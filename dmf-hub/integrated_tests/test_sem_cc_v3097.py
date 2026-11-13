"""v3.0.97: contas de RESULTADO cadastradas na Domínio sem 'permite rateio de centro de custo' (ex.: criadas pelo TXT de
Contas novas) — a Domínio recusava o lote. Lista por empresa: só essas contas vão sem o setor."""
import sqlite3

import pytest

try:
    import notas_mv_v353 as MV
except ImportError as e:
    pytest.skip(str(e), allow_module_level=True)

PLANO = {'1196': {'class_code': '4.1.1.01.01.025'}, '1099': {'class_code': '4.2.1.01.02.005'}, '1197': {'class_code': '2.1.1.03.03.042'}}


def _ls():
    return [{'conta': '1196', 'cc': '50'}, {'conta': '1099', 'cc': '70'}, {'conta': '1197', 'cc': '50'}]


def test_so_as_contas_da_lista_perdem_o_setor():
    ls = _ls()
    assert MV.tirar_cc_patrimonial(ls, PLANO, 'resultado', {'1196'}) == 2
    assert [l['cc'] for l in ls] == ['', '70', '']          # 1196 (lista) e 1197 (passivo) sem; 1099 mantém


def test_sem_lista_continua_como_antes():
    ls = _ls()
    MV.tirar_cc_patrimonial(ls, PLANO, 'resultado')
    assert [l['cc'] for l in ls] == ['50', '70', '']


def test_lista_gravada_por_empresa():
    db = sqlite3.connect(':memory:')
    assert MV.contas_sem_cc(db, 'a') == set()
    assert MV.contas_sem_cc(db, 'a', '1196, 1201;1231 1232') == {'1196', '1201', '1231', '1232'}
    assert MV.contas_sem_cc(db, 'a') == {'1196', '1201', '1231', '1232'} and MV.contas_sem_cc(db, 'b') == set()
    assert MV.contas_sem_cc(db, 'a', '') == set()                 # apagar a lista
