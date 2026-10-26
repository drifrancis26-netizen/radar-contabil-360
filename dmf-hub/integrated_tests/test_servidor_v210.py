"""v2.1.0 — modo servidor (saldovera.com.br): nada de dados, telas ou APIs sem login; login, bloqueio, CSRF, sair,
usuários do escritório. O modo local (Windows) continua igual — coberto pela suíte inteira."""
import pytest
from fastapi.testclient import TestClient

import usuarios_v210 as SV

SENHA = 'Contabil-Forte-2026'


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
    t = TestClient(server.app, base_url='https://saldovera.com.br')
    yield t
    server._SESSIONS.clear(); SV._FALHAS.clear()


def entrar(t, email='ana@dmf.com.br', senha=SENHA):
    r = t.post('/api/auth/entrar', json={'email': email, 'senha': senha})
    return r, (t.get('/api/bootstrap').json().get('csrf') if r.status_code == 200 else None)


ROTAS_PROTEGIDAS = ['/api/v4/companies', '/api/v3/company/x', '/api/v20/calendario', '/api/v19/layouts', '/api/v21/usuarios',
                    '/api/v12/company/x/radar']
PAGINAS = ['/', '/conciliar?c=x', '/controle', '/radar', '/agentes', '/usuarios', '/cadastros', '/fiscal-antigo', '/calendario']


def test_sem_login_nada_aparece(srv):
    t = srv
    for p in PAGINAS:
        r = t.get(p, follow_redirects=False)
        assert r.status_code == 303 and r.headers['location'].startswith('/entrar?volta='), p
    for p in ROTAS_PROTEGIDAS:
        r = t.get(p)
        assert r.status_code == 401 and r.headers.get('x-saldovera-login') == '1', p
    assert t.get('/api/bootstrap').status_code == 401              # sem sessão anônima no servidor
    assert t.post('/api/v3/company', json={'company_id': 'x'}).status_code == 401
    # o que é público: tela Entrar, estilos/imagens e o teste de saúde (sem dados)
    assert t.get('/entrar').status_code == 200 and t.get('/assets/conta.css').status_code == 200
    assert t.get('/api/health').json()['auth'] == 'login'
    assert 'strict-transport-security' in t.get('/entrar').headers


def test_host_e_origem_estranhos_sao_recusados(srv):
    t = srv
    assert TestClient(t.app, base_url='https://outro.com').get('/entrar').status_code == 403
    assert TestClient(t.app, base_url='https://127.0.0.1').get('/entrar').status_code == 403     # IP direto do servidor
    r = t.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': SENHA}, headers={'origin': 'https://ataque.com'})
    assert r.status_code == 403


def test_login_sessao_csrf_e_sair(srv):
    t = srv
    r, csrf = entrar(t)
    assert r.status_code == 200 and csrf
    c = r.headers['set-cookie'].lower()
    assert 'secure' in c and 'httponly' in c and 'samesite=strict' in c
    assert t.get('/api/v4/companies').status_code == 200
    assert t.get('/', follow_redirects=False).status_code == 200
    assert t.get('/api/auth/eu').json()['papel'] == 'admin'
    # mudança sem o token CSRF é recusada mesmo logado
    assert t.post('/api/v3/company', json={'company_id': 'a', 'cnpj': '11222333000181', 'name': 'A LTDA'}).status_code == 403
    assert t.post('/api/v3/company', json={'company_id': 'a', 'cnpj': '11222333000181', 'name': 'A LTDA'}, headers={'x-dmf-csrf': csrf}).status_code == 200
    assert t.post('/api/auth/sair', headers={'x-dmf-csrf': csrf}).status_code == 200
    assert t.get('/api/v4/companies').status_code == 401


def test_senha_errada_bloqueia_por_tentativas(srv):
    t = srv
    for _ in range(5):
        assert t.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': 'errada-errada'}).status_code == 401
    r = t.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': SENHA})
    assert r.status_code == 429 and 'minuto' in r.json()['detail']
    # e-mail inexistente responde igual a senha errada (não revela quem tem conta)
    SV._FALHAS.clear()
    a = t.post('/api/auth/entrar', json={'email': 'ninguem@dmf.com.br', 'senha': SENHA}).json()['detail']
    b = t.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': 'outra-senha-x'}).json()['detail']
    assert a == b


def test_admin_cria_desativa_e_redefine(srv):
    t = srv
    _, csrf = entrar(t)
    h = {'x-dmf-csrf': csrf}
    assert t.post('/api/v21/usuarios', json={'nome': 'Caio', 'email': 'caio@dmf.com.br', 'senha': 'curta'}, headers=h).status_code == 422
    assert t.post('/api/v21/usuarios', json={'nome': 'Caio', 'email': 'caio@dmf.com.br', 'senha': 'Provisoria-123'}, headers=h).status_code == 200
    assert t.post('/api/v21/usuarios', json={'nome': 'Caio 2', 'email': 'CAIO@dmf.com.br', 'senha': 'Provisoria-123'}, headers=h).status_code == 422
    lista = t.get('/api/v21/usuarios').json()
    caio = next(u for u in lista['usuarios'] if u['email'] == 'caio@dmf.com.br')
    assert any(a['evento'] == 'entrou' for a in lista['acessos'])
    # Caio entra: precisa criar a própria senha; membro não vê a tela de usuários
    c = TestClient(t.app, base_url='https://saldovera.com.br')
    r, csrf_c = entrar(c, 'caio@dmf.com.br', 'Provisoria-123')
    assert r.json()['trocar_senha'] is True
    assert c.get('/api/v21/usuarios').status_code == 403
    assert c.post('/api/auth/senha', json={'atual': 'errada', 'nova': 'Minha-Senha-Nova-9'}, headers={'x-dmf-csrf': csrf_c}).status_code == 403
    assert c.post('/api/auth/senha', json={'atual': 'Provisoria-123', 'nova': 'Minha-Senha-Nova-9'}, headers={'x-dmf-csrf': csrf_c}).status_code == 200
    assert c.get('/api/auth/eu').json()['trocar_senha'] is False
    # desativar derruba a sessão na hora e impede novo login
    assert t.post(f'/api/v21/usuarios/{caio["id"]}', json={'ativo': False}, headers=h).status_code == 200
    assert c.get('/api/v4/companies').status_code == 401
    assert entrar(c, 'caio@dmf.com.br', 'Minha-Senha-Nova-9')[0].status_code == 401
    # o admin não se desativa sozinho
    eu = next(u for u in t.get('/api/v21/usuarios').json()['usuarios'] if u['email'] == 'ana@dmf.com.br')
    assert t.post(f'/api/v21/usuarios/{eu["id"]}', json={'ativo': False}, headers=h).status_code == 409


def test_senha_guardada_com_scrypt_e_sal():
    a, b = SV.hash_senha(SENHA), SV.hash_senha(SENHA)
    assert a != b and a.startswith('scrypt$') and SENHA not in a
    assert SV.confere_senha(SENHA, a) and not SV.confere_senha(SENHA + 'x', a) and not SV.confere_senha(SENHA, 'lixo')


def test_modo_local_continua_sem_login(tmp_path, monkeypatch):
    import hub_api, server
    monkeypatch.delenv('SALDOVERA_MODO', raising=False)
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data')
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    t = TestClient(server.app, base_url='http://127.0.0.1:8501')
    assert t.get('/api/bootstrap').json()['mode'] == 'local'
    assert t.get('/api/v4/companies').status_code == 200
    assert t.post('/api/auth/entrar', json={'email': 'a@b.com', 'senha': 'x'}).status_code == 404
    assert TestClient(server.app, base_url='https://saldovera.com.br').get('/').status_code == 403   # local não atende domínio


def test_senha_provisoria_nao_da_acesso_aos_dados(srv):
    t = srv
    _, csrf = entrar(t)
    t.post('/api/v21/usuarios', json={'nome': 'Bia Nova', 'email': 'bianova@dmf.com.br', 'senha': 'Provisoria-123'}, headers={'x-dmf-csrf': csrf})
    c = TestClient(t.app, base_url='https://saldovera.com.br')
    r, csrf_c = entrar(c, 'bianova@dmf.com.br', 'Provisoria-123')
    assert r.json()['trocar_senha'] and csrf_c
    assert c.get('/api/v4/companies').status_code == 403
    assert c.get('/conciliar?c=x', follow_redirects=False).headers['location'] == '/entrar?trocar=1'
    assert c.post('/api/auth/senha', json={'atual': 'Provisoria-123', 'nova': 'Bia-Senha-Propria-7'}, headers={'x-dmf-csrf': csrf_c}).status_code == 200
    assert c.get('/api/v4/companies').status_code == 200


# ------------------------------------------------------------------ v3.0.1: atrás do túnel da Cloudflare (PC do escritório)

@pytest.fixture
def tunel(tmp_path, monkeypatch):
    import hub_api, hub_setup, server
    monkeypatch.setenv('SALDOVERA_MODO', 'servidor')
    monkeypatch.setenv('SALDOVERA_HOSTS', 'app.saldovera.com.br,localhost,127.0.0.1')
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


def test_tunel_entrega_http_com_origem_https(tunel):
    """O túnel chega em http://127.0.0.1:8501 com Host app.saldovera.com.br; o navegador manda Origin https://."""
    t = TestClient(tunel, base_url='http://app.saldovera.com.br', client=('127.0.0.1', 5000))
    o = {'origin': 'https://app.saldovera.com.br', 'cf-connecting-ip': '200.1.1.1'}
    r = t.post('/api/auth/entrar', json={'email': 'bia@dmf.com.br', 'senha': SENHA}, headers=o)
    assert r.status_code == 200 and 'secure' in r.headers['set-cookie'].lower()
    # o cookie é Secure: o navegador (em https) devolve; aqui o túnel fala http, então vai à mão
    o['cookie'] = 'dmf_session=' + r.cookies['dmf_session']
    csrf = t.get('/api/bootstrap', headers=o).json()['csrf']
    assert t.post('/api/v3/company', json={'company_id': 'a', 'cnpj': '11222333000181', 'name': 'A LTDA'},
                  headers={**o, 'x-dmf-csrf': csrf}).status_code == 200
    # origem de outro site continua recusada
    assert t.post('/api/auth/entrar', json={'email': 'bia@dmf.com.br', 'senha': SENHA},
                  headers={'origin': 'https://ataque.com'}).status_code == 403
    # e o próprio escritório entra pelo navegador deste computador (com login)
    loc = TestClient(tunel, base_url='http://localhost:8501', client=('127.0.0.1', 5001))
    assert loc.get('/api/v4/companies').status_code == 401
    assert loc.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': SENHA}).status_code == 200


def test_tunel_bloqueio_por_pessoa_e_nao_pelo_computador(tunel):
    t = TestClient(tunel, base_url='http://app.saldovera.com.br', client=('127.0.0.1', 5000))
    for _ in range(5):
        t.post('/api/auth/entrar', json={'email': 'x@dmf.com.br', 'senha': 'errada-errada'}, headers={'cf-connecting-ip': '200.1.1.1'})
    assert t.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': SENHA}, headers={'cf-connecting-ip': '200.1.1.1'}).status_code == 429
    # outra pessoa (outro endereço real) entra normalmente
    assert t.post('/api/auth/entrar', json={'email': 'bia@dmf.com.br', 'senha': SENHA}, headers={'cf-connecting-ip': '189.9.9.9'}).status_code == 200
