"""v3.0.126: sessão sobrevive ao reinício do servidor (atualização), sem guardar o cookie em claro."""
import sqlite3
import time

import pytest

import hub_api
import sessoes_v3126 as SS


@pytest.fixture()
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(hub_api, 'STORE', tmp_path)
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'arquivos.db')
    monkeypatch.setattr(SS, '_ttl', lambda: 3600.0)
    db = sqlite3.connect(str(tmp_path / 'arquivos.db'))
    import usuarios_v210 as SV
    SV._schema(db)
    db.execute("INSERT INTO usuarios_v210 (id,email,nome,senha,papel,ativo,criado_em) VALUES "
               "('u1','ana@exemplo.com','ANA','x','membro',1,'2026-11-12')")
    db.commit(); db.close()
    return tmp_path


def _sessao():
    return {'csrf': 'tok', 'updated': time.monotonic(), 'criada': time.monotonic(), 'totp_pendente': 'SEGREDO',
            'usuario': {'id': 'u1', 'email': 'ana@exemplo.com', 'nome': 'ANA', 'papel': 'membro', 'ativo': 1, 'trocar_senha': 0}}


def test_sessao_volta_depois_do_reinicio_sem_cookie_em_claro(base):
    antes = SS.Sessoes()
    antes['cookie-abc'] = _sessao()
    SS.esperar()
    disco = (base / 'arquivos.db').read_bytes()
    assert b'cookie-abc' not in disco and b'SEGREDO' not in disco
    depois = SS.Sessoes()                      # processo novo: memória vazia
    s = depois.get('cookie-abc')
    assert s and s['csrf'] == 'tok' and s['usuario']['nome'] == 'ANA' and 'totp_pendente' not in s
    assert abs(s['updated'] - time.monotonic()) < 5
    assert depois.get('outro-cookie') is None


def test_sair_apaga_e_inativo_ou_expirado_nao_volta(base, monkeypatch):
    a = SS.Sessoes()
    a['c1'] = _sessao(); a['c2'] = _sessao(); a['c3'] = _sessao()
    SS.esperar()
    a.pop('c1', None)
    SS.esperar()
    assert SS.Sessoes().get('c1') is None
    # usuário desligado depois do login
    db = sqlite3.connect(str(base / 'arquivos.db')); db.execute("UPDATE usuarios_v210 SET ativo=0"); db.commit(); db.close()
    assert SS.Sessoes().get('c2') is None
    SS.esperar()
    db = sqlite3.connect(str(base / 'arquivos.db')); db.execute("UPDATE usuarios_v210 SET ativo=1"); db.commit(); db.close()
    # inatividade acima do tempo da sessão
    monkeypatch.setattr(SS, '_ttl', lambda: 0.0)
    time.sleep(0.01)
    assert SS.Sessoes().get('c3') is None


def test_sessao_local_sem_usuario_tambem_volta(base):
    a = SS.Sessoes()
    a['loc'] = {'csrf': 'x', 'updated': time.monotonic()}
    SS.esperar()
    s = SS.Sessoes().get('loc')
    assert s and s['csrf'] == 'x' and 'usuario' not in s


def test_atualizacao_periodica_grava_ultima_atividade(base):
    a = SS.Sessoes()
    a['c'] = _sessao()
    dict.__getitem__(a, 'c')['updated'] = time.monotonic()
    SS.atualizar_todas(a)
    SS.esperar()
    db = sqlite3.connect(str(base / 'arquivos.db'))
    assert db.execute('SELECT count(*) FROM sessoes_v3126').fetchone()[0] == 1
    db.close()


def test_pedido_nao_espera_o_banco_travado(base):
    """Com outra transação segurando o banco (como o login gravando o acesso), criar a sessão não pode esperar."""
    db = sqlite3.connect(str(base / 'arquivos.db'), timeout=30)
    db.execute('BEGIN IMMEDIATE')
    db.execute("UPDATE usuarios_v210 SET nome='ANA' WHERE id='u1'")
    t = time.monotonic()
    a = SS.Sessoes()
    a['rapida'] = _sessao()
    a.pop('rapida', None)
    assert time.monotonic() - t < 0.5
    db.commit(); db.close()
    SS.esperar()
    assert SS.Sessoes().get('rapida') is None
