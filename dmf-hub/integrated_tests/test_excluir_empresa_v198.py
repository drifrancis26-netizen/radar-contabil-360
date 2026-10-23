"""v1.9.8 — excluir empresa: só com o nome digitado; backup completo antes; dados e pastas da empresa saem."""
from test_v109_motor import client  # noqa: F401


def test_excluir_empresa_com_confirmacao_e_backup(client):
    t, h = client
    import hub_api
    from hub_api import _db
    assert t.post('/api/v13/company/a/excluir', headers=h, json={'confirmacao': 'outra'}).status_code == 422
    assert t.post('/api/v13/company/a/excluir', json={'confirmacao': 'EMPRESA TESTE LTDA'}).status_code == 403      # sem token
    r = t.post('/api/v13/company/a/excluir', headers=h, json={'confirmacao': 'empresa teste ltda'})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['registros_apagados'] > 0 and 'companies' in j['tabelas']
    with _db() as db:
        assert db.execute("SELECT COUNT(*) FROM companies WHERE company_id='a'").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM uploads WHERE company_id='a'").fetchone()[0] == 0
    backups = list((hub_api.STORE / 'exclusoes').glob('a_*/backup_antes_de_excluir.zip'))
    assert backups and backups[0].stat().st_size > 0
    assert all(c['id'] != 'a' for c in t.get('/api/v13/companies').json()['companies'])
    assert t.post('/api/v13/company/a/excluir', headers=h, json={'confirmacao': 'x'}).status_code == 404
