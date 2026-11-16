"""v3.0.146: sem filtro, a quebra por centro de custo das contas de resultado vem do Razão por CC (antes: tudo "sem CC")."""
import sqlite3
from decimal import Decimal
import controladoria_balancete_v372 as CB


def test_quebra_cc_sem_filtro(monkeypatch):
    import dre_cc_v3114 as DCC
    monkeypatch.setattr(DCC, '_linhas_periodo', lambda db, cid, i, f: [
        ['2026-08-05', '478', 'D', '100.00', '70', 'h'], ['2026-08-06', '478', 'D', '50.00', '', 'h2'],
        ['2026-08-07', '999', 'D', '10.00', '70', 'fora']])
    linhas = [{'conta': '478', 'classe': '4.1.01', 'analitica': True, 'debito': Decimal('200'), 'credito': Decimal('0')},
              {'conta': '10', 'classe': '1.1.01', 'analitica': True, 'debito': Decimal('5'), 'credito': Decimal('0')}]
    q = CB.quebra_cc(sqlite3.connect(':memory:'), 'c', {'inicio': '2026-08-01', 'fim': '2026-08-31'}, linhas)
    assert q == {'478': {'70': Decimal('100.00'), CB.SEM_CC: Decimal('100.00')}}
    assert linhas[0]['debito'] == Decimal('200')   # não altera o saldo


def test_chave_nao_depende_das_casas_decimais():
    import dre_cc_v3114 as DCC
    a = DCC.chaves([['2026-08-30', '1131', 'D', '10000.0', '', 'NFS-e 2']])[0][0]
    b = DCC.chaves([['2026-08-30', '1131', 'D', '10000.00', '', 'NFS-e 2']])[0][0]
    assert a == b
