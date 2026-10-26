"""v3.0.1: o backup (e o backup automático antes de excluir uma empresa) não leva a pasta do acesso online (com a
credencial do túnel), nem backups de exclusões anteriores, nem as cópias diárias."""
import io
import zipfile


def test_backup_sem_credencial_do_tunel_e_sem_exclusoes(tmp_path, monkeypatch):
    import hub_api
    from backup_v1 import create_backup
    monkeypatch.setattr(hub_api, 'STORE', tmp_path); monkeypatch.setattr(hub_api, 'DB', tmp_path / 'arquivos.db')
    with hub_api._db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS t (x)')
    for rel in ('online/tunel.json', 'online/cloudflared.exe', 'exclusoes/a_1/backup_antes_de_excluir.zip',
                'copias_diarias/arquivos_2026-10-26.db', 'uploads/empresa/extrato.pdf'):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True); (tmp_path / rel).write_bytes(b'x')
    nomes = zipfile.ZipFile(io.BytesIO(create_backup())).namelist()
    assert 'uploads/empresa/extrato.pdf' in nomes and 'arquivos.db' in nomes
    assert not [n for n in nomes if n.startswith(('online/', 'exclusoes/', 'copias_diarias/'))]
