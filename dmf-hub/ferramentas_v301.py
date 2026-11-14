"""v3.0.1: o administrador escolhe quais ferramentas cada pessoa da equipe vê (modo com login).

- Tudo começa liberado; o administrador desliga o que não quer (tela Usuários › Ferramentas).
- Administrador sempre vê tudo. Painel e Empresas nunca são desligados (são a entrada).
- Vale no servidor: a tela desligada volta para a lista de empresas e as APIs exclusivas dela respondem 403.
  APIs usadas por mais de uma tela (ex.: agentes usados dentro da Conciliação) continuam abertas.
- Modo local (Windows, sem login): nada muda.
- A tabela já guarda o escopo ('usuario'); 'escritorio' fica pronto para quando houver vários escritórios.
- v3.0.20: o Controle de documentos mostra a carteira inteira do escritório (todas as empresas, equipes e cobranças),
  por isso vem DESLIGADO para membro (PADRAO_DESLIGADA) e só abre quando o administrador liga na tela Usuários.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()

# chave, nome na tela, páginas, APIs exclusivas da ferramenta
FERRAMENTAS = [
    ('conciliar', 'Conciliação', ('/conciliar',), (r'^/api/v11/company/[^/]+/motor/', r'^/api/v18/company/[^/]+/(contas|lote)')),
    ('radar', 'Radar 360', ('/radar',), (r'^/api/v12/company/[^/]+/radar',)),
    ('razao', 'Razão', ('/razao', '/revisao'), (r'^/api/v14/company/[^/]+/(razao|contas-balancete)',)),   # v3.0.135: + Revisão do fechamento
    ('demonstrativos', 'Demonstrativos', ('/demonstrativos',), (r'^/api/v13/company/[^/]+/(balanco|dre)',)),
    ('controladoria', 'Controladoria', ('/controladoria',), (r'^/api/v22/company/[^/]+/controladoria',)),
    ('provisao', 'Provisões do SPED Fiscal', ('/provisao',), (r'^/api/v22/company/[^/]+/sped-provisao',)),
    ('apuracao', 'Apuração IRPJ e CSLL', ('/apuracao',), (r'^/api/v20/company/[^/]+/apuracao',)),
    ('fiscal', 'Fiscal × Contábil', ('/fiscal', '/fiscal-antigo'), (r'^/api/v20/company/[^/]+/fiscal/',)),
    ('ecd', 'ECD', ('/ecd',), (r'^/api/v20/company/[^/]+/ecd', r'^/api/v20/ecd/')),
    ('agentes', 'Agentes', ('/agentes',), ()),
    ('vero', 'Pergunte ao Vero', (), (r'^/api/v19/company/[^/]+/agentes/perguntar',)),
    ('controle', 'Controle de documentos', ('/controle',), (r'^/api/v20/controle',)),
    ('calendario', 'Calendário', ('/calendario',), (r'^/api/v20/calendario',)),
    ('carteira', 'Carteira da equipe', ('/carteira',), (r'^/api/v31/carteira',)),   # v3.0.106
]
CHAVES = [f[0] for f in FERRAMENTAS]
PADRAO_DESLIGADA = {'controle', 'carteira'}   # v3.0.106: carteira da equipe só para quem o administrador liberar     # v3.0.20: só com liberação explícita do administrador
_PAGINAS = {p: k for k, _, ps, _ in FERRAMENTAS for p in ps}
_APIS = [(re.compile(rx), k) for k, _, _, rxs in FERRAMENTAS for rx in rxs]


def _db():
    from hub_api import _db as abre
    return abre()


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS ferramentas_v301 (escopo TEXT NOT NULL, alvo TEXT NOT NULL, ferramenta TEXT NOT NULL,
        ativo INTEGER NOT NULL, em TEXT NOT NULL, PRIMARY KEY(escopo, alvo, ferramenta))''')


def ferramenta_do_caminho(path: str) -> str:
    if path in _PAGINAS:
        return _PAGINAS[path]
    return next((k for rx, k in _APIS if rx.match(path)), '')


def _desligadas(db, uid) -> set:
    """Desligadas pelo administrador + as que vêm desligadas e ainda não foram ligadas para este usuário."""
    _schema(db)
    gravadas = {r[0]: r[1] for r in db.execute("SELECT ferramenta,ativo FROM ferramentas_v301 WHERE escopo='usuario' AND alvo=?", (uid,))}
    return {k for k, a in gravadas.items() if not a} | {k for k in PADRAO_DESLIGADA if not gravadas.get(k)}


def bloqueadas(u) -> set:
    """Ferramentas desligadas para este usuário (vazio para administrador e modo local)."""
    if not u or u.get('papel') == 'admin':
        return set()
    with _db() as db:
        return _desligadas(db, u['id'])


def checar(request: Request, u):
    """Chamado pelo middleware do server.py. Devolve a resposta de recusa ou None."""
    k = ferramenta_do_caminho(request.url.path)
    if not k or k not in bloqueadas(u):
        return None
    nome = next(n for c, n, _, _ in FERRAMENTAS if c == k)
    if request.url.path.startswith('/api/'):
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail': f'A ferramenta {nome} não está liberada para o seu usuário. Fale com o administrador.'}, status_code=403)
    from fastapi.responses import RedirectResponse
    return RedirectResponse('/?bloqueada=' + k, status_code=303, headers={'Cache-Control': 'no-store'})


@router.get('/api/v21/minhas-ferramentas')
def minhas(req: Request):
    import usuarios_v210 as SV
    u = SV.usuario_da_sessao(req) if SV.servidor() else None
    return {'bloqueadas': sorted(bloqueadas(u))}


@router.get('/api/v21/usuarios/{uid}/ferramentas')
def do_usuario(uid: str, req: Request):
    import usuarios_v210 as SV
    SV.exige(req, admin=True)
    with _db() as db:
        _schema(db)
        alvo = SV._usuario(db, uid)
        if not alvo:
            raise HTTPException(404, 'Usuário não encontrado.')
        off = set() if alvo['papel'] == 'admin' else _desligadas(db, uid)
    return {'usuario': {'id': alvo['id'], 'nome': alvo['nome'], 'papel': alvo['papel']},
            'ferramentas': [{'chave': k, 'nome': n, 'liberada': k not in off, 'padrao_desligada': k in PADRAO_DESLIGADA}
                            for k, n, _, _ in FERRAMENTAS]}


@router.post('/api/v21/usuarios/{uid}/ferramentas')
async def definir(uid: str, req: Request):
    import usuarios_v210 as SV
    adm = SV.exige(req, admin=True)
    o = await req.json()
    lib = o.get('liberadas') if isinstance(o, dict) else None
    if not isinstance(lib, list) or any(k not in CHAVES for k in lib):
        raise HTTPException(422, 'Lista de ferramentas inválida.')
    agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    with _db() as db:
        _schema(db)
        alvo = SV._usuario(db, uid)
        if not alvo:
            raise HTTPException(404, 'Usuário não encontrado.')
        for k in CHAVES:
            db.execute('INSERT OR REPLACE INTO ferramentas_v301 VALUES (?,?,?,?,?)', ('usuario', uid, k, int(k in lib), agora))
        off = [k for k in CHAVES if k not in lib]
        SV._registrar(db, alvo['email'], SV._ip(req), f'ferramentas definidas por {adm["email"]}: '
                      + ('todas liberadas' if not off else 'desligadas ' + ', '.join(off)))
    return {'ok': True, 'desligadas': off}
