"""v3.0.180 — com vários pacotes na pasta, o vigia instala só o de versão mais alta."""
import zipfile

import vigia_saldovera as V


def _zip(p, versao):
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr(f'Saldovera_v{versao}/server.py', '')
        z.writestr(f'Saldovera_v{versao}/ATUALIZACAO_v{versao.replace(".", "_")}_LEIA_PRIMEIRO.txt', 'x')
    return p


def test_fica_so_a_maior_versao(tmp_path, monkeypatch):
    ap = tmp_path / 'aplicados'; ap.mkdir()
    monkeypatch.setattr(V, 'APLICADOS', ap)
    monkeypatch.setattr(V, 'log', lambda *a, **k: None)
    a = _zip(tmp_path / 'Saldovera_v3.0.177.zip', '3.0.177')
    b = _zip(tmp_path / 'Saldovera_v3.0.179.zip', '3.0.179')
    c = _zip(tmp_path / 'Saldovera_v3.0.178.zip', '3.0.178')
    (tmp_path / 'copiando.zip').write_bytes(b'PK\x03\x04incompleto')
    r = V.so_a_mais_nova([a, b, c, tmp_path / 'copiando.zip'])
    assert r == [b] and b.exists() and not a.exists() and not c.exists()
    assert sorted(p.name.split('_', 3)[-1] for p in ap.iterdir()) == ['Saldovera_v3.0.177.zip', 'Saldovera_v3.0.178.zip']
    assert (tmp_path / 'copiando.zip').exists()
    assert V.so_a_mais_nova([b]) == [b]
