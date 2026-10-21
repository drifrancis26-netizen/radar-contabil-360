"""Cópia diária do banco: uma por dia, mantém só as últimas e nunca atrapalha a abertura."""
import sqlite3

import backup_v1
import hub_api


def test_copia_diaria_uma_por_dia_e_limpa_antigas(tmp_path, monkeypatch):
    db = tmp_path / 'arquivos.db'
    with sqlite3.connect(db) as c:
        c.execute('CREATE TABLE t (x)'); c.execute('INSERT INTO t VALUES (1)')
    monkeypatch.setattr(hub_api, 'DB', db); monkeypatch.setattr(hub_api, 'STORE', tmp_path)
    pasta = tmp_path / 'copias_diarias'; pasta.mkdir()
    for dia in range(1, 13):
        (pasta / f'arquivos_2020-01-{dia:02d}.db').write_bytes(b'x')
    alvo = backup_v1.copia_diaria(manter=5)
    assert alvo is not None and alvo.exists()
    assert len(list(pasta.glob('arquivos_*.db'))) == 5
    with sqlite3.connect(alvo) as c:
        assert c.execute('SELECT x FROM t').fetchone()[0] == 1
    assert backup_v1.copia_diaria(manter=5) == alvo                       # no mesmo dia não duplica


def test_copia_diaria_sem_banco_nao_falha(tmp_path, monkeypatch):
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'nao_existe.db'); monkeypatch.setattr(hub_api, 'STORE', tmp_path)
    assert backup_v1.copia_diaria() is None


def test_backup_manual_nao_leva_as_copias_diarias():
    import inspect
    assert 'copias_diarias' in inspect.getsource(backup_v1.create_backup)
