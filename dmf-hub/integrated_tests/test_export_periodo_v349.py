"""v3.0.49: arquivo da Domínio só do período e sem repetir o que já foi exportado (mesmo vindo de outro extrato)."""
import sqlite3
from hub_motor_v109 import _chave_exp, _ja_exportados, _periodo_export, _schema_exportados


def _out(itens, code='550'):
    return {'bank_code': code, 'items': [dict(bank_row=i, **x) for i, x in enumerate(itens)]}


ITENS = [{'date': '2026-02-03', 'amount': '-10.00', 'description': 'TARIFA'}, {'date': '2026-02-03', 'amount': '-10.00', 'description': 'TARIFA'},
         {'date': '2026-02-20', 'amount': '-50.00', 'description': 'PIX'}, {'date': '2026-03-02', 'amount': '-7.00', 'description': 'IOF'}]


def test_periodo_padrao_e_o_mes_com_mais_lancamentos():
    assert _periodo_export(_out(ITENS), '', '') == ('2026-02-01', '2026-02-28')
    assert _periodo_export(_out(ITENS), '2026-03-01', '2026-03-31') == ('2026-03-01', '2026-03-31')


def test_mesmo_movimento_em_outro_extrato_tem_a_mesma_chave():
    a = _out(ITENS); b = _out([{'date': '2026-01-30', 'amount': '5.00', 'description': 'X'}] + ITENS)   # extrato maior
    ka = [_chave_exp(a, s) for s in a['items']]; kb = [_chave_exp(b, s) for s in b['items'][1:]]
    assert ka == kb and ka[0] != ka[1]        # duas tarifas iguais no mesmo dia: chaves diferentes
    assert _chave_exp(_out(ITENS, '889'), _out(ITENS, '889')['items'][0]) != ka[0]     # outra conta


def test_ja_exportados():
    db = sqlite3.connect(':memory:'); _schema_exportados(db)
    a = _out(ITENS)
    db.execute('INSERT INTO motor_exportados_v349 VALUES (?,?,?,?,?)', ('c', _chave_exp(a, a['items'][2]), 'u1', '2026-02-20', '2026-11-06T10:00'))
    b = _out(ITENS)
    assert list(_ja_exportados(db, 'c', b, b['items']).values()) == ['2026-11-06T10:00']
