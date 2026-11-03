"""v3.0.20: login reforçado no modo servidor — convite com verificação de e-mail, nova senha por link e duas etapas."""
import re

import pyotp
import pytest
from fastapi.testclient import TestClient

import conta_v320 as CT
from test_acesso_empresas_v301 import srv, entrar, SENHA  # noqa: F401

NOVA = 'Outra-Senha-Forte-2026'


@pytest.fixture
def caixa(monkeypatch):
    enviados = []
    monkeypatch.setattr(CT, '_transporte', lambda d, a, t: (enviados.append({'para': d, 'assunto': a, 'texto': t}), (True, ''))[1])
    return enviados


def _token(texto):
    return re.search(r'[?&]t=([\w-]+)', texto).group(1)


def _anonimo(app):
    return TestClient(app, base_url='https://saldovera.com.br')


def test_convite_verifica_o_email_e_a_pessoa_cria_a_propria_senha(srv, caixa):
    adm, ha = entrar(srv, 'ana@dmf.com.br')
    r = adm.post('/api/v21/usuarios', json={'nome': 'Caio Novo', 'email': 'caio@dmf.com.br', 'papel': 'membro'}, headers=ha).json()
    assert r['email_enviado'] and r['link'].startswith('https://saldovera.com.br/ativar?t=')
    assert caixa[-1]['para'] == 'caio@dmf.com.br' and r['link'] in caixa[-1]['texto']
    caio = next(u for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['email'] == 'caio@dmf.com.br')
    assert caio['pendente'] and not caio['email_verificado']
    an = _anonimo(srv)
    # sem ativar não entra (nem com senha qualquer)
    assert an.post('/api/auth/entrar', json={'email': 'caio@dmf.com.br', 'senha': '!'}).status_code == 401
    t = _token(r['link'])
    assert an.get(f'/api/auth/token?t={t}').json() == {'tipo': 'convite', 'nome': 'Caio Novo', 'email': 'caio@dmf.com.br'}
    assert an.post('/api/auth/ativar', json={'t': t, 'senha': 'curta'}).status_code == 422
    ok = an.post('/api/auth/ativar', json={'t': t, 'senha': NOVA})
    assert ok.status_code == 200 and ok.json()['ok'] and an.get('/api/auth/eu').json()['email'] == 'caio@dmf.com.br'
    assert an.post('/api/auth/ativar', json={'t': t, 'senha': NOVA}).status_code == 404          # uso único
    caio = next(u for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['email'] == 'caio@dmf.com.br')
    assert not caio['pendente'] and caio['email_verificado']
    assert _anonimo(srv).post('/api/auth/entrar', json={'email': 'caio@dmf.com.br', 'senha': NOVA}).status_code == 200
    # reenviar convite para quem já ativou não faz sentido
    assert adm.post(f'/api/v21/usuarios/{caio["id"]}/convite', headers=ha).status_code == 409


def test_convite_sem_email_configurado_mostra_o_link(srv):
    adm, ha = entrar(srv, 'ana@dmf.com.br')
    r = adm.post('/api/v21/usuarios', json={'nome': 'Duda', 'email': 'duda@dmf.com.br'}, headers=ha).json()
    assert not r['email_enviado'] and 'SMTP' in r['motivo'] and '/ativar?t=' in r['link']
    uid = next(u['id'] for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['email'] == 'duda@dmf.com.br')
    novo = adm.post(f'/api/v21/usuarios/{uid}/convite', headers=ha).json()
    an = _anonimo(srv)
    assert an.get(f'/api/auth/token?t={_token(r["link"])}').status_code == 404                  # só o último link vale
    assert an.get(f'/api/auth/token?t={_token(novo["link"])}').status_code == 200


def test_esqueci_a_senha_nao_revela_quem_existe_e_o_link_troca_a_senha(srv, caixa):
    an = _anonimo(srv)
    a = an.post('/api/auth/esqueci', json={'email': 'ninguem@dmf.com.br'}).json()
    b = an.post('/api/auth/esqueci', json={'email': 'bia@dmf.com.br'}).json()
    assert a == b and len(caixa) == 1 and caixa[0]['para'] == 'bia@dmf.com.br'
    bia_antes, _ = entrar(srv, 'bia@dmf.com.br')
    t = _token(caixa[0]['texto'])
    assert an.get(f'/api/auth/token?t={t}').json()['tipo'] == 'redefinir'
    assert an.post('/api/auth/redefinir', json={'t': t, 'senha': NOVA}).status_code == 200
    assert bia_antes.get('/api/v4/companies').status_code == 401                               # sessões antigas caíram
    assert _anonimo(srv).post('/api/auth/entrar', json={'email': 'bia@dmf.com.br', 'senha': SENHA}).status_code == 401
    assert _anonimo(srv).post('/api/auth/entrar', json={'email': 'bia@dmf.com.br', 'senha': NOVA}).status_code == 200
    # limite: 3 pedidos por hora por e-mail
    for _ in range(4):
        an.post('/api/auth/esqueci', json={'email': 'bia@dmf.com.br'})
    assert len(caixa) <= 4


@pytest.mark.politica_real
def test_administrador_precisa_ativar_duas_etapas_e_depois_entra_com_codigo(srv, monkeypatch):
    monkeypatch.delenv('SALDOVERA_2FA', raising=False)
    an = _anonimo(srv)
    r = an.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': SENHA}).json()
    assert r['configurar_2fa']
    h = {'x-dmf-csrf': an.get('/api/bootstrap').json()['csrf']}
    assert an.get('/api/v4/companies').status_code == 403                                     # nada de dados antes
    assert an.get('/empresa', follow_redirects=False).headers['location'] == '/entrar?duas_etapas=1'
    novo = an.get('/api/auth/2fa/novo').json()
    assert novo['qr_svg'].lstrip().startswith('<') and 'otpauth://totp/' in novo['uri']
    assert an.post('/api/auth/2fa/ativar', json={'codigo': '000000'}, headers=h).status_code == 422
    ok = an.post('/api/auth/2fa/ativar', json={'codigo': pyotp.TOTP(novo['segredo']).now()}, headers=h).json()
    codigos = ok['codigos_recuperacao']
    assert len(codigos) == 10 and an.get('/api/v4/companies').status_code == 200
    # próximo login: senha certa só pede o código
    an2 = _anonimo(srv)
    r = an2.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': SENHA}).json()
    assert r['codigo'] and 'desafio' in r and an2.get('/api/v4/companies').status_code == 401
    assert an2.post('/api/auth/codigo', json={'desafio': r['desafio'], 'codigo': '123456'}).status_code == 401
    # o código já usado na ativação não vale de novo (mesmo intervalo de 30 s): o de recuperação vale, uma vez
    rec = an2.post('/api/auth/codigo', json={'desafio': r['desafio'], 'codigo': codigos[0]})
    assert rec.status_code == 200 and an2.get('/api/v4/companies').status_code == 200
    an3 = _anonimo(srv)
    d3 = an3.post('/api/auth/entrar', json={'email': 'ana@dmf.com.br', 'senha': SENHA}).json()['desafio']
    assert an3.post('/api/auth/codigo', json={'desafio': d3, 'codigo': codigos[0]}).status_code == 401
    # membro não é obrigado (política "admin")
    bia = _anonimo(srv)
    assert not bia.post('/api/auth/entrar', json={'email': 'bia@dmf.com.br', 'senha': SENHA}).json()['configurar_2fa']


@pytest.mark.politica_real
def test_desafio_expira_em_tentativas(srv, monkeypatch):
    monkeypatch.setenv('SALDOVERA_2FA', 'todos')
    import usuarios_v210 as SV
    from hub_api import _db
    segredo = pyotp.random_base32()
    with _db() as db:
        CT.schema(db)
        db.execute("UPDATE usuarios_v210 SET totp_segredo=?, totp_ativo=1 WHERE email='bia@dmf.com.br'", (segredo,))
    an = _anonimo(srv)
    d = an.post('/api/auth/entrar', json={'email': 'bia@dmf.com.br', 'senha': SENHA}).json()['desafio']
    for _ in range(CT.DESAFIO_TENTATIVAS):
        assert an.post('/api/auth/codigo', json={'desafio': d, 'codigo': '000000'}).status_code == 401
    assert an.post('/api/auth/codigo', json={'desafio': d, 'codigo': pyotp.TOTP(segredo).now()}).status_code == 429


def test_administrador_zera_duas_etapas_e_gera_link_de_senha(srv, caixa):
    from hub_api import _db
    adm, ha = entrar(srv, 'ana@dmf.com.br')
    bid = next(u['id'] for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['email'] == 'bia@dmf.com.br')
    with _db() as db:
        CT.schema(db); db.execute('UPDATE usuarios_v210 SET totp_ativo=1, totp_segredo=? WHERE id=?', (pyotp.random_base32(), bid))
    assert next(u for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['id'] == bid)['dois_fatores']
    assert adm.post(f'/api/v21/usuarios/{bid}/zerar-2fa', headers=ha).json()['ok']
    assert not next(u for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['id'] == bid)['dois_fatores']
    r = adm.post(f'/api/v21/usuarios/{bid}/link-senha', headers=ha).json()
    assert '/redefinir?t=' in r['link'] and r['email_enviado']
    bia, hb = entrar(srv, 'bia@dmf.com.br')
    assert bia.post(f'/api/v21/usuarios/{bid}/link-senha', headers=hb).status_code == 403          # só administrador


def test_modo_local_nao_tem_estas_rotas(tmp_path, monkeypatch):
    import hub_api, server
    monkeypatch.delenv('SALDOVERA_MODO', raising=False)
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data'); monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    (tmp_path / 'data').mkdir()
    t = TestClient(server.app, base_url='http://127.0.0.1:8501')
    assert t.post('/api/auth/esqueci', json={'email': 'x@y.com'}).status_code == 404
    assert t.get('/api/auth/token?t=abc').status_code == 404
