"""Reclassificação de um lado do Razão da conta de pendências, sem alterar a fonte.
v3.0.220 (M-4): a conta é por empresa — 909 (Rancho, padrão) ou 1180 (Rede Longevus, padrão pelo CNPJ);
configurável em /motor/pendencias-conta. O Razão importado precisa ser da conta da empresa."""
from __future__ import annotations

import calendar
import csv
import hashlib
import io
import json
import re
import zipfile
from collections import Counter
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from centro_custo_conc_v3104 import e_resultado, modo as usa_centros
from export_dominio_txt import gerar, limpar
from hub_api import _db, _local
from hub_motor_v109 import _export_settings, _plan, _schema as schema_motor
from hub_setup import company_record, only
from razao_dominio import ler
from razao_v14 import MAX_BYTES, _iso, agora, chaves

ROTA = '/company/{company_id}/motor/pendencias-909'
router = APIRouter(prefix='/api/v11')
CONTA = '909'          # v3.0.220 (M-4): padrão do Rancho; a conta por empresa é resolvida em _conta_pendencias()
CONTA_PADRAO_LONGEVUS = '1180'
CNPJ_LONGEVUS = '56228293000113'   # REDE LONGEVUS DE SAUDE LTDA (ver doc principal no Drive)


def _conta_pendencias(db, cid):
    """v3.0.220 (M-4): conta de pendências da empresa — configurada em pendencias_conta_v3220; sem configuração,
    Longevus (CNPJ acima) usa 1180 e as demais usam 909. Nunca assume 909 para a Longevus."""
    db.execute('CREATE TABLE IF NOT EXISTS pendencias_conta_v3220 (company_id TEXT PRIMARY KEY, conta TEXT NOT NULL, em TEXT NOT NULL)')
    row = db.execute('SELECT conta FROM pendencias_conta_v3220 WHERE company_id=?', (cid,)).fetchone()
    if row and re.fullmatch(r'\d{1,7}', row[0]):
        return row[0]
    try:
        cnpj, _ = company_record(db, cid)
        if re.sub(r'\D', '', cnpj or '') == CNPJ_LONGEVUS:
            return CONTA_PADRAO_LONGEVUS
    except Exception:
        pass
    return CONTA


@router.get('/company/{company_id}/motor/pendencias-conta')
def rota_conta(company_id: str, req: Request):
    """v3.0.220 (M-4): qual conta de pendências esta empresa usa (909 Rancho / 1180 Longevus)."""
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        return {'conta_pendencias': _conta_pendencias(db, cid), 'padrao_rancho': CONTA, 'padrao_longevus': CONTA_PADRAO_LONGEVUS}


@router.post('/company/{company_id}/motor/pendencias-conta')
async def rota_definir_conta(company_id: str, req: Request):
    """v3.0.220 (M-4): define a conta de pendências da empresa (administrador)."""
    _local(req, True)
    cid = only(company_id)
    o = await req.json()
    conta = str(o.get('conta') or '').strip()
    if not re.fullmatch(r'\d{1,7}', conta):
        raise HTTPException(422, 'Conta de pendências: só números, até 7 dígitos')
    with _db() as db:
        company_record(db, cid)
        _conta_pendencias(db, cid)
        db.execute('INSERT INTO pendencias_conta_v3220 VALUES (?,?,?) ON CONFLICT(company_id) DO UPDATE SET conta=excluded.conta, em=excluded.em',
                   (cid, conta, agora()))
    return {'saved': True, 'conta_pendencias': conta}


class Parte(BaseModel):
    conta: str = Field(pattern=r'^\d{1,7}$')
    valor: str = Field(pattern=r'^\d{1,13}\.\d{2}$')
    historico: str = Field(default='', max_length=200)


class Classificacao(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=5000)
    conta: str = Field(default='', max_length=7, pattern=r'^\d*$')
    revisao: int = Field(ge=0)
    partes: list[Parte] | None = Field(default=None, min_length=2, max_length=50)


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS pendencias_909_lotes_v3211 (
        company_id TEXT NOT NULL, id TEXT NOT NULL, arquivo TEXT NOT NULL, importado TEXT NOT NULL,
        inicio TEXT NOT NULL, fim TEXT NOT NULL, movimentos_json TEXT NOT NULL, revisao INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(company_id, id))''')
    db.execute('''CREATE TABLE IF NOT EXISTS pendencias_909_classificacoes_v3211 (
        company_id TEXT NOT NULL, lote TEXT NOT NULL, linha INTEGER NOT NULL, destino TEXT NOT NULL,
        PRIMARY KEY(company_id, lote, linha))''')


def _lote(db, cid, lote):
    row = db.execute('''SELECT arquivo, inicio, fim, movimentos_json, revisao FROM pendencias_909_lotes_v3211
                       WHERE company_id=? AND id=?''', (cid, lote)).fetchone()
    if row is None:
        raise HTTPException(404, 'Razão de pendências não encontrado nesta empresa.')
    return row


def ler_pendencias(raw, cnpj, conta=CONTA):
    doc = ler(raw)
    meta = doc['metadata']
    if meta['cnpj'] != re.sub(r'\D', '', cnpj):
        raise ValueError('O CNPJ do Razão precisa ser igual ao da empresa selecionada.')
    if not doc['conferido']:
        raise ValueError('Leitura do Razão inconclusiva. ' + ' '.join(doc['avisos'][:3]))
    contas = [c for c in doc['contas'] if c['codigo'] == conta]
    if len(contas) != 1 or meta['por_centro']:
        raise ValueError(f'Emita o Razão da conta {conta} em um único bloco, com a contrapartida e sem quebra por centro de custo.')
    conta_doc = contas[0]
    if conta_doc['totais'] != [conta_doc['total_debito'], conta_doc['total_credito']]:
        raise ValueError(f'Os totais de débito e crédito precisam coincidir com os totais impressos da conta {conta}.')
    ini, fim = (_iso(meta[k]) for k in ('inicio', 'fim'))
    date.fromisoformat(ini)
    date.fromisoformat(fim)
    itens = chaves(conta_doc['lancamentos'])
    numeros = Counter(x['numero'] for x in itens)
    movimentos = []
    for x in itens:
        date.fromisoformat(x['data'])
        if not ini <= x['data'] <= fim or Decimal(x['valor']) <= 0:
            raise ValueError('O Razão tem movimento fora do período ou com valor inválido.')
        codigo = x['contrapartida']
        bloqueio = (
            'Número original ausente ou repetido no Razão' if not x['numero'] or numeros[x['numero']] != 1 else
            'Contrapartida ausente ou inválida' if not re.fullmatch(r'\d{1,7}', codigo) or int(codigo) == int(conta) else
            'Movimento com filial informada' if x['filial'] else ''
        )
        movimentos.append({k: x[k] for k in ('data', 'numero', 'lado', 'valor', 'historico', 'contrapartida')} |
                          {'id': x['i'], 'bloqueio': bloqueio})
    return ini, fim, movimentos


def _analiticas(db, cid):
    return {k: p for k, p in _plan(db, cid).items() if p['analytical'] and re.fullmatch(r'\d{1,7}', k)}


def _classificacoes(db, cid, lote):
    return dict(db.execute('''SELECT linha,destino FROM pendencias_909_classificacoes_v3211
                              WHERE company_id=? AND lote=?''', (cid, lote)))


def _destino(valor):
    # As classificações simples das versões anteriores continuam sendo um código reduzido.
    return {'destino': '', 'partes': json.loads(valor)} if valor.startswith('[') else {'destino': valor, 'partes': []}


def _partes(x, valor):
    conf = _destino(valor)
    return conf['partes'] or [{'conta': conf['destino'], 'valor': x['valor'], 'historico': ''}]


def _validar_partes(x, partes, plano):
    fixa = x['contrapartida']
    if (x['bloqueio'] or fixa not in plano
        or any(p['conta'] not in plano or int(p['conta']) == int(fixa) for p in partes)):
        mensagem = x['bloqueio'] or 'Confira a contrapartida e use contas analíticas diferentes da conta original.'
        raise HTTPException(422, f'Lançamento {x["numero"]}: {mensagem}')
    valores = [Decimal(p['valor']) for p in partes]
    if any(v <= 0 for v in valores) or sum(valores) != Decimal(x['valor']):
        raise HTTPException(422, f'Lançamento {x["numero"]}: cada parte deve ser positiva e a soma deve fechar com o valor original.')


@router.get(ROTA)
def listar(company_id: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        conta = _conta_pendencias(db, cid)
        rows = db.execute('''SELECT id,arquivo,inicio,fim FROM pendencias_909_lotes_v3211
                             WHERE company_id=? ORDER BY importado DESC,id''', (cid,)).fetchall()
    return {'conta_pendencias': conta,
            'lotes': [dict(zip(('id', 'arquivo', 'inicio', 'fim'), row)) for row in rows]}


@router.post(ROTA)
async def importar(company_id: str, req: Request):
    _local(req)
    cid = only(company_id)
    with _db() as db:
        cnpj, _ = company_record(db, cid)
        conta = _conta_pendencias(db, cid)
    form = await req.form(max_files=1, max_fields=1)
    try:
        arquivo = form.get('file')
        if not isinstance(arquivo, UploadFile):
            raise HTTPException(422, 'Selecione o PDF do Razão.')
        nome = (arquivo.filename or 'Razão.pdf').replace('\\', '/').rsplit('/', 1)[-1][:240]
        raw = await arquivo.read(MAX_BYTES + 1)
    finally:
        await form.close()
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, 'Razão acima de 80 MB.')
    if not nome.lower().endswith('.pdf') or not raw.startswith(b'%PDF-'):
        raise HTTPException(422, f'Envie o Razão da conta {conta} em PDF.')
    lote = hashlib.sha256(raw).hexdigest()
    with _db() as db:
        _schema(db)
        existente = db.execute('SELECT 1 FROM pendencias_909_lotes_v3211 WHERE company_id=? AND id=?', (cid, lote)).fetchone()
    if existente:
        return {'id': lote, 'existente': True, 'conta_pendencias': conta}
    try:
        ini, fim, movimentos = await run_in_threadpool(ler_pendencias, raw, cnpj, conta)
    except (ValueError, ArithmeticError) as e:
        raise HTTPException(422, str(e)) from e
    with _db() as db:
        _schema(db)
        db.execute('''INSERT OR IGNORE INTO pendencias_909_lotes_v3211
                      (company_id,id,arquivo,importado,inicio,fim,movimentos_json) VALUES (?,?,?,?,?,?,?)''',
                   (cid, lote, nome, agora(), ini, fim, json.dumps(movimentos, ensure_ascii=False)))
    return {'id': lote, 'existente': False, 'conta_pendencias': conta}


@router.get(ROTA + '/{lote}')
def abrir(company_id: str, lote: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        _schema(db)
        db.execute('BEGIN')
        arquivo, ini, fim, blob, revisao = _lote(db, cid, lote)
        destinos = _classificacoes(db, cid, lote)
        plano = _analiticas(db, cid)
        conta = _conta_pendencias(db, cid)
    return {'arquivo': arquivo, 'inicio': ini, 'fim': fim, 'revisao': revisao, 'conta_pendencias': conta,
            'movimentos': [x | _destino(destinos.get(x['id'], '')) for x in json.loads(blob)],
            'contas': [{'codigo': k, 'nome': p['description']} for k, p in plano.items()]}


@router.post(ROTA + '/{lote}/classificar')
def classificar(company_id: str, lote: str, alteracao: Classificacao, req: Request):
    _local(req)
    cid = only(company_id)
    with _db() as db:
        _schema(db)
        db.execute('BEGIN IMMEDIATE')
        _, _, _, blob, revisao = _lote(db, cid, lote)
        if revisao != alteracao.revisao:
            raise HTTPException(409, 'A revisão mudou em outra sessão. Os dados foram atualizados. Selecione as linhas novamente.')
        movimentos = json.loads(blob)
        ids = sorted(set(alteracao.ids))
        destino = alteracao.conta
        plano = _analiticas(db, cid)
        if alteracao.partes is not None and (len(ids) != 1 or destino):
            raise HTTPException(422, 'Desmembre um lançamento por vez.')
        if destino and destino not in plano:
            raise HTTPException(422, 'Escolha uma conta analítica do plano.')
        for i in ids:
            if not 0 <= i < len(movimentos):
                raise HTTPException(422, 'Selecione apenas linhas deste Razão.')
            x = movimentos[i]
            if alteracao.partes is not None:
                partes = [p.model_dump() for p in alteracao.partes]
                _validar_partes(x, partes, plano)
                destino = json.dumps(partes, ensure_ascii=False)
            elif destino:
                _validar_partes(x, _partes(x, destino), plano)
        if destino:
            db.executemany('''INSERT INTO pendencias_909_classificacoes_v3211 VALUES (?,?,?,?)
                              ON CONFLICT(company_id,lote,linha) DO UPDATE SET destino=excluded.destino''',
                           [(cid, lote, i, destino) for i in ids])
        else:
            db.executemany('DELETE FROM pendencias_909_classificacoes_v3211 WHERE company_id=? AND lote=? AND linha=?',
                           [(cid, lote, i) for i in ids])
        db.execute('UPDATE pendencias_909_lotes_v3211 SET revisao=revisao+1 WHERE company_id=? AND id=?', (cid, lote))
    return {'revisao': revisao + 1}


@router.get(ROTA + '/{lote}/exportar')
def exportar(company_id: str, lote: str, req: Request, revisao: int, mes: str = ''):
    _local(req, False)
    cid = only(company_id)
    if mes and (not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', mes) or mes.startswith('0000-')):
        raise HTTPException(422, 'Selecione a competência que deseja exportar.')
    with _db() as db:
        cnpj, _ = company_record(db, cid)
        _schema(db)
        schema_motor(db)
        db.execute('BEGIN')
        _, _, _, blob, atual = _lote(db, cid, lote)
        if revisao != atual:
            raise HTTPException(409, 'A revisão mudou. Confira as classificações antes de baixar novamente.')
        destinos = _classificacoes(db, cid, lote)
        plano = _analiticas(db, cid)
        cfg = _export_settings(db, cid)
        exige_centro = usa_centros(db, cid)
        conta = _conta_pendencias(db, cid)
    movimentos = [(x, _partes(x, destinos[x['id']])) for x in json.loads(blob) if (not mes or x['data'][:7] == mes) and x['id'] in destinos]
    if exige_centro and any(e_resultado(plano, c) for x, partes in movimentos
                            for c in [x['contrapartida'], *(p['conta'] for p in partes)]):
        raise HTTPException(422, 'A empresa exige centro de custo nas contas de resultado. Este TXT não pode preservar esse dado.')
    por_mes = {}
    for x, partes in movimentos:
        por_mes.setdefault(x['data'][:7], []).append((x, partes))
    if not por_mes:
        raise HTTPException(422, 'Nenhum lançamento classificado no período selecionado.')
    pacote = io.BytesIO()
    with zipfile.ZipFile(pacote, 'w', zipfile.ZIP_DEFLATED) as z:
        for competencia, linhas in sorted(por_mes.items()):
            txt, lista = _arquivos_mes(cnpj, cfg, plano, competencia, linhas, conta)
            z.writestr(f'PENDENCIAS_{conta}_{cnpj}_{competencia}.txt', txt)
            z.writestr(f'ORIGINAIS_PARA_CONFERIR_{competencia}.csv', lista)
    nome = f'PENDENCIAS_{conta}_{cnpj}_{mes or "TODAS_COMPETENCIAS"}'
    return Response(pacote.getvalue(), media_type='application/zip',
                    headers={'Content-Disposition': f'attachment; filename="{nome}.zip"', 'Cache-Control': 'no-store'})


def _arquivos_mes(cnpj, cfg, plano, mes, movimentos, conta=CONTA):
    lancamentos = []
    lista = io.StringIO(newline='')
    csv_out = csv.writer(lista, delimiter=';')
    csv_out.writerow(['Data', 'Número original', 'Débito original', 'Crédito original', 'Valor', 'Novo débito', 'Novo crédito', 'Histórico', 'Valores das partes'])
    for x, partes in movimentos:
        _validar_partes(x, partes, plano)
        c = x['contrapartida']
        dt, valor, historico = x['data'], x['valor'], x['historico']
        debitos, creditos = [], []
        for p in partes:
            debito, credito = (p['conta'], c) if x['lado'] == 'D' else (c, p['conta'])
            debitos.append(debito)
            creditos.append(credito)
            lancamentos.append({'date': dt, 'value': p['valor'], 'history': p['historico'] or historico,
                                'debit': debito, 'credit': credito})
        texto_csv = limpar(historico)
        if texto_csv.startswith(('=', '+', '-', '@')):
            texto_csv = "'" + texto_csv
        csv_out.writerow([date.fromisoformat(dt).strftime('%d/%m/%Y'), x['numero'],
                          conta if x['lado'] == 'D' else c, c if x['lado'] == 'D' else conta,
                          valor.replace('.', ','), ' + '.join(dict.fromkeys(debitos)), ' + '.join(dict.fromkeys(creditos)), texto_csv,
                          ' + '.join(p['valor'].replace('.', ',') for p in partes) if len(partes) > 1 else ''])
    ano, nmes = map(int, mes.split('-'))
    try:
        txt, _ = gerar(cfg['dominio_company_code'], cnpj, mes + '-01',
                       f'{mes}-{calendar.monthrange(ano, nmes)[1]:02}', lancamentos, set(plano),
                       **{k: cfg[k] for k in ('controle_cabecalho', 'usuario', 'complemento_02', 'sequencia', 'bom')})
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return txt, lista.getvalue().encode('utf-8-sig')
