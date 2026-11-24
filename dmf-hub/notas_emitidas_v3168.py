"""v3.0.168 — Notas EMITIDAS pela empresa (NF-e e NFS-e Nacional), baixadas do SIEG, para a Conciliação reconhecer o
CLIENTE de um recebimento no extrato (como o Acompanhamento de Saídas do sistema contábil faz).

Só identifica: nome e CNPJ/CPF do cliente, número, data e valor. Nada é lançado nem provisionado.
Nota cancelada (evento no mesmo pacote) não entra. A nota precisa ter a própria empresa como emitente.
"""
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

JANELA_MESES = 6


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS notas_emitidas_v3168 (company_id TEXT NOT NULL, chave TEXT NOT NULL, modelo TEXT,
        emissao TEXT, numero TEXT, cliente TEXT, cliente_doc TEXT, valor TEXT, cancelada INTEGER DEFAULT 0, gravada_em TEXT,
        PRIMARY KEY(company_id, chave))''')


def _l(t):
    return t.rsplit('}', 1)[-1]


def _f(no, *cam):
    for n in cam:
        if no is None:
            return None
        no = next((c for c in no if _l(c.tag) == n), None)
    return no


def _t(no, *cam):
    n = _f(no, *cam)
    return (n.text or '').strip() if n is not None and n.text else ''


def _d(no, nome):
    return None if no is None else next((c for c in no.iter() if _l(c.tag) == nome), None)


def _dec(v):
    try:
        return Decimal(str(v).strip())
    except (InvalidOperation, ValueError):
        return None


def ler(raw: bytes):
    """{'chave', 'modelo', 'emitente', 'emissao', 'numero', 'cliente', 'cliente_doc', 'valor'} | {'cancela': chave} | None."""
    if b'<!DOCTYPE' in raw[:2000].upper():
        return None
    try:
        r = ET.fromstring(raw)
    except ET.ParseError:
        return None
    nfe = _d(r, 'infNFe')
    if nfe is not None:
        ide, emit, dest = _f(nfe, 'ide'), _f(nfe, 'emit'), _f(nfe, 'dest')
        chave = re.sub(r'\D', '', nfe.get('Id') or '')
        return {'chave': chave, 'modelo': 'NFC-e' if _t(ide, 'mod') == '65' else 'NF-e', 'emitente': _t(emit, 'CNPJ') or _t(emit, 'CPF'),
                'emissao': (_t(ide, 'dhEmi') or _t(ide, 'dEmi'))[:10], 'numero': _t(ide, 'nNF'),
                'cliente': _t(dest, 'xNome'), 'cliente_doc': _t(dest, 'CNPJ') or _t(dest, 'CPF'),
                'valor': _t(_d(nfe, 'ICMSTot'), 'vNF'), 'finalidade': _t(ide, 'finNFe')}
    nfs = _d(r, 'infNFSe')
    if nfs is not None:
        dps = _d(nfs, 'infDPS')
        toma = _f(dps, 'toma') if dps is not None else None
        emit = _f(nfs, 'emit')
        return {'chave': re.sub(r'\D', '', nfs.get('Id') or ''), 'modelo': 'NFS-e', 'emitente': _t(emit, 'CNPJ') or _t(emit, 'CPF'),
                'emissao': (_t(dps, 'dhEmi') if dps is not None else '')[:10], 'numero': _t(nfs, 'nNFSe'),
                'cliente': _t(toma, 'xNome'), 'cliente_doc': _t(toma, 'CNPJ') or _t(toma, 'CPF'),
                'valor': _t(_f(nfs, 'valores'), 'vLiq') or _t(_d(dps, 'vServPrest'), 'vServ')}
    ev = _d(r, 'infEvento')
    if ev is not None and _t(ev, 'tpEvento') in ('110111', '110112'):
        return {'cancela': re.sub(r'\D', '', _t(ev, 'chNFe'))}
    ped = _d(r, 'infPedReg')
    if ped is not None and (_d(ped, 'e101101') is not None or _d(ped, 'e105102') is not None):
        return {'cancela': re.sub(r'\D', '', _t(ped, 'chNFSe'))}
    return None


def gravar(db, cid, cnpj, xmls):
    """Grava as notas emitidas pela empresa. Devolve {'novas', 'repetidas', 'canceladas', 'ignoradas'}."""
    _schema(db)
    proprio = re.sub(r'\D', '', cnpj or '')
    lidas, cancel, ign = {}, set(), 0
    for raw in xmls:
        n = ler(raw)
        if not n:
            ign += 1
            continue
        if 'cancela' in n:
            cancel.add(n['cancela'])
            continue
        if re.sub(r'\D', '', n['emitente']) != proprio or not n['chave'] or n.get('finalidade') == '4' or _dec(n['valor']) is None:
            ign += 1                                        # outra emitente, devolução ou nota sem valor
            continue
        lidas[n['chave']] = n
    agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    novas = rep = 0
    for ch, n in lidas.items():
        if db.execute('SELECT 1 FROM notas_emitidas_v3168 WHERE company_id=? AND chave=?', (cid, ch)).fetchone():
            rep += 1
            continue
        db.execute('INSERT INTO notas_emitidas_v3168 VALUES (?,?,?,?,?,?,?,?,?,?)',
                   (cid, ch, n['modelo'], n['emissao'], n['numero'], n['cliente'][:160], re.sub(r'\D', '', n['cliente_doc']),
                    str(_dec(n['valor'])), 0, agora))
        novas += 1
    canc = 0
    for ch in cancel:
        canc += db.execute('UPDATE notas_emitidas_v3168 SET cancelada=1 WHERE company_id=? AND chave=?', (cid, ch)).rowcount
    return {'novas': novas, 'repetidas': rep, 'canceladas': canc, 'ignoradas': ign}


def _menos_meses(iso, n):
    a, m = int(iso[:4]), int(iso[5:7]) - n
    while m < 1:
        a, m = a - 1, m + 12
    return f'{a:04d}-{m:02d}-01'


def partes_motor(db, cid, inicio='', fim=''):
    """No formato das notas de saída do motor de conciliação (identifica o cliente de um recebimento)."""
    try:
        _schema(db)
        ini, fim = str(inicio or '')[:10], str(fim or '')[:10]
        lim = _menos_meses(ini, JANELA_MESES) if len(ini) == 10 else ''
        out = []
        for emissao, numero, cliente, doc, valor, modelo in db.execute(
                'SELECT emissao,numero,cliente,cliente_doc,valor,modelo FROM notas_emitidas_v3168 WHERE company_id=? AND cancelada=0', (cid,)):
            if not cliente or (lim and emissao < lim) or (fim and emissao > fim):
                continue
            out.append({'data': emissao, 'numero': numero, 'parte_nome': cliente, 'parte_doc': doc or '', 'valor': valor,
                        'valor_liquido': valor, 'origem': 'XML_EMITIDA_' + (modelo or '')})
        return out
    except Exception:
        return []


def contar(db, cid):
    try:
        _schema(db)
        return db.execute('SELECT COUNT(*) FROM notas_emitidas_v3168 WHERE company_id=? AND cancelada=0', (cid,)).fetchone()[0]
    except Exception:
        return 0
