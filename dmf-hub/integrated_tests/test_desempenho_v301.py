"""v3.0.1: Radar lento (20 s). A leitura do Comparativo fica guardada ao lado do PDF e a hierarquia de contas é
calculada sem comparar todas com todas."""
import os
import time
from decimal import Decimal

import hierarquia
import radar_v2 as R


def test_com_filhas_igual_ao_metodo_antigo():
    clss = ['1', '1.1', '1.1.1', '1.1.1.01', '1.1.2', '2', '2.1', '2.1.1', '3.01', '10', '10.1']
    antigo = {c for c in clss if any(o != c and o.startswith(c + '.') for o in clss)}
    assert hierarquia.com_filhas(clss) >= antigo
    assert {c for c in clss if c in hierarquia.com_filhas(clss)} == antigo
    assert '1' not in hierarquia.com_filhas(['10', '10.1'])          # 10 não é filha de 1
    assert hierarquia.com_filhas(clss, 2) & set(clss) == {'1', '2', '10'}


def test_com_filhas_rapido():
    clss = [f'{a}.{b}.{c}.{d:03d}' for a in range(1, 6) for b in range(1, 6) for c in range(1, 6) for d in range(40)]
    t = time.time()
    hierarquia.com_filhas(clss)
    assert time.time() - t < 0.5


class _P:
    def __init__(self, entries):
        self.entries = entries


def test_leitura_guardada_do_comparativo(tmp_path, monkeypatch):
    pdf = tmp_path / 'abc.pdf'
    pdf.write_bytes(b'%PDF-1.4 falso')
    entradas = [{'codigo': '101', 'competencia': '2026-01', 'valor': Decimal('1234.56'), 'natureza': 'D'},
                {'codigo': '202', 'competencia': '2026-02', 'valor': Decimal('-0.01'), 'natureza': 'C'}]
    R.guardar_leitura(pdf, _P(entradas))
    os.utime(pdf, (time.time() - 10, time.time() - 10))     # PDF mais antigo que a leitura guardada
    import dominio_pdf
    monkeypatch.setattr(dominio_pdf, 'parse_dominio_pdf', lambda *a, **k: (_ for _ in ()).throw(AssertionError('releu')))
    R._parse_cmp.cache_clear()
    lido = R._parse_cmp(str(pdf), pdf.stat().st_mtime)
    assert lido.entries == entradas and isinstance(lido.entries[0]['valor'], Decimal)


def test_leitura_corrompida_rele_o_pdf(tmp_path, monkeypatch):
    pdf = tmp_path / 'abc.pdf'
    pdf.write_bytes(b'%PDF-1.4 falso')
    (tmp_path / 'abc.leitura-v1.json').write_text('{quebrado', encoding='utf-8')
    import dominio_pdf
    monkeypatch.setattr(dominio_pdf, 'parse_dominio_pdf', lambda *a, **k: _P([{'codigo': '1', 'valor': Decimal('2')}]))
    R._parse_cmp.cache_clear()
    assert R._parse_cmp(str(pdf), pdf.stat().st_mtime).entries[0]['valor'] == Decimal('2')
    R._parse_cmp.cache_clear()


def test_aquecer_le_comparativos_antigos(tmp_path, monkeypatch):
    import hub_api, dominio_pdf
    monkeypatch.setattr(hub_api, 'STORE', tmp_path)
    (tmp_path / 'movement_files' / 'c1').mkdir(parents=True)
    (tmp_path / 'movement_files' / 'c1' / 'h.pdf').write_bytes(b'%PDF')
    monkeypatch.setattr(dominio_pdf, 'parse_dominio_pdf', lambda *a, **k: _P([{'codigo': '1', 'valor': Decimal('3')}]))
    R._parse_cmp.cache_clear()
    R.aquecer()
    assert (tmp_path / 'movement_files' / 'c1' / 'h.leitura-v1.json').exists()
    R._parse_cmp.cache_clear()
