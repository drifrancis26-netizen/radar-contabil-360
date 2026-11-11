"""v3.0.90 — CNPJs do mesmo grupo aceitos no relatório financeiro de uma empresa.

Caso real: o financeiro da FEIRA GRÃOS sai do sistema com o cabeçalho da GRÃOS DA TERRA (outra empresa do grupo, outro
CNPJ, outra raiz). Antes o Saldovera recusava ("CNPJ do arquivo difere do cadastro"), sem saída.

Regra: o operador confirma UMA vez, na prévia do relatório, que aquele CNPJ é de empresa do mesmo grupo e que o relatório
é desta conta. O CNPJ fica guardado nesta empresa (com quem confirmou e quando) e os próximos relatórios com ele entram
sem perguntar, sempre com um aviso no arquivo. Vale só para relatório financeiro ligado a uma conta bancária desta
empresa; extrato, Razão, notas e balancete continuam exigindo o CNPJ do cadastro.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone


def _dig(v) -> str:
    return re.sub(r'\D', '', str(v or ''))


def fmt(c: str) -> str:
    c = _dig(c)
    return f'{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}' if len(c) == 14 else c


def tabelas(db):
    db.execute('CREATE TABLE IF NOT EXISTS grupo_cnpj_v3090(company_id TEXT NOT NULL, cnpj TEXT NOT NULL, nome TEXT, '
               'aceito_por TEXT, aceito_em TEXT NOT NULL, PRIMARY KEY(company_id, cnpj))')


def aceitos(db, cid: str) -> dict:
    tabelas(db)
    return {c: {'cnpj': c, 'nome': n or '', 'aceito_por': p or '', 'aceito_em': e}
            for c, n, p, e in db.execute('SELECT cnpj,nome,aceito_por,aceito_em FROM grupo_cnpj_v3090 WHERE company_id=?', (cid,))}


def aceitar(db, cid: str, cnpj: str, nome: str = '', por: str = '') -> dict:
    c = _dig(cnpj)
    if len(c) != 14:
        raise ValueError('CNPJ inválido')
    tabelas(db)
    em = datetime.now(timezone.utc).isoformat(timespec='seconds')
    db.execute('INSERT OR IGNORE INTO grupo_cnpj_v3090 VALUES (?,?,?,?,?)', (cid, c, str(nome or '')[:120], str(por or '')[:120], em))
    return aceitos(db, cid)[c]


def remover(db, cid: str, cnpj: str):
    tabelas(db)
    db.execute('DELETE FROM grupo_cnpj_v3090 WHERE company_id=? AND cnpj=?', (cid, _dig(cnpj)))


def situacao(db, cid: str, cnpj_empresa: str, metadata: dict) -> dict | None:
    """Para a prévia: None se o CNPJ do arquivo é o da empresa (ou filial, mesma raiz) ou não veio; senão os dados do
    outro CNPJ e se ele já foi aceito como do mesmo grupo."""
    achado, emp = _dig((metadata or {}).get('cnpj')), _dig(cnpj_empresa)
    if not achado or achado == emp or achado[:8] == emp[:8]:
        return None
    a = aceitos(db, cid).get(achado)
    try:                                     # v3.0.95: CNPJ de outra empresa cadastrada → a prévia avisa e não oferece aceitar
        outra = db.execute('SELECT name FROM companies WHERE cnpj=? AND company_id<>?', (achado, cid)).fetchone()
    except Exception:
        outra = None
    nome = (metadata or {}).get('company_detected') or (metadata or {}).get('empresa') or (a or {}).get('nome') or ''
    return {'cnpj': fmt(achado), 'nome': nome, 'aceito': bool(a), 'aceito_por': (a or {}).get('aceito_por', ''),
            'aceito_em': (a or {}).get('aceito_em', ''), 'outra_empresa': outra[0] if outra else ''}
