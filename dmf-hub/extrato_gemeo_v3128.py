"""v3.0.128: o mesmo extrato em dois formatos (OFX + PDF) se completam: quem pagou/recebeu vem do PDF.

O OFX de algumas instituições (ex.: Sicoob) traz só "TRANSF.RECEBIDA - PIX SICOOB" ou "PIX RECEBIDO - OUTRA IF", sem o
remetente; o PDF do mesmo extrato traz "REM.: <NOME>" e o CPF/CNPJ nas linhas de baixo. Com os dois importados na mesma
conta bancária, cada movimento sem nome do arquivo aberto ganha o nome e o documento do movimento GÊMEO do outro arquivo:
mesma conta, mesma data, mesmo valor e o histórico de um começando como o do outro. Havendo mais de um candidato com
pessoas diferentes, nada é completado (sem chute).

Só preenche 'favorecido' e 'cnpj_cpf' em memória para a classificação (cliente/fornecedor pelo nome ou CNPJ, parte
relacionada). Histórico, valor e data não mudam: a chave de exportação e a memória continuam as mesmas. Nada é gravado.
"""
from __future__ import annotations

import json
import re
import unicodedata
from decimal import Decimal, InvalidOperation

_VAZIO = re.compile(r'^\W*$')


def _u(s):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()).strip()


def _v(x):
    s = str(x or '').strip().replace('R$', '').replace(' ', '')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return Decimal(s).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        return None


_PADROES = [re.compile(r'\bREM\.?:\s*(.+?)(?:\s+TRANSFERENCIA PIX\b|\s+PAGAMENTO PIX\b|\s+RECEBIMENTO PIX\b|\s+\*{3}|$)'),
            re.compile(r'\b(?:DEST|FAV)\.?:\s*(.+?)(?:\s+TRANSFERENCIA PIX\b|\s+PAGAMENTO PIX\b|\s+\*{3}|$)'),
            re.compile(r'\b(?:RECEBIMENTO|PAGAMENTO) PIX\s+(.+?)(?:\s+\d{2,3}[.\s]\d{3}|\s+\*{3}|$)')]


def pessoa(row):
    """Nome da contraparte num movimento (coluna própria ou texto do PDF)."""
    f = str(row.get('favorecido') or '').strip()
    if f:
        return _u(f)
    d = _u(row.get('descricao'))
    for p in _PADROES:
        m = p.search(d)
        if m:
            nome = re.sub(r'\s+(?:SOLICITACAO PIX|COB)$', '', re.sub(r'\s+\d[\d./-]*$', '', m.group(1))).strip(' -')
            if len(nome) >= 3 and not re.match(r'^[\d*.]', nome):     # só documento (às vezes mascarado): fica o CPF/CNPJ
                return nome
    return ''


# palavras de históricos que não dizem quem é a outra parte ("TRANSF.RECEBIDA - PIX SICOOB", "PIX EMITIDO OUTRA IF")
_GENERICAS = set('''PIX TRANSF TRANSFERENCIA RECEBIDA RECEBIDO REALIZADA EMITIDO ENVIADO ENVIADA SICOOB SICREDI OUTRA IF MESMA TIT
TITULARIDADE TED DOC CRED CREDITO DEB DEBITO EM CONTA CC C C DE DA DO P PARA INSTITUICAO BANCO RECEBIMENTO PAGAMENTO'''.split())


def _sem_pessoa(row):
    if str(row.get('favorecido') or '').strip() or re.sub(r'\D', '', str(row.get('cnpj_cpf') or '')) or pessoa(row):
        return False
    palavras = re.findall(r'[A-Z0-9]+', _u(row.get('descricao')))
    return bool(palavras) and all(w in _GENERICAS or w.isdigit() for w in palavras)


def completar(db, cid, bid, bmeta, braw):
    """Completa favorecido/cnpj_cpf de braw (em memória). Devolve quantos movimentos foram completados."""
    if not braw or not any(_sem_pessoa(r) for r in braw):
        return 0
    conta = bmeta.get('bank_id')
    if not conta:
        return 0
    ini, fim = str(bmeta.get('start') or '')[:10], str(bmeta.get('end') or '')[:10]
    gemeos = {}
    for uid, meta in db.execute("SELECT id,metadata_json FROM uploads WHERE company_id=? AND kind='bank' AND id<>?", (cid, bid)):
        try:
            m = json.loads(meta or '{}')
        except Exception:
            continue
        if m.get('bank_id') != conta:
            continue
        if ini and m.get('end') and str(m['end'])[:10] < ini or fim and m.get('start') and str(m['start'])[:10] > fim:
            continue
        ex = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
        if not ex:
            continue
        for r in json.loads(ex[0]):
            nome, doc = pessoa(r), re.sub(r'\D', '', str(r.get('cnpj_cpf') or ''))
            if not (nome or doc):
                continue
            k = (str(r.get('data') or '')[:10], _v(r.get('valor')))
            gemeos.setdefault(k, []).append((_u(r.get('descricao')), nome, doc if len(doc) in (11, 14) else ''))
    n = 0
    for r in braw:
        if not _sem_pessoa(r):
            continue
        k = (str(r.get('data') or '')[:10], _v(r.get('valor')))
        cands = gemeos.get(k) or []
        d = _u(r.get('descricao'))[:18]
        pref = [c for c in cands if d and c[0].startswith(d)] or (cands if len({(c[1], c[2]) for c in cands}) == 1 else [])
        pessoas = {(c[1], c[2]) for c in pref}
        if len(pessoas) != 1:
            continue
        nome, doc = next(iter(pessoas))
        if nome:
            r['favorecido'] = nome
        if doc:
            r['cnpj_cpf'] = doc
        r['pessoa_pelo_outro_arquivo'] = True
        n += 1
    return n
