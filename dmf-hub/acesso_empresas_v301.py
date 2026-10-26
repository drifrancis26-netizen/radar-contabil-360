"""v3.0.1 — autorização por empresa no modo servidor.

Padrão seguro: membros começam sem empresas. Administradores acessam todas.
As rotas empresariais são protegidas ANTES da execução; as listagens são
filtradas no próprio endpoint. Rotas globais sensíveis são exclusivas do admin.
Não altera o modo local nem a base dos módulos contábeis.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()
_EMPRESA_API = re.compile(r"^/api/v\d+/company/([^/]+)(?:/|$)")
_BIBLIOTECA = re.compile(r"^/api/v2/library/([^/]+)(?:/|$)")
_PAGINAS_EMPRESA = frozenset({
    "/empresa", "/conciliar", "/radar", "/razao", "/demonstrativos",
    "/apuracao", "/fiscal", "/fiscal-antigo", "/ecd", "/agentes",
    "/cadastros", "/workspace",
})
_PAGINAS_ADMIN = frozenset({"/controle", "/calendario"})


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS permissoes_empresas_v301 (
        usuario_id TEXT NOT NULL,
        company_id TEXT NOT NULL,
        concedido_por TEXT NOT NULL,
        concedido_em TEXT NOT NULL,
        PRIMARY KEY(usuario_id, company_id)
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS perm_emp_v301_company ON permissoes_empresas_v301(company_id)")


def autorizadas(db, usuario):
    """None: administrador sem limite; set: empresas liberadas ao colaborador."""
    if usuario and usuario.get("papel") == "admin":
        return None
    if not usuario or not usuario.get("id") or not usuario.get("ativo", True):
        return set()
    schema(db)
    return {r[0] for r in db.execute(
        "SELECT p.company_id FROM permissoes_empresas_v301 p "
        "JOIN companies c ON c.company_id=p.company_id WHERE p.usuario_id=?",
        (usuario["id"],),
    )}


def pode_acessar(usuario, company_id):
    if not usuario or not company_id:
        return False
    if usuario.get("papel") == "admin":
        return True
    from hub_api import _db
    with _db() as db:
        return company_id in autorizadas(db, usuario)


def exige_empresa(req, company_id):
    """Para endpoints com empresa no corpo multipart, não no endereço."""
    from usuarios_v210 import servidor, usuario_da_sessao
    if not servidor():
        return
    usuario = usuario_da_sessao(req)
    if not pode_acessar(usuario, company_id):
        raise HTTPException(403, "Esta empresa não está liberada para seu usuário.")


def filtrar_companies(req, empresas, campo="id"):
    from usuarios_v210 import servidor, usuario_da_sessao
    if not servidor():
        return empresas
    usuario = usuario_da_sessao(req)
    if not usuario:
        return []
    if usuario.get("papel") == "admin":
        return empresas
    from hub_api import _db
    with _db() as db:
        permitidas = autorizadas(db, usuario)
    return [empresa for empresa in empresas if empresa.get(campo) in permitidas]


def autorizacao_de_rota(req, usuario):
    """Nega por padrão rotas globais com dados; autoriza recursos empresariais explícitos."""
    if usuario.get("papel") == "admin":
        return True
    path = req.url.path
    if path in _PAGINAS_ADMIN:
        return False
    if path in _PAGINAS_EMPRESA:
        cid = req.query_params.get("c") or req.query_params.get("empresa")
        return not cid or pode_acessar(usuario, cid)
    if not path.startswith("/api/"):
        return True  # telas públicas sem dados, protegidas pelo login global
    if path.startswith("/api/auth/") or path in ("/api/bootstrap", "/api/health"):
        return True
    m = _EMPRESA_API.match(path) or _BIBLIOTECA.match(path)
    if m:
        return pode_acessar(usuario, m.group(1))
    if path.startswith("/api/v2/download/"):
        return pode_acessar(usuario, req.query_params.get("company_id"))
    if path in ("/api/v13/companies", "/api/v4/companies"):
        return req.method in ("GET", "HEAD")
    if path in ("/api/v2/parse", "/api/v2/archive"):
        # archive verifica empresa no corpo multipart, antes de gravar
        return req.method == "POST"
    # Backups de toda a carteira, calendários, equipes, ECD global, etc.
    # permanecem exclusivos do administrador, inclusive exportações diretas.
    return False


@router.get("/api/v21/usuarios/{uid}/empresas")
def ler_permissoes(uid: str, req: Request):
    from usuarios_v210 import exige, _db, _usuario
    exige(req, admin=True)
    with _db() as db:
        schema(db)
        usuario = _usuario(db, uid)
        if not usuario:
            raise HTTPException(404, "Usuário não encontrado.")
        empresas = [
            {"id": r[0], "name": r[1], "cnpj": r[2]}
            for r in db.execute("SELECT company_id,name,cnpj FROM companies ORDER BY name")
        ]
        liberadas = sorted(autorizadas(db, usuario) or []) if usuario["papel"] != "admin" else []
    return {"usuario": {"id": uid, "nome": usuario["nome"], "papel": usuario["papel"]},
            "todas": empresas, "liberadas": liberadas,
            "administrador_sem_restricao": usuario["papel"] == "admin"}


@router.post("/api/v21/usuarios/{uid}/empresas")
async def salvar_permissoes(uid: str, req: Request):
    from usuarios_v210 import exige, _db, _usuario, _registrar, _ip
    admin = exige(req, admin=True)
    data = await req.json()
    ids = data.get("empresas")
    if not isinstance(ids, list) or len(ids) > 10000 or not all(isinstance(x, str) for x in ids):
        raise HTTPException(422, "Informe uma lista de empresas.")
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "Empresas repetidas.")
    with _db() as db:
        schema(db)
        alvo = _usuario(db, uid)
        if not alvo:
            raise HTTPException(404, "Usuário não encontrado.")
        if alvo["papel"] == "admin":
            raise HTTPException(409, "Administradores já têm acesso a todas as empresas.")
        validas = {r[0] for r in db.execute("SELECT company_id FROM companies")}
        desconhecidas = set(ids) - validas
        if desconhecidas:
            raise HTTPException(422, "Uma ou mais empresas não existem.")
        antes = autorizadas(db, alvo)
        db.execute("DELETE FROM permissoes_empresas_v301 WHERE usuario_id=?", (uid,))
        agora = datetime.now(timezone.utc).isoformat()
        db.executemany(
            "INSERT INTO permissoes_empresas_v301 VALUES (?,?,?,?)",
            [(uid, cid, admin["id"], agora) for cid in ids],
        )
        _registrar(db, alvo["email"], _ip(req),
                   "empresas por " + admin["email"] +
                   ": +" + ",".join(sorted(set(ids)-antes)) +
                   " -" + ",".join(sorted(antes-set(ids))))
    return {"ok": True, "usuario_id": uid, "empresas": sorted(ids), "total": len(ids)}
