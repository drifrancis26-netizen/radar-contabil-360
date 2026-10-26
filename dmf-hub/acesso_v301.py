"""v3.0.1: quais empresas cada usuário enxerga (modo com login).

- Administrador vê todas e define, na tela Usuários, as empresas de cada membro da equipe.
- Membro vê as empresas liberadas pelo administrador e as que ele mesmo cadastrou (liberadas automaticamente).
- A regra vale no servidor, para toda tela e toda API: o identificador da empresa vem do endereço (/company/<id>,
  ?c=<id>) ou do corpo das poucas rotas que recebem a empresa por JSON. Empresa não liberada responde 404, como se
  não existisse (não revela o que há na base).
- Rotas com dados de todas as empresas juntas (backup geral, chamadas de IA, arquivamento antigo) e excluir empresa
  ficam só para administrador. Listas (Empresas, andamento, calendário) são filtradas.
- Modo local (Windows, sem login): nada muda.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()
_CID = re.compile(r'/company/([A-Za-z0-9_-]{1,100})(?=/|$)')
NAO_SAO_EMPRESA = {'upsert'}
CHAVES_QUERY = ('c', 'cid', 'company_id', 'empresa')
SO_ADMIN = (re.compile(r'^/api/v5/backup$'), re.compile(r'^/api/v19/ia/chamadas$'), re.compile(r'^/api/v2/archive$'),
            re.compile(r'^/api/v13/company/[^/]+/excluir$'))
# rotas que recebem a empresa no corpo JSON
CORPO = {'/api/v3/company', '/api/v4/company/upsert', '/api/v20/calendario/marca'}
CRIAM = {'/api/v3/company', '/api/v4/company/upsert'}


def _db():
    from hub_api import _db as abre
    return abre()


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS acesso_empresas_v301 (usuario_id TEXT NOT NULL, company_id TEXT NOT NULL,
        origem TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(usuario_id, company_id))''')


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def usuario(req: Request):
    import usuarios_v210 as SV
    return SV.usuario_da_sessao(req) if SV.servidor() else None


def permitidas(req_ou_usuario) -> set | None:
    """None = todas (modo local ou administrador); senão o conjunto de empresas liberadas."""
    u = usuario(req_ou_usuario) if isinstance(req_ou_usuario, Request) else req_ou_usuario
    if not u or u.get('papel') == 'admin':
        return None
    with _db() as db:
        _schema(db)
        return {r[0] for r in db.execute('SELECT company_id FROM acesso_empresas_v301 WHERE usuario_id=?', (u['id'],))}


def filtrar(req: Request, ids):
    p = permitidas(req)
    return ids if p is None else [i for i in ids if i in p]


def liberar(db, uid, cid, origem):
    _schema(db)
    db.execute('INSERT OR IGNORE INTO acesso_empresas_v301 VALUES (?,?,?,?)', (uid, cid, origem, _agora()))


def _ids_da_requisicao(request: Request, corpo: bytes | None) -> set:
    ids = {m for m in _CID.findall(request.url.path) if m not in NAO_SAO_EMPRESA}
    q = parse_qs(request.url.query)
    for k in CHAVES_QUERY:
        ids.update(v for v in q.get(k, []) if v)
    if corpo:
        try:
            o = json.loads(corpo)
            if isinstance(o, dict) and o.get('company_id'):
                ids.add(str(o['company_id']))
        except ValueError:
            pass
    return ids


async def checar(request: Request, u: dict):
    """Chamado pelo middleware do server.py para usuário logado no modo servidor. Devolve uma resposta de recusa
    ou None. Também devolve, para cadastro de empresa, o id a liberar depois do sucesso."""
    from fastapi.responses import JSONResponse
    if u.get('papel') == 'admin':
        return None, None
    path = request.url.path
    if any(r.match(path) for r in SO_ADMIN):
        return JSONResponse({'detail': 'Só um administrador pode fazer isso.'}, status_code=403), None
    corpo = await request.body() if (request.method == 'POST' and path in CORPO) else None
    ids = _ids_da_requisicao(request, corpo)
    if not ids:
        return None, None
    p = permitidas(u)
    fora = ids - p
    if path in CRIAM and request.method == 'POST' and len(ids) == 1:
        cid = next(iter(ids))
        with _db() as db:
            existe = db.execute('SELECT 1 FROM companies WHERE company_id=?', (cid,)).fetchone()
        if not existe:
            return None, cid            # empresa nova: quem cadastra passa a enxergá-la
        if cid in p:
            return None, None
        return JSONResponse({'detail': 'Esta empresa já está cadastrada no escritório. Peça acesso ao administrador.'},
                            status_code=403), None
    if fora:
        if path.startswith('/api/'):
            return JSONResponse({'detail': 'Empresa não encontrada'}, status_code=404), None
        from fastapi.responses import RedirectResponse
        return RedirectResponse('/', status_code=303, headers={'Cache-Control': 'no-store'}), None
    return None, None


def depois(cid, u, status):
    if cid and status == 200:
        with _db() as db:
            liberar(db, u['id'], cid, 'criou')


# ------------------------------------------------------------------ tela Usuários (administrador)

@router.get('/api/v21/usuarios/{uid}/empresas')
def empresas_do_usuario(uid: str, req: Request):
    import usuarios_v210 as SV
    SV.exige(req, admin=True)
    with _db() as db:
        _schema(db)
        alvo = SV._usuario(db, uid)
        if not alvo:
            raise HTTPException(404, 'Usuário não encontrado.')
        lib = {r[0]: r[1] for r in db.execute('SELECT company_id,origem FROM acesso_empresas_v301 WHERE usuario_id=?', (uid,))}
        emps = db.execute('SELECT company_id,name,cnpj FROM companies ORDER BY name').fetchall()
    return {'usuario': {'id': alvo['id'], 'nome': alvo['nome'], 'papel': alvo['papel']},
            'empresas': [{'id': c, 'nome': n, 'cnpj': j, 'liberada': c in lib, 'origem': lib.get(c, '')} for c, n, j in emps]}


@router.post('/api/v21/usuarios/{uid}/empresas')
async def definir_empresas(uid: str, req: Request):
    import usuarios_v210 as SV
    adm = SV.exige(req, admin=True)
    o = await req.json()
    pedidas = {str(x) for x in (o.get('empresas') or [])}
    with _db() as db:
        _schema(db)
        alvo = SV._usuario(db, uid)
        if not alvo:
            raise HTTPException(404, 'Usuário não encontrado.')
        existentes = {r[0] for r in db.execute('SELECT company_id FROM companies')}
        if pedidas - existentes:
            raise HTTPException(422, 'Empresa inexistente na lista.')
        db.execute('DELETE FROM acesso_empresas_v301 WHERE usuario_id=? AND company_id NOT IN (%s)'
                   % ','.join('?' * len(pedidas)) if pedidas else 'DELETE FROM acesso_empresas_v301 WHERE usuario_id=?',
                   (uid, *pedidas))
        for c in pedidas:
            liberar(db, uid, c, 'admin')
        SV._registrar(db, alvo['email'], SV._ip(req), f'empresas definidas por {adm["email"]}: {len(pedidas)}')
    return {'ok': True, 'empresas': len(pedidas)}


def ao_excluir_empresa(db, cid):
    _schema(db)
    db.execute('DELETE FROM acesso_empresas_v301 WHERE company_id=?', (cid,))
