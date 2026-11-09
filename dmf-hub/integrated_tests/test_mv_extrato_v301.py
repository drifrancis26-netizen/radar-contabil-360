"""v3.0.1: financeiro do MV — "Extrato Bancário Conciliado ou não" (SOULMV Controle Bancário).

Antes: recusado com "O arquivo traz mais de uma conta (1476, 1559)" — "DEB C/C-1476" é o número do lançamento,
não a conta. Sem o bloqueio, o leitor genérico juntaria vários lançamentos num só. PDF fictício gerado no teste."""
import io

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from hub_imports import parse_finance_pdf

CAB = ['SOULMV - Sistema de Controle Bancário Emitido por: TESTE', 'Extrato Bancário Conciliado ou não Em: 26/10/2026 11:19',
       'Extrato no período: 01/08/2026 até 31/08/2026 Lançamento: TODOS',
       'Banco: TODOS Conta: TODOS 0, Empresa: 1 - CLINICA EXEMPLO, Moeda: R$', 'Considera data dos Cheques: COMPENSAÇÃO Processo: TODOS']
PAG1 = CAB + ['Banco. :479 - BANCO EXEMPLO', 'Agência :1234 - BANCO EXEMPLO', 'Conta99483', 'Empresa :1 - CLINICA EXEMPLO',
              'Saldo Anterior : 1.000,00', 'Data Histórico Dt. Pré- Nr. documento Valor',
              '11/08/2026 APORTE DOS SÓCIOS - EXEMPLO DOC - 6 100.000,00C', 'Saldo do Dia : 100.000,00C', 'Saldo Atualizado : 101.000,00C',
              '14/08/2026 REF. A COMPRA/SERV. DE SOFTWARE EXEMPLO S/A DEB C/C-1476 -1.452,92D', '289373',
              'REF. A COMPRA/SERV. DE SOFTWARE EXEMPLO S/A DEB C/C-1476 1.452,92C', '289373',
              'CONTA DE ADIANTAMENTO DE DISTRIBUIDORA DEB C/C-413 -1.365,00D', 'EXEMPLO LTDA 27',
              'TARIFA C/C SISPAG DOC - 18 -141,75D', 'Saldo do Dia : -1.506,75D', 'Saldo Atualizado : 99.493,25C',
              '20/08/2026 REF. A COMPRA/SERV. DE ROUPAS EXEMPLO DEB C/C-1559 -7.310,10D',
              'CLINICA EXEMPLO - LEMA DO RODAPÉ.', 'MV | SoulMV']
PAG2 = CAB + ['20/08/2026 PROFISSIONAIS LTDA DEB C/C-1559 D', '20/08/2026 RENDIMENTO PAGO APLICAÇÃO DOC - 22 0,04C',
              'Saldo do Dia : -7.310,06D', 'Saldo Atualizado : 92.183,19C',
              'a) Créditos Gerais : 0,00', 'e) Saldo Atualizado : 92.183,19 C', 'h) Saldo Geral (e) : 92.183,19 C']


def pdf(pag1=PAG1, pag2=PAG2):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4); W, H = A4
    for i, pag in enumerate((pag1, pag2), 1):
        c.setFont('Helvetica', 7); c.drawString(20, H - 20, f'Página: {i} /2'); y = H - 34
        for l in pag:
            c.drawString(20, y, l); y -= 11
        c.showPage()
    c.save(); return buf.getvalue()


def test_le_o_extrato_do_mv_com_prova_por_dia():
    r = parse_finance_pdf(pdf(), 'R_EXTRATO.pdf')
    m = r['metadata']
    assert m['source'] == 'MV_EXTRATO_BANCARIO' and m['account'] == '99483' and m['dias_conferidos'] == 3
    assert m['saldo_anterior'] == '1000,00' and m['saldo_final_impresso'] == '92183,19'
    assert [x['valor'] for x in r['rows']] == ['100000,00', '-1452,92', '1452,92', '-1365,00', '-141,75', '-7310,10', '0,04']
    assert r['rows'][1]['documento'] == '1476' and r['rows'][1]['historico_mv'] == 'REF. A COMPRA/SERV. DE SOFTWARE EXEMPLO S/A 289373'
    # v3.0.64: favorecido separado do histórico (o banco só diz "SISPAG DIVERSOS")
    assert (r['rows'][1]['pessoa'], r['rows'][1]['operacao'], r['rows'][1]['descricao']) == ('SOFTWARE EXEMPLO S/A', 'pagamento', 'PAGTO REF 289373')
    assert r['rows'][3]['historico_mv'] == 'CONTA DE ADIANTAMENTO DE DISTRIBUIDORA EXEMPLO LTDA 27'
    assert (r['rows'][3]['pessoa'], r['rows'][3]['operacao']) == ('DISTRIBUIDORA EXEMPLO LTDA', 'adiantamento')
    assert r['rows'][5]['pessoa'] == 'ROUPAS EXEMPLO PROFISSIONAIS LTDA'    # virada de página
    assert r['rows'][4]['operacao'] == 'tarifa' and 'pessoa' not in r['rows'][4]
    assert m['liquido_movimento'] == '91183,19'


def test_saldo_do_dia_que_nao_confere_bloqueia():
    ruim = [l.replace('Saldo do Dia : -1.506,75D', 'Saldo do Dia : -1.506,76D') for l in PAG1]
    with pytest.raises(ValueError, match='Saldo do Dia impresso'):
        parse_finance_pdf(pdf(ruim), 'R_EXTRATO.pdf')


def test_linha_com_valor_nao_entendida_bloqueia():
    ruim = PAG2[:6] + ['VALOR SOLTO 12,00'] + PAG2[6:]
    with pytest.raises(ValueError, match='não foram entendidas'):
        parse_finance_pdf(pdf(PAG1, ruim), 'R_EXTRATO.pdf')


def test_deb_cc_nao_e_conta_no_importador_universal():
    import importador_universal as U
    assert U.identidade(['Conta99483\nREF. A COMPRA DEB C/C-1476 -1,00D\nOUTRA DEB C/C-1559 -2,00D'])['account'] == '99483'
    with pytest.raises(U.Bloqueado, match='mais de uma conta'):
        U.identidade(['Conta: 12345-6\nC/C 99887-1'])
