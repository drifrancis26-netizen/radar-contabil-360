"""v3.0.48: natureza do Diário na linha e folha paga antes do lançamento do financeiro no mesmo mês."""
import classifier_v109 as C
from reconciliation_proximos_v332 import sugerir


def test_natureza_vem_do_diario():
    fin = [{'data': '2026-02-05', 'valor': '-4150,27', 'descricao': 'WESLEY', 'favorecido': 'WESLEY', 'documento': '650253-1',
            'complemento': 'RESCISÃO', 'competencia': '01/2026'}]
    s = C.classificar([{'data': '2026-02-05', 'valor': '-4150,27', 'descricao': 'FOL PAGTO'}], '889', {0: [0]}, fin, {}, (), None, None)[0]
    assert s['natureza'] == 'RESCISÃO' and s['fin_description'] == 'RESCISÃO'


def _par(dbanco, dfin, valor):
    b = [{'row': 0, 'date': dbanco, 'amount': valor, 'description': 'FOL PAGTO'}]
    f = [{'row': 0, 'date': dfin, 'amount': valor, 'description': 'FOLHA'}]
    return sugerir(b, f, [{'descricao': 'FOL PAGTO'}], [{'descricao': 'FOLHA'}])


def test_mesmo_mes_valor_alto_ate_15_dias():
    assert [x['tipo'] for x in _par('2026-02-20', '2026-02-28', '-30655.18')] == ['DATA_PROXIMA']


def test_valor_baixo_ou_outro_mes_nao_casa_longe():
    assert not [x for x in _par('2026-02-20', '2026-02-28', '-300.00') if x['tipo'] == 'DATA_PROXIMA']
    assert not [x for x in _par('2026-01-25', '2026-02-05', '-30655.18') if x['tipo'] == 'DATA_PROXIMA']
