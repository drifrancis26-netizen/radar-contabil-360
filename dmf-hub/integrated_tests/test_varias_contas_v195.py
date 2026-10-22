"""v1.9.5 — todas as contas de uma empresa (matriz e filiais, Itaú, Bradesco, BTG) no modo só financeiro.

Dados SINTÉTICOS (nomes e valores inventados). O teste com os arquivos reais da SC AGRO é opcional
(DMF_TEST_DOCUMENTS apontando para a pasta com os PDFs/OFX)."""
import io
import os
from pathlib import Path

import pytest

import classifier_v109 as C
from test_v109_motor import PARAMS, CLIENTES, FORNECEDORES


def run(movs, links=None, fin=None, outros=(), partes=(), filiais=()):
    return C.classificar(movs, '9', links or {}, fin or [], PARAMS, list(partes), CLIENTES, FORNECEDORES, [],
                         list(outros), {'name': 'EMPRESA TESTE LTDA', 'cnpj': '11222333000181'}, filiais=list(filiais))


# ------------------------------------------------------------------ transferência x coincidência de valor

def test_valor_igual_em_outra_conta_mas_financeiro_nomeia_terceiro_nao_e_transferencia():
    # paga 1.500.000 a um fornecedor e, no mesmo dia, outra conta recebe 1.500.000 de um cliente
    s = run([{'data': '2026-08-13', 'valor': '-1500000,00', 'descricao': 'PAGAMENTO'}], {0: [0]},
            [{'pessoa': 'BETO PRODUTOR RURAL', 'descricao': 'PAGAMENTO DE MERCADORIA FATURADA'}],
            outros=[('2026-08-13', 150000000)])[0]
    assert s['layer'] == 'FORNECEDOR'


def test_transferencia_entre_contas_do_financeiro_com_par_na_outra_conta():
    s = run([{'data': '2026-08-13', 'valor': '-1000,00', 'descricao': 'TRANSFERENCIA ENTRE CONTAS'}], {0: [0]},
            [{'pessoa': 'TRANSFERENCIA ENTRE CONTAS', 'descricao': 'TRANSFERENCIA ENTRE CONTAS BAHIA ITAU PARA PIAUI ITAU'}],
            outros=[('2026-08-13', 100000)])[0]
    assert s['layer'] == 'TRANSFERENCIA' and s['contra'] == PARAMS['transit_account']


def test_pessoa_e_a_propria_empresa_com_par_e_transferencia():
    s = run([{'data': '2026-08-13', 'valor': '700,00', 'descricao': 'PIX'}], {0: [0]},
            [{'pessoa': 'EMPRESA TESTE LTD', 'descricao': 'VALOR ENVIADO'}], outros=[('2026-08-13', -70000)])[0]
    assert s['layer'] == 'TRANSFERENCIA'


# ------------------------------------------------------------------ filial cadastrada como outra empresa

def test_par_em_filial_com_conta_cadastrada_no_grupo():
    filial = {'role': 'grupo', 'name': 'EMPRESA TESTE FILIAL PI', 'cnpj': '11222333000262', 'account_in': '3001', 'account_out': '3001'}
    s = run([{'data': '2026-08-05', 'valor': '-400000,00', 'descricao': 'TRANSFERENCIA ENTRE CONTAS'}], {0: [0]},
            [{'pessoa': 'TRANSFERENCIA ENTRE CONTAS', 'descricao': 'TRANSFERENCIA ENTRE CONTAS BAHIA PARA PIAUI'}],
            partes=[filial], filiais=[('2026-08-05', 40000000, '11.222.333/0002-62', 'EMPRESA TESTE PI')])[0]
    assert s['layer'] == 'GRUPO' and s['contra'] == '3001' and 'filial' in s['reason']


def test_par_em_filial_sem_cadastro_fica_pendente_explicando():
    s = run([{'data': '2026-08-05', 'valor': '-400000,00', 'descricao': 'TRANSFERENCIA ENTRE CONTAS'}], {0: [0]},
            [{'pessoa': 'TRANSFERENCIA ENTRE CONTAS', 'descricao': 'TRANSFERENCIA ENTRE CONTAS'}],
            filiais=[('2026-08-05', 40000000, '11.222.333/0002-62', 'EMPRESA TESTE PI')])[0]
    assert s['status'] == 'PENDENTE' and 'Cadastre essa filial' in s['reason']


def test_transferencia_na_propria_empresa_tem_prioridade_sobre_filial():
    s = run([{'data': '2026-08-05', 'valor': '-10,00', 'descricao': 'TRANSFERENCIA ENTRE CONTAS'}], {0: [0]},
            [{'pessoa': 'TRANSFERENCIA ENTRE CONTAS', 'descricao': 'TRANSFERENCIA ENTRE CONTAS'}],
            outros=[('2026-08-05', 1000)], filiais=[('2026-08-05', 1000, '11222333000262', 'PI')])[0]
    assert s['layer'] == 'TRANSFERENCIA'


# ------------------------------------------------------------------ OFX do Bradesco

OFX_BRADESCO = b"""OFXHEADER:100
DATA:OFXSGML
<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>BRL
<BANKACCTFROM><BANKID>0237<ACCTID>38<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST><DTSTART>20260903120000<DTEND>20260903120000
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20260817120000<TRNAMT>22000,00<FITID>N1<MEMO>PIX RECEBIDO</STMTTRN>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260820120000<TRNAMT>-21418,54<FITID>N2<MEMO>PAGTO COBRANCA</STMTTRN>
</BANKTRANLIST><LEDGERBAL><BALAMT>581,56<DTASOF>00000000</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""


def test_ofx_bradesco_com_virgula_decimal():
    from hub_imports import parse_bank_ofx
    r = parse_bank_ofx(OFX_BRADESCO)
    assert [x['valor'] for x in r['rows']] == ['22000,00', '-21418,54']
    # saldo do OFX do Bradesco não tem data (é o do momento da emissão): não vira saldo de fechamento
    assert r['metadata']['saldo_final'] is None


def test_ofx_vazio_explica_que_nao_houve_movimento():
    from hub_imports import parse_bank_ofx
    vazio = OFX_BRADESCO.split(b'<STMTTRN>')[0] + b'</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>'
    with pytest.raises(ValueError, match='nenhuma movimentação'):
        parse_bank_ofx(vazio)


# ------------------------------------------------------------------ extrato PDF do Bradesco (sintético)

def _bradesco_pdf(saldo_linha3='2.700,00', total_deb='-300,00'):
    rl = pytest.importorskip('reportlab')  # noqa: F841
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); W, H = 623.63, 870
    c = canvas.Canvas(buf, pagesize=(W, H)); c.setFont('Helvetica', 7)
    at = lambda x, top, t: c.drawString(x, H - top - 7, t)
    rt = lambda x, top, t: c.drawRightString(x, H - top - 7, t)
    at(46, 143, 'Agência | Conta'); at(236, 143, 'Total Disponível (R$)')
    at(46, 158, '07914 | 0000045-0')
    at(40, 178, 'Extrato de: Ag: 7914 | CC: 0000045-0 | Entre 01/08/2026 e 31/08/2026')
    at(44, 211, 'Data'); at(105, 211, 'Lançamento'); at(273, 211, 'Dcto.')
    at(344, 211, 'Crédito'); rt(391, 211, '(R$)'); at(436, 211, 'Débito'); rt(480, 211, '(R$)'); at(529, 211, 'Saldo'); rt(569, 211, '(R$)')
    at(41, 230, '31/07/2026'); at(102, 230, 'SALDO ANTERIOR'); rt(572, 230, '1.000,00')
    at(102, 240, 'TED-TRANSF ELET DISPON')                       # histórico acima…
    at(41, 244, '03/08/2026'); at(270, 244, '7364442'); rt(394, 244, '2.000,00'); rt(572, 244, '3.000,00')
    at(102, 249, 'REMET.ALFA ALIMENTOS')                          # …e abaixo da linha do valor
    at(102, 259, 'PAGTO ELETRON COBRANCA')
    at(270, 264, '1893'); rt(483, 264, '-300,00'); rt(572, 264, saldo_linha3)
    at(102, 268, 'BETO PRODUTOR RURAL')
    at(41, 280, 'Total'); rt(394, 280, '2.000,00'); rt(483, 280, total_deb); rt(572, 280, '2.700,00')
    at(40, 300, 'Últimos Lançamentos')
    at(41, 312, '02/09/2026'); at(102, 312, 'PIX RECEBIDO'); rt(394, 312, '9.999,00'); rt(572, 312, '12.699,00')
    c.showPage(); c.save()
    return buf.getvalue()


def test_extrato_bradesco_pdf_le_historico_em_volta_e_confere_saldo_linha_a_linha():
    from hub_imports import identify_document, parse_bank_pdf
    raw = _bradesco_pdf()
    assert identify_document(raw, 'x.pdf')['kind'] == 'bank'
    r = parse_bank_pdf(raw)
    m = r['metadata']
    assert m['bank'] == 'BRADESCO' and m['account'] == '0000045-0' and m['branch'] == '7914'
    assert [(x['data'], x['valor']) for x in r['rows']] == [('2026-08-03', '2000,00'), ('2026-08-03', '-300,00')]
    assert r['rows'][0]['descricao'] == 'TED-TRANSF ELET DISPON REMET.ALFA ALIMENTOS'
    assert r['rows'][0]['favorecido'] == 'ALFA ALIMENTOS' and r['rows'][1]['favorecido'] == 'BETO PRODUTOR RURAL'
    assert m['saldo_anterior']['valor'] == '1000,00' and m['saldo_final']['valor'] == '2700,00'
    assert any('Últimos Lançamentos' in w for w in m['warnings'])       # setembro ficou de fora


def test_extrato_bradesco_pdf_bloqueia_quando_saldo_nao_fecha():
    from hub_imports import parse_bank_pdf
    with pytest.raises(ValueError, match='saldo não fecha'):
        parse_bank_pdf(_bradesco_pdf(saldo_linha3='2.699,00'))


# ------------------------------------------------------------------ arquivos reais (opcional)

REAL = os.environ.get('DMF_TEST_DOCUMENTS')


@pytest.mark.skipif(not REAL or not Path(REAL, 'BRADESCO MTZ 45-0.pdf').exists(), reason='documentos reais não informados')
def test_real_gerente_max_de_todas_as_contas_e_bradesco():
    from hub_imports import process
    for nome, conta in (('BRADESCO MTZ 45-0.pdf', '450'), ('BTG PACTUAL.pdf', '20946570'), ('ITAU MT.pdf', '511470'), ('ITAU TO.pdf', '994361')):
        r = process(Path(REAL, nome).read_bytes(), nome, 'finance')
        assert r['metadata']['account'] == conta, nome
    b = Path(REAL, 'BAHIA BRADESCO AGOSTO PDF.PDF')
    if b.exists():
        r = process(b.read_bytes(), b.name, 'bank')
        assert r['metadata']['saldo_final']['valor'] == '136308,58' and len(r['rows']) == 360
