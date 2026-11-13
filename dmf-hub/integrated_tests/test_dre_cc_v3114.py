"""v3.0.114: DRE por centro de custo (lançamentos do leiaute 11758) e exclusão do Razão por arquivo — dados fictícios."""
from decimal import Decimal

import pytest

pytest.importorskip('fastapi')
import dre_cc_v3114 as DCC  # noqa: E402

TXT = ('30/09/2026;510;;1000,00;;FOLHA 09/2026 SALARIOS - CC 31 DIRETORIA;1;;31;\r\n'
       '30/09/2026;510;;400,00;;FOLHA 09/2026 SALARIOS - CC 11 FARMACIA GERAL;;;11;\r\n'
       '30/09/2026;;119;1400,00;;FOLHA 09/2026 LIQUIDO A PAGAR;;;;\r\n'
       '02/09/2026;529;504;16,50;;TAR PIX;1;;19;\r\n').encode('cp1252')


def test_le_lotes_e_cc():
    r = DCC.ler(TXT)
    assert r['lotes'] == 2 and r['inicio'] == '2026-09-02' and r['fim'] == '2026-09-30'
    assert ['2026-09-30', '510', 'D', '1000.00', '31', 'FOLHA 09/2026 SALARIOS - CC 31 DIRETORIA'] in r['linhas']
    assert ['2026-09-02', '504', 'C', '16.50', '', 'TAR PIX'] in r['linhas']


def test_recusa_lote_que_nao_fecha():
    ruim = TXT.replace(b'1400,00', b'1399,00')
    with pytest.raises(ValueError, match='não fecha'):
        DCC.ler(ruim)


def test_registro_do_cc_soma_sinteticas(monkeypatch):
    plano = {'510': {'cls': '4.3.1.01.01.001', 'desc': 'SALÁRIOS', 'a': True}, '119': {'cls': '2.1.1.03.08.001', 'desc': 'SALÁRIOS A PAGAR', 'a': True},
             '529': {'cls': '4.5.1.01.01.001', 'desc': 'TARIFAS', 'a': True}, '504': {'cls': '1.1.1.02.01.001', 'desc': 'ITAÚ', 'a': True},
             '431': {'cls': '4.3', 'desc': 'DESPESAS COM PESSOAL', 'a': False}, '215': {'cls': '4', 'desc': 'CUSTOS E DESPESAS', 'a': False}}
    linhas = DCC.ler(TXT)['linhas']
    monkeypatch.setattr(DCC, '_plano', lambda db, cid, v: plano)
    monkeypatch.setattr(DCC, '_linhas_periodo', lambda db, cid, a, b: [l for l in linhas if a <= l[0] <= b])
    base = {'start': '01/09/2026', 'end': '30/09/2026', '_data': {'metadata': {'source_system': 'DOMINIO'}, 'rows': []}}
    mov, _, _ = DCC.movimento_por_cc(None, 'c', 'v', base)
    assert mov['31']['510'] == [Decimal('1000.00'), 0] and mov['11']['510'][0] == Decimal('400.00') and mov['19']['529'][0] == Decimal('16.50')
    reg = DCC.registro(None, 'c', 'v', base, '31')
    por = {r['classificacao']: r for r in reg['rows']}
    assert por['4.3.1.01.01.001']['analitica'] == 'SIM' and por['4']['debito'] == '1000.00' and por['4.3']['codigo'] == '431'
    assert '2.1.1.03.08.001' not in por                 # só resultado entra na DRE do CC


def test_rotas_de_exclusao_do_razao():
    from pathlib import Path
    f = (Path(DCC.__file__).parent / 'razao_v14.py').read_text(encoding='utf-8')
    assert "@router.delete('/company/{company_id}/razao-arquivos/{sha}')" in f and "@router.delete('/company/{company_id}/razao-arquivos')" in f
