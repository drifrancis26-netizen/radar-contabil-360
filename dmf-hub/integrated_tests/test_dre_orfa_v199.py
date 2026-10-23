"""v1.9.9 — DRE com analítica fora da hierarquia do plano (caso SC AGRO: 3.1.7.01.002 sem 3.1.7 e 3.1.7.01, impressa
sob 3.1.6): o grupo sintético sem filhas pela classificação não pode ser contado como analítica."""
import demonstrativos_v1 as DM


def _r(cod, cls, desc, d, c, an):
    return {'codigo': cod, 'classificacao': cls, 'descricao': desc, 'debito': d, 'credito': c, 'analitica': an}


def test_analitica_orfa_nao_duplica_o_grupo():
    rows = [_r('1', '3', 'RECEITAS', '0', '1150', 'NAO'), _r('2', '3.1', 'RECEITAS OPERACIONAIS', '0', '1150', 'NAO'),
            _r('3', '3.1.1', 'VENDAS', '0', '1000', 'NAO'), _r('4', '3.1.1.01.001', 'VENDA DE MERCADORIAS', '0', '1000', 'SIM'),
            _r('5', '3.1.6', 'OUTRAS RECEITAS NAO OPERACIONAIS', '0', '150', 'NAO'), _r('2620', '3.1.7.01.002', 'REEMBOLSO', '0', '150', 'SIM'),
            _r('6', '4', 'CUSTOS E DESPESAS', '400', '0', 'NAO'), _r('7', '4.1', 'DESPESAS', '400', '0', 'NAO'),
            _r('8', '4.1.1.01.001', 'ALUGUEL', '400', '0', 'SIM')]
    m = DM.montar({'rows': rows}, {})
    assert m['check']['ok'] and m['check']['by_accounts'] == 750
    assert any('3.1.7.01.002' in a and 'fora da hierarquia' in a for a in m['warnings'])
