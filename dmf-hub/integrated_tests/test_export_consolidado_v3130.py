"""v3.0.130: um arquivo com todas as contas bancárias do período (escolha dos pares extrato + financeiro)."""
import contas_v195
import export_consolidado_v3130 as X


def test_meses_do_periodo():
    assert X.meses('2026-06-01', '2026-09-30') == ['2026-06', '2026-07', '2026-08', '2026-09']
    assert X.meses('2025-12-15', '2026-01-10') == ['2025-12', '2026-01']


def test_pares_por_conta_e_mes_e_o_que_fica_de_fora(monkeypatch):
    it = lambda i, ini, fim, imp='2026-10-01': {'id': i, 'inicio': ini, 'fim': fim, 'importado': imp}
    fontes = {
        'santander': {'extratos': [it('e6', '2026-06-01', '2026-06-30'), it('e7', '2026-07-01', '2026-07-31'),
                                   it('e7b', '2026-07-01', '2026-07-31', '2026-10-05')],
                      'financeiros': [it('f6', '2026-06-01', '2026-06-30'), it('f7', '2026-07-01', '2026-07-31')], 'virtuais': []},
        'sicoob': {'extratos': [it('s6', '2026-06-01', '2026-06-30')], 'financeiros': [], 'virtuais': []},
        'caixa': {'extratos': [], 'financeiros': [it('fv', '2026-06-01', '2026-06-30')],
                  'virtuais': [dict(it('v6', '2026-06-01', '2026-06-30'), financeiro='fv')]},
    }
    monkeypatch.setattr(contas_v195, '_fontes', lambda db, cid: fontes)
    usar, fora = X.pares(None, 'c1', '2026-06-01', '2026-07-31')
    assert ('santander', '2026-06', 'e6', 'f6') in usar
    assert ('santander', '2026-07', 'e7b', 'f7') in usar                 # o extrato mais recente do mês
    assert ('caixa', '2026-06', 'v6', 'fv') in usar                      # modo só financeiro
    assert ('sicoob', '2026-06', 'falta o financeiro') in fora
