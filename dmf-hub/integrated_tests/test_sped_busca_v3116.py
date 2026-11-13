"""v3.0.116: busca de notas em todos os SPEDs importados (valor, número, participante, CNPJ) — SPED fictício."""
import contextlib
import sqlite3

import pytest

pytest.importorskip('fastapi')
import sped_provisao_v327 as S  # noqa: E402
from pathlib import Path  # noqa: E402

# reaproveita o SPED fictício do teste da v3.0.27 sem importar aquele módulo (ele depende do cliente de teste do FastAPI)
_fonte = (Path(__file__).parent / 'test_sped_provisao_v327.py').read_text(encoding='utf-8')
_ini = _fonte.index("CNPJ = '"); _fim = _fonte.index('\ndef test_')
_ns = {}
exec(_fonte[_ini:_fim], _ns)
sped = _ns['sped']


def test_valor_da_busca():
    assert S._valor_busca('1.882,70') == (S.Decimal('1882.70'), False)
    assert S._valor_busca('R$ 300,00') == (S.Decimal('300.00'), False)
    assert S._valor_busca('1882.7') == (S.Decimal('1882.7'), False)
    assert S._valor_busca('300') == (S.Decimal('300'), True)
    assert S._valor_busca('1.882') == (S.Decimal('1882'), True)
    assert S._valor_busca('FORNECEDOR')[0] is None


@pytest.fixture
def busca(monkeypatch):
    con = sqlite3.connect(':memory:')
    S._tabelas(con)
    lido = S.ler(sped())
    con.execute('INSERT INTO sped_prov_arquivos_v327 VALUES (?,?,?,?,?,?,?,?)', ('c', lido['hash'], 'dez.txt', lido['inicio'], lido['fim'], 3, '0', 'x'))

    @contextlib.contextmanager
    def _db():
        yield con
    monkeypatch.setattr(S, '_contexto', lambda req, cid, gravar=False: ('c', _db, None))
    monkeypatch.setattr(S, '_carregar', lambda cid, sha: lido)
    S._IDX.clear()
    return lambda q: S.rota_busca('c', None, q)


def test_busca_em_todos_os_speds(busca):
    r = busca('300,00')
    assert r['total'] == 1 and r['resultados'][0]['numero'] == '101' and r['resultados'][0]['motivo'] == 'valor da nota'
    r = busca('250,00')                                                  # valor de um CFOP dentro da nota
    assert r['resultados'][0]['numero'] == '101' and r['resultados'][0]['cfop'] == '1556' and 'CFOP' in r['resultados'][0]['motivo']
    assert busca('40')['resultados'][0]['numero'] == '55'               # inteiro: 40 acha 40,00
    assert busca('transportes')['resultados'][0]['participante'] == 'TRANSPORTES DOIS'
    assert busca('99888777')['resultados'][0]['motivo'] == 'CNPJ'
    assert busca('999,99')['total'] == 0 and busca('x')['total'] == 0
