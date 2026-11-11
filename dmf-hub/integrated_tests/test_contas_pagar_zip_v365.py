"""v3.0.65: Contas a pagar por plano de contas emitido por VENCIMENTO (com previsão/em aberto) e zip com vários meses.
Arquivos sintéticos no layout do relatório; nomes e valores inventados."""
import io
import zipfile

import pytest

import financeiro_v326 as F
import hub_imports as H
from reportlab.pdfgen import canvas


def _pdf(linhas):
    b = io.BytesIO()
    c = canvas.Canvas(b)
    y = 800
    for l in linhas:
        c.setFont('Helvetica', 6); c.drawString(10, y, l); y -= 9
    c.showPage(); c.save()
    return b.getvalue()


def contas_pagar(total='1.405,00'):
    """Janeiro emitido por data de PAGAMENTO (o mesmo do test_financeiro_v326)."""
    return _pdf(['Contas a pagar por plano de contas (analítico)',
                 '*** Lojas: 1 *** Nivel: 4 *** Pagamento: de 01/01/2026 até 31/01/2026 *** Situação: pago. ***',
                 'Datas Valores totais do documento Vl relativo ao',
                 'Nº Doc Credor Venc. Emissão Pgto. Parte Valor bruto Ajuste plano contas Situação Observação',
                 '02 - CONTAS DE RESULTADO - CUSTOS E DESPESAS 1.405,00 100 %',
                 '02.01 - CUSTOS 1.300,00 92,5 %',
                 '02.01.001 - PESCADOS 1.300,00 92,5 %',
                 '100-1 PEIXARIA TESTE LTDA 02/01/2026 11/12/2025 02/01/2026 1/1 800,00 0,00 800,00 pago (pago com boleto)',
                 '200-1 MERCADO TESTE 05/01/2026 20/12/2025 05/01/2026 1/2 450,00 10,00 400,00 pago (pago com pix)',
                 '§300-7 Ifood 07/01/2026 08/12/2025 07/01/2026 80,00 20,00 100,00 pago Taxa adm',
                 '02.02 - DESPESAS 105,00 7,5 %',
                 '02.02.001 - LIMPEZA 105,00 7,5 %',
                 '200-1 MERCADO TESTE 05/01/2026 20/12/2025 05/01/2026 1/2 450,00 10,00 60,00 pago (pago com pix)',
                 '400-1 LOJA CARTAO 09/01/2026 20/12/2025 09/01/2026 1/1 45,00 0,00 45,00 pago (pago com cartão de crédito)',
                 f'Total de contas a pagar no período: {total}',
                 '17/07/2026 10:52 contas a pagar por plano de contas (analítico).rtm Página 1 de 1'])


def _cab(filtro):
    return ['Contas a pagar por plano de contas (analítico)',
            f'*** Lojas: 1 *** Nivel: 4 *** {filtro} *** Situação: previsão, em aberto, pago. ***',
            'Datas Valores totais do documento Vl relativo ao',
            'Nº Doc Credor Venc. Emissão Pgto. Parte Valor bruto Ajuste plano contas Situação Observação']


def por_vencimento_fev():
    return _pdf(_cab('Vencimento: de 01/02/2026 até 28/02/2026') + [
        '02 - CONTAS DE RESULTADO - CUSTOS E DESPESAS 3.623,16 100 %',
        '02.01 - CUSTOS 3.623,16 100 %',
        '02.01.001 - PESCADOS 3.623,16 100 %',
        '500-1 PEIXARIA TESTE LTDA 03/02/2026 20/01/2026 03/02/2026 1/1 1.000,00 0,00 1.000,00 pago (pago com boleto)',
        '600-1 MERCADO TESTE 10/02/2026 20/01/2026 28/01/2026 1/1 300,00 0,00 300,00 pago (pago com pix)',     # pago em janeiro
        '100-1 PEIXARIA TESTE LTDA 02/02/2026 11/12/2025 02/01/2026 1/1 800,00 0,00 800,00 pago (pago com boleto)',  # também no de jan
        'CARRO1ABC1D23DETRAN 25/02/2026 25/02/2026 25/02/2026 1/1 323,16 0,00 323,16 pago TAXA EMPLACAMENTO (pago com boleto)',
        '00119 FERIAS 27/02/2026 27/02/2026 1/1 1.200,00 0,00 1.200,00 previsão FERIAS FUNCIONARIO',
        'Total de contas a pagar no período: 3.623,16',
        '17/07/2026 10:52 contas a pagar por plano de contas (analítico).rtm Página 1 de 1'])


def test_por_vencimento_com_previsao_entra_so_o_pago_no_mes():
    r = H.process(por_vencimento_fev(), 'fev.pdf', 'finance')
    assert [(x['data'], x['documento'], x['debito']) for x in r['rows']] == [
        ('2026-02-03', '500-1', '1.000,00'), ('2026-02-25', 'CARRO1ABC1D23DETRAN', '323,16')]
    w = ' '.join(r['metadata']['warnings'])
    assert 'VENCIMENTO' in w and '2 pagamento(s) fora do período' in w and '1 título(s) em aberto ou previsão (1.200,00)' in w
    assert r['metadata']['filtro_relatorio'] == 'vencimento' and r['metadata']['start'] == '2026-02-01'


def test_relatorio_sem_situacao_pago_continua_recusado():
    raw = _pdf([l.replace('previsão, em aberto, pago', 'previsão, em aberto') for l in _cab('Vencimento: de 01/02/2026 até 28/02/2026')]
               + ['Total de contas a pagar no período: 0,00'])
    with pytest.raises(ValueError, match='situação "pago"'):
        F.ler_contas_pagar(raw)


def _zip(arquivos):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for n, d in arquivos:
            z.writestr('RELATORIO FINANCEIRO/' + n, d)
    return b.getvalue()


def test_zip_de_varios_meses_vira_uma_parte_por_mes_de_pagamento():
    raw = _zip([('JAN.pdf', contas_pagar()), ('FEV.pdf', por_vencimento_fev())])
    idn = H.identify_document(raw, 'RELATORIO_FINANCEIRO.zip')
    assert idn['kind'] == 'finance' and idn['multi_contas']
    r = H.process(raw, 'RELATORIO_FINANCEIRO.zip', 'finance')
    m = r['metadata']
    assert m['multi_contas'] and [p['mes'] for p in m['partes']] == ['2026-01', '2026-02']
    jan, fev = r['partes']['m|2026-01'], r['partes']['m|2026-02']
    # 100-1 está nos dois relatórios: entra uma vez; o 600-1 (vence em fev, pago em jan) vai para janeiro
    assert sorted(x['documento'] for x in jan['rows']) == ['100-1', '200-1', '400-1', '600-1', '§300-7']
    assert [x['documento'] for x in fev['rows']] == ['500-1', 'CARRO1ABC1D23DETRAN']
    assert jan['metadata']['start'] == '2026-01-01' and fev['metadata']['end'] == '2026-02-28'
    assert jan['metadata']['chave_secao'] == 'CONTAS A PAGAR' and jan['metadata']['parte'] == 'm|2026-01'
    assert any('1 pagamento(s) estavam em mais de um relatório' in w for w in m['warnings'])
    pf = next(p for p in m['partes'] if p['mes'] == '2026-02')
    assert 'por vencimento' in pf['avisos'][0] and 'jan/2026' in pf['avisos'][0] and 'mar/2026' in pf['avisos'][0]
    assert any('1.200,00' in a for a in pf['avisos'])                  # previsão de fevereiro: não é pagamento
    pj = next(p for p in m['partes'] if p['mes'] == '2026-01')
    assert 'mês completo' in pj['avisos'][0]


def test_zip_com_pdf_que_nao_confere_bloqueia_tudo():
    raw = _zip([('JAN.pdf', contas_pagar()), ('ERRADO.pdf', contas_pagar(total='9.999,00'))])
    with pytest.raises(ValueError, match='1 de 2 PDF'):
        H.process(raw, 'x.zip', 'finance')
    with pytest.raises(ValueError, match='zip é de contas a pagar'):
        H.process(_zip([('JAN.pdf', contas_pagar())]), 'x.zip', 'bank')


def test_planilha_xlsx_nao_e_tratada_como_zip():
    import openpyxl
    b = io.BytesIO(); openpyxl.Workbook().save(b)
    assert not F.eh_zip_relatorios(b.getvalue()) and F.eh_zip_relatorios(_zip([('a.pdf', b'%PDF-1.4')]))


def test_texto_rapido_le_igual_ao_pdfplumber_e_volta_para_ele_se_nao_fechar(monkeypatch):
    raw = por_vencimento_fev()
    r = F.ler_contas_pagar_rapido(raw)
    lento = F.ler_contas_pagar(raw, H._pdf_text(raw))
    chave = lambda l: [(p['doc'], p['credor'], p['pagamento'], p['valor_pago']) for p in l['pagamentos']]
    assert r['leitura'] == 'rapida' and chave(r) == chave(lento) and r['total'] == lento['total']
    monkeypatch.setattr(F, 'paginas_rapidas', lambda raw: ['texto que não confere'])
    r2 = F.ler_contas_pagar_rapido(raw)
    assert r2['leitura'] == 'pdfplumber' and chave(r2) == chave(lento)
