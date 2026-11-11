"""v3.0.72.1 — Contas a pagar (Tortarelli) não desmembra a saída do banco: cruzamento 1 para 1, sem herdar pessoas de
grupos N:M; lote só no financeiro do MV, e nunca com soma diferente do banco."""
from decimal import Decimal

import fornecedores_pagos_v364 as FP
import hub_motor_v109 as M

FRAW = [{'pessoa': 'BIGRAF EMBALAGENS EIRELI', 'valor': '-6166.05', 'data': '2026-02-03'},
        {'pessoa': 'VTE - SSA CARD', 'valor': '-35.40', 'data': '2026-02-03'},
        {'pessoa': 'SITIO DO GALERA', 'valor': '-1260.00', 'data': '2026-02-02'},
        {'pessoa': 'BRAZ-WENDELL', 'valor': '-480.54', 'data': '2026-02-19'},
        {'pessoa': 'BRAZ-WENDELL', 'valor': '-454.58', 'data': '2026-02-19'}]


def test_n_para_m_no_mesmo_dia_nao_vincula_pessoas():
    r = {'strong': [{'bank_row': 1, 'finance_row': 2}],
         'residual': [{'tipo': 'MESMO_DIA', 'bank_rows': [0, 5], 'finance_rows': [0, 1]}]}     # APLIC AUT + outro × BIGRAF + VTE
    for lotes in (True, False):
        ls = M._links(r, FRAW, lotes)
        assert ls[1] == [2] and 0 not in ls and 5 not in ls


def test_contas_a_pagar_so_junta_titulos_do_mesmo_favorecido():
    r = {'groups': [{'bank_row': 7, 'finance_rows': [3, 4]}, {'bank_row': 8, 'finance_rows': [0, 1]}]}
    ls = M._links(r, FRAW, lotes=False)
    assert ls[7] == [3, 4] and 8 not in ls                  # dois títulos do Wendell: sim; BIGRAF + VTE: não
    assert M._links(r, FRAW, lotes=True)[8] == [0, 1]         # financeiro do MV: o grupo segue para o desmembramento
    assert M.FONTES_COM_LOTE == ('MV_EXTRATO_BANCARIO',)


def test_lote_com_soma_diferente_do_banco_volta_para_o_extrato():
    s = {'bank_row': 0, 'amount': '-1855.65', 'finance_rows': [0, 1], 'layer': 'FORNECEDOR', 'contra': '506', 'history': 'APLIC AUT',
         'decision': {}, 'lines': [{'debit': '506', 'credit': '889', 'value': '1855.65', 'history': 'x'}]}
    FP.desmembrar_lotes([s], FRAW, {0: {'contra': '506'}, 1: {'contra': '492'}}, None, '889')
    assert s['layer'] == 'PENDENTE' and s['lines'] == [] and s['finance_rows'] == [] and not s.get('lote_fin')
    assert 'não são o mesmo pagamento' in s['reason'] and 'R$ 6.201,45' in s['reason']


def _sug(row, amount, partes):
    return {'bank_row': row, 'amount': amount, 'finance_rows': [p['linha'] for p in partes], 'layer': 'LOTE', 'contra': '',
            'lines': [{'debit': '506', 'credit': '889', 'value': amount.lstrip('-'), 'history': 'x'}],
            'lote_fin': partes, 'partes': [], 'reason': ''}


def test_v3072_2_lote_que_nao_fecha_com_o_banco_nunca_sai_do_motor():
    bigraf = [{'linha': 0, 'valor': '6166.05', 'conta': '506'}, {'linha': 1, 'valor': '35.40', 'conta': '492'}]
    envio, aplic = _sug(0, '-4345.72', [dict(p) for p in bigraf]), _sug(1, '-1855.65', [dict(p) for p in bigraf])
    M._travar_lotes([envio, aplic])
    for s in (envio, aplic):
        assert not s['lote_fin'] and s['lines'] == [] and s['finance_rows'] == [] and s['layer'] == 'PENDENTE'


def test_v3072_2_lote_certo_continua_e_linha_repetida_cai():
    ok = _sug(0, '-6201.45', [{'linha': 0, 'valor': '6166.05'}, {'linha': 1, 'valor': '35.40'}])
    M._travar_lotes([ok])
    assert len(ok['lote_fin']) == 2 and ok['lines']
    a = _sug(0, '-6201.45', [{'linha': 0, 'valor': '6166.05'}, {'linha': 1, 'valor': '35.40'}])
    b = _sug(1, '-6201.45', [{'linha': 0, 'valor': '6166.05'}, {'linha': 1, 'valor': '35.40'}])
    M._travar_lotes([a, b])
    assert not a['lote_fin'] and not b['lote_fin']
