"""v3.0.45: arquivo de janeiro que avança alguns dias em fevereiro não aparece em fevereiro."""
from contas_v195 import mes_principal, _do_mes


def test_mes_principal():
    assert mes_principal('2026-01-02', '2026-02-13') == '2026-01'
    assert mes_principal('2026-01-12', '2026-02-02') == '2026-01'
    assert mes_principal('2026-02-02', '2026-02-27') == '2026-02'
    assert mes_principal('2026-01-25', '2026-02-20') == '2026-02'


def test_do_mes_nao_traz_janeiro_em_fevereiro():
    jan = {'id': 'j', 'inicio': '2026-01-12', 'fim': '2026-02-02', 'importado': '2026-11-04'}
    fev = {'id': 'f', 'inicio': '2026-02-02', 'fim': '2026-02-27', 'importado': '2026-11-03'}
    assert _do_mes([jan], '2026-02') is None
    assert _do_mes([jan, fev], '2026-02')['id'] == 'f' and _do_mes([jan, fev], '2026-01')['id'] == 'j'
