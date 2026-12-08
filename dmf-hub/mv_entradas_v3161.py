"""v3.0.161 — Produtos das notas pelo relatório "Entradas de Produtos" do SoulMV (R_ENTRADA).

Para que serve
  Na Controladoria (aba Imobilizado e composição pelo Razão), o botão "produtos" de um lançamento mostra os itens da nota.
  Até a v3.0.160 os itens vinham só do XML importado em Provisões › XML. Muitas notas de compra (marketplace, notas que o
  fornecedor não manda XML, notas de meses sem XML) só existem no MV. Agora, quando o XML da nota não está no Saldovera,
  os itens vêm do relatório "Entradas de Produtos" do MV, com a origem dita na tela ("itens do MV").

Regras
  - O XML (documento fiscal) continua vencendo: o MV só entra quando não há XML da nota.
  - Guarda só descrição, unidade, quantidade, unitário e total de cada produto, por documento + fornecedor do MV.
  - Reimportar o mesmo período substitui os documentos com a mesma chave (documento, fornecedor, data de entrada).
  - É consulta: não gera lançamento, não muda classificação.

Leitura
  Texto do PDF (pdfplumber, sem layout) ou TXT exportado pelo próprio MV. Cabeçalho de cada documento:
    "Entrada: 17/08/2026" · "Documento: 000000004 Tipo: NOTA FISCAL Fornecedor:71 AGUIARMED ... CNPJ/CPF: 63.456.879/0001-09"
  Linha de produto: código, descrição, unidade e a série de valores (Quant, Unitário, ..., Vl. Total, Conv. Lote Qtd);
  a descrição pode continuar nas linhas seguintes. O Vl. Total é o penúltimo valor da linha (o último é a quantidade do lote).
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request, UploadFile

router = APIRouter()
API = '/api/v22/company/{company_id}/controladoria/mv-entradas'
Z = Decimal('0')

_NUM = r'-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?|-?\d+\.\d+'
R_ENT = re.compile(r'^\s*Entrada:\s*(\d{2}/\d{2}/\d{4})')
R_DOC = re.compile(r'^\s*Documento:\s*(\S+)\s+Tipo:\s*(.+?)\s+Fornecedor:\s*(\d+)\s+(.+?)(?:\s+CNPJ/CPF:\s*(\S*))?\s*$')
R_ITEM = re.compile(r'^\s*(\d{1,9})\s+(.+?)\s+([A-ZÀ-Ü][A-ZÀ-Ü./]*)\s+((?:' + _NUM + r')(?:\s+(?:' + _NUM + r')){3,})(?:\s+(\S.*))?\s*$')
FIM_DESC = re.compile(r'^\s*(Resumo por|Documento:|Entrada:|\* As Entradas|HOSPITAL|SOULMV|Relat[óo]rio|Per[íi]odo|Produtos Considerados|'
                      r'Pr[óo]prios|Motivo|Unitario|Produto\s+Unidade|MV \|)', re.I)


def _dec(t):
    t = str(t).strip()
    try:
        if ',' in t:
            return Decimal(t.replace('.', '').replace(',', '.'))
        return Decimal(t)
    except InvalidOperation:
        return None


def _iso(d):
    return f'{d[6:10]}-{d[3:5]}-{d[:2]}' if re.fullmatch(r'\d{2}/\d{2}/\d{4}', d or '') else ''


def ler_texto(txt: str):
    """Texto do relatório → lista de documentos com itens. Levanta ValueError se não for o relatório."""
    if 'Entradas de Produtos' not in txt[:4000]:
        raise ValueError('Não é o relatório "Entradas de Produtos" do MV (R_ENTRADA).')
    docs, doc, data, item, por_chave = [], None, '', None, {}
    for linha in txt.splitlines():
        m = R_ENT.match(linha)
        if m:
            data, item = m[1], None
            continue
        m = R_DOC.match(linha)
        if m:
            k = (_num(m[1]), m[3], _iso(data))
            if k in por_chave:                     # o mesmo documento continua na página seguinte (cabeçalho repetido)
                doc = por_chave[k]
            else:
                doc = {'documento': m[1], 'tipo': m[2].strip(), 'fornecedor_cod': m[3], 'fornecedor': m[4].strip(),
                       'cnpj': (m[5] or '').strip(), 'entrada': _iso(data), 'itens': [], 'total_produtos': ''}
                docs.append(doc); por_chave[k] = doc
            item = None
            continue
        if doc is None:
            continue
        mt = re.search(r'Total Produtos:\s*(' + _NUM + ')', linha)
        if mt:
            doc['total_produtos'] = str(_dec(mt[1]) or ''); item = None
            continue
        m = R_ITEM.match(linha)
        if m:
            nums = [_dec(x) for x in m[4].split()]
            if len(nums) >= 4 and None not in nums and nums[0] and nums[0] > 0:
                qt, vu = nums[0], nums[1]
                real = nums[3] if len(nums) > 3 and nums[3] else vu        # "Vl Real" (unitário depois do desconto)
                alvo = qt * real
                cands = [(abs(v - alvo), -k, v) for k, v in enumerate(nums[4:]) if v] or [(abs(v - alvo), -k, v) for k, v in enumerate(nums[2:]) if v]
                total = min(cands)[2] if cands else alvo.quantize(Decimal('0.01'))
                item = {'codigo': m[1], 'produto': m[2].strip(), 'unidade': m[3], 'quantidade': str(qt), 'unitario': str(vu),
                        'valor': str(total)}
                doc['itens'].append(item)
                continue
        if item is not None:
            if not linha.strip() or FIM_DESC.match(linha):
                item = None
                continue
            if len(item['produto']) < 200:
                item['produto'] = (item['produto'] + ' ' + linha.strip())[:200]
    docs = [d for d in docs if d['itens']]
    if not docs:
        raise ValueError('O relatório não tem produtos legíveis (veja se é o "Entradas de Produtos" em PDF com texto).')
    for d in docs:
        d['total'] = str(sum((Decimal(i['valor']) for i in d['itens']), Z))
    return docs


def ler(raw: bytes, nome: str = ''):
    if raw[:4] == b'%PDF':
        import hub_imports as H
        txt = '\n'.join(H._pdf_text(raw))
    else:
        for enc in ('utf-8', 'cp1252', 'latin-1'):
            try:
                txt = raw.decode(enc); break
            except UnicodeDecodeError:
                continue
    return ler_texto(txt)


def _tab(db):
    db.execute('''CREATE TABLE IF NOT EXISTS mv_entradas_v3161 (company_id TEXT NOT NULL, chave TEXT NOT NULL, numero TEXT NOT NULL,
                  dados TEXT NOT NULL, arquivo TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id, chave))''')
    db.execute('CREATE INDEX IF NOT EXISTS ix_mv_entradas_v3161_num ON mv_entradas_v3161(company_id, numero)')


def _num(d):
    return str(d or '').strip().lstrip('0') or '0'


def gravar(db, cid, docs, arquivo):
    _tab(db)
    agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    for d in docs:
        chave = f"{_num(d['documento'])}|{d['fornecedor_cod']}|{d['entrada']}"
        db.execute('INSERT OR REPLACE INTO mv_entradas_v3161 VALUES (?,?,?,?,?,?)',
                   (cid, chave, _num(d['documento']), json.dumps(d, ensure_ascii=False), arquivo[:200], agora))
    return len(docs)


def resumo(db, cid):
    _tab(db)
    r = db.execute('SELECT COUNT(*), MIN(json_extract(dados,"$.entrada")), MAX(json_extract(dados,"$.entrada")) '
                   'FROM mv_entradas_v3161 WHERE company_id=?', (cid,)).fetchone()
    return {'documentos': r[0] or 0, 'de': r[1] or '', 'ate': r[2] or ''}


def buscar(db, cid, numero, alvo_palavras, palavras, valor='', data='', *, estrito=False):
    """Documento do MV com esse número; desempata pelo fornecedor (palavras do histórico), valor e mês. None se não houver."""
    _tab(db)
    rows = db.execute('SELECT dados FROM mv_entradas_v3161 WHERE company_id=? AND numero=?', (cid, _num(numero))).fetchall()
    if not rows:
        return None
    cands = []
    for blob, in rows:
        d = json.loads(blob)
        pts = len(alvo_palavras & palavras(d.get('fornecedor'))) * 10
        try:
            pts += 5 if valor and abs(Decimal(d.get('total') or '0') - Decimal(str(valor))) < Decimal('0.05') else 0
        except Exception:
            pass
        mesmo_mes = bool(data) and str(d.get('entrada') or '')[:7] == str(data)[:7]
        pts += int(mesmo_mes)
        if not estrito or mesmo_mes:
            cands.append((pts, d))
    if not cands:
        return None
    cands.sort(key=lambda x: -x[0])
    pts, d = cands[0]
    # várias entradas do mesmo documento e fornecedor (entrega parcial): junta os itens
    mesmos = [x for p, x in cands if x.get('fornecedor_cod') == d.get('fornecedor_cod')]
    concorrentes = len({x.get('fornecedor_cod') for p, x in cands})
    if estrito and (pts < 6 or not d.get('fornecedor_cod') or any(p == pts and x not in mesmos for p, x in cands)):
        return {'ambigua': concorrentes}
    if pts < 10 and concorrentes > 1:
        return {'ambigua': len(cands)}
    itens = [dict(i, ncm='', cfop='') for x in mesmos for i in x.get('itens') or []]
    total = sum((Decimal(x.get('total') or '0') for x in mesmos), Z)
    return {'achada': True, 'origem': 'mv', 'modelo': d.get('tipo') or 'NOTA FISCAL', 'fornecedor': d.get('fornecedor') or '',
            'cnpj': d.get('cnpj') or '', 'emissao': min(x.get('entrada') or '' for x in mesmos), 'total': str(total),
            'chave': '', 'descricao': '', 'itens': itens, 'entradas_mv': len(mesmos), 'pontos': pts}


@router.post(API)
async def rota_ler(company_id: str, req: Request, file: UploadFile):
    import controladoria_v370 as C
    cid, _db = C._ctx(req, company_id, True)
    raw = await file.read(60 * 1024 * 1024 + 1)
    if len(raw) > 60 * 1024 * 1024:
        raise HTTPException(413, 'Relatório acima de 60 MB')
    from starlette.concurrency import run_in_threadpool
    try:
        docs = await run_in_threadpool(ler, raw, file.filename or '')
    except ValueError as e:
        raise HTTPException(422, str(e))
    nome = (file.filename or 'R_ENTRADA.pdf') + ' · ' + hashlib.sha256(raw).hexdigest()[:12]
    with _db() as db:
        n = gravar(db, cid, docs, nome)
        r = resumo(db, cid)
    return {'lidos': n, 'itens': sum(len(d['itens']) for d in docs), **r}


@router.get(API)
def rota_resumo(company_id: str, req: Request):
    import controladoria_v370 as C
    cid, _db = C._ctx(req, company_id)
    with _db() as db:
        return resumo(db, cid)
