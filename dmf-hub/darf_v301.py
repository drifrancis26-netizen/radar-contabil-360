"""v3.0.1: DARF e Comprovante de Arrecadação da Receita Federal — guia de impostos unificada desmembrada por conta.

Caso de uso: a empresa paga uma guia só (ex.: DARF da DCTFWeb de 10.000,00 = 8.000,00 de INSS + 2.000,00 de IRRF) e o
banco mostra um débito único. Na contabilidade cada imposto vai para a sua conta, sempre contra o banco.

Como funciona:
- O PDF do DARF (guia a pagar) ou do Comprovante de Arrecadação (pagamento feito, emitido no e-CAC) traz a
  "Composição do Documento de Arrecadação": Código · Denominação · Principal · Multa · Juros · Total.
- Cada linha é lida pela posição das colunas do cabeçalho; principal + multa + juros tem de dar o total da linha, e a
  soma das linhas tem de dar o total do documento impresso. Se algo não fechar, nada é importado.
- O operador define uma vez a conta de cada código de receita (1082 → INSS a recolher, 0561 → IRRF a recolher...) e as
  contas de multa e de juros. A saída do banco com o mesmo valor e data compatível recebe a sugestão "DARF" já
  desmembrada. Nada é aprovado sozinho.
- Datas: no Comprovante vale a data de arrecadação (até 3 dias de diferença para o banco); na guia vale o vencimento
  (pagamento de até 40 dias antes a 5 dias depois).
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from hub_api import _db, _local
from hub_setup import company_record, only
from texto_pt import plur

# Guardado em 26/10/2026 a pedido do usuário: por enquanto só o "Desmembrar" manual na Conciliação.
# Para ligar: ATIVO = True (rotas, sugestão "DARF" no motor e a seção no passo 6 da configuração voltam juntas).
ATIVO = False

router = APIRouter(prefix='/api/v20')
MAX_BYTES = 20 * 1024 * 1024
DINHEIRO = re.compile(r'^\d{1,3}(?:\.\d{3})*,\d{2}$')
CODIGO = re.compile(r'^(\d{4})(?:-(\d{1,2}))?$')
COLUNAS = ('principal', 'multa', 'juros', 'total')
MULTA, JUROS = '_MULTA', '_JUROS'


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _dec(t):
    return Decimal(t.replace('.', '').replace(',', '.'))


def _iso(br):
    d, m, a = br.split('/')
    return f'{a}-{m}-{d}'


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS darf_docs_v301 (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, chave TEXT NOT NULL, arquivo TEXT NOT NULL, origem TEXT NOT NULL,
        numero TEXT NOT NULL, cnpj TEXT NOT NULL, periodo TEXT NOT NULL, vencimento TEXT NOT NULL, arrecadacao TEXT NOT NULL,
        total TEXT NOT NULL, composicao_json TEXT NOT NULL, em TEXT NOT NULL, UNIQUE(company_id, chave))''')
    db.execute('''CREATE TABLE IF NOT EXISTS darf_contas_v301 (
        company_id TEXT NOT NULL, codigo TEXT NOT NULL, conta TEXT NOT NULL, PRIMARY KEY(company_id, codigo))''')


# ------------------------------------------------------------------ leitura do PDF

def _linhas(words):
    out = []
    for w in sorted(words, key=lambda w: (round(w['top']), w['x0'])):
        if out and abs(out[-1][0] - w['top']) <= 2.5:
            out[-1][1].append(w)
        else:
            out.append([w['top'], [w]])
    return [(t, sorted(ws, key=lambda w: w['x0'])) for t, ws in out]


def _campo(linhas, rotulo, padrao):
    """Valor de um campo do formulário: na mesma linha, logo depois do rótulo, ou na linha de baixo, na mesma coluna
    (o DARF imprime os rótulos numa linha e os valores embaixo)."""
    pat = re.compile(padrao)
    for i, (_, ws) in enumerate(linhas):
        txt = ' '.join(w['text'] for w in ws)
        m = re.search(rotulo, txt, re.I)
        if not m:
            continue
        # palavra onde o rótulo começa
        pos, x_rot = 0, ws[0]['x0']
        for w in ws:
            if pos >= m.start():
                x_rot = w['x0']; break
            pos += len(w['text']) + 1
        fim = len(txt[:m.end()].split())
        depois = ws[fim:]
        if depois and pat.fullmatch(depois[0]['text']):
            return depois[0]['text']
        for _, prox in linhas[i + 1:i + 3]:
            cand = [w for w in prox if pat.fullmatch(w['text']) and abs(w['x0'] - x_rot) <= 40]
            if cand:
                return min(cand, key=lambda w: abs(w['x0'] - x_rot))['text']
    return ''


def _cabecalho(texto, linhas):
    up = texto.upper()
    origem = 'comprovante' if 'COMPROVANTE DE ARRECADA' in up else 'darf'
    cnpj = re.search(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}', texto)
    numero = re.search(r'(\d{2}\.\d{2}\.\d{5}\.\d{7}-\d|\d{17})', texto)
    DATA = r'\d{2}/\d{2}/\d{4}'
    venc = _campo(linhas, r'Data\s+de\s+Vencimento|Vencimento', DATA) or _campo(linhas, r'Pagar\s+este\s+documento\s+at[ée]', DATA)
    arrec = _campo(linhas, r'Data\s+(?:de\s+|da\s+)?Arrecada[çc][ãa]o', DATA)
    per = _campo(linhas, r'Per[íi]odo\s+de\s+Apura[çc][ãa]o', r'\d{2}/\d{2}/\d{4}|\d{2}/\d{4}|[A-Za-zÀ-ÿ]+/\d{4}')
    return {'origem': origem, 'cnpj': re.sub(r'\D', '', cnpj.group(0)) if cnpj else '',
            'numero': re.sub(r'\D', '', numero.group(1)) if numero else '', 'periodo': per,
            'vencimento': _iso(venc) if venc else '', 'arrecadacao': _iso(arrec) if arrec else ''}


def _total_impresso(linhas_texto):
    for i, t in enumerate(linhas_texto):
        if re.search(r'Valor\s+Total\s+do\s+Documento', t, re.I):
            for cand in [t] + linhas_texto[i + 1:i + 3]:
                vals = re.findall(r'\d{1,3}(?:\.\d{3})*,\d{2}', cand)
                if vals:
                    return _dec(vals[-1])
    return None


def ler_pagina(page_words, texto):
    """Um documento (DARF ou comprovante) por página. Devolve None se a página não tem a composição."""
    linhas = _linhas(page_words)
    cab_i = next((i for i, (_, ws) in enumerate(linhas)
                  if {'Principal', 'Multa', 'Juros', 'Total'} <= {w['text'] for w in ws} and any(w['text'].startswith('C') and 'digo' in w['text'] for w in ws)), None)
    if cab_i is None:
        return None
    cab = {w['text'].lower(): w for w in linhas[cab_i][1] if w['text'].lower() in COLUNAS}
    centros = {k: (w['x0'] + w['x1']) / 2 for k, w in cab.items()}
    bordas = {k: w['x1'] for k, w in cab.items()}
    itens, problemas, totais = [], [], None
    for _, ws in linhas[cab_i + 1:]:
        txt = ' '.join(w['text'] for w in ws)
        if re.match(r'(Totais|Total\s+(?:do|geral))', txt, re.I) or re.search(r'Valor\s+Total\s+do\s+Documento', txt, re.I):
            vals = _valores(ws, centros, bordas)
            if vals is not None and vals.get('total') is not None:
                totais = vals
            break
        m = CODIGO.match(ws[0]['text'])
        if m and ws[0]['x1'] < min(centros.values()):
            vals = _valores(ws, centros, bordas)
            nome = ' '.join(w['text'] for w in ws[1:] if not DINHEIRO.match(w['text'])).strip()
            if vals is None or vals.get('total') is None:
                problemas.append(f'código {ws[0]["text"]}: valores fora das colunas')
                continue
            p, mu, j, t = (vals.get(k) or Decimal(0) for k in COLUNAS)
            if vals.get('principal') is None:
                p = t - mu - j
            if p + mu + j != t:
                problemas.append(f'código {ws[0]["text"]}: principal + multa + juros ({p + mu + j}) diferente do total ({t})')
                continue
            itens.append({'codigo': m.group(1), 'variacao': m.group(2) or '', 'denominacao': nome[:200],
                          'principal': str(p), 'multa': str(mu), 'juros': str(j), 'total': str(t)})
        elif itens and not any(DINHEIRO.match(w['text']) for w in ws) and len(txt) < 200 and not re.match(r'(PA|Per[íi]odo|Vencimento|Observa)', txt):
            itens[-1]['denominacao'] = (itens[-1]['denominacao'] + ' ' + txt).strip()[:200]   # denominação em 2 linhas
    linhas_texto = [l for l in texto.splitlines()]
    impresso = _total_impresso(linhas_texto)
    if impresso is None and totais:
        impresso = totais['total']
    return {'itens': itens, 'problemas': problemas, 'total_impresso': impresso, **_cabecalho(texto, linhas)}


def _valores(ws, centros, bordas):
    out = {}
    for w in ws:
        if not DINHEIRO.match(w['text']):
            continue
        meio = (w['x0'] + w['x1']) / 2
        k = min(centros, key=lambda c: min(abs(centros[c] - meio), abs(bordas[c] - w['x1'])))
        if min(abs(centros[k] - meio), abs(bordas[k] - w['x1'])) > 45 or k in out:
            return None
        out[k] = _dec(w['text'])
    return out


def ler_pdf(raw: bytes):
    import pdfplumber
    docs, problemas = [], []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for n, page in enumerate(pdf.pages, 1):
            texto = page.extract_text() or ''
            d = ler_pagina(page.extract_words(), texto)
            page.close()
            if d is None:
                continue
            d['pagina'] = n
            if d['problemas']:
                problemas += [f'p{n} {x}' for x in d['problemas']]
                continue
            if not d['itens']:
                problemas.append(f'p{n}: composição sem linhas de receita')
                continue
            soma = sum((Decimal(i['total']) for i in d['itens']), Decimal(0))
            if d['total_impresso'] is None:
                problemas.append(f'p{n}: total do documento não encontrado')
                continue
            if soma != d['total_impresso']:
                problemas.append(f'p{n}: as receitas somam {soma} e o total do documento é {d["total_impresso"]}')
                continue
            if not (d['arrecadacao'] or d['vencimento']):
                problemas.append(f'p{n}: data de vencimento ou de arrecadação não encontrada')
                continue
            d['total'] = str(soma)
            docs.append(d)
    if problemas:
        raise ValueError('DARF: ' + plur(len(problemas), 'documento não fechou', 'documentos não fecharam') +
                         '; importação bloqueada. ' + '; '.join(problemas[:3]))
    if not docs:
        raise ValueError('Não encontrei a "Composição do Documento de Arrecadação" neste PDF. Use o DARF com composição '
                         '(ex.: DCTFWeb) ou o Comprovante de Arrecadação do e-CAC.')
    return docs


# ------------------------------------------------------------------ sugestão no motor

def _dias(a, b):
    return (date.fromisoformat(a) - date.fromisoformat(b)).days


def candidatos(docs, data_banco, valor_cent):
    out = []
    for d in docs:
        if int(Decimal(d['total']) * 100) != valor_cent:
            continue
        if d['arrecadacao']:
            dist = abs(_dias(data_banco, d['arrecadacao']))
            if dist <= 3:
                out.append((dist, d))
        elif d['vencimento']:
            delta = _dias(data_banco, d['vencimento'])
            if -40 <= delta <= 5:
                out.append((abs(delta), d))
    out.sort(key=lambda x: x[0])
    return out


def partes_do_doc(d, contas):
    """Linhas do lançamento: uma por conta (receitas da mesma conta se juntam), multa e juros nas contas próprias."""
    por_conta, faltam = {}, []

    def soma(conta, rotulo, v):
        if v <= 0:
            return
        if not conta:
            faltam.append(rotulo)
            return
        por_conta.setdefault(conta, [Decimal(0), []])
        por_conta[conta][0] += v
        por_conta[conta][1].append(rotulo)
    for i in d['composicao']:
        soma(contas.get(i['codigo'], ''), f'código {i["codigo"]}', Decimal(i['principal']))
        soma(contas.get(MULTA, ''), 'multa', Decimal(i['multa']))
        soma(contas.get(JUROS, ''), 'juros', Decimal(i['juros']))
    numero = d['numero'][-8:] if d['numero'] else ''
    partes = [{'conta': c, 'valor': str(v), 'historico': f'PAGTO DARF {numero} - {", ".join(dict.fromkeys(r))}'.replace('  ', ' ')[:512]}
              for c, (v, r) in por_conta.items()]
    return partes, list(dict.fromkeys(faltam))


def aplicar_darf(db, cid, sugs, conta_banco):
    if not ATIVO:
        return
    try:
        _schema(db)
        docs = [dict(zip(('id', 'origem', 'numero', 'periodo', 'vencimento', 'arrecadacao', 'total', 'composicao'), (*r[:7], json.loads(r[7]))))
                for r in db.execute('SELECT id,origem,numero,periodo,vencimento,arrecadacao,total,composicao_json FROM darf_docs_v301 WHERE company_id=?', (cid,))]
        contas = dict(db.execute('SELECT codigo,conta FROM darf_contas_v301 WHERE company_id=?', (cid,)).fetchall())
    except Exception:
        return
    if not docs:
        return
    # o mesmo pagamento pode ter guia e comprovante importados: vale o comprovante
    comp = {d['numero'] for d in docs if d['origem'] == 'comprovante' and d['numero']}
    docs = [d for d in docs if not (d['origem'] == 'darf' and d['numero'] in comp)]
    from classifier_v109 import _linhas as linhas_simples, cents
    usados = set()
    for s in sugs:
        if s.get('fora_do_banco') or (s.get('decision') or {}).get('status') == 'APROVADO':
            continue
        if s.get('layer') not in ('PENDENTE', 'REGRA', 'MEMORIA', 'IA'):
            continue
        try:
            c = cents(s['amount'])
        except Exception:
            continue
        if c >= 0:
            continue
        cands = [x for x in candidatos(docs, str(s.get('date'))[:10], -c) if x[1]['id'] not in usados]
        if not cands or (len(cands) > 1 and cands[0][0] == cands[1][0]):
            continue                                  # nenhum ou dois documentos iguais: o operador decide
        d = cands[0][1]
        usados.add(d['id'])
        partes, faltam = partes_do_doc(d, contas)
        rotulo = 'Comprovante de Arrecadação' if d['origem'] == 'comprovante' else 'DARF'
        quando = d['arrecadacao'] or d['vencimento']
        motivo = (f'{rotulo} {d["numero"] or ""} de {quando[8:10]}/{quando[5:7]}/{quando[:4]}, mesmo valor: '
                  + ', '.join(f'{i["codigo"]} {Decimal(i["total"]):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.') for i in d['composicao']) + '.')
        s['darf'] = {'id': d['id'], 'numero': d['numero'], 'origem': d['origem'], 'composicao': d['composicao'], 'faltam': faltam}
        if faltam:
            s.update(layer='DARF', confidence='ALTA', status='PENDENTE', contra='', partes=[],
                     reason=motivo + ' Defina a conta de ' + ', '.join(faltam) + ' (Configuração da empresa, passo 6) para desmembrar.')
            continue
        hist = f'PAGTO DARF {d["numero"][-8:] if d["numero"] else ""} {d["periodo"]}'.strip()[:512]
        s.update(layer='DARF', confidence='ALTA', status='SUGERIDO', reason=motivo, history=hist)
        if len(partes) == 1:
            s['contra'] = partes[0]['conta']; s['partes'] = []
            s['lines'] = linhas_simples(s, c, conta_banco)
        else:
            s['contra'] = partes[0]['conta']; s['partes'] = partes
            s['lines'] = [{'debit': p['conta'], 'credit': conta_banco, 'value': p['valor'], 'history': p['historico']} for p in partes]


# ------------------------------------------------------------------ rotas

@router.get('/company/{company_id}/darf')
def listar(company_id: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        docs = [{'id': r[0], 'arquivo': r[1], 'origem': r[2], 'numero': r[3], 'periodo': r[4], 'vencimento': r[5],
                 'arrecadacao': r[6], 'total': r[7], 'composicao': json.loads(r[8]), 'em': r[9]}
                for r in db.execute('''SELECT id,arquivo,origem,numero,periodo,vencimento,arrecadacao,total,composicao_json,em
                    FROM darf_docs_v301 WHERE company_id=? ORDER BY COALESCE(NULLIF(arrecadacao,''),vencimento) DESC''', (cid,))]
        contas = dict(db.execute('SELECT codigo,conta FROM darf_contas_v301 WHERE company_id=?', (cid,)).fetchall())
    codigos = {}
    for d in docs:
        for i in d['composicao']:
            codigos.setdefault(i['codigo'], i['denominacao'])
    return {'documentos': docs, 'contas': contas, 'codigos': [{'codigo': k, 'denominacao': v} for k, v in sorted(codigos.items())]}


@router.post('/company/{company_id}/darf')
async def importar(company_id: str, req: Request, file: UploadFile = File(...)):
    _local(req)
    cid = only(company_id)
    raw = await file.read(MAX_BYTES + 1)
    nome = (file.filename or 'darf.pdf')[:200]
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, 'Arquivo excede 20 MB')
    if not raw.startswith(b'%PDF'):
        raise HTTPException(422, 'Envie o DARF ou o Comprovante de Arrecadação em PDF')

    def _corpo():
        try:
            docs = ler_pdf(raw)
        except ValueError as e:
            raise HTTPException(422, str(e))
        except Exception:
            raise HTTPException(422, 'Não consegui ler este PDF. Confira se é o DARF ou o Comprovante de Arrecadação da Receita.')
        with _db() as db:
            cnpj, _ = company_record(db, cid)
            _schema(db)
            raiz = re.sub(r'\D', '', cnpj or '')[:8]
            outra = [d for d in docs if d['cnpj'] and raiz and d['cnpj'][:8] != raiz]
            if outra:
                raise HTTPException(409, f'Este DARF é do CNPJ {outra[0]["cnpj"]}, de outra empresa')
            novos = 0
            for d in docs:
                chave = f'{d["origem"]}:{d["numero"]}' if d['numero'] else 'sha:' + hashlib.sha256(raw).hexdigest()[:24] + f':{d["pagina"]}'
                n = db.execute('''INSERT OR IGNORE INTO darf_docs_v301 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                               (secrets.token_urlsafe(10), cid, chave, nome, d['origem'], d['numero'], d['cnpj'], d['periodo'],
                                d['vencimento'], d['arrecadacao'], d['total'], json.dumps(d['itens'], ensure_ascii=False), _agora())).rowcount
                novos += n
            contas = dict(db.execute('SELECT codigo,conta FROM darf_contas_v301 WHERE company_id=?', (cid,)).fetchall())
        sem = sorted({i['codigo'] for d in docs for i in d['itens'] if i['codigo'] not in contas})
        if any(Decimal(i['multa']) > 0 for d in docs for i in d['itens']) and MULTA not in contas:
            sem.append('multa')
        if any(Decimal(i['juros']) > 0 for d in docs for i in d['itens']) and JUROS not in contas:
            sem.append('juros')
        return {'documentos': len(docs), 'novos': novos, 'repetidos': len(docs) - novos,
                'total': str(sum((Decimal(d['total']) for d in docs), Decimal(0))), 'sem_conta': sem}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)


@router.post('/company/{company_id}/darf/{did}/excluir')
def excluir(company_id: str, did: str, req: Request):
    _local(req)
    cid = only(company_id)
    with _db() as db:
        _schema(db)
        n = db.execute('DELETE FROM darf_docs_v301 WHERE company_id=? AND id=?', (cid, did)).rowcount
    if not n:
        raise HTTPException(404, 'Documento não encontrado nesta empresa')
    return {'ok': True}


@router.post('/company/{company_id}/darf/contas')
async def salvar_contas(company_id: str, req: Request):
    _local(req)
    cid = only(company_id)
    o = await req.json()
    contas = o.get('contas') if isinstance(o, dict) else None
    if not isinstance(contas, dict) or len(contas) > 300:
        raise HTTPException(422, 'Contas em formato inválido')
    from hub_motor_v109 import _plan, _check_account
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        plan = _plan(db, cid)
        for codigo, conta in contas.items():
            codigo = str(codigo).strip()
            if not (re.fullmatch(r'\d{4}', codigo) or codigo in (MULTA, JUROS)):
                raise HTTPException(422, f'Código de receita inválido: {codigo}')
            rot = {'_MULTA': 'Multa', '_JUROS': 'Juros'}.get(codigo, f'Código {codigo}')
            conta = _check_account(plan, conta, rot, obrigatoria=False)
            if conta:
                db.execute('INSERT INTO darf_contas_v301 VALUES (?,?,?) ON CONFLICT(company_id,codigo) DO UPDATE SET conta=excluded.conta',
                           (cid, codigo, conta))
            else:
                db.execute('DELETE FROM darf_contas_v301 WHERE company_id=? AND codigo=?', (cid, codigo))
    return {'ok': True}
