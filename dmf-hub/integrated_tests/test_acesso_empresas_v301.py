"""Permissões por empresa no Saldovera (modo servidor), sem dados reais."""
import sqlite3
from types import SimpleNamespace

import acesso_empresas_v301 as P


def _db():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE companies(company_id TEXT PRIMARY KEY, cnpj TEXT, name TEXT)")
    db.executemany("INSERT INTO companies VALUES (?,?,?)", [
        ("a", "11222333000181", "Empresa A"),
        ("b", "22333444000192", "Empresa B"),
    ])
    P.schema(db)
    return db


def _req(path, query=None):
    return SimpleNamespace(url=SimpleNamespace(path=path), query_params=query or {}, method="GET")


def test_admin_ve_todas_e_membro_sem_empresas_nao_ve_nada():
    db = _db()
    admin = {"id": "ad", "papel": "admin", "ativo": 1}
    membro = {"id": "m", "papel": "membro", "ativo": 1}
    assert P.autorizadas(db, admin) is None
    assert P.autorizadas(db, membro) == set()
    db.close()


def test_autorizacao_imediata_concede_e_revoga():
    db = _db()
    membro = {"id": "m", "papel": "membro", "ativo": 1}
    db.execute("INSERT INTO permissoes_empresas_v301 VALUES (?,?,?,?)", ("m", "a", "admin", "2026-10-26"))
    assert P.autorizadas(db, membro) == {"a"}
    db.execute("DELETE FROM permissoes_empresas_v301 WHERE usuario_id=? AND company_id=?", ("m", "a"))
    assert P.autorizadas(db, membro) == set()
    db.close()


def test_colaborador_sem_acesso_bloqueia_rotas_empresariais(monkeypatch):
    monkeypatch.setattr(P, "pode_acessar", lambda usuario, company_id: company_id == "a")
    membro = {"id": "m", "papel": "membro", "ativo": 1}
    assert P.autorizacao_de_rota(_req("/api/v17/company/a/razao"), membro)
    assert not P.autorizacao_de_rota(_req("/api/v17/company/b/razao"), membro)
    assert not P.autorizacao_de_rota(_req("/api/v2/library/b"), membro)
    assert not P.autorizacao_de_rota(_req("/api/v2/download/x", {"company_id": "b"}), membro)
    assert not P.autorizacao_de_rota(_req("/api/v2/backup"), membro)
    assert not P.autorizacao_de_rota(_req("/api/v20/controle"), membro)
    assert not P.autorizacao_de_rota(_req("/api/v20/calendario"), membro)
    assert not P.autorizacao_de_rota(_req("/api/v13/company/b/excluir"), membro)
    assert not P.autorizacao_de_rota(_req("/empresa", {"c": "b"}), membro)
    assert P.autorizacao_de_rota(_req("/empresa", {"c": "a"}), membro)
    assert P.autorizacao_de_rota(_req("/api/v13/companies"), membro)


def test_listagem_filtrada(monkeypatch):
    import usuarios_v210 as U
    monkeypatch.setattr(U, "servidor", lambda: True)
    monkeypatch.setattr(U, "usuario_da_sessao", lambda req: {"id": "m", "papel": "membro", "ativo": 1})
    monkeypatch.setattr(P, "autorizadas", lambda db, u: {"a"})
    class DB:
        def __enter__(self): return self
        def __exit__(self, *args): return None
    import hub_api
    monkeypatch.setattr(hub_api, "_db", lambda: DB())
    data = [{"id": "a"}, {"id": "b"}]
    assert P.filtrar_companies(_req("/api/v13/companies"), data) == [{"id": "a"}]
    assert data == [{"id": "a"}, {"id": "b"}]
