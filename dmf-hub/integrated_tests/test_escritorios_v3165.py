"""v3.0.165 — escritórios: separar empresas por escritório, filtro respeitando o acesso do membro, chave do SIEG por escritório."""
import os

import pytest
from fastapi.testclient import TestClient

import sieg_v3164 as SG


@pytest.fixture
def cli(tmp_path, monkeypatch):
    import hub_api, hub_setup, server
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data')
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    (tmp_path / 'data').mkdir()
    monkeypatch.delenv('DMF_SIEG_API_KEY', raising=False)
    server._SESSIONS.clear()
    c = TestClient(server.app, base_url='http://127.0.0.1', raise_server_exceptions=False)
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    for cid, cnpj in (('emp_a', '11.222.333/0001-81'), ('emp_b', '11.444.777/0001-61'), ('emp_c', '22.333.444/0001-81')):
        assert c.post('/api/v4/company/upsert', json={'company_id': cid, 'cnpj': cnpj, 'name': cid.upper() + ' LTDA', 'tax_regime': 'Lucro Real'}, headers=h).status_code == 200
    yield c, h
    server._SESSIONS.clear()


def test_criar_atribuir_listar_excluir(cli):
    c, h = cli
    assert c.post('/api/v3165/escritorios', json={'nome': 'DMF'}).status_code == 403          # sem CSRF
    dmf = c.post('/api/v3165/escritorios', json={'nome': 'DMF'}, headers=h).json()['id']
    par = c.post('/api/v3165/escritorios', json={'nome': 'Escritório Parceiro'}, headers=h).json()['id']
    assert c.post('/api/v3165/escritorios', json={'nome': 'dmf'}, headers=h).status_code == 409
    assert c.post('/api/v3165/escritorios', json={'nome': 'x'}, headers=h).status_code == 422
    for cid, e in (('emp_a', dmf), ('emp_b', dmf), ('emp_c', par)):
        assert c.post(f'/api/v3165/company/{cid}/escritorio', json={'escritorio_id': e}, headers=h).status_code == 200
    assert c.post('/api/v3165/company/emp_a/escritorio', json={'escritorio_id': 'esc_0000000000'}, headers=h).status_code == 404
    r = c.get('/api/v3165/escritorios').json()
    assert {e['nome']: e['empresas'] for e in r['escritorios']} == {'DMF': 2, 'Escritório Parceiro': 1}
    assert r['empresas'] == {'emp_a': dmf, 'emp_b': dmf, 'emp_c': par} and r['sem_escritorio'] == 0
    assert c.post(f'/api/v3165/escritorios/{dmf}', json={'nome': 'DMF Contábil'}, headers=h).status_code == 200
    r = c.post(f'/api/v3165/escritorios/{par}/excluir', json={}, headers=h).json()
    assert r['empresas_sem_escritorio'] == 1
    r = c.get('/api/v3165/escritorios').json()
    assert [e['nome'] for e in r['escritorios']] == ['DMF Contábil'] and r['sem_escritorio'] == 1
    assert c.get('/api/v13/companies').status_code == 200                                     # empresa continua lá


def test_chave_do_sieg_por_escritorio(cli):
    c, h = cli
    dmf = c.post('/api/v3165/escritorios', json={'nome': 'DMF'}, headers=h).json()['id']
    c.post('/api/v3165/company/emp_a/escritorio', json={'escritorio_id': dmf}, headers=h)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-GERAL-000000001111'}, headers=h)
    a = c.get('/api/v3164/sieg/company/emp_a/config').json()           # v3.0.168: a geral NÃO vale para empresa de escritório
    assert not a['configurada'] and a['geral_disponivel'] and a['final_geral'] == '…1111' and a['escritorio_nome'] == 'DMF'
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DA-DMF-0000002222', 'escritorio': dmf}, headers=h)
    assert c.get('/api/v3164/sieg/company/emp_a/config').json()['final'] == '…2222'
    assert c.get('/api/v3164/sieg/company/emp_b/config').json()['final'] == '…1111'           # sem escritório: geral
    assert SG._chave(dmf).endswith('2222') and SG._chave('').endswith('1111')
    assert 'CHAVE-DA-DMF' not in c.get('/api/v3164/sieg/company/emp_a/config').text
    assert c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-X-00000000003333', 'escritorio': '../x'}, headers=h).status_code == 422
    c.post(f'/api/v3165/escritorios/{dmf}/excluir', json={}, headers=h)
    assert c.get('/api/v3164/sieg/company/emp_a/config').json()['final'] == '…1111'           # sem escritório de novo: geral
