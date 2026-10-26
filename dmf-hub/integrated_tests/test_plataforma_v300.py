"""v3.0.0 — plataforma multi-escritório: cada escritório num processo e banco próprios; portal com login, convites,
permissões, superadministrador com 2 fatores, suporte somente leitura, auditoria, backup/restauração individual e
formulário de demonstração. Os escritórios rodam como processos reais (uvicorn em socket Unix)."""
import io
import json
import sqlite3
import time
import zipfile

import pyotp
import pytest
from fastapi.testclient import TestClient

APP = 'https://app.saldovera.com.br'
SITE = 'https://saldovera.com.br'
SENHA = 'Senha-Forte-Teste-26'


@pytest.fixture
def plat(tmp_path, monkeypatch):
    monkeypatch.setenv('SV_DADOS', str(tmp_path / 'sv'))
    monkeypatch.setenv('SV_SOCKETS', '/tmp/sv-teste-' + tmp_path.name[-8:])
    monkeypatch.setenv('SV_DOMINIO', 'saldovera.com.br')
    monkeypatch.setenv('SV_NOTIFICAR', 'francis02work@gmail.com')
    for k in ('SMTP_HOST', 'SALDOVERA_MODO'):
        monkeypatch.delenv(k, raising=False)
    from plataforma import central, seguranca as S, app as A
    central._PRONTO.clear()
    for lim in (S.LOGIN, S.TOTP, S.RECUPERAR, S.FORMULARIO):
        lim.limpa()
    # superadministrador já ativado (o fluxo de ativação tem teste próprio)
    seg = pyotp.random_base32()
    with central.db() as con:
        con.execute('INSERT INTO usuarios (id, email, nome, senha, superadmin, totp_segredo, criado_em) VALUES (?,?,?,?,1,?,?)',
                    ('usuper', 'francis02work@gmail.com', 'Francis', S.hash_senha(SENHA), seg, central.agora()))
    with TestClient(A.app, base_url=APP, headers={'origin': APP}) as t:
        yield t, seg, A
    import os
    import signal
    from plataforma import escritorios as ESC
    for p in list(ESC._PROCS.values()):           # garante que nenhum processo de escritório fica para trás
        try:
            os.kill(p['proc'].pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    ESC._PROCS.clear(); ESC._LOCKS.clear(); A._CLIENTES.clear()


def novo(t):
    return TestClient(t.app, base_url=APP, headers={'origin': APP})


def csrf(c):
    return c.get('/_sv/api/eu').json()['csrf']


def post(c, url, dados=None):
    return c.post(url, json=dados or {}, headers={'x-sv-csrf': csrf(c)})


def entrar_super(t, seg):
    r = t.post('/_sv/api/entrar', json={'email': 'francis02work@gmail.com', 'senha': SENHA})
    assert r.status_code == 200 and r.json()['proximo'] == '/_sv/dois-fatores'
    assert t.get('/_sv/api/plataforma').status_code == 401          # sem o 2º fator, nada
    codigo = pyotp.TOTP(seg).now()
    assert t.post('/_sv/api/dois-fatores', json={'codigo': codigo}).status_code == 200
    return t


def aceitar(c, link, nome='Pessoa Teste', senha=SENHA):
    tok = link.split('#t=')[1]
    return c.post('/_sv/api/convite/aceitar', json={'token': tok, 'nome': nome, 'senha': senha})


def tenant_csrf(c):
    return c.get('/api/bootstrap').json()['csrf']


def criar_empresa(c, cid, cnpj, nome):
    r = c.post('/api/v3/company', json={'company_id': cid, 'cnpj': cnpj, 'name': nome}, headers={'x-dmf-csrf': tenant_csrf(c)})
    assert r.status_code == 200, r.text


def montar_escritorio(t, nome, email_admin, cnpj, empresa):
    r = post(t, '/_sv/api/plataforma/escritorios', {'nome': nome, 'email_admin': email_admin})
    assert r.status_code == 200, r.text
    eid, link = r.json()['id'], r.json()['link']
    assert link and r.json()['email'] == 'nao_configurado'          # sem SMTP: o link aparece para envio manual
    adm = novo(t)
    assert aceitar(adm, link, 'Admin ' + nome).json()['ativo'] is False      # escritório ainda pendente
    assert adm.post('/_sv/api/entrar', json={'email': email_admin, 'senha': SENHA}).status_code == 403
    assert post(t, f'/_sv/api/plataforma/escritorios/{eid}/status', {'status': 'ativo'}).status_code == 200
    assert adm.post('/_sv/api/entrar', json={'email': email_admin, 'senha': SENHA}).status_code == 200
    criar_empresa(adm, empresa[0], cnpj, empresa[1])
    return eid, adm


def test_sem_login_nada_e_publico_e_enderecos_estranhos(plat):
    t, _, A = plat
    for p in ('/', '/conciliar?c=x', '/controle', '/radar'):
        r = t.get(p, follow_redirects=False)
        assert r.status_code == 303 and r.headers['location'].startswith('/_sv/entrar'), p
    for p in ('/api/v4/companies', '/api/v5/backup', '/api/v3/company/x/extraction/y', '/_sv/api/plataforma', '/_sv/api/equipe', '/_sv/api/eu'):
        assert t.get(p).status_code == 401, p
    for p in ('/_sv/painel', '/_sv/equipe', '/_sv/conta'):
        assert t.get(p, follow_redirects=False).status_code == 303, p
    assert t.get('/_sv/entrar').status_code == 200 and t.get('/assets/dmf_ds.css').status_code == 200
    for p in ('/assets/%2e%2e/plataforma/central.py', '/assets/..%2fplataforma/central.py', '/assets/../plataforma/central.py'):
        r = t.get(p, follow_redirects=False)
        assert r.status_code in (303, 404) and 'import' not in r.text, p        # nunca entrega arquivo fora de /assets
    site = TestClient(A.app, base_url=SITE)
    assert site.get('/').status_code == 200 and 'Saldovera' in site.get('/').text
    for p in ('/api/v4/companies', '/_sv/entrar', '/_sv/api/plataforma', '/conciliar', '/assets/conciliar.js'):
        assert site.get(p).status_code == 404, p
    assert TestClient(A.app, base_url='https://outro.com.br').get('/').status_code == 403
    assert TestClient(A.app, base_url='http://127.0.0.1:8000').get('/').status_code == 403
    # POST de outra origem é recusado antes de qualquer coisa
    assert t.post('/_sv/api/entrar', json={}, headers={'origin': 'https://ataque.com'}).status_code == 403


def test_isolamento_entre_escritorios_e_permissoes(plat):
    t, seg, A = plat
    entrar_super(t, seg)
    ea, adm_a = montar_escritorio(t, 'Contábil Alfa', 'ana@alfa.com.br', '11222333000181', ('emp_alfa', 'ALFA COMERCIO LTDA'))
    eb, adm_b = montar_escritorio(t, 'Contábil Beta', 'bia@beta.com.br', '11444777000161', ('emp_beta', 'BETA SERVICOS LTDA'))
    # cada escritório só vê as próprias empresas — o banco é outro, em outro processo
    assert [c['id'] for c in adm_a.get('/api/v4/companies').json()['companies']] == ['emp_alfa']
    assert [c['id'] for c in adm_b.get('/api/v4/companies').json()['companies']] == ['emp_beta']
    assert adm_b.get('/api/v3/company/emp_alfa').status_code == 404
    # tentar escolher o escritório pelo navegador não muda nada
    sess_b = adm_b.cookies.get('__Host-sv')
    dmf_b = adm_b.cookies.get('dmf_session')
    for extra in ({'X-SV-Escritorio': ea}, {'X-Forwarded-Host': 'x'}, {'Cookie': f'__Host-sv={sess_b}; dmf_session={dmf_b}; escritorio={ea}'}):
        r = adm_b.get('/api/v4/companies', headers=extra)
        assert r.status_code == 200, (extra, r.status_code, r.text)
        assert [c['id'] for c in r.json()['companies']] == ['emp_beta']
    assert adm_b.get(f'/api/v4/companies?escritorio={ea}').json()['companies'][0]['id'] == 'emp_beta'
    # backup do escritório: só o administrador dele (e o arquivo é só dele)
    bk = adm_a.get('/api/v5/backup')
    assert bk.status_code == 200
    with zipfile.ZipFile(io.BytesIO(bk.content)) as z:
        z.extract('arquivos.db', path='/tmp/sv-bk-teste')
    with sqlite3.connect('/tmp/sv-bk-teste/arquivos.db') as con:
        assert [r[0] for r in con.execute('SELECT company_id FROM companies')] == ['emp_alfa']
    # usuário comum: convidado pelo admin do escritório
    r = post(adm_a, '/_sv/api/equipe/convites', {'email': 'caio@alfa.com.br', 'papel': 'usuario'})
    assert r.status_code == 200 and r.json()['link']
    caio = novo(t)
    assert aceitar(caio, r.json()['link'], 'Caio Alfa').json()['ativo'] is True
    tenant_csrf(caio)                                     # a tela sempre abre a sessão do Saldovera primeiro
    assert caio.get('/api/v4/companies').json()['companies'][0]['id'] == 'emp_alfa'
    assert caio.get('/api/v5/backup').status_code == 403
    assert caio.get('/_sv/api/equipe').status_code == 403
    assert caio.get('/_sv/api/plataforma').status_code == 403
    eu_caio = caio.get('/_sv/api/eu').json()
    assert post(caio, '/_sv/api/equipe/convites', {'email': 'x@alfa.com.br', 'papel': 'admin'}).status_code == 403
    caio_id = [u for u in adm_a.get('/_sv/api/equipe').json()['usuarios'] if u['email'] == 'caio@alfa.com.br'][0]['id']
    assert post(caio, f'/_sv/api/equipe/usuarios/{caio_id}', {'papel': 'admin'}).status_code == 403
    assert post(caio, '/_sv/api/plataforma/escritorios', {'nome': 'Meu'}).status_code == 403
    assert eu_caio['papel'] == 'usuario' and not eu_caio['superadmin']
    # admin de um escritório não mexe em gente de outro
    bia_id = [u for u in adm_b.get('/_sv/api/equipe').json()['usuarios']][0]['id']
    assert post(adm_a, f'/_sv/api/equipe/usuarios/{bia_id}', {'ativo': False}).status_code == 404
    assert post(adm_a, f'/_sv/api/equipe/usuarios/{bia_id}/redefinir').status_code == 404
    # sem CSRF do portal, mudança recusada mesmo logado
    assert adm_a.post('/_sv/api/equipe/convites', json={'email': 'y@alfa.com.br'}).status_code == 403
    # admin desativa o Caio: a sessão aberta cai na hora
    assert post(adm_a, f'/_sv/api/equipe/usuarios/{caio_id}', {'ativo': False}).status_code == 200
    assert caio.get('/api/v4/companies').status_code == 401
    # suspensão do escritório: derruba quem está dentro e impede novo login
    assert post(t, f'/_sv/api/plataforma/escritorios/{ea}/status', {'status': 'suspenso', 'motivo': 'teste'}).status_code == 200
    assert adm_a.get('/api/v4/companies').status_code == 401
    r = adm_a.post('/_sv/api/entrar', json={'email': 'ana@alfa.com.br', 'senha': SENHA})
    assert r.status_code == 403 and 'suspenso' in r.json()['detail']
    assert adm_b.get('/api/v4/companies').status_code == 200            # o outro escritório segue normal
    assert post(t, f'/_sv/api/plataforma/escritorios/{ea}/status', {'status': 'ativo'}).status_code == 200
    assert adm_a.post('/_sv/api/entrar', json={'email': 'ana@alfa.com.br', 'senha': SENHA}).status_code == 200
    tenant_csrf(adm_a)                                    # ambiente religado: a tela abre nova sessão do Saldovera
    assert [c['id'] for c in adm_a.get('/api/v4/companies').json()['companies']] == ['emp_alfa']      # dados preservados


def test_suporte_comeca_somente_leitura_e_fica_registrado(plat):
    t, seg, A = plat
    entrar_super(t, seg)
    eb, adm_b = montar_escritorio(t, 'Contábil Beta', 'bia@beta.com.br', '11444777000161', ('emp_beta', 'BETA SERVICOS LTDA'))
    assert post(t, f'/_sv/api/plataforma/escritorios/{eb}/acessar', {'motivo': 'x'}).status_code == 422       # motivo obrigatório
    assert post(t, f'/_sv/api/plataforma/escritorios/{eb}/acessar', {'motivo': 'Conferir importação do extrato'}).status_code == 200
    eu = t.get('/_sv/api/eu').json()
    assert eu['suporte'] and eu['ambiente']['nome'] == 'Contábil Beta' and not eu['escrita']
    pagina = t.get('/')
    assert pagina.status_code == 200 and '/_sv/static/barra.js' in pagina.text          # faixa do ambiente injetada
    tenant_csrf(t)
    assert t.get('/api/v4/companies').json()['companies'][0]['id'] == 'emp_beta'
    r = t.post('/api/v3/company', json={'company_id': 'x1', 'cnpj': '11222333000181', 'name': 'X'}, headers={'x-dmf-csrf': tenant_csrf(t)})
    assert r.status_code == 403 and 'somente leitura' in r.json()['detail']
    assert post(t, '/_sv/api/ambiente/escrita', {'habilitar': True, 'motivo': 'Corrigir cadastro a pedido'}).status_code == 200
    criar_empresa(t, 'x1', '11222333000181', 'EMPRESA SUPORTE LTDA')
    assert post(t, '/_sv/api/ambiente/sair').status_code == 200
    log = adm_b.get('/_sv/api/equipe').json()['suporte']
    acoes = [a['acao'] for a in log]
    assert {'suporte_entrou', 'suporte_escrita_habilitada', 'suporte_escrita', 'suporte_saiu'} <= set(acoes)
    pl = t.get('/_sv/api/plataforma').json()
    assert pl['auditoria']['integra'] and pl['auditoria']['registros'] > 5
    from plataforma import central
    with central.db() as con:
        with pytest.raises(sqlite3.DatabaseError):
            con.execute("UPDATE auditoria SET ator='outro' WHERE seq=1")
    with central.db() as con:
        with pytest.raises(sqlite3.DatabaseError):
            con.execute('DELETE FROM auditoria')
    # quem contorna o banco e muda uma linha quebra a corrente
    con = sqlite3.connect(central.config.central_db())
    con.execute('DROP TRIGGER auditoria_sem_alterar'); con.execute("UPDATE auditoria SET ator='forjado' WHERE seq=2"); con.commit(); con.close()
    with central.db() as con:
        assert central.verificar_auditoria(con)[0] is False


def test_backup_e_restauracao_de_um_escritorio_nao_afeta_outro(plat):
    t, seg, A = plat
    entrar_super(t, seg)
    ea, adm_a = montar_escritorio(t, 'Contábil Alfa', 'ana@alfa.com.br', '11222333000181', ('emp_alfa', 'ALFA COMERCIO LTDA'))
    eb, adm_b = montar_escritorio(t, 'Contábil Beta', 'bia@beta.com.br', '11444777000161', ('emp_beta', 'BETA SERVICOS LTDA'))
    bk = t.get(f'/_sv/api/plataforma/escritorios/{ea}/backup')
    assert bk.status_code == 200
    criar_empresa(adm_a, 'emp_alfa2', '11444777000161', 'ALFA DOIS LTDA')
    assert len(adm_a.get('/api/v4/companies').json()['companies']) == 2
    b_antes = adm_b.get('/api/v4/companies').json()
    from plataforma import escritorios as ESC
    beta_db = (ESC.pasta_dados(eb) / 'arquivos.db').read_bytes()
    r = t.post(f'/_sv/api/plataforma/escritorios/{ea}/restaurar', files={'file': ('a.zip', b'nao e zip')}, data={'confirmacao': ea},
               headers={'x-sv-csrf': csrf(t)})
    assert r.status_code == 422
    r = t.post(f'/_sv/api/plataforma/escritorios/{ea}/restaurar', files={'file': ('a.zip', bk.content)}, data={'confirmacao': 'errado'},
               headers={'x-sv-csrf': csrf(t)})
    assert r.status_code == 422
    r = t.post(f'/_sv/api/plataforma/escritorios/{ea}/restaurar', files={'file': ('a.zip', bk.content)}, data={'confirmacao': ea},
               headers={'x-sv-csrf': csrf(t)})
    assert r.status_code == 200 and r.json()['empresas'] == 1
    tenant_csrf(adm_a)
    assert [c['id'] for c in adm_a.get('/api/v4/companies').json()['companies']] == ['emp_alfa']
    assert adm_b.get('/api/v4/companies').json() == b_antes and (ESC.pasta_dados(eb) / 'arquivos.db').read_bytes() == beta_db
    assert list((ESC.pasta_dados(ea).parent).glob('dados_antes_*'))      # estado anterior guardado
    # backup adulterado é recusado
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(bk.content)) as z, zipfile.ZipFile(buf, 'w') as w:
        for i in z.infolist():
            w.writestr(i, z.read(i) if i.filename != 'arquivos.db' else z.read(i)[:-10] + b'0' * 10)
    r = t.post(f'/_sv/api/plataforma/escritorios/{ea}/restaurar', files={'file': ('a.zip', buf.getvalue())}, data={'confirmacao': ea},
               headers={'x-sv-csrf': csrf(t)})
    assert r.status_code == 422 and 'corrompido' in r.json()['detail']


def test_recuperacao_de_senha_e_troca(plat):
    t, seg, A = plat
    entrar_super(t, seg)
    ea, adm_a = montar_escritorio(t, 'Contábil Alfa', 'ana@alfa.com.br', '11222333000181', ('emp_alfa', 'ALFA COMERCIO LTDA'))
    anon = novo(t)
    r1 = anon.post('/_sv/api/recuperar', json={'email': 'ana@alfa.com.br'}).json()
    r2 = anon.post('/_sv/api/recuperar', json={'email': 'ninguem@x.com.br'}).json()
    assert r1 == r2                                                           # não revela quem tem conta
    r = anon.post('/_sv/api/recuperar', json={'email': 'francis02work@gmail.com'}).json()
    assert r['ok']
    from plataforma import central
    with central.db() as con:                                                 # acesso mestre não se redefine pela web
        assert not con.execute("SELECT 1 FROM tokens WHERE usuario_id='usuper' AND tipo='redefinir'").fetchone()
    ana_id = adm_a.get('/_sv/api/equipe').json()['usuarios'][0]['id']
    link = post(t, f'/_sv/api/plataforma/usuarios/{ana_id}/redefinir').json()['link']
    tok = link.split('#t=')[1]
    assert anon.post('/_sv/api/redefinir', json={'token': tok, 'senha': 'curta'}).status_code == 422
    assert anon.post('/_sv/api/redefinir', json={'token': tok, 'senha': 'Nova-Senha-Da-Ana-1'}).status_code == 200
    assert anon.post('/_sv/api/redefinir', json={'token': tok, 'senha': 'Outra-Senha-Ana-22'}).status_code == 400   # uso único
    assert adm_a.get('/api/v4/companies').status_code == 401                 # sessões antigas encerradas
    assert anon.post('/_sv/api/entrar', json={'email': 'ana@alfa.com.br', 'senha': SENHA}).status_code == 401
    assert anon.post('/_sv/api/entrar', json={'email': 'ana@alfa.com.br', 'senha': 'Nova-Senha-Da-Ana-1'}).status_code == 200
    assert post(anon, '/_sv/api/senha', {'atual': 'errada', 'nova': 'Mais-Uma-Senha-9'}).status_code == 403
    assert post(anon, '/_sv/api/senha', {'atual': 'Nova-Senha-Da-Ana-1', 'nova': 'Mais-Uma-Senha-9'}).status_code == 200
    # bloqueio por tentativas
    for _ in range(5):
        novo(t).post('/_sv/api/entrar', json={'email': 'ana@alfa.com.br', 'senha': 'errada-errada'})
    assert novo(t).post('/_sv/api/entrar', json={'email': 'ana@alfa.com.br', 'senha': 'Mais-Uma-Senha-9'}).status_code == 429


def test_ativacao_do_acesso_mestre_exige_aplicativo(plat, capsys):
    t, _, A = plat
    from plataforma import cli
    cli.superadmin('francis02work@gmail.com', 'Francis', mostrar=True)
    link = capsys.readouterr().out.strip().split()[-1]
    tok = link.split('#t=')[1]
    anon = novo(t)
    assert anon.post('/_sv/api/entrar', json={'email': 'francis02work@gmail.com', 'senha': SENHA}).status_code == 401   # senha antiga zerada
    v = anon.post('/_sv/api/ativar/ver', json={'token': tok}).json()
    assert v['qr'].startswith('<svg') and v['email'] == 'francis02work@gmail.com'
    assert anon.post('/_sv/api/ativar', json={'token': tok, 'senha': 'Mestre-Senha-Forte-1', 'codigo': '000000'}).status_code == 422
    codigo = pyotp.TOTP(v['segredo']).now()
    assert anon.post('/_sv/api/ativar', json={'token': tok, 'senha': 'Mestre-Senha-Forte-1', 'codigo': codigo}).status_code == 200
    assert anon.post('/_sv/api/ativar/ver', json={'token': tok}).status_code == 404          # link de uso único
    assert anon.post('/_sv/api/entrar', json={'email': 'francis02work@gmail.com', 'senha': 'Mestre-Senha-Forte-1'}).json()['proximo'] == '/_sv/dois-fatores'
    assert anon.post('/_sv/api/dois-fatores', json={'codigo': codigo}).status_code == 401    # mesmo código não vale duas vezes
    # alguém que se cadastra com o mesmo e-mail por convite não vira superadmin: o e-mail já existe
    from plataforma import central
    with central.db() as con:
        assert con.execute("SELECT COUNT(*) FROM usuarios WHERE email='francis02work@gmail.com'").fetchone()[0] == 1


def test_formulario_de_demonstracao(plat, monkeypatch):
    t, seg, A = plat
    site = TestClient(A.app, base_url=SITE, headers={'origin': SITE})
    ini = site.get('/api/demonstracao/inicio').json()
    dados = {'nome': 'Maria Souza', 'escritorio': 'Souza Contabilidade', 'email': 'maria@souza.com.br', 'whatsapp': '(71) 99999-0000',
             'mensagem': 'Quero ver a conciliação.', 'aceite': True, **ini}
    assert site.post('/api/demonstracao', json=dados).status_code == 400                     # enviado rápido demais (robô)
    velho = str(int(time.time()) - 10)
    ok = dict(dados, t=velho, a=A._assinar(velho))
    assert site.post('/api/demonstracao', json=dict(ok, site='http://spam')).status_code == 400   # campo invisível preenchido
    assert site.post('/api/demonstracao', json=dict(ok, a='forjado')).status_code == 400
    r = site.post('/api/demonstracao', json=dict(ok, email='x', whatsapp='12', aceite=False))
    assert r.status_code == 422 and set(r.json()['campos']) == {'email', 'whatsapp', 'aceite'}
    r = site.post('/api/demonstracao', json=ok)
    assert r.status_code == 200 and r.json()['protocolo']
    assert site.post('/api/demonstracao', json=ok, headers={'origin': 'https://ataque.com'}).status_code == 403
    # aparece no painel, com a situação do aviso por e-mail (sem SMTP: registrado como não configurado)
    entrar_super(t, seg)
    sol = t.get('/_sv/api/plataforma').json()['solicitacoes']
    assert sol[0]['email'] == 'maria@souza.com.br' and sol[0]['whatsapp'] == '71999990000' and sol[0]['notificacao'] == 'nao_configurado'
    # falha ao gravar não mostra sucesso
    from plataforma import central

    def quebra():
        raise sqlite3.OperationalError('disco cheio')
    monkeypatch.setattr(central, 'db', quebra)
    site2 = TestClient(A.app, base_url=SITE, headers={'origin': SITE}, raise_server_exceptions=False)
    assert site2.post('/api/demonstracao', json=dict(ok, email='outra@x.com.br')).status_code == 500
