"""v3.0.26: relatórios financeiros de base — Contas a pagar por plano de contas (PDF, pagos) e Movimentações (XLSX
com conta de pagamento). Arquivos sintéticos no mesmo layout; nomes e valores inventados."""
import io
from decimal import Decimal

import openpyxl
import pytest
from reportlab.pdfgen import canvas

import financeiro_v326 as F
import hub_imports as H
from test_sistema_controle_v320 import _bancos
from test_v109_motor import client  # noqa: F401

CAB = ['Contas a pagar por plano de contas (analítico)',
       '*** Lojas: 1 *** Nivel: 4 *** Pagamento: de 01/01/2026 até 31/01/2026 *** Situação: pago. ***',
       'Datas Valores totais do documento Vl relativo ao',
       'Nº Doc Credor Venc. Emissão Pgto. Parte Valor bruto Ajuste plano contas Situação Observação']


def _pdf(linhas):
    b = io.BytesIO()
    c = canvas.Canvas(b)
    y = 800
    for l in linhas:
        if y < 40:
            c.showPage(); y = 800
        c.setFont('Helvetica', 6); c.drawString(10, y, l); y -= 9
    c.showPage(); c.save()
    return b.getvalue()


def contas_pagar(total_plano='1.300,00', total='1.405,00', situacao='Situação: pago.'):
    cab = [l.replace('Situação: pago.', situacao) for l in CAB]
    return _pdf(cab + [
        '02 - CONTAS DE RESULTADO - CUSTOS E DESPESAS 1.405,00 100 %',
        '02.01 - CUSTOS 1.300,00 92,5 %',
        f'02.01.001 - PESCADOS {total_plano} 92,5 %',
        '100-1 PEIXARIA TESTE LTDA 02/01/2026 11/12/2025 02/01/2026 1/1 800,00 0,00 800,00 pago (pago com boleto)',
        '200-1 MERCADO TESTE 05/01/2026 20/12/2025 05/01/2026 1/2 450,00 10,00 400,00 pago (pago com pix)',
        '§300-7 Ifood 07/01/2026 08/12/2025 07/01/2026 80,00 20,00 100,00 pago Taxa adm',
        '02.02 - DESPESAS 105,00 7,5 %',
        '02.02.001 - LIMPEZA 105,00 7,5 %',
        '200-1 MERCADO TESTE 05/01/2026 20/12/2025 05/01/2026 1/2 450,00 10,00 60,00 pago (pago com pix)',
        '400-1 LOJA CARTAO 09/01/2026 20/12/2025 09/01/2026 1/1 45,00 0,00 45,00 pago (pago com cartão de crédito)',
        f'Total de contas a pagar no período: {total}',
        '17/07/2026 10:52 contas a pagar por plano de contas (analítico).rtm Página 1 de 1'])


def test_contas_pagar_um_pagamento_por_titulo():
    raw = contas_pagar()
    assert H.identify_document(raw, 'cp.pdf')['kind'] == 'finance'
    r = H.process(raw, 'cp.pdf', 'finance')
    rows = r['rows']
    assert [(x['documento'], x['debito']) for x in rows] == [('100-1', '800,00'), ('200-1', '460,00'), ('§300-7', '100,00'), ('400-1', '45,00')]
    assert rows[1]['categoria'].count('|') == 1                 # título rateado em dois planos = um pagamento
    m = r['metadata']
    assert m['total_debitos'] == '1.405,00' and m['total_creditos'] == '0,00'
    assert any('cartão' in w for w in m['warnings'])


@pytest.mark.parametrize('kw', [{'total_plano': '1.200,00'}, {'total': '1.500,00'}])
def test_contas_pagar_que_nao_fecha_bloqueia(kw):
    with pytest.raises(ValueError, match='não conferiu'):
        F.ler_contas_pagar(contas_pagar(**kw))


def test_contas_pagar_em_aberto_recusado():
    with pytest.raises(ValueError, match='situação "pago"'):
        F.ler_contas_pagar(contas_pagar(situacao='Situação: em aberto.'))


# ------------------------------------------------------------------ Movimentações XLSX

COLS = ['Vencimento', 'Competencia', 'Tipo de Doc.', 'Nº Doc', 'Valor total', 'Favorecido / Cliente', 'T. de Lcto', 'Descrição',
        'Parcela', 'Despesa', 'Receitas', 'Categoria', 'Sub-Categoria', 'Centro de Custo', 'Foma de Pagamento',
        'Nº Cheque ou Boleto', 'CC/Cartão', 'Conta de Pagamento', 'Pagamento']


def movimentacoes(extra=()):
    import datetime as dt
    d = lambda dia, m=1: dt.datetime(2026, m, dia)
    linhas = [
        # rateio do mesmo boleto em duas lojas (com meio centavo) = um pagamento de 100,01
        (d(5), d(5), 'Nota Fiscal', '61', 200, 'Grafica Teste', 'Despesas', 'Comandas', '1/2', 50.005, 0, 'Fixa', 'Uso', 'Loja A', 'Boleto', 'B61', 'Conta Bancária', '341 - Itaú - 01 - Matriz', d(5)),
        (d(5), d(5), 'Nota Fiscal', '61', 200, 'Grafica Teste', 'Despesas', 'Comandas', '1/2', 50.005, 0, 'Fixa', 'Uso', 'Loja B', 'Boleto', 'B61', 'Conta Bancária', '341 - Itaú - 01 - Matriz', d(5)),
        # vendas sem documento: cada linha é um movimento
        (d(6), d(6), 'VD - Pix', '-', 30, 'Venda Pix', 'Receitas', 'Venda Pix', '-', 0, 30, 'RC', 'Pix', 'Loja A', '-', '-', 'Conta Bancária', '341 - Itaú - 02 - Barra', d(6)),
        (d(6), d(6), 'VD - Pix', '-', 30, 'Venda Pix', 'Receitas', 'Venda Pix', '-', 0, 30, 'RC', 'Pix', 'Loja A', '-', '-', 'Conta Bancária', '341 - Itaú - 02 - Barra', d(6)),
        (d(7), d(7), 'VD - Pix', '-', -5, 'Venda Pix', 'Receitas', 'Venda Pix', '-', 0, -5, 'RC', 'Pix', 'Loja A', '-', '-', 'Conta Bancária', '341 - Itaú - 02 - Barra', d(7)),
        (d(3, 2), d(3, 2), 'Transferencias', '-', 70, 'Matriz', 'Movimentações', 'Transf.', '-', 70, 0, 'MV', 'Transf', 'Loja A', '-', '-', 'Conta Bancária', '341 - Itaú - 02 - Barra', d(3, 2)),
        (d(8), d(8), 'Recibo', '9', 12, 'Padaria', 'Despesas', 'Lanche', '-', 12, 0, 'Fixa', 'Uso', 'Loja A', 'Dinheiro', '-', 'Conta Bancária', 'VT - Dinheiro - 01 - Matriz', d(8)),
    ] + list(extra)
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(COLS)
    for l in linhas:
        ws.append(list(l))
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


def test_movimentacoes_divide_por_conta_e_mes():
    raw = movimentacoes()
    idn = H.identify_document(raw, 'mov.xlsx')
    assert idn['kind'] == 'finance' and idn['multi_contas']
    r = H.process(raw, 'mov.xlsx', 'finance')
    ps = {p['parte']: p for p in r['metadata']['partes']}
    assert set(ps) == {'m1|2026-01', 'm2|2026-01', 'm2|2026-02', 'm3|2026-01'}
    assert ps['m3|2026-01']['caixa'] and not ps['m1|2026-01']['caixa']
    matriz = r['partes']['m1|2026-01']['rows']
    assert [(x['debito'], x['centros_custo']) for x in matriz] == [('100,01', 'Loja A | Loja B')]
    barra = r['partes']['m2|2026-01']['rows']
    assert [x['valor'] for x in barra] == ['30,00', '30,00', '-5,00']       # estorno negativo vira saída
    assert any('estorno' in w for w in r['metadata']['warnings'])


def test_movimentacoes_despesa_e_receita_na_mesma_linha_bloqueia():
    import datetime as dt
    ruim = (dt.datetime(2026, 1, 9),) * 2 + ('NF', '77', 10, 'X', 'Despesas', 'Y', '1/1', 10, 10, 'F', 'U', 'Loja A', 'Boleto', 'B77',
                                             'Conta Bancária', '341 - Itaú - 01 - Matriz', dt.datetime(2026, 1, 9))
    with pytest.raises(ValueError, match='mesma linha'):
        F.ler_movimentacoes(movimentacoes([ruim]))


def test_planilha_qualquer_nao_e_movimentacoes():
    wb = openpyxl.Workbook(); wb.active.append(['Data', 'Valor']); b = io.BytesIO(); wb.save(b)
    assert not F.eh_movimentacoes(b.getvalue())


def test_lote_movimentacoes_grava_parte(client):
    t, h = client
    ids = _bancos(t, h)
    raw = movimentacoes()
    r = t.post('/api/v18/company/a/lote/identificar', headers=h, files={'file': ('mov.xlsx', raw)}).json()
    assert r['multi_contas'] and len(r['partes']) == 4
    ps = {p['parte']: p for p in r['partes']}
    assert ps['m3|2026-01']['bank_id'] is None
    base = {'confirm_company': 'true', 'bank_id': ids['Itaú Matriz'], 'confirm_bank_link': 'true', 'parte': 'm1|2026-01'}
    x = t.post('/api/v4/company/a/sources/finance', headers=h, files={'file': ('mov.xlsx', raw)}, data=base)
    assert x.status_code == 200, x.text
    assert [y['debito'] for y in x.json()['rows']] == ['100,01']
    assert Decimal('100.01') == sum(Decimal(y['debito'].replace(',', '.')) for y in x.json()['rows'])
