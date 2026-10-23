"""v1.9.9 — equipes e pessoas: cadastro vindo da carteira, renomear, mudar de equipe, excluir movendo as empresas,
e atribuição em lote. Empresas sintéticas."""
import pytest

from test_v109_motor import client as _client  # noqa: F401


@pytest.fixture
def client(_client):
    t, h = _client
    for doc, nome, eq, resp in (('11222333000181', 'ALFA LTDA', 'EQUIPE A', 'ANA'), ('11444777000161', 'BETA LTDA', 'EQUIPE A', 'ANA'),
                                ('52998224725', 'GAMA ME', 'EQUIPE B', 'BRUNO'), ('66579901000198', 'DELTA SA', '', '')):
        assert t.post('/api/v20/controle/empresa', headers=h, json={'documento': doc, 'nome': nome, 'equipe': eq, 'responsavel': resp}).status_code == 200
    return t, h


def test_cadastro_vem_da_carteira_e_conta_empresas(client):
    t, h = client
    e = t.get('/api/v20/controle/equipes').json()
    por_eq = {x['equipe']: x for x in e['equipes']}
    assert por_eq['EQUIPE A']['empresas'] == 2 and por_eq['EQUIPE B']['empresas'] == 1
    ana = next(p for x in e['equipes'] for p in x['pessoas'] if p['nome'] == 'ANA')
    assert ana['empresas'] == 2 and ana['equipe'] == 'EQUIPE A'
    assert e['sem_responsavel'] == 1 and e['total_empresas'] == 4


def test_renomear_pessoa_leva_as_empresas(client):
    t, h = client
    e = t.get('/api/v20/controle/equipes').json()
    ana = next(p for x in e['equipes'] for p in x['pessoas'] if p['nome'] == 'ANA')
    assert t.post('/api/v20/controle/pessoa', headers=h, json={'id': ana['id'], 'nome': 'ANA PAULA', 'equipe': 'EQUIPE A', 'papel': 'analista'}).status_code == 200
    emp = t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['empresas']
    assert {x['responsavel'] for x in emp if x['nome'] in ('ALFA LTDA', 'BETA LTDA')} == {'ANA PAULA'}
    assert t.post('/api/v20/controle/pessoa', headers=h, json={'nome': 'BRUNO'}).status_code == 409      # nome repetido


def test_mudar_de_equipe_move_as_empresas(client):
    t, h = client
    ana = next(p for x in t.get('/api/v20/controle/equipes').json()['equipes'] for p in x['pessoas'] if p['nome'] == 'ANA')
    t.post('/api/v20/controle/pessoa', headers=h, json={'id': ana['id'], 'nome': 'ANA', 'equipe': 'EQUIPE C', 'papel': 'supervisor'})
    e = {x['equipe']: x for x in t.get('/api/v20/controle/equipes').json()['equipes']}
    assert e['EQUIPE C']['empresas'] == 2 and e.get('EQUIPE A', {'empresas': 0})['empresas'] == 0


def test_excluir_pessoa_move_ou_deixa_sem_responsavel(client):
    t, h = client
    eq = t.get('/api/v20/controle/equipes').json()
    bruno = next(p for x in eq['equipes'] for p in x['pessoas'] if p['nome'] == 'BRUNO')
    assert t.post('/api/v20/controle/pessoa/excluir', headers=h, json={'id': bruno['id'], 'mover_para': 'NINGUEM'}).status_code == 422
    r = t.post('/api/v20/controle/pessoa/excluir', headers=h, json={'id': bruno['id'], 'mover_para': 'ANA'}).json()
    assert r['empresas_movidas'] == 1
    emp = {x['nome']: x for x in t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['empresas']}
    assert emp['GAMA ME']['responsavel'] == 'ANA'
    ana = next(p for x in t.get('/api/v20/controle/equipes').json()['equipes'] for p in x['pessoas'] if p['nome'] == 'ANA')
    assert t.post('/api/v20/controle/pessoa/excluir', headers=h, json={'id': ana['id']}).json()['empresas_movidas'] == 3
    assert t.get('/api/v20/controle/equipes').json()['sem_responsavel'] == 4


def test_atribuir_em_lote_e_renomear_equipe(client):
    t, h = client
    emp = {x['nome']: x['id'] for x in t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['empresas']}
    r = t.post('/api/v20/controle/atribuir', headers=h, json={'carteira_ids': [emp['DELTA SA'], emp['GAMA ME']], 'responsavel': 'ANA'})
    assert r.json()['empresas'] == 2
    d = {x['nome']: x for x in t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['empresas']}
    assert d['DELTA SA']['responsavel'] == 'ANA' and d['DELTA SA']['equipe'] == 'EQUIPE A'          # leva a equipe da pessoa
    assert t.post('/api/v20/controle/atribuir', headers=h, json={'carteira_ids': [emp['DELTA SA']], 'responsavel': 'FULANO'}).status_code == 422
    assert t.post('/api/v20/controle/equipe', headers=h, json={'de': 'EQUIPE A', 'para': 'FISCAL'}).json()['empresas'] == 4
    assert {x['equipe'] for x in t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['empresas']} == {'FISCAL'}
    assert t.post('/api/v20/controle/atribuir', json={'carteira_ids': [emp['DELTA SA']], 'responsavel': 'ANA'}).status_code == 403   # sem token
