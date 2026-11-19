"""v3.0.164 — Buscar no SIEG: chave guardada só na máquina e nunca devolvida, token JWT no modo direto, paginação com o
limite respeitado, resposta em lista Base64 ou zip, notas gravadas pelo caminho de sempre (sem duplicar). SIEG simulado."""
import base64
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

import sieg_v3164 as SG
from test_rtc_v3154 import _ibscbs, _nfe

CID = 'empresa_sieg'
CNPJ = '11222333000181'
JWT = 'aaa.bbb.ccc'


def _nota(n):
    return _nfe([('84713012', '100.00', _ibscbs('000', '000001', '100.00', vcbs='0.90', vuf='0.10'))], numero=n)


class Falso:
    def __init__(self, notas, formato='lista'):
        self.notas, self.formato, self.chamadas = notas, formato, []

    def __call__(self, url, headers, corpo=None):
        self.chamadas.append((url, dict(headers), corpo))
        if url.endswith('/create-jwt'):
            assert headers.get('X-Access-Mode') == 'direct'
            return 200, json.dumps({'token': JWT}).encode(), 'application/json'
        assert headers['Authorization'] == f'Bearer {JWT}' and headers['X-API-Key'] == 'CHAVE-DE-TESTE-1234567890'
        if headers['X-API-Key'].startswith('RUIM'):
            return 401, b'{"message":"nao autenticado"}', 'application/json'
        if corpo['TipoXml'] != 1:
            return 200, b'[]', 'application/json'
        assert corpo['CnpjDest'] == CNPJ and corpo['Take'] == 50 and corpo['DataEmissaoInicio'] == '2026-10-01' and corpo['DataEmissaoFim'] == '2026-10-31'
        pag = self.notas[corpo['Skip']:corpo['Skip'] + 50]
        if self.formato == 'zip':
            b = io.BytesIO()
            with zipfile.ZipFile(b, 'w') as z:
                for k, x in enumerate(pag):
                    z.writestr(f'{k}.xml', x)
            return 200, json.dumps(base64.b64encode(b.getvalue()).decode()).encode(), 'application/json'
        return 200, json.dumps([base64.b64encode(x).decode() for x in pag]).encode(), 'application/json'


@pytest.fixture
def cli(tmp_path, monkeypatch):
    import hub_api, hub_setup, server
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data')
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    (tmp_path / 'data').mkdir()
    monkeypatch.delenv('DMF_SIEG_API_KEY', raising=False)
    monkeypatch.setattr(SG, 'INTERVALO', 0.0)
    SG._JWT.update(token='', ate=0.0); SG._JOBS.clear(); SG._ULTIMA[0] = 0.0
    server._SESSIONS.clear()
    c = TestClient(server.app, base_url='http://127.0.0.1', raise_server_exceptions=False)
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    assert c.post('/api/v4/company/upsert', json={'company_id': CID, 'cnpj': '11.222.333/0001-81', 'name': 'EMPRESA SIEG LTDA',
                                                  'tax_regime': 'Lucro Real'}, headers=h).status_code == 200
    yield c, h, monkeypatch
    server._SESSIONS.clear()


def test_chave_nunca_volta_e_exige_csrf(cli):
    c, h, _ = cli
    assert c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}).status_code == 403
    assert c.post('/api/v3164/sieg/config', json={'chave': 'curta'}, headers=h).status_code == 422
    r = c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    assert r.status_code == 200 and {k: r.json()[k] for k in ('configurada', 'final', 'do_ambiente')} == {'configurada': True, 'final': '…7890', 'do_ambiente': False}
    assert 'CHAVE-DE-TESTE' not in c.get('/api/v3164/sieg/config').text
    assert c.post('/api/v3164/sieg/config', json={'chave': 'APAGAR'}, headers=h).json()['configurada'] is False


def test_sem_chave_nao_busca(cli):
    c, h, _ = cli
    r = c.post(f'/api/v3164/sieg/company/{CID}/buscar', json={'mes': '2026-10'}, headers=h)
    assert r.status_code == 422 and 'Chave API' in r.json()['detail']
    assert c.post(f'/api/v3164/sieg/company/{CID}/buscar', json={'mes': '2026-10'}).status_code == 403


@pytest.mark.parametrize('formato', ['lista', 'zip'])
def test_busca_pagina_grava_e_nao_duplica(cli, formato):
    c, h, mp = cli
    falso = Falso([_nota(n) for n in range(1, 61)], formato)          # 60 notas: duas páginas
    mp.setattr(SG, '_http', falso)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    job = {}
    r = SG.buscar_mes(CID, CNPJ, '2026-10', job)
    assert r['baixados'] == 60 and r['novas'] == 60 and r['repetidas'] == 0
    nfe = [x for x in falso.chamadas if x[0].endswith('/baixar-xmls') and x[2]['TipoXml'] == 1 and not x[2]['BaixarEventos']]
    assert [x[2]['Skip'] for x in nfe] == [0, 50, 60]          # v3.0.170: só para na página vazia
    assert sum(1 for x in falso.chamadas if x[0].endswith('/create-jwt')) == 1          # token reaproveitado
    r2 = SG.buscar_mes(CID, CNPJ, '2026-10', {})
    assert r2['novas'] == 0 and r2['repetidas'] == 60
    assert c.get(f'/api/v22/company/{CID}/notas-xml?mes=2026-10').json()['notas'] == 60


def test_chave_recusada_vira_mensagem_clara(cli):
    c, h, mp = cli

    def recusa(url, headers, corpo=None):
        if url.endswith('/create-jwt'):
            return 200, json.dumps({'token': JWT}).encode(), ''
        return 401, b'{"message":"Erro ao obter dados de usuario"}', ''
    mp.setattr(SG, '_http', recusa)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    r = c.post('/api/v3164/sieg/testar', json={}, headers=h)
    assert r.status_code == 502 and 'recusou a chave' in r.json()['detail']
    assert 'CHAVE-DE-TESTE' not in r.text


def test_limite_429_espera_e_tenta_de_novo(cli):
    c, h, mp = cli
    falso = Falso([_nota(1)])
    vez = {'n': 0}

    def com429(url, headers, corpo=None):
        if url.endswith('/baixar-xmls') and corpo['TipoXml'] == 1:
            vez['n'] += 1
            if vez['n'] == 1:
                return 429, b'', ''
        return falso(url, headers, corpo)
    mp.setattr(SG, '_http', com429)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    assert SG.buscar_mes(CID, CNPJ, '2026-10', {})['novas'] == 1 and vez['n'] == 5          # 429, a página e a página vazia que encerra
