"""v3.0.87 — backup completo: banco + originais num zip conferido, retenção, segunda cópia, segredos fora,
restauração pelo backup_v1. Dados sintéticos."""
import json
import os
import sqlite3
import time
import zipfile
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import backup_completo as B


def _dados(tmp: Path) -> Path:
    d = tmp / 'dados'
    (d / 'uploads' / 'company_1').mkdir(parents=True)
    (d / 'online').mkdir(); (d / 'ia').mkdir(); (d / 'copias_diarias').mkdir()
    with closing(sqlite3.connect(d / 'arquivos.db')) as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('CREATE TABLE companies(company_id TEXT, name TEXT)')
        c.execute("INSERT INTO companies VALUES ('c1','EMPRESA FICTICIA LTDA')"); c.commit()
    (d / 'uploads' / 'company_1' / 'extrato.bin').write_bytes(b'OFXHEADER:100 extrato ficticio')
    (d / 'online' / 'tunel.json').write_text('{"segredo":"x"}')          # credencial do túnel: nunca no backup
    (d / 'ia' / 'chave').write_text('sk-ficticia')                       # chave da IA: nunca no backup
    (d / 'ia' / 'config.json').write_text('{"provedor":"desligada"}')
    velho = d / 'copias_diarias' / 'arquivos_2026-10-23.tmp'; velho.write_bytes(b'x')
    os.utime(velho, (time.time() - 3 * 86400,) * 2)
    return d


def test_backup_completo_conferido_sem_segredos_e_restauravel(tmp_path):
    d = _dados(tmp_path); dest = tmp_path / 'backups'
    r = B.fazer(d, dest, datetime(2026, 11, 11, 21, 30))
    z = zipfile.ZipFile(r['arquivo'])
    nomes = set(z.namelist())
    assert {'arquivos.db', 'uploads/company_1/extrato.bin', 'ia/config.json', 'manifest.json'} <= nomes
    assert not any(n.startswith('online/') for n in nomes) and 'ia/chave' not in nomes
    assert r['empresas'] == 1 and r['tipo'] == 'diario'
    assert not (d / 'copias_diarias' / 'arquivos_2026-10-23.tmp').exists()      # resto de cópia interrompida
    assert (dest / 'DESTINOS.txt').exists()                                      # modelo para a segunda cópia
    # restaura com o restaurador que já existia (mesmo formato)
    import backup_v1
    alvo = tmp_path / 'restaurado'
    backup_v1.restore(r['arquivo'], alvo)
    with closing(sqlite3.connect(alvo / 'arquivos.db')) as c:
        assert c.execute('SELECT name FROM companies').fetchone()[0] == 'EMPRESA FICTICIA LTDA'
    assert (alvo / 'uploads' / 'company_1' / 'extrato.bin').read_bytes() == b'OFXHEADER:100 extrato ficticio'


def test_zip_adulterado_e_recusado(tmp_path):
    d = _dados(tmp_path); dest = tmp_path / 'backups'
    r = B.fazer(d, dest, datetime(2026, 11, 11, 21, 30))
    ruim = tmp_path / 'ruim.zip'
    with zipfile.ZipFile(r['arquivo']) as a, zipfile.ZipFile(ruim, 'w') as b:
        for n in a.namelist():
            b.writestr(n, b'adulterado' if n.endswith('extrato.bin') else a.read(n))
    with pytest.raises(ValueError):
        B.conferir(ruim)


def test_retencao_e_segunda_copia(tmp_path):
    d = _dados(tmp_path); dest = tmp_path / 'backups'; extra = tmp_path / 'pendrive'
    dest.mkdir(); (dest / 'DESTINOS.txt').write_text(f'# comentário\n{extra}\n', encoding='utf-8')
    dia = datetime(2026, 11, 2, 22, 0)                        # segunda-feira
    for k in range(20):                                  # 2 a 21/11: domingos 8 e 15
        r = B.fazer(d, dest, dia + timedelta(days=k))
    assert r['extras'] and r['extras'][0]['ok']
    tipos = [p.name.rsplit('_', 1)[1] for p in dest.glob('saldovera_*.zip')]
    assert tipos.count('diario.zip') == B.MANTER['diario']
    assert tipos.count('semanal.zip') == 2                    # dois domingos no intervalo
    assert len(list(extra.glob('saldovera_*.zip'))) == B.MANTER_EXTRA


def test_agenda_so_a_noite_com_sistema_parado(tmp_path):
    dest = tmp_path / 'b'
    noite, tarde = datetime(2026, 11, 11, 22, 0), datetime(2026, 11, 11, 15, 0)
    assert B._deve_rodar(dest, 900, noite)                    # nunca teve backup e está parado
    assert not B._deve_rodar(dest, 30, noite)                 # alguém usando
    dest.mkdir(); z = dest / 'saldovera_2026-11-11_0100_diario.zip'; z.write_bytes(b'x')
    os.utime(z, (noite.replace(hour=1).timestamp(),) * 2)
    assert not B._deve_rodar(dest, 900, noite)                # já fez hoje
    os.utime(z, ((tarde - timedelta(days=3)).timestamp(),) * 2)
    assert B._deve_rodar(dest, 900, tarde)                    # atrasado (> 36 h): roda na primeira pausa


def test_pasta_de_backups_fora_da_versao():
    assert B.pasta_backups(Path('C:/SALDOVERA/Saldovera_ATUAL/Saldovera_v3.0.72.6')).as_posix() == 'C:/SALDOVERA/backups'
    assert B.pasta_backups(Path('/opt/saldovera')).as_posix() == '/opt/backups'


def test_situacao_para_o_administrador(tmp_path, monkeypatch):
    try:
        import usuarios_v210 as U
        import server
    except ImportError as e:                                  # ambiente sem FastAPI completo
        pytest.skip(str(e))
    d = _dados(tmp_path); raiz = tmp_path / 'SALDOVERA' / 'Saldovera_ATUAL'; raiz.mkdir(parents=True)
    monkeypatch.setattr(B, 'pasta_dados', lambda: d)
    monkeypatch.setattr(server, 'ROOT', raiz)
    chamadas = []
    monkeypatch.setattr(U, 'exige', lambda req, admin=False: chamadas.append(admin) or {'papel': 'admin'})
    s = U.backup_situacao(None)
    assert s['ultimo'] is None and s['copias'] == [] and chamadas == [True]
    U.backup_agora(None)
    assert (raiz / 'atualizacao' / 'backup_agora.txt').exists()
    r = B.fazer(d, B.pasta_backups(raiz)); B.registrar(d, {'ok': True, **r})
    s = U.backup_situacao(None)
    assert s['ultimo']['ok'] and s['ultimo']['empresas'] == 1 and len(s['copias']) == 1 and s['pedido_pendente']
    assert all(c is True for c in chamadas)                      # sempre exige administrador


def test_tela_mostra_o_cartao_so_para_admin():
    from pathlib import Path
    h = (Path(__file__).resolve().parents[1] / 'usuarios.html').read_text(encoding='utf-8')
    assert 'id="cardBackup" hidden' in h and "api('/api/v21/backup')" in h
