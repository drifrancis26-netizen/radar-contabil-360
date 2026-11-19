"""v3.0.165 — Escritórios: separar as empresas da carteira por escritório (ex.: as da DMF e as de outro escritório parceiro).

- Cada empresa pertence a no máximo um escritório; sem escritório = "Sem escritório" (nada muda para quem não usa).
- A lista de Empresas filtra por escritório; em Usuários o administrador libera de uma vez todas as empresas de um escritório.
- Cada escritório pode ter a própria Chave API do SIEG (cada um tem a sua conta no SIEG): ver sieg_v3164.
- Criar, renomear e excluir escritório e mudar a empresa de escritório: administrador (no modo servidor). Excluir um
  escritório não apaga empresa nenhuma: elas voltam para "Sem escritório".
"""
import re
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

import hub_api

router = APIRouter(prefix='/api/v3165')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS escritorios_v3165 (id TEXT PRIMARY KEY, nome TEXT NOT NULL UNIQUE COLLATE NOCASE,
        criado_em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS empresa_escritorio_v3165 (company_id TEXT PRIMARY KEY, escritorio_id TEXT NOT NULL)''')


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _quem(req: Request, admin: bool):
    import usuarios_v210 as SV
    if not SV.servidor():
        import server
        server._session(req, req.method not in ('GET', 'HEAD'))
        return
    SV.exige(req, admin=admin)


def escritorio_da_empresa(db, cid) -> str:
    _schema(db)
    r = db.execute('SELECT escritorio_id FROM empresa_escritorio_v3165 WHERE company_id=?', (cid,)).fetchone()
    return r[0] if r else ''


def nome(db, eid) -> str:
    _schema(db)
    r = db.execute('SELECT nome FROM escritorios_v3165 WHERE id=?', (eid,)).fetchone()
    return r[0] if r else ''


def _nome_ok(n):
    n = re.sub(r'\s+', ' ', str(n or '')).strip()
    if not 2 <= len(n) <= 80:
        raise HTTPException(422, 'Dê um nome ao escritório (2 a 80 caracteres).')
    return n


def ao_excluir_empresa(db, cid):
    _schema(db)
    db.execute('DELETE FROM empresa_escritorio_v3165 WHERE company_id=?', (cid,))


@router.get('/escritorios')
def listar(req: Request):
    """Escritórios e o escritório de cada empresa que esta pessoa enxerga."""
    _quem(req, False)
    import acesso_v301 as AC
    with hub_api._db() as db:
        _schema(db)
        esc = db.execute('SELECT id, nome FROM escritorios_v3165 ORDER BY nome COLLATE NOCASE').fetchall()
        mapa = dict(db.execute('SELECT company_id, escritorio_id FROM empresa_escritorio_v3165').fetchall())
        ids = [r[0] for r in db.execute('SELECT company_id FROM companies')]
    vis = set(AC.filtrar(req, ids))
    mapa = {c: e for c, e in mapa.items() if c in vis}
    cont = {}
    for e in mapa.values():
        cont[e] = cont.get(e, 0) + 1
    return {'escritorios': [{'id': i, 'nome': n, 'empresas': cont.get(i, 0)} for i, n in esc],
            'empresas': mapa, 'sem_escritorio': sum(1 for c in vis if c not in mapa)}


@router.post('/escritorios')
async def criar(req: Request):
    _quem(req, True)
    o = await req.json()
    n = _nome_ok(o.get('nome'))
    with hub_api._db() as db:
        _schema(db)
        if db.execute('SELECT 1 FROM escritorios_v3165 WHERE nome=?', (n,)).fetchone():
            raise HTTPException(409, f'Já existe o escritório "{n}".')
        eid = 'esc_' + secrets.token_hex(5)
        db.execute('INSERT INTO escritorios_v3165 VALUES (?,?,?)', (eid, n, _agora()))
    return {'id': eid, 'nome': n}


@router.post('/escritorios/{eid}')
async def renomear(eid: str, req: Request):
    _quem(req, True)
    o = await req.json()
    n = _nome_ok(o.get('nome'))
    with hub_api._db() as db:
        _schema(db)
        if not nome(db, eid):
            raise HTTPException(404, 'Escritório não encontrado.')
        if db.execute('SELECT 1 FROM escritorios_v3165 WHERE nome=? AND id<>?', (n, eid)).fetchone():
            raise HTTPException(409, f'Já existe o escritório "{n}".')
        db.execute('UPDATE escritorios_v3165 SET nome=? WHERE id=?', (n, eid))
    return {'id': eid, 'nome': n}


@router.post('/escritorios/{eid}/excluir')
def excluir(eid: str, req: Request):
    _quem(req, True)
    with hub_api._db() as db:
        _schema(db)
        if not nome(db, eid):
            raise HTTPException(404, 'Escritório não encontrado.')
        n = db.execute('SELECT COUNT(*) FROM empresa_escritorio_v3165 WHERE escritorio_id=?', (eid,)).fetchone()[0]
        db.execute('DELETE FROM empresa_escritorio_v3165 WHERE escritorio_id=?', (eid,))
        db.execute('DELETE FROM escritorios_v3165 WHERE id=?', (eid,))
    try:
        import sieg_v3164 as SG
        SG.apagar_chave_escritorio(eid)
    except Exception:
        pass
    return {'ok': True, 'empresas_sem_escritorio': n}


@router.post('/company/{company_id}/escritorio')
async def definir(company_id: str, req: Request):
    _quem(req, True)
    from hub_setup import only
    cid = only(company_id)
    o = await req.json()
    eid = str(o.get('escritorio_id') or '')
    with hub_api._db() as db:
        _schema(db)
        if not db.execute('SELECT 1 FROM companies WHERE company_id=?', (cid,)).fetchone():
            raise HTTPException(404, 'Empresa não encontrada.')
        if eid:
            if not nome(db, eid):
                raise HTTPException(404, 'Escritório não encontrado.')
            db.execute('INSERT OR REPLACE INTO empresa_escritorio_v3165 VALUES (?,?)', (cid, eid))
        else:
            db.execute('DELETE FROM empresa_escritorio_v3165 WHERE company_id=?', (cid,))
    return {'company_id': cid, 'escritorio_id': eid}
