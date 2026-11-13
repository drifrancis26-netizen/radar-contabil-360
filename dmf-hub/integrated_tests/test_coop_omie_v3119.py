"""v3.0.119 (dados fictícios): extratos PDF SICOOB (SISBR) e SICREDI conferidos pelo saldo; Contas a Pagar do Omie
(títulos em aberto) identifica o fornecedor do boleto debitado sem nome."""
import io
from datetime import datetime

import pytest

import bancos_coop_v3119 as C
from bancos_v3031 import LeituraBloqueada
from classifier_v109 import Partes, classificar

SICOOB = ['''SISTEMA DE COOPERATIVAS DE CRÉDITO DO BRASIL
PLATAFORMA DE SERVIÇOS FINANCEIROS DO SICOOB - SISBR
EXTRATO DE CONTA CORRENTE 14/07/2026 - 15:20:38
Cooperativa: 1234-5 / SICOOB TESTE
Conta: 11.111-1 / EMPRESA TESTE LTDA
Periodo: 01/06/2026 - 30/06/2026
HISTÓRICO DE MOVIMENTAÇÃO
Data Documento Histórico Valor
02/06 Pix PIX EMITIDO OUTRA IF R$ 600,00D
Pagamento Pix 22.333.444 0001-81
02/06 3912429 DÉB.TIT.COMPE EFETIVADO R$ 1.000,00D
02/06 3912456 TRANSF.RECEBIDA - PIX SICOOB R$ 5.000,00C
REM.: CLIENTE ALFA LTDA 11.222.333 0001-81
02/06 SALDO DO DIA R$ 3.500,00C
01/06 COMPRA NACIONAL DEBIT MASTERCARD R$ 100,00D
MERCADO TESTE
01/06 SALDO DO DIA R$ 100,00C
29/05 SALDO BLOQUEADO ANTERIOR R$ 0,00*
29/05 SALDO ANTERIOR R$ 200,00C
RESUMO
Saldo em conta: 3.500,00C
''']

SICREDI = ['''Associado: EMPRESA TESTE LTDA
Cooperativa: 0911
Conta: 01234-5
Extrato (Período de 01/06/2026 a 30/06/2026)
Data Descrição Documento Valor (R$) Saldo (R$)
SALDO ANTERIOR 413,63
01/06/2026 DEBITO CONVENIOS 29980158000157 SEGURADORA TESTE SEG -720,22 -306,59
05/06/2026 CESTA DE RELACIONAMENTO -100,00 -406,59
05/06/2026 RECEBIMENTO PIX 11222333000181 CLIENTE ALFA PIX_CRED 1.410,00 1.003,41
Lançamentos Futuros (Próximos 30 dias)
Data Descrição Valor (R$)
05/08/2026 Juros Cheque Especial -89,36
''']


def test_sicoob_ordem_invertida_historico_e_saldos():
    assert C.is_sicoob(SICOOB[0])
    r = C.sicoob(SICOOB)
    rows, m = r['rows'], r['metadata']
    assert [(x['data'], x['valor']) for x in rows] == [('2026-06-01', '-100,00'), ('2026-06-02', '5.000,00'), ('2026-06-02', '-1.000,00'), ('2026-06-02', '-600,00')]
    assert rows[0]['descricao'] == 'COMPRA NACIONAL DEBIT MASTERCARD MERCADO TESTE'
    assert rows[3]['cnpj_cpf'] == '22333444000181' and rows[1]['cnpj_cpf'] == '11222333000181'
    assert (m['bank'], m['account'], m['saldo_inicial']['valor'], m['saldo_final']['valor']) == ('SICOOB', '11.111-1', '200,00', '3.500,00')


def test_sicoob_saldo_que_nao_fecha_bloqueia():
    with pytest.raises(LeituraBloqueada, match='não fecha'):
        C.sicoob([SICOOB[0].replace('02/06 SALDO DO DIA R$ 3.500,00C', '02/06 SALDO DO DIA R$ 3.400,00C')])


def test_sicredi_ignora_lancamentos_futuros():
    assert C.is_sicredi(SICREDI[0])
    r = C.sicredi(SICREDI)
    assert [x['valor'] for x in r['rows']] == ['-720,22', '-100,00', '1.410,00']
    assert r['rows'][2]['cnpj_cpf'] == '11222333000181' and r['metadata']['saldo_final']['valor'] == '1.003,41'
    with pytest.raises(LeituraBloqueada, match='não fecha'):
        C.sicredi([SICREDI[0].replace('1.003,41', '1.003,40')])


def _omie(linhas, total):
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(['Contas a Pagar'])
    ws.append(['Minha Empresa (Nome Fantasia)', 'Minha Empresa (Razão Social)', 'Minha Empresa (CNPJ)', 'Previsão', 'CNPJ/CPF', 'Razão Social',
               'Tags', 'Emissão', 'Vencimento', 'Registro', 'Categoria', 'Conta Corrente', 'Nota Fiscal', 'Parcela', 'Documento', 'Número',
               'Pedido de Venda', 'Vendedor', 'Projeto', 'Origem', 'Valor da Conta', 'Valor PIS', 'Valor COFINS', 'Valor CSLL', 'Valor IR',
               'Valor ISS', 'Valor INSS', 'Valor Líquido', 'Valor Pago', 'A Pagar'])
    ws.append([None] * 20 + [-total] + [0] * 6 + [-total, 0, -total])
    for forn, cnpj, venc, nf, parc, v in linhas:
        d = datetime.fromisoformat(venc)
        ws.append(['EMP', 'EMPRESA TESTE LTDA', '11.222.333/0003-43', d, cnpj, forn, 'Fornecedor', d, d, d, 'Móveis', 'Banco Transitória',
                   nf, parc, 'NF-e', 'x', 'N/D', 'N/D', 'N/D', 'Conta a Pagar', -v] + [0] * 6 + [-v, 0, -v])
    b = io.BytesIO(); wb.save(b); return b.getvalue()


LINHAS = [('MOVEIS BETA LTDA', '04.721.465/0007-88', '2026-06-29', '000003731', '003/015', 1000.00),
          ('MOVEIS BETA LTDA', '04.721.465/0007-88', '2026-07-29', '000003731', '004/015', 1000.00),
          ('GAMA FLORES LTDA', '05.825.017/0003-63', '2026-06-28', '000013670', '002/003', 450.50),
          ('DELTA ALUGUEIS', '54.772.514/0001-94', '2026-06-30', 'N/D', '004/009', 450.50)]


def test_omie_le_e_confere_o_total():
    import omie_titulos_v3119 as O
    raw = _omie(LINHAS, 2901.00)
    assert O.eh_omie(raw)
    r = O.ler(raw)
    assert r['tipo'] == 'entradas' and r['metadata']['relatorio'] == 'omie_titulos' and r['metadata']['cnpj'] == '11.222.333/0003-43'
    t = r['notas'][0]
    assert (t['numero'], t['parcela'], t['vencimento'], t['valor'], t['parte_documento']) == ('3731', '003/015', '2026-06-29', '1000.00', '04721465000788')
    assert r['notas'][3]['numero'] == ''
    with pytest.raises(ValueError, match='não bate'):
        O.ler(_omie(LINHAS, 2900.00))


def test_boleto_sem_nome_acha_o_titulo_pelo_valor_e_vencimento():
    import omie_titulos_v3119 as O
    idx = Partes(O.ler(_omie(LINHAS, 2901.00))['notas'])
    P = {'supplier_mode': 'sintetica', 'supplier_account': '210'}
    mov = lambda v, d: {'data': d, 'valor': v, 'descricao': 'DÉB.TIT.COMPE EFETIVADO'}
    s = classificar([mov('-1.000,00', '2026-06-30')], '504', {}, [], P, (), Partes([]), idx)[0]
    assert (s['layer'], s['contra'], s['confidence'], s['nota_ref']) == ('FORNECEDOR', '210', 'MEDIA', '3731')
    assert 'parcela 003/015' in s['reason'] and 'sem baixa no Omie' in s['reason'] and s['history'].endswith('NF 3731')
    # dois títulos de fornecedores diferentes com o mesmo valor e vencimento próximo: não escolhe
    assert classificar([mov('-450,50', '2026-06-29')], '504', {}, [], P, (), Partes([]), idx)[0]['layer'] == 'PENDENTE'
    # vencimento longe do débito: não casa
    assert classificar([mov('-1.000,00', '2026-06-10')], '504', {}, [], P, (), Partes([]), idx)[0]['layer'] == 'PENDENTE'


def test_omie_no_quadro_errado_e_reconhecido_como_notas():
    pytest.importorskip('fastapi')
    from hub_imports import identify_document
    r = identify_document(_omie(LINHAS, 2901.00), 'pivot.xlsx')
    assert r['kind'] == 'notas' and r['omie_titulos'] is True
