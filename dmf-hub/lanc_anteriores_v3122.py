"""v3.0.122: "Lançamentos" do sistema contábil (relação de lançamentos de um período já escriturado) como FONTE de natureza para a
conciliação, quando o período vai ser refeito.

Caso: o período foi importado no sistema contábil com erros (valores duplicados etc.) e será apagado e refeito pelo extrato. Muitos
lançamentos antigos estão certos — a natureza foi perguntada ao cliente. Este módulo lê a relação de lançamentos e, para
cada movimento do EXTRATO, procura o lançamento antigo que movimentou a MESMA conta do banco, no mesmo sentido, com o
MESMO valor e a mesma data (ou até 3 dias de diferença). Achado, a sugestão herda a contrapartida e o histórico.

Regras que preservam o extrato:
  * o valor, a data e a quantidade de lançamentos vêm sempre do extrato; o lançamento antigo só dá a natureza;
  * pareamento 1 para 1: um lançamento antigo serve a UM movimento do banco (duplicados antigos não duplicam nada);
  * lançamento antigo cuja contrapartida é OUTRA conta bancária da empresa = transferência entre contas próprias: vai pela
    conta transitória (os dois extratos zeram nela), nunca banco contra banco;
  * lote antigo com várias contrapartidas (D 953 683,65 + D 372 55,04 / C 890 738,69) vira o mesmo desmembramento;
  * regra cadastrada pelo usuário prevalece; nada é aprovado sozinho.

Leitura: totais impressos (débitos = créditos, número de lançamentos) conferidos; se não fecham, nada é gravado.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/v3122')
Z = Decimal('0')
VAL = r'\d{1,3}(?:[ .]\d{3})*,\d{2}'   # v3.0.199: milhar com espaço ou com ponto
_LIN = re.compile(rf'^(\d{{2}}/\d{{2}}/\d{{4}}) (\d+) (\d+) ({VAL}) (-?{VAL}) (.*?)\s*$')
_USR = re.compile(r'^(.*?)\s+([A-Z0-9][A-Z0-9._-]{2,})$')


def _d(s):
    s = str(s).replace(' ', '').replace('.', '')
    neg = s.startswith('-')
    v = Decimal(s.lstrip('-').replace(',', '.'))
    return -v if neg else v


def _iso(s):
    return f'{s[6:10]}-{s[3:5]}-{s[:2]}'


def eh_lancamentos(texto: str) -> bool:
    t = texto.upper()
    return 'LANÇAMENTOS' in t and 'DÉBITO-CRÉDITO' in t and 'HISTÓRICO' in t and 'USUÁRIO' in t


def ler(raw: bytes) -> dict:
    from bancos_v3031 import texto_paginas
    pages = texto_paginas(raw)
    if not pages or not eh_lancamentos('\n'.join(pages[:1])):
        raise ValueError('Não é a relação de "Lançamentos" do sistema contábil (colunas Data, Débito, Crédito, Valor, Débito-Crédito, Histórico, Usuário)')
    txt = '\n'.join(pages)
    cnpj = re.search(r'(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})', txt)
    per = re.search(r'Período:\s*(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})', txt)
    tdeb = re.search(rf'Total de débitos:\s*({VAL})', txt)
    tcred = re.search(rf'Total de créditos:\s*({VAL})', txt)
    qtd = re.search(r'Número de lançamentos:\s*(\d+)', txt)
    if not (cnpj and per and tdeb and tcred and qtd):
        raise ValueError('Relação de lançamentos sem CNPJ, período ou totais impressos (Total de débitos/créditos e Número de lançamentos); leitura bloqueada')
    # cabeçalho da página: o texto do PDF às vezes vem sem a linha "Data Débito Crédito..." e com as linhas do topo em
    #   outra ordem; elas são puladas pelo conteúdo. O histórico continua de uma página para a outra.
    fixas = set()
    for ln in pages[0].splitlines():
        ln = ln.strip()
        if _LIN.match(ln):
            break
        fixas.add(ln)
    pula = re.compile(r'^(\d+/\d+|\d{2}/\d{2}/\d{4}|Hora:.*|Emissão:.*|Página:.*|Período:.*|C\.N\.P\.J\.:.*|LANÇAMENTOS|'
                      r'Data Débito Crédito.*|Sistema licenciado.*)$')
    linhas, atual = [], None
    for pi, pg in enumerate(pages, 1):
        for ln in pg.splitlines():
            ln = ln.strip()
            if not ln or ln in fixas or pula.match(ln):
                continue
            if ln.startswith('Total de débitos') or ln.startswith('Total de créditos') or ln.startswith('Número de lançamentos'):
                atual = None
                continue
            m = _LIN.match(ln)
            if m:
                dt, deb, cred, val, acum, resto = m.groups()
                u = _USR.match(resto)
                hist, usuario = (u.group(1), u.group(2)) if u else (resto, '')
                atual = {'data': _iso(dt), 'deb': deb, 'cred': cred, 'valor': _d(val), 'acum': _d(acum), 'hist': [hist], 'usuario': usuario, 'pg': pi}
                linhas.append(atual)
            elif re.match(r'^\d{2}/\d{2}/\d{4}\s', ln):
                raise ValueError(f'Relação de lançamentos: linha fora do layout na página {pi} ("{ln[:80]}"); leitura bloqueada')
            elif atual is not None:
                atual['hist'].append(ln)
    soma = sum((x['valor'] for x in linhas), Z)
    deb_tot = sum((x['valor'] for x in linhas if x['deb'] != '0'), Z)
    cred_tot = sum((x['valor'] for x in linhas if x['cred'] != '0'), Z)
    if len(linhas) != int(qtd.group(1)):
        raise ValueError(f'Relação de lançamentos: li {len(linhas)} lançamentos, o relatório imprime {qtd.group(1)}; leitura bloqueada')
    if deb_tot != _d(tdeb.group(1)) or cred_tot != _d(tcred.group(1)):
        raise ValueError(f'Relação de lançamentos: débitos {deb_tot} / créditos {cred_tot} lidos não batem com os totais impressos '
                         f'{tdeb.group(1)} / {tcred.group(1)}; leitura bloqueada')
    # lotes: linha com débito e crédito é um lançamento sozinho; linhas com "0" num dos lados formam um lote que fecha
    #   quando débitos = créditos dentro dele
    lotes, aberto = [], None
    for x in linhas:
        h = re.sub(r'\s+', ' ', ' '.join(x['hist'])).strip().rstrip('-').strip()
        if x['deb'] != '0' and x['cred'] != '0':
            lotes.append({'data': x['data'], 'p': [[x['deb'], 'D', str(x['valor'])], [x['cred'], 'C', str(x['valor'])]],
                          'h': h, 'u': x['usuario'], 'pg': x['pg']})
            continue
        if aberto is None:
            aberto = {'data': x['data'], 'p': [], 'h': h, 'u': x['usuario'], 'pg': x['pg'], 's': Z}
        aberto['p'].append([x['deb'], 'D', str(x['valor'])] if x['deb'] != '0' else [x['cred'], 'C', str(x['valor'])])
        aberto['s'] += x['valor'] if x['deb'] != '0' else -x['valor']
        if aberto['s'] == 0:
            aberto.pop('s'); lotes.append(aberto); aberto = None
    avisos = []
    if aberto is not None:
        avisos.append('O último lote do relatório não fecha (débitos ≠ créditos) e foi deixado de fora.')
    return {'lotes': lotes, 'metadata': {
        'cnpj': cnpj.group(1), 'start': _iso(per.group(1)), 'end': _iso(per.group(2)), 'count': len(linhas), 'lotes': len(lotes),
        'total_debitos': str(deb_tot), 'total_creditos': str(cred_tot), 'warnings': avisos}}


# ====================================================================== banco de dados e rotas

def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS lanc_anteriores_v3122 (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, sha256 TEXT NOT NULL, filename TEXT NOT NULL,
        metadata_json TEXT NOT NULL, lotes_json TEXT NOT NULL, imported_at TEXT NOT NULL, UNIQUE(company_id, sha256))''')


def lotes_da_empresa(db, cid):
    try:
        _schema(db)
        out = []
        for (blob,) in db.execute('SELECT lotes_json FROM lanc_anteriores_v3122 WHERE company_id=? ORDER BY imported_at', (cid,)):
            out.extend(json.loads(blob))
        return out
    except Exception:
        return []


def _ctx(req, company_id):
    from hub_api import _db, _local
    from hub_setup import company_record, only
    _local(req)
    cid = only(company_id)
    return cid, _db, company_record


@router.post('/company/{company_id}/lancamentos-anteriores')
async def rota_importar(company_id: str, req: Request):
    cid, _db, company_record = _ctx(req, company_id)
    form = await req.form(max_files=1, max_fields=3)
    try:
        f = form.get('file')
        if not f:
            raise HTTPException(422, 'Selecione o PDF "Lançamentos" do sistema contábil')
        raw = await f.read(80 * 1024 * 1024 + 1)
        nome = f.filename or 'lancamentos.pdf'
        salvar = str(form.get('salvar') or '') in ('1', 'true', 'sim')
    finally:
        await form.close()
    from starlette.concurrency import run_in_threadpool
    try:
        lido = await run_in_threadpool(ler, raw)
    except ValueError as e:
        raise HTTPException(422, str(e))
    with _db() as db:
        _schema(db)
        cnpj, _ = company_record(db, cid)
        doc = re.sub(r'\D', '', lido['metadata']['cnpj'])
        if doc[:8] != re.sub(r'\D', '', cnpj or '')[:8]:
            raise HTTPException(409, f'Os lançamentos são do CNPJ {lido["metadata"]["cnpj"]}, não da empresa selecionada')
        sha = hashlib.sha256(raw).hexdigest()
        m = lido['metadata']
        if not salvar:
            return {'preview': True, 'metadata': m}
        if db.execute('SELECT 1 FROM lanc_anteriores_v3122 WHERE company_id=? AND sha256=?', (cid, sha)).fetchone():
            return {'saved': True, 'duplicate': True, 'metadata': m}
        db.execute('INSERT INTO lanc_anteriores_v3122 VALUES (?,?,?,?,?,?,?)',
                   (secrets.token_urlsafe(12), cid, sha, nome[:170], json.dumps(m, ensure_ascii=False),
                    json.dumps(lido['lotes'], ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
    return {'saved': True, 'duplicate': False, 'metadata': m}


@router.get('/company/{company_id}/lancamentos-anteriores')
def rota_listar(company_id: str, req: Request):
    cid, _db, _ = _ctx(req, company_id)
    with _db() as db:
        _schema(db)
        return {'arquivos': [{'id': i, 'arquivo': f, 'imported_at': t, **json.loads(m)} for i, f, m, t in db.execute(
            'SELECT id,filename,metadata_json,imported_at FROM lanc_anteriores_v3122 WHERE company_id=? ORDER BY imported_at DESC', (cid,))]}


@router.delete('/company/{company_id}/lancamentos-anteriores/{arq_id}')
def rota_excluir(company_id: str, arq_id: str, req: Request):
    cid, _db, _ = _ctx(req, company_id)
    with _db() as db:
        _schema(db)
        n = db.execute('DELETE FROM lanc_anteriores_v3122 WHERE company_id=? AND id=?', (cid, arq_id)).rowcount
    if not n:
        raise HTTPException(404, 'Arquivo não encontrado nesta empresa')
    return {'deleted': True}


# ====================================================================== pareamento com o extrato

def _dias(a, b):
    try:
        return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)
    except Exception:
        return 999


def aplicar(sugs, conta_banco, lotes, contas_bancos=(), transitoria='', janela=3):
    """Pós-classificação: cada movimento do extrato herda a natureza do lançamento antigo da MESMA conta do banco, no mesmo
    sentido e valor, data igual (1ª passada) ou até `janela` dias (2ª passada). 1 para 1. Devolve quantos herdaram."""
    conta_banco = str(conta_banco or '').strip()
    if not conta_banco or not lotes:
        return 0
    outros_bancos = {str(c).strip() for c in contas_bancos if str(c or '').strip() and str(c).strip() != conta_banco}
    idx = {}
    for k, lt in enumerate(lotes):
        lado = [p for p in lt['p'] if p[0] == conta_banco]
        if len(lado) != 1:
            continue                       # o banco não aparece, ou aparece mais de uma vez no lote: ambíguo
        conta, dc, val = lado[0]
        if any(p[1] == dc for p in lt['p'] if p is not lado[0]):
            continue                       # outra partida do mesmo lado do banco: não dá para herdar só a contrapartida
        cent = int(Decimal(val) * 100) * (1 if dc == 'D' else -1)
        idx.setdefault(cent, []).append(k)
    usados, herdou = set(), 0
    for passada in (0, 1):
        for s in sugs:
            if s.get('_anterior') or s.get('layer') == 'REGRA':
                continue
            try:
                cent = int(Decimal(str(s['amount'])) * 100)
            except Exception:
                continue
            cands = [k for k in idx.get(cent, []) if k not in usados
                     and (_dias(lotes[k]['data'], s['date']) == 0 if passada == 0 else _dias(lotes[k]['data'], s['date']) <= janela)]
            if not cands:
                continue
            k = min(cands, key=lambda k: (_dias(lotes[k]['data'], s['date']), lotes[k]['data']))
            usados.add(k)
            _herdar(s, lotes[k], conta_banco, outros_bancos, transitoria, len(cands))
            herdou += 1
    # 3ª passada: o banco junta vários lançamentos antigos do mesmo dia (cobrança com várias NF, boletos do mesmo
    #   fornecedor): a ÚNICA combinação de 2 a 4 lançamentos antigos ainda livres que soma o valor do banco vira o
    #   desmembramento. Mais de uma combinação possível = fica como está (não adivinha).
    from itertools import combinations
    por_lado = {}
    for cent, ks in idx.items():
        for k in ks:
            por_lado.setdefault(1 if cent > 0 else -1, []).append((k, abs(cent)))
    for s in sugs:
        if s.get('_anterior') or s.get('layer') == 'REGRA':
            continue
        try:
            cent = int(Decimal(str(s['amount'])) * 100)
        except Exception:
            continue
        sinal = 1 if cent > 0 else -1
        for jan in (0, janela):
            livres = [(k, v) for k, v in por_lado.get(sinal, []) if k not in usados and v < abs(cent)
                      and _dias(lotes[k]['data'], s['date']) <= jan]
            if len(livres) > 30:
                livres = sorted(livres, key=lambda kv: _dias(lotes[kv[0]]['data'], s['date']))[:30]
            achados = []
            for n in (2, 3, 4):
                for comb in combinations(livres, n):
                    if sum(v for _, v in comb) == abs(cent):
                        achados.append(comb)
                        if len(achados) > 1:
                            break
                if len(achados) > 1:
                    break
            if len(achados) == 1:
                ks = [k for k, _ in achados[0]]
                usados.update(ks)
                _herdar_varios(s, [lotes[k] for k in ks], conta_banco)
                herdou += 1
                break
            if achados:
                break
    for s in sugs:
        s.pop('_anterior', None)
    return herdou


def _herdar_varios(s, lts, conta_banco):
    entrada = Decimal(str(s['amount'])) > 0
    linhas = []
    for lt in lts:
        for conta, dc, val in lt['p']:
            if conta == conta_banco:
                continue
            linhas.append({'debit': conta_banco if entrada else conta, 'credit': conta if entrada else conta_banco,
                           'value': str(Decimal(val)), 'history': (lt.get('h') or '')[:250]})
    datas = sorted({lt['data'] for lt in lts})
    s['_anterior'] = True
    s['anterior'] = {'data': datas[0], 'usuario': ', '.join(sorted({lt.get('u', '') for lt in lts if lt.get('u')})),
                     'partidas': [p for lt in lts for p in lt['p']], 'historico': ' | '.join(lt.get('h', '') for lt in lts), 'varios': len(lts)}
    s.update(contra=linhas[0]['credit' if entrada else 'debit'], layer='ANTERIOR', confidence='MEDIA', status='SUGERIDO',
             history=' / '.join(dict.fromkeys(lt.get('h', '') for lt in lts))[:250], lines=linhas,
             reason=(f'O banco juntou {len(lts)} lançamentos anteriores do sistema contábil ({", ".join(d[8:10] + "/" + d[5:7] for d in datas)}) que somam '
                     'exatamente este valor — é a única combinação possível. Desmembrado como estava, cada parte com o seu histórico. '
                     'Valor total e data são os do extrato.'))
    _partes(s, linhas, entrada)


def _partes(s, linhas, entrada):
    """v3.0.123: sugestão com várias linhas vai como desmembramento (a aprovação lê 'partes'; sem isso aprovaria uma
    linha só, com a 1ª conta e o valor inteiro)."""
    if len(linhas) > 1:
        s['partes'] = [{'conta': l['credit'] if entrada else l['debit'], 'valor': l['value'], 'historico': l['history']} for l in linhas]
    else:
        s.pop('partes', None)


def _herdar(s, lt, conta_banco, outros_bancos, transitoria, n_cands):
    contras = [p for p in lt['p'] if p[0] != conta_banco]
    entrada = Decimal(str(s['amount'])) > 0
    d = lt['data']
    origem = f'Lançamento anterior no sistema contábil de {d[8:10]}/{d[5:7]}/{d[:4]}' + (f' ({lt["u"]})' if lt.get('u') else '')
    partidas = ' + '.join(f'{"D" if p[1] == "D" else "C"} {p[0]}' for p in lt['p'])
    antes = s.get('layer') if s.get('layer') not in (None, '', 'PENDENTE') else ''
    hist = (lt.get('h') or s.get('history') or '')[:250]
    s['_anterior'] = True
    s['anterior'] = {'data': d, 'usuario': lt.get('u', ''), 'partidas': lt['p'], 'historico': lt.get('h', ''), 'pagina': lt.get('pg')}
    if contras and all(p[0] in outros_bancos for p in contras):
        # transferência entre contas próprias: pela transitória, para os dois extratos zerarem
        motivo = (f'{origem}: {partidas}, transferência para outra conta bancária da empresa. Vai pela conta transitória '
                  '(o outro extrato lança a outra ponta e a transitória zera). Valor e data do extrato.')
        s.update(contra=str(transitoria or ''), layer='TRANSFERENCIA', confidence='MEDIA', reason=motivo + ('' if transitoria else ' Cadastre a conta transitória.'),
                 status='SUGERIDO' if transitoria else 'PENDENTE', history=hist)
        if transitoria:
            v = str(abs(Decimal(str(s['amount']))))
            s['lines'] = [{'debit': conta_banco if entrada else str(transitoria), 'credit': str(transitoria) if entrada else conta_banco,
                           'value': v, 'history': hist}]
        else:
            s['lines'] = []
        return
    linhas = []
    for conta, dc, val in contras:
        # do lado do banco, cada contrapartida mantém o seu valor (lote desmembrado como estava)
        linhas.append({'debit': conta_banco if entrada else conta, 'credit': conta if entrada else conta_banco, 'value': str(Decimal(val)), 'history': hist})
    conf = 'ALTA' if (_dias(d, s['date']) == 0 and n_cands == 1) else 'MEDIA'
    motivo = (f'{origem}: {partidas} — natureza já identificada. Valor e data são os do extrato; o lançamento antigo só dá a conta e o histórico.'
              + (f' Havia {n_cands} lançamentos antigos iguais (duplicados?): usado um só.' if n_cands > 1 else '')
              + (f' Antes: {antes.lower()}.' if antes else ''))
    s.update(contra=contras[0][0], layer='ANTERIOR', confidence=conf, reason=motivo,
             status='SUGERIDO', history=hist, lines=linhas)
    _partes(s, linhas, entrada)
