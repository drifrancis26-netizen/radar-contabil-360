"""v3.0.88: conta de e-mail para convites informada na tela (antes só por variável de ambiente)."""
import json

import pytest

try:
    import conta_v320 as C
    import hub_api
except ImportError as e:                                   # ambiente sem FastAPI completo
    pytest.skip(str(e), allow_module_level=True)


@pytest.fixture
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(hub_api, 'STORE', tmp_path)
    for k in ('SMTP_HOST', 'SMTP_PORTA', 'SMTP_USUARIO', 'SMTP_SENHA', 'SMTP_REMETENTE'):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(C, '_transporte', None)
    return tmp_path


def test_grava_na_pasta_online_e_nao_devolve_senha(dados):
    assert C.email_situacao() == {'configurado': False}
    s = C.email_salvar({'host': 'smtp.gmail.com', 'porta': 587, 'usuario': 'escritorio@gmail.com', 'senha': 'abcd efgh ijkl mnop'})
    assert s['configurado'] and s['tem_senha'] and 'senha' not in s and s['remetente'] == 'escritorio@gmail.com'
    arq = dados / 'online' / 'email.json'
    assert json.loads(arq.read_text())['senha'] == 'abcdefghijklmnop'   # Gmail mostra a senha de app com espaços
    # senha em branco mantém a guardada
    C.email_salvar({'host': 'smtp.gmail.com', 'porta': 587, 'usuario': 'escritorio@gmail.com', 'senha': ''})
    assert C.smtp()['senha'] == 'abcdefghijklmnop'
    C.email_salvar({'apagar': True})
    assert not arq.exists() and C.smtp() is None


def test_recusa_dados_ruins_e_respeita_variaveis_do_servidor(dados, monkeypatch):
    for ruim in ({'host': 'nao é host', 'usuario': 'a@b.com', 'senha': 'x'}, {'host': 'smtp.x.com', 'porta': 8080, 'usuario': 'a@b.com', 'senha': 'x'},
                 {'host': 'smtp.x.com', 'usuario': 'a@b.com'}, {'host': 'smtp.x.com', 'usuario': 'sem-arroba', 'senha': 'x'}):
        with pytest.raises(ValueError):
            C.email_salvar(ruim)
    monkeypatch.setenv('SMTP_HOST', 'smtp.servidor.com'); monkeypatch.setenv('SMTP_USUARIO', 'srv@x.com')
    assert C.email_situacao()['origem'] == 'ambiente'
    with pytest.raises(ValueError):
        C.email_salvar({'host': 'smtp.gmail.com', 'usuario': 'a@gmail.com', 'senha': 'x'})


def test_envia_com_starttls_e_login(dados, monkeypatch):
    enviados = []

    class Falso:
        def __init__(self, host, porta, timeout=None): self.h = (host, porta)
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): enviados.append('tls')
        def login(self, u, s): enviados.append(('login', u, s))
        def send_message(self, m): enviados.append(('para', m['To'], m['From'], m['Subject']))
    monkeypatch.setattr(C.smtplib, 'SMTP', Falso)
    C.email_salvar({'host': 'smtp.gmail.com', 'porta': 587, 'usuario': 'escritorio@gmail.com', 'senha': 'abcdefghijklmnop'})
    ok, erro = C.enviar('colega@x.com', 'Convite', 'texto')
    assert ok and erro == ''
    assert enviados == ['tls', ('login', 'escritorio@gmail.com', 'abcdefghijklmnop'), ('para', 'colega@x.com', 'Saldovera <escritorio@gmail.com>', 'Convite')]


def test_senha_errada_vira_mensagem_util(dados, monkeypatch):
    class Recusa:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): pass
        def login(self, u, s): raise C.smtplib.SMTPAuthenticationError(535, b'bad')
    monkeypatch.setattr(C.smtplib, 'SMTP', Recusa)
    C.email_salvar({'host': 'smtp.gmail.com', 'usuario': 'e@gmail.com', 'senha': 'x' * 16})
    ok, erro = C.enviar('a@b.com', 's', 't')
    assert not ok and 'senha de app' in erro


def test_backup_manual_nao_leva_segredos(dados):
    import backup_v1
    import zipfile, io
    (dados / 'ia').mkdir(); (dados / 'ia' / 'chave').write_text('sk-ficticia-0000000000000000')
    C.email_salvar({'host': 'smtp.gmail.com', 'usuario': 'e@gmail.com', 'senha': 'x' * 16})
    with hub_api._db() as db:
        db.execute('SELECT 1')
    nomes = zipfile.ZipFile(io.BytesIO(backup_v1.create_backup())).namelist()
    assert 'ia/chave' not in nomes and not any(n.startswith('online/') for n in nomes)
