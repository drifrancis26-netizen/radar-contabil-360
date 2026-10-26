"""v3.0.1: no modo com login, cada membro da equipe vê só as empresas liberadas pelo administrador e as que cadastrou.
A regra vale no servidor: listas filtradas e qualquer rota da empresa (endereço, ?c=, corpo JSON) recusada."""
import pytest
from fastapi.testclient import TestClient

import usuarios_v210 as SV

SENHA = 'Contabil-Forte-2026'
A, B = 'company_11222333000181', 'company_96701123000129'


@pytest.fixture
def srv(tmp_path, monkeypatch):
    import hub_api, hub_setup, server
    monkeypatch.setenv('SALDOVERA_MODO', 'servidor')
    monkeypatch.setenv('SALDOVERA_HOSTS', 'saldovera.com.br')
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data')
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    server._SESSIONS.clear(); SV._FALHAS.clear()
    (tmp_path / 'data').mkdir()
    with hub_api._db() as db:
        SV.criar_usuario(db, 'ana@dmf.com.br', 'Ana Admin', SENHA, 'admin')
        SV.criar_usuario(db, 'bia@dmf.com.br', 'Bia Equipe', SENHA, 'membro')
    yield server.app
    server._SESSIONS.clear(); SV._FALHAS.clear()


def entrar(app, email):
    t = TestClient(app, base_url='https://saldovera.com.br')
    assert t.post('/api/auth/entrar', json={'email': email, 'senha': SENHA}).status_code == 200
    return t, {'x-dmf-csrf': t.get('/api/bootstrap').json()['csrf']}


def ids(t, url='/api/v4/companies'):
    return {c['id'] for c in t.get(url).json()['companies']}


def test_membro_ve_so_o_liberado_e_o_que_cadastrou(srv):
    adm, ha = entrar(srv, 'ana@dmf.com.br')
    assert adm.post('/api/v3/company', json={'company_id': A, 'cnpj': A[-14:], 'name': 'EMPRESA A LTDA'}, headers=ha).status_code == 200
    bia, hb = entrar(srv, 'bia@dmf.com.br')
    assert ids(bia) == set() and ids(bia, '/api/v13/companies') == set()
    # rotas da empresa A: pelo endereço, por ?c= e pelas páginas
    assert bia.get(f'/api/v3/company/{A}').status_code == 404
    assert bia.get(f'/api/v12/company/{A}/radar').status_code == 404
    assert bia.get(f'/api/v2/download/x?company_id={A}').status_code == 404
    assert bia.get(f'/conciliar?c={A}', follow_redirects=False).headers['location'] == '/'
    # não pode "recadastrar" a empresa A para ganhar acesso
    r = bia.post('/api/v3/company', json={'company_id': A, 'cnpj': A[-14:], 'name': 'EMPRESA A LTDA'}, headers=hb)
    assert r.status_code == 403 and 'administrador' in r.json()['detail']
    assert bia.post('/api/v20/calendario/marca', json={'company_id': A, 'obrig': 'x', 'competencia': '2026-09', 'status': 'feito'}, headers=hb).status_code == 404
    # empresa que ela cadastra fica liberada para ela
    assert bia.post('/api/v3/company', json={'company_id': B, 'cnpj': B[-14:], 'name': 'EMPRESA B LTDA'}, headers=hb).status_code == 200
    assert ids(bia) == {B} and bia.get(f'/api/v3/company/{B}').status_code == 200
    # o administrador continua vendo tudo
    assert ids(adm) == {A, B}


def test_administrador_libera_e_retira(srv):
    adm, ha = entrar(srv, 'ana@dmf.com.br')
    for cid, nome in ((A, 'EMPRESA A LTDA'), (B, 'EMPRESA B LTDA')):
        adm.post('/api/v3/company', json={'company_id': cid, 'cnpj': cid[-14:], 'name': nome}, headers=ha)
    bia_id = next(u['id'] for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['email'] == 'bia@dmf.com.br')
    assert adm.post(f'/api/v21/usuarios/{bia_id}/empresas', json={'empresas': [A]}, headers=ha).status_code == 200
    bia, hb = entrar(srv, 'bia@dmf.com.br')
    assert ids(bia) == {A} and bia.get(f'/api/v3/company/{A}').status_code == 200
    assert bia.get(f'/api/v3/company/{B}').status_code == 404
    lista = adm.get(f'/api/v21/usuarios/{bia_id}/empresas').json()['empresas']
    assert {e['id']: e['liberada'] for e in lista} == {A: True, B: False}
    # membro não define acessos nem faz o que é só de administrador
    assert bia.post(f'/api/v21/usuarios/{bia_id}/empresas', json={'empresas': [A, B]}, headers=hb).status_code == 403
    assert bia.get('/api/v5/backup').status_code == 403
    assert bia.post(f'/api/v13/company/{A}/excluir', json={'confirmacao': 'EMPRESA A LTDA'}, headers=hb).status_code == 403
    # retirar vale na hora, mesmo com a sessão aberta
    assert adm.post(f'/api/v21/usuarios/{bia_id}/empresas', json={'empresas': []}, headers=ha).status_code == 200
    assert bia.get(f'/api/v3/company/{A}').status_code == 404 and ids(bia) == set()


def test_modo_local_continua_vendo_tudo(tmp_path, monkeypatch):
    import hub_api, server
    monkeypatch.delenv('SALDOVERA_MODO', raising=False)
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data'); monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    t = TestClient(server.app, base_url='http://127.0.0.1:8501')
    h = {'x-dmf-csrf': t.get('/api/bootstrap').json()['csrf']}
    assert t.post('/api/v3/company', json={'company_id': A, 'cnpj': A[-14:], 'name': 'EMPRESA A LTDA'}, headers=h).status_code == 200
    assert ids(t) == {A}
