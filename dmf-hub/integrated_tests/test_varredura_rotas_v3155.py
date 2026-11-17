"""v3.0.155 — varredura de TODAS as rotas que gravam: sem o token CSRF nada é aceito, e corpo ou arquivo inválido nunca vira
erro 500. Protege as rotas que forem criadas depois (falha aponta a rota nova)."""
import re

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

CID = 'empresa_varredura'
# Rotas que podem responder sem CSRF de propósito: sair (só encerra a sessão), simulador (só calcula) e exportação da
# carteira (só lê). Tudo o mais que grava precisa do token.
SEM_CSRF_OK = {'/api/auth/sair', '/api/v3153/reforma/simular', '/api/v31/carteira/exportar'}


def _todas(rs):
    for x in rs:
        if isinstance(x, APIRoute):
            yield x
        elif hasattr(x, 'original_router'):
            yield from _todas(x.original_router.routes)


@pytest.fixture(scope='module')
def ambiente(tmp_path_factory):
    import hub_api, hub_setup, server
    d = tmp_path_factory.mktemp('varredura') / 'data'
    d.mkdir()
    antes = (hub_api.STORE, hub_api.DB, hub_setup.STORE)
    hub_api.STORE, hub_api.DB, hub_setup.STORE = d, d / 'arquivos.db', d
    server._SESSIONS.clear()
    c = TestClient(server.app, base_url='http://127.0.0.1', raise_server_exceptions=False)
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    assert c.post('/api/v4/company/upsert', json={'company_id': CID, 'cnpj': '11.222.333/0001-81', 'name': 'EMPRESA VARREDURA LTDA',
                                                  'tax_regime': 'Lucro Real'}, headers=h).status_code == 200
    rotas = []
    for rt in _todas(server.app.routes):
        if rt.path.endswith(('/sair', '/excluir')) or 'DELETE' in rt.methods:
            continue
        for m in sorted(rt.methods & {'POST', 'PUT', 'PATCH'}):
            p = re.sub(r'\{(company_id|cid)[^}]*\}', CID, rt.path)
            rotas.append((m, rt.path, re.sub(r'\{[^}]+\}', 'x1', p)))
    yield c, h, rotas
    server._SESSIONS.clear()
    hub_api.STORE, hub_api.DB, hub_setup.STORE = antes


def test_nada_grava_sem_csrf(ambiente):
    c, h, rotas = ambiente
    aceitas = [(m, r) for m, r, p in rotas if r not in SEM_CSRF_OK and c.request(m, p, json={}).status_code < 300]
    assert not aceitas, aceitas


def test_corpo_ou_arquivo_invalido_nunca_vira_500(ambiente):
    c, h, rotas = ambiente
    ruins = []
    for m, r, p in rotas:
        for kw in ({'json': []}, {'json': {'valor': '1e999', 'data': '2026-02-30', 'itens': 'x', 'mes': '2026-13', 'id': -1}},
                   {'files': {'file': ('lixo.pdf', b'%PDF-1.4 lixo', 'application/pdf')}},
                   {'files': {'file': ('lixo.zip', b'PK\x03\x04lixo', 'application/zip')}}):
            s = c.request(m, p, headers=h, **kw).status_code
            if s >= 500 and s != 502 and s != 503:     # 502/503 = serviço externo indisponível (internet), com mensagem
                ruins.append((s, m, r, list(kw)[0]))
    assert not ruins, ruins
