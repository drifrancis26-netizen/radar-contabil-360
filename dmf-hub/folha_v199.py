"""v1.9.9 — Documentos adicionais da Conciliação: relatório de líquidos da folha (salário, férias, rescisão, 13º,
adiantamento), exportado do sistema de folha.

Para que serve: a saída de salário no banco pode vir funcionário a funcionário (PIX/TED para cada um) ou num lote só
(valor cheio da folha). Com o relatório de líquidos, o motor reconhece as duas formas e sugere a contrapartida da folha
(ex.: Salários a pagar), com o nome do funcionário no histórico. É opcional e dá para excluir depois de importar.

Regras do projeto mantidas: nada é aprovado sozinho (camada FOLHA = sugestão), valores em Decimal/centavos, o original
fica guardado, e a leitura só é aceita se a soma das linhas bater com o total impresso (quando o relatório traz total)."""
from __future__ import annotations

from texto_pt import plur
import csv
import hashlib
import io
import json
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

import hub_api
from hub_api import _db, _local
from hub_setup import company_record, only

router = APIRouter(prefix='/api/v20')
TIPOS = {'salario': 'Salário', 'ferias': 'Férias', 'rescisao': 'Rescisão', 'decimo': '13º salário', 'adiantamento': 'Adiantamento'}
MAX = 30 * 1024 * 1024
MONEY = r'-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}'


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]', ' ', s)).strip()


def _dec(s):
    t = str(s or '').strip().replace('R$', '').replace(' ', '')
    if not t:
        return None
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    try:
        return Decimal(t).quantize(Decimal('0.01'))
    except InvalidOperation:
        return None


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS folha_v20 (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, tipo TEXT NOT NULL, competencia TEXT NOT NULL,
        arquivo TEXT NOT NULL, sha256 TEXT NOT NULL, linhas_json TEXT NOT NULL, total TEXT NOT NULL, prova TEXT NOT NULL, por TEXT NOT NULL DEFAULT '',
        em TEXT NOT NULL, UNIQUE(company_id, sha256))''')
    db.execute('''CREATE TABLE IF NOT EXISTS folha_contas_v20 (company_id TEXT NOT NULL, tipo TEXT NOT NULL, conta TEXT NOT NULL, PRIMARY KEY(company_id, tipo))''')


# ------------------------------------------------------------------ leitura do relatório

_CPF = re.compile(r'\d{3}\.?\d{3}\.?\d{3}-?\d{2}')
_IGNORAR = re.compile(r'^(TOTAL|SUBTOTAL|SUB TOTAL|EMPRESA|CNPJ|PAGINA|FOLHA|COMPETENCIA|RELACAO|LIQUIDO|EMISSAO|DATA|CODIGO|NOME|FUNCIONARIO|EMPREGADO|BANCO|AGENCIA)\b')


def _linhas_texto(raw, nome):
    if raw[:5] == b'%PDF-':
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            if len(pdf.pages) > 300:
                raise ValueError('Relatório acima de 300 páginas')
            return [l for p in pdf.pages for l in (p.extract_text(x_tolerance=1.5) or '').splitlines()]
    raise ValueError('formato')


def _tabela(raw, nome):
    """CSV/XLSX: procura colunas de nome e de líquido (e CPF, se houver)."""
    rows = []
    if raw[:2] == b'PK':
        import openpyxl, zipfile
        with zipfile.ZipFile(io.BytesIO(raw)) as z:      # mesmo limite do leitor de extratos (zip-bomba)
            if sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024 or len(z.infolist()) > 5000:
                raise ValueError('XLSX excede limite de expansão seguro')
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        for ws in wb.worksheets:
            rows += [list(r) for r in ws.iter_rows(values_only=True)]
    else:
        for enc in ('utf-8-sig', 'cp1252', 'latin-1'):
            try:
                texto = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        dial = csv.Sniffer().sniff(texto[:4000], delimiters=';,\t') if texto.strip() else csv.excel
        rows = [r for r in csv.reader(io.StringIO(texto), dial)]
    for i, r in enumerate(rows[:30]):
        cab = [_norm(x) for x in r]
        cn = next((k for k, c in enumerate(cab) if c.startswith(('NOME', 'FUNCIONARIO', 'EMPREGADO', 'COLABORADOR'))), None)
        cv = next((k for k, c in enumerate(cab) if c.startswith(('LIQUIDO', 'VALOR LIQUIDO', 'VALOR'))), None)
        if cn is not None and cv is not None:
            cc = next((k for k, c in enumerate(cab) if c.startswith('CPF')), None)
            out, total = [], None
            for r2 in rows[i + 1:]:
                g = lambda k: r2[k] if k is not None and k < len(r2) else None
                nome = str(g(cn) or '').strip()
                v = g(cv)
                v = Decimal(str(v)).quantize(Decimal('0.01')) if isinstance(v, (int, float)) else _dec(v)
                if not nome and v is None:
                    continue
                if _norm(nome).startswith('TOTAL'):
                    total = v
                    continue
                if v is None or not nome:
                    continue
                out.append({'nome': nome[:120], 'cpf': re.sub(r'\D', '', str(g(cc) or '')), 'valor': v})
            return out, total
    raise ValueError('Não encontrei as colunas de nome e líquido na planilha')


def ler_liquidos(raw: bytes, nome: str):
    """Devolve (linhas [{nome, cpf, valor}], total impresso ou None)."""
    if raw[:5] != b'%PDF-':
        return _tabela(raw, nome)
    out, total = [], None
    linhas = _linhas_texto(raw, nome)
    # v3.0.1: a Domínio imprime o milhar com espaço (3 180,40); antes só o ponto era aceito e "3 180,40" virava 180,40
    from valores_br import padrao, estilo_milhar
    money = r'-?' + padrao(estilo_milhar('\n'.join(linhas)))
    for ln in linhas:
        t = ln.strip()
        vals = re.findall(money, t)
        if not vals:
            continue
        n = _norm(t)
        if n.startswith(('TOTAL', 'TOTAL GERAL', 'TOTAL DA EMPRESA', 'TOTAL LIQUIDO')):
            total = _dec(vals[-1])
            continue
        # v3.0.1: na Domínio o total vem no fim da linha "Empregados: 42 Estagiários: 0 ... Total da Empresa: 68 023,00"
        mt = re.search(r'Total\s+(?:da\s+Empresa|Geral|L[íi]quido)\s*:?\s*(' + money + ')', t, re.I)
        if mt:
            total = _dec(mt.group(1))
            continue
        # nome = maior trecho de letras da linha; o líquido = último valor da linha
        cpf = _CPF.search(t)
        sem_num = re.sub(money, ' ', t)
        sem_num = _CPF.sub(' ', sem_num)
        trechos = [x.strip() for x in re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'.\- ]{4,}", sem_num)]
        trechos = [x for x in trechos if not _IGNORAR.match(_norm(x)) and len(_norm(x).split()) >= 2]
        if not trechos:
            continue
        out.append({'nome': max(trechos, key=len)[:120], 'cpf': re.sub(r'\D', '', cpf.group()) if cpf else '', 'valor': _dec(vals[-1])})
    if not out:
        raise ValueError('Nenhum funcionário com valor líquido encontrado no PDF')
    return out, total


# ------------------------------------------------------------------ casamento com o extrato (chamado pelo motor)

def _mes(d):
    return str(d or '')[:7]


def _mes_ant(c):
    a, m = int(c[:4]), int(c[5:7]) - 1
    return f'{a - (m == 0):04d}-{(m or 12):02d}'


def aplicar_folha(db, cid, sugs, conta_banco):
    """Saída do banco ainda sem contrapartida que bate com a folha:
    - valor igual ao líquido de UM funcionário (com o nome no histórico, ou valor único na folha) → funcionário;
    - valor igual ao total de um relatório (pagamento em lote) → lote da folha.
    Considera a folha da competência do pagamento e a do mês anterior (salário pago no início do mês seguinte)."""
    try:
        _schema(db)
        folhas = [dict(zip(('id', 'tipo', 'competencia', 'arquivo', 'linhas', 'total'), (r[0], r[1], r[2], r[3], json.loads(r[4]), r[5])))
                  for r in db.execute('SELECT id,tipo,competencia,arquivo,linhas_json,total FROM folha_v20 WHERE company_id=?', (cid,))]
        contas = dict(db.execute('SELECT tipo,conta FROM folha_contas_v20 WHERE company_id=?', (cid,)).fetchall())
    except Exception:
        return
    if not folhas:
        return
    from classifier_v109 import _linhas, cents, nome_do_extrato
    usados = set()
    for s in sugs:
        if s.get('layer') != 'PENDENTE' or s.get('fora_do_banco') or (s.get('decision') or {}).get('status') == 'APROVADO':
            continue
        try:
            c = cents(s['amount'])
        except Exception:
            continue
        if c >= 0:
            continue
        valor = -c
        comp = _mes(s.get('date'))
        cands = [f for f in folhas if f['competencia'] in (comp, _mes_ant(comp))]
        if not cands:
            continue
        hist = _norm(nome_do_extrato(s.get('description') or ''))
        achado = None
        # 1) lote: valor cheio de um relatório
        for f in cands:
            if cents(f['total']) == valor and ('lote', f['id']) not in usados:
                achado = ('lote', f, None)
                break
        # 2) individual: líquido de um funcionário
        if not achado:
            por_valor = [(f, i, l) for f in cands for i, l in enumerate(f['linhas']) if cents(l['valor']) == valor and (f['id'], i) not in usados]
            com_nome = [x for x in por_valor if hist and len(set(_norm(x[2]['nome']).split()) & set(hist.split())) >= 2]
            if len(com_nome) == 1:
                achado = ('func', com_nome[0][0], com_nome[0][1], 'ALTA')
            elif len(por_valor) == 1 and not com_nome:
                achado = ('func', por_valor[0][0], por_valor[0][1], 'MEDIA')
        if not achado:
            continue
        f = achado[1]
        conta = contas.get(f['tipo'], '')
        rot = TIPOS.get(f['tipo'], f['tipo'])
        comp_br = f'{f["competencia"][5:]}/{f["competencia"][:4]}'
        if achado[0] == 'lote':
            usados.add(('lote', f['id']))
            motivo = f'Total da folha de {rot.lower()} de {comp_br} ({plur(len(f["linhas"]), "funcionário", "funcionários")}), pago em lote.'
            s['folha'] = {'tipo': f['tipo'], 'competencia': f['competencia'], 'lote': True, 'funcionarios': len(f['linhas'])}
            conf = 'ALTA'
            hist_novo = f'PAGAMENTO {rot.upper()} {comp_br} - {len(f["linhas"])} FUNCIONARIOS'
        else:
            usados.add((f['id'], achado[2]))
            func = f['linhas'][achado[2]]
            motivo = f'Líquido de {func["nome"]} na folha de {rot.lower()} de {comp_br}.'
            s['folha'] = {'tipo': f['tipo'], 'competencia': f['competencia'], 'lote': False, 'funcionario': func['nome']}
            conf = achado[3]
            hist_novo = f'PAGAMENTO {rot.upper()} {comp_br} - {func["nome"].upper()}'
        s.update(layer='FOLHA', confidence=conf, status='SUGERIDO',
                 reason=motivo + ('' if conta else ' Defina a conta da folha na configuração (Documentos adicionais) para gerar o lançamento.'))
        if conta:
            s['contra'] = conta
            s['history'] = hist_novo[:512]
            s['lines'] = _linhas(s, c, conta_banco)


# ------------------------------------------------------------------ rotas

@router.get('/company/{company_id}/folha')
def listar(company_id: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        itens = [{'id': r[0], 'tipo': r[1], 'tipo_nome': TIPOS.get(r[1], r[1]), 'competencia': r[2], 'arquivo': r[3], 'funcionarios': len(json.loads(r[4])),
                  'total': r[5], 'prova': r[6], 'por': r[7], 'em': r[8]}
                 for r in db.execute('SELECT id,tipo,competencia,arquivo,linhas_json,total,prova,por,em FROM folha_v20 WHERE company_id=? ORDER BY competencia DESC,tipo', (cid,))]
        contas = dict(db.execute('SELECT tipo,conta FROM folha_contas_v20 WHERE company_id=?', (cid,)).fetchall())
    return {'relatorios': itens, 'contas': contas, 'tipos': TIPOS}


@router.post('/company/{company_id}/folha')
async def importar(company_id: str, req: Request, file: UploadFile = File(...), tipo: str = Form('salario'), competencia: str = Form(...), por: str = Form('')):
    _local(req)
    cid = only(company_id)
    if tipo not in TIPOS:
        raise HTTPException(422, 'Tipo de folha inválido')
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', competencia or ''):
        raise HTTPException(422, 'Competência inválida (AAAA-MM)')
    raw = await file.read(MAX + 1)
    if len(raw) > MAX:
        raise HTTPException(413, 'Arquivo acima de 30 MB')
    nome = str(file.filename or 'folha')[:160]
    if not re.search(r'\.(pdf|csv|xlsx|txt)$', nome, re.I):
        raise HTTPException(422, 'Envie o relatório de líquidos em PDF, CSV ou XLSX')
    from starlette.concurrency import run_in_threadpool
    try:
        linhas, total = await run_in_threadpool(ler_liquidos, raw, nome)
    except ValueError as e:
        raise HTTPException(422, str(e) if str(e) != 'formato' else 'Formato não reconhecido')
    except Exception:
        raise HTTPException(422, 'Não consegui ler o relatório de líquidos')
    soma = sum((l['valor'] for l in linhas), Decimal(0))
    if total is not None and total != soma:
        raise HTTPException(422, {'mensagem': f'A soma dos líquidos lidos ({soma}) não bate com o total impresso ({total}); nada foi gravado.',
                                  'funcionarios': len(linhas)})
    prova = 'total' if total is not None else 'sem_total'
    sha = hashlib.sha256(raw).hexdigest()
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        if db.execute('SELECT 1 FROM folha_v20 WHERE company_id=? AND sha256=?', (cid, sha)).fetchone():
            raise HTTPException(409, 'Este relatório já foi importado')
        pasta = hub_api.STORE / 'folha' / cid
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f'{sha}.bin').write_bytes(raw)
        fid = uuid.uuid4().hex[:16]
        db.execute('INSERT INTO folha_v20 VALUES (?,?,?,?,?,?,?,?,?,?,?)', (fid, cid, tipo, competencia, nome, sha,
                   json.dumps([{**l, 'valor': str(l['valor'])} for l in linhas], ensure_ascii=False), str(soma), prova, (por or '')[:80], _now()))
    return {'ok': True, 'id': fid, 'funcionarios': len(linhas), 'total': str(soma), 'prova': prova,
            'aviso': '' if prova == 'total' else 'O relatório não traz total impresso: confira a quantidade de funcionários e o total antes de usar.'}


@router.post('/company/{company_id}/folha/{fid}/excluir')
async def excluir(company_id: str, fid: str, req: Request):
    _local(req)
    cid = only(company_id)
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT sha256 FROM folha_v20 WHERE company_id=? AND id=?', (cid, fid)).fetchone()
        if not r:
            raise HTTPException(404, 'Relatório não encontrado')
        db.execute('DELETE FROM folha_v20 WHERE company_id=? AND id=?', (cid, fid))
    (hub_api.STORE / 'folha' / cid / f'{r[0]}.bin').unlink(missing_ok=True)
    return {'ok': True}


@router.post('/company/{company_id}/folha/contas')
async def salvar_contas(company_id: str, req: Request):
    _local(req)
    cid = only(company_id)
    obj = await req.json()
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        for t, conta in (obj.get('contas') or {}).items():
            if t not in TIPOS:
                continue
            conta = str(conta or '').strip()
            if conta and not re.fullmatch(r'\d{1,10}', conta):
                raise HTTPException(422, 'Conta deve ser o código reduzido (numérico)')
            if conta:
                db.execute('INSERT OR REPLACE INTO folha_contas_v20 VALUES (?,?,?)', (cid, t, conta))
            else:
                db.execute('DELETE FROM folha_contas_v20 WHERE company_id=? AND tipo=?', (cid, t))
    return {'ok': True}
