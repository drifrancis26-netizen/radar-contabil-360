"""v3.0.39 — Diário de Títulos (Raffinato): complementa o histórico dos lançamentos do financeiro.

O relatório "Relatório Diário de Títulos · Pagos" traz, por título, a Observação (FOLHA SALARIAL, RESCISÃO-JOSÉ,
FÉRIAS DE 03/02 A 04/03, FGTS RESCISÓRIO...), a competência e multa/juro/desconto. O Nº do título é o mesmo
"Nº Título" da Conta Financeira, então o Saldovera junta os dois pelo número.

Regras:
- não cria movimento nem altera valor: só acrescenta texto ao histórico (e a natureza para agrupar quando a
  pessoa do título é a própria empresa);
- leitura provada: a soma do Pago de cada dia confere com "Total do Dia ... Baixas" e o total com o "Total Geral";
  qualquer diferença bloqueia o arquivo;
- o PDF sobrepõe colunas (pessoa longa invade a Emissão), por isso os campos são separados pela ordem em que
  foram desenhados, não pela posição.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request, UploadFile

router = APIRouter()
D = r'\d{2}/\d{2}/\d{4}'
MONEY = r'-?\d{1,3}(?:\.\d{3})*,\d{2}'
Z = Decimal('0')
COLS = ('numero', 'pessoa', 'emissao', 'status', 'observacao', 'prev', 'venc', 'baixa', 'comp', 'valor', 'multa', 'desconto', 'pago')
CAB = {'Nº': 'numero', 'Pessoa': 'pessoa', 'Emissão': 'emissao', 'Status': 'status', 'Observação': 'observacao', 'Prev.': 'prev',
       'Venc.': 'venc', 'Data': 'baixa', 'Comp.': 'comp', 'Valor': 'valor', 'Multa/Juro': 'multa', 'Desconto': 'desconto', 'Pago': 'pago'}


def _m(s):
    return Decimal(s.replace('.', '').replace(',', '.'))


def _iso(s):
    return f'{s[6:10]}-{s[3:5]}-{s[0:2]}' if s and re.fullmatch(D, s) else ''


def eh_diario(texto: str) -> bool:
    t = (texto or '').upper()
    return 'RELATÓRIO DIÁRIO DE TÍTULOS' in t and 'Nº PESSOA EMISSÃO STATUS OBSERVAÇÃO' in t


def _linhas(page):
    """Linhas com os pedaços de texto na ordem de desenho: [(x0, texto)]."""
    grupos = []
    for c in page.chars:
        g = next((g for g in grupos if abs(g[0] - c['top']) <= 1.5), None)
        if g is None:
            g = [c['top'], []]; grupos.append(g)
        g[1].append(c)
    out = []
    for top, cs in sorted(grupos, key=lambda g: g[0]):
        toks, cur = [], None
        for c in cs:
            if cur and (c['x0'] < cur[2] - 1 or c['x0'] - cur[2] > 2.5):
                toks.append(cur); cur = None
            if cur:
                cur[1] += c['text']; cur[2] = c['x1']
            else:
                cur = [c['x0'], c['text'], c['x1']]
        if cur:
            toks.append(cur)
        out.append([(t[0], t[1].strip()) for t in toks if t[1].strip()])
    return out


def ler(raw: bytes) -> dict:
    import pdfplumber
    titulos, avisos = [], []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        first = pdf.pages[0].extract_text() or ''
        if not eh_diario(first):
            raise ValueError('Não é o Relatório Diário de Títulos do Raffinato')
        per = re.search(r'a partir de (' + D + r') até (' + D + ')', first, re.I)
        cnpj = re.search(r'CNPJ:\s*([\d./-]+)', first)
        nome = next((l for l in first.splitlines()[1:3] if 'LTDA' in l.upper() or 'EIRELI' in l.upper()), first.splitlines()[1] if len(first.splitlines()) > 1 else '')
        secao, x_col, dia, total_geral = 'Pagar', None, [], None
        for pn, page in enumerate(pdf.pages, 1):
            for toks in _linhas(page):
                texto = ' '.join(t for _, t in sorted(toks))
                if not toks or texto.startswith('Raffinato '):
                    continue
                if texto in ('Pagar', 'Receber'):
                    secao = texto; continue
                if texto.startswith('Nº Pessoa Emissão'):
                    x_col = sorted((x, CAB[t.split()[0]]) for x, t in toks if t.split()[0] in CAB)
                    continue
                tot = re.search(r'Total (do Dia|Geral): Títulos: (' + MONEY + r').*Baixas: (' + MONEY + ')', texto)
                if tot:
                    baixas = _m(tot[3])
                    if tot[1] == 'do Dia':
                        soma = sum((t['pago'] for t in dia), Z)
                        if soma != baixas:
                            raise ValueError(f'Diário de Títulos: o dia não fecha na página {pn} (títulos {soma} × total {baixas})')
                        dia = []
                    else:
                        total_geral = baixas
                    continue
                if not x_col or not re.match(r'\d+-\d+$', toks[0][1] if toks[0][0] < 60 else next((t for x, t in toks if x < 60), '')):
                    continue
                campos = {}
                for x, t in toks:
                    col = max((c for c in x_col if c[0] <= x + 4), default=x_col[0])[1]
                    campos[col] = (campos.get(col, '') + ' ' + t).strip()
                try:
                    tit = {'secao': secao, 'numero': campos['numero'], 'pessoa': campos.get('pessoa', ''),
                           'emissao': _iso(campos.get('emissao', '')), 'status': campos.get('status', ''),
                           'observacao': re.sub(r'\s+', ' ', campos.get('observacao', '')).strip(),
                           'prev': _iso(campos.get('prev', '')), 'venc': _iso(campos.get('venc', '')),
                           'baixa': _iso(campos.get('baixa', '')), 'comp': campos.get('comp', ''),
                           'valor': _m(campos['valor']), 'multa': _m(campos.get('multa') or '0,00'),
                           'desconto': _m(campos.get('desconto') or '0,00'), 'pagina': pn}
                    tit['pago'] = _m(campos['pago']) if campos.get('pago') else tit['valor'] + tit['multa'] - tit['desconto']
                except (KeyError, ArithmeticError) as e:
                    raise ValueError(f'Diário de Títulos: linha não interpretada na página {pn}: {texto[:90]}') from e
                if tit['valor'] + tit['multa'] - tit['desconto'] != tit['pago']:
                    raise ValueError(f'Diário de Títulos: título {tit["numero"]} não fecha (valor + multa - desconto ≠ pago)')
                if not campos.get('pago'):
                    avisos.append(f'Título {tit["numero"]}: coluna Pago em branco no PDF; usado valor + multa - desconto.')
                dia.append(tit); titulos.append(tit)
    if not titulos or total_geral is None:
        raise ValueError('Diário de Títulos: relatório sem títulos ou sem o Total Geral')
    if dia:
        raise ValueError('Diário de Títulos: o último dia não tem total')
    soma = sum((t['pago'] for t in titulos), Z)
    if soma != total_geral:
        raise ValueError(f'Diário de Títulos: soma dos títulos ({soma}) difere do Total Geral ({total_geral})')
    return {'cnpj': cnpj[1] if cnpj else '', 'nome': nome.strip(), 'inicio': _iso(per[1]) if per else '', 'fim': _iso(per[2]) if per else '',
            'titulos': titulos, 'total': soma, 'avisos': avisos, 'hash': hashlib.sha256(raw).hexdigest()}


# ------------------------------------------------------------------ guardar por empresa e complementar o financeiro

def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS diario_titulos_v339 (company_id TEXT NOT NULL, sha TEXT NOT NULL, nome TEXT NOT NULL,
        inicio TEXT, fim TEXT, qtd INTEGER, total TEXT, titulos_json TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id, sha))''')


def indice(db, cid) -> dict:
    """Nº do título → dados do título (o arquivo mais novo vence)."""
    try:
        schema(db)
        idx = {}
        for (blob,) in db.execute('SELECT titulos_json FROM diario_titulos_v339 WHERE company_id=? ORDER BY em', (cid,)):
            for t in json.loads(blob):
                idx[t['numero']] = t
        return idx
    except Exception:
        return {}


def complementar(fin_rows: list, idx: dict) -> int:
    """Acrescenta Observação/competência do Diário às linhas do financeiro com o mesmo Nº de título.
    Valor e data ficam como estão. Devolve quantas linhas foram complementadas."""
    n = 0
    for r in fin_rows:
        t = idx.get(str(r.get('documento') or '').strip())
        if not t:
            continue
        r['complemento'] = t.get('observacao') or ''
        r['competencia'] = t.get('comp') or ''
        if Decimal(str(t.get('multa') or 0)) or Decimal(str(t.get('desconto') or 0)):
            r['multa_juro'], r['desconto_titulo'] = str(t.get('multa')), str(t.get('desconto'))
        n += 1
    return n


def _salvar(db, cid, lido, nome):
    schema(db)
    tit = [{k: (str(v) if isinstance(v, Decimal) else v) for k, v in t.items()} for t in lido['titulos']]
    db.execute('INSERT OR REPLACE INTO diario_titulos_v339 VALUES (?,?,?,?,?,?,?,?,?)',
               (cid, lido['hash'], nome[:170], lido['inicio'], lido['fim'], len(tit), str(lido['total']),
                json.dumps(tit, ensure_ascii=False), datetime.now(timezone.utc).isoformat(timespec='seconds')))


def _resumo(lido):
    obs = sum(1 for t in lido['titulos'] if t['observacao'])
    return {'inicio': lido['inicio'], 'fim': lido['fim'], 'titulos': len(lido['titulos']), 'com_observacao': obs,
            'total': str(lido['total']).replace('.', ','), 'cnpj': lido['cnpj'], 'nome': lido['nome'], 'avisos': lido['avisos'][:5],
            'exemplos': [{'numero': t['numero'], 'pessoa': t['pessoa'][:50], 'observacao': t['observacao'][:70],
                          'pago': str(t['pago']).replace('.', ',')} for t in lido['titulos'] if t['observacao']][:6]}


@router.post('/api/v339/company/{company_id}/diario-titulos')
async def rota_salvar(company_id: str, req: Request, file: UploadFile):
    from hub_api import _db, _local
    from hub_setup import only, company_record
    _local(req, True); cid = only(company_id)
    raw = await file.read(40 * 1024 * 1024 + 1)
    if len(raw) > 40 * 1024 * 1024:
        raise HTTPException(413, 'Arquivo acima de 40 MB')
    from starlette.concurrency import run_in_threadpool
    try:
        lido = await run_in_threadpool(ler, raw)
    except ValueError as e:
        raise HTTPException(422, str(e))
    with _db() as db:
        cnpj_emp = re.sub(r'\D', '', str(company_record(db, cid)[0] or ''))
        if cnpj_emp and re.sub(r'\D', '', lido['cnpj']) and re.sub(r'\D', '', lido['cnpj']) != cnpj_emp:
            raise HTTPException(409, f'Este Diário de Títulos é do CNPJ {lido["cnpj"]}, não desta empresa; nada foi gravado.')
        _salvar(db, cid, lido, file.filename or 'diario.pdf')
    return {'saved': True, **_resumo(lido)}


@router.get('/api/v339/company/{company_id}/diario-titulos')
def rota_lista(company_id: str, req: Request):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, False); cid = only(company_id)
    with _db() as db:
        schema(db)
        return {'arquivos': [dict(zip(('sha', 'nome', 'inicio', 'fim', 'titulos', 'total', 'em'), r)) for r in db.execute(
            'SELECT sha,nome,inicio,fim,qtd,total,em FROM diario_titulos_v339 WHERE company_id=? ORDER BY inicio DESC', (cid,))]}


@router.delete('/api/v339/company/{company_id}/diario-titulos/{sha}')
def rota_apagar(company_id: str, sha: str, req: Request):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, True); cid = only(company_id)
    with _db() as db:
        schema(db)
        n = db.execute('DELETE FROM diario_titulos_v339 WHERE company_id=? AND sha=?', (cid, sha)).rowcount
    return {'deleted': bool(n)}
