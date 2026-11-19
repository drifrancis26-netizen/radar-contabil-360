"""v3.0.69: extratos BB (Consultas), Banco do Nordeste e Santander IBPJ (Documento/Saldo), partes emendadas e zip no lote.
PDFs sintéticos no layout de cada banco; nomes e valores inventados."""
import base64
import io
import zipfile

import pytest
from reportlab.pdfgen import canvas

import extratos_v369 as E
import hub_imports as H
import lote_zip_v369 as LZ
from bancos_v3031 import LeituraBloqueada


def _pdf(paginas):
    b = io.BytesIO()
    c = canvas.Canvas(b)
    for linhas in paginas:
        y = 800
        for l in linhas:
            c.setFont('Helvetica', 6); c.drawString(10, y, l); y -= 9
        c.showPage()
    c.save()
    return b.getvalue()


def bb(final='1.000,00 C'):
    return _pdf([['Consultas - Extrato de conta corrente', 'Cliente - Conta atual', 'Agência 1234-5',
                  'Conta corrente 99887-6EMPRESA TESTE COM DE T L EPP', 'Período do extrato 03 / 2026', 'Lançamentos',
                  'Dt. balancete Dt. movimento Ag. origem Lote Histórico Documento Valor R$ Saldo',
                  '28/02/2026 0000 00000000 Saldo Anterior 500,00 C',
                  '02/03/2026 0000 14397821 Pix - Recebido 21.105.523.083.541 800,00 C',
                  '02/03 11:05 01112547525 CLIENTE UM',
                  '02/03/2026 0000 13105109 Pagamento de Boleto 10.201 300,00 D 1.000,00 C',
                  'FORNECEDOR DOIS LTDA'],
                 ['05/03/2026 0000 14024732 Cielo Vendas Crédito 83.864.286 250,00 C',
                  '06/03/2026 0000 00000351 BB Rende Fácil 9.903 250,00 D 1.000,00 C',
                  'Rende Facil',
                  f'31/03/2026 0000 00000999 S A L D O {final}',
                  'Transação efetuada com sucesso por: J0000000 OPERADOR.']])


def test_bb_le_com_saldo_conferido_e_nome_na_linha_de_baixo():
    r = H.process(bb(), 'bb.pdf', 'bank')
    m = r['metadata']
    assert [(x['data'], x['valor']) for x in r['rows']] == [('2026-03-02', '800,00'), ('2026-03-02', '-300,00'),
                                                           ('2026-03-05', '250,00'), ('2026-03-06', '-250,00')]
    assert r['rows'][1]['favorecido'] == 'FORNECEDOR DOIS LTDA' and 'CLIENTE UM' in r['rows'][0]['descricao']
    assert (m['bank'], m['compe'], m['account'], m['branch'], m['start'], m['end']) == ('BANCO DO BRASIL', '001', '99887-6', '1234-5', '2026-03-01', '2026-03-31')
    assert m['saldo_inicial']['valor'] == '500,00' and m['saldo_final']['valor'] == '1.000,00' and m['titular_impresso'].startswith('EMPRESA TESTE')
    assert H.identify_document(bb(), 'bb.pdf')['kind'] == 'bank'


def test_bb_saldo_que_nao_fecha_bloqueia():
    with pytest.raises(Exception, match='saldo não fecha'):
        H.process(bb(final='999,00 C'), 'bb.pdf', 'bank')


def bnb():
    return _pdf([['Extrato de Conta Corrente - no período', 'Titular:', 'EMPRESA TESTE LTDA', 'Agência/Conta Corrente:',
                  '187 - SALVADOR CENTRO/000012345-6', 'Saldo Anterior: Período: até', 'R$ 100,00 01/03/2026 31/03/2026',
                  'Detalhamento do Extrato', 'Data Histórico Documento Valor R$ Saldo R$',
                  'RECEBIVEIS CARTAO', '02/03/2026 10866 50,00 150,00', 'CREDITO',
                  'PGTO TITULO INTERNET', 'BANK', '03/03/2026 5301 - 120,00 30,00', 'FORNECEDOR XIS', 'LTDA',
                  '04/03/2026 APLICACAO FUNDO BN 52639 - 30,00 0,00',
                  'Detalhamento do Saldo', 'Saldo Disponível R$ 9.999,00']])


def test_banco_do_nordeste_historico_centrado_e_saldo_linha_a_linha():
    r = H.process(bnb(), 'bnb.pdf', 'bank')
    assert [(x['valor'], x['descricao']) for x in r['rows']] == [('50,00', 'RECEBIVEIS CARTAO CREDITO'),
        ('-120,00', 'PGTO TITULO INTERNET BANK FORNECEDOR XIS LTDA'), ('-30,00', 'APLICACAO FUNDO BN')]
    m = r['metadata']
    assert (m['bank'], m['compe'], m['account'], m['saldo_inicial']['valor'], m['saldo_final']['valor']) == ('BANCO DO NORDESTE', '004', '000012345-6', '100,00', '0,00')
    assert not any('9.999' in w for w in m['warnings'][:1])


def santander(ini, fim, saldo_ant, linhas, periodo=('Mar 01', 'Mar 31')):
    cab = ['Internet Banking Empresarial', 'EMPRESA TESTE LTDA Agência: 3670 Conta: 130045874', 'Conta Corrente > Extrato >',
           f'Períodos:Sun {periodo[0]} 00:00:00 GMT-03:00 2026aTue {periodo[1]} 00:00:00 GMT- Data/Hora:06/04/2026às08h27', '03:00 2026',
           'Data Histórico Documento Valor (R$) Saldo (R$)', f'{ini} SALDO ANTERIOR {saldo_ant}']
    return _pdf([cab + linhas + ['Saldo', 'A - Saldo de Conta Corrente 77.777,00']])


P1 = ['02/03/2026 PIX RECEBIDO 11111111111 000000 100,00', '02/03/2026 TARIFA PIX RECEBIDO QR CHECKOUT 000000 -1,00 99,00',
      '10/03/2026 PAGAMENTO DE BOLETO FORNECEDOR A 642485 -50,00', '10/03/2026 PIX RECEBIDO 22222222222 000000 10,00']
P2 = ['10/03/2026 PAGAMENTO DE BOLETO FORNECEDOR A 642485 -50,00', '10/03/2026 PIX RECEBIDO 22222222222 000000 10,00',
      '10/03/2026 PIX RECEBIDO 33333333333 000000 5,00 64,00', '20/03/2026 PIX ENVIADO FULANO 000000 -14,00 50,00',
      '25/03/2026 TARIFA MENSAL 000000 0,00 50,00']


def test_santander_cortado_em_500_bloqueia_e_as_duas_partes_emendam(monkeypatch):
    monkeypatch.setattr(E, 'LIMITE_SANTANDER', 4)
    p1 = santander('01/03/2026', '', '0,00', P1)
    with pytest.raises(LeituraBloqueada, match='só os primeiros 4 lançamentos.*até 10/03'):
        E.ler(p1)
    p2 = santander('10/03/2026', '', '99,00', P2, ('Mar 10', 'Mar 31'))
    z = io.BytesIO()
    with zipfile.ZipFile(z, 'w') as zz:
        zz.writestr('SANT 2.pdf', p2); zz.writestr('SANT 1.pdf', p1)
    r = H.process(z.getvalue(), 'EXTRATO_SANTANDER.zip', 'bank')
    m = r['metadata']
    assert [x['valor'] for x in r['rows']] == ['100,00', '-1,00', '-50,00', '10,00', '5,00', '-14,00', '0,00']   # 10/03 vem inteiro da parte 2
    assert (m['start'], m['end'], m['saldo_inicial']['valor'], m['saldo_final']['valor']) == ('2026-03-01', '2026-03-31', '0,00', '50,00')
    assert 'incompleto' not in m and m['partes'] == ['SANT 1.pdf', 'SANT 2.pdf'] and '2 partes' in m['warnings'][0]


def test_partes_que_nao_emendam_ou_deixam_buraco_bloqueiam(monkeypatch):
    monkeypatch.setattr(E, 'LIMITE_SANTANDER', 4)
    p1 = santander('01/03/2026', '', '0,00', P1)
    errado = santander('10/03/2026', '', '98,00', P2[:2] + ['10/03/2026 PIX RECEBIDO 33333333333 000000 5,00 63,00', '20/03/2026 PIX ENVIADO FULANO 000000 -14,00 49,00'], ('Mar 10', 'Mar 31'))
    with pytest.raises(LeituraBloqueada, match='não emendam'):
        E.juntar([('a.pdf', p1), ('b.pdf', errado)])
    tarde = santander('11/03/2026', '', '59,00', ['20/03/2026 PIX ENVIADO FULANO 000000 -9,00 50,00'], ('Mar 11', 'Mar 31'))
    with pytest.raises(LeituraBloqueada, match='cortado no dia 10/03'):
        E.juntar([('a.pdf', p1), ('b.pdf', tarde)])
    with pytest.raises(LeituraBloqueada, match='Falta a parte seguinte'):
        E.juntar([('a.pdf', p1)])
    with pytest.raises(LeituraBloqueada, match='contas diferentes'):
        E.juntar([('a.pdf', bb()), ('b.pdf', bnb())])


def test_zip_do_lote_separa_por_conta_e_junta_partes(monkeypatch):
    monkeypatch.setattr(E, 'LIMITE_SANTANDER', 4)
    p1 = santander('01/03/2026', '', '0,00', P1)
    p2 = santander('10/03/2026', '', '99,00', P2, ('Mar 10', 'Mar 31'))
    z = io.BytesIO()
    with zipfile.ZipFile(z, 'w') as zz:
        for n, d in (('EXTRATOS/BB.pdf', bb()), ('EXTRATOS/BNB.pdf', bnb()), ('EXTRATOS/SANT1.pdf', p1),
                     ('EXTRATOS/SANT2.pdf', p2), ('EXTRATOS/itau.ofx', b'<OFX></OFX>'), ('__MACOSX/._BB.pdf', b'x')):
            zz.writestr(n, d)
    d = LZ.desempacotar(z.getvalue())
    nomes = [a['nome'] for a in d['arquivos']]
    assert nomes[:2] == ['BB.pdf', 'BNB.pdf'] and nomes[2].startswith('EXTRATO_SANTANDER_130045874_2026-03') and nomes[3] == 'itau.ofx'
    juntos = base64.b64decode(d['arquivos'][2]['b64'])                 # na ordem do zip; as partes no lugar da 1ª
    assert H.identify_document(juntos, nomes[2])['kind'] == 'bank'
    assert len(H.process(juntos, nomes[2], 'bank')['rows']) == 7 and '2 partes' in d['avisos'][0]


def test_zip_sem_extrato_e_limites():
    z = io.BytesIO()
    with zipfile.ZipFile(z, 'w') as zz:
        zz.writestr('leia.docx', b'x')
    with pytest.raises(ValueError, match='não tem extrato'):
        LZ.desempacotar(z.getvalue())


def test_titular_abreviado_do_bb_e_banco_do_nordeste_no_cadastro():
    from bank_adapters import validate_identity
    m = H.process(bb(), 'bb.pdf', 'bank')['metadata']
    # conta ainda sem número: a prévia mostra (o operador confirma o vínculo)
    assert validate_identity(m, ('BANCO DO BRASIL', '001', '', ''), '', 'EMPRESA TESTE COMERCIO DE TORTAS LTDA', allow_unlinked=True)
    with pytest.raises(ValueError):
        validate_identity(m, ('BANCO DO BRASIL', '001', '', ''), '', 'OUTRA EMPRESA LTDA', allow_unlinked=True)
    # conta cadastrada igual: agência + conta com dígito identificam
    assert validate_identity(m, ('BANCO DO BRASIL', '001', '1234-5', '99887-6'), '', 'EMPRESA TESTE COMERCIO DE TORTAS LTDA')
    n = H.process(bnb(), 'bnb.pdf', 'bank')['metadata']
    assert validate_identity(n, ('BNB', '', '187', '000012345-6'), '', 'EMPRESA TESTE LTDA')


def test_so_o_saldo_bloqueia_v3180():
    """v3.0.180: linha que o leitor não entende fica de fora com ATENÇÃO quando o saldo fecha sem ela."""
    import hub_imports as H2
    s = _pdf([['Extrato de Conta Corrente - no período', 'Titular:', 'EMPRESA TESTE LTDA', 'Agência/Conta Corrente:',
               '187 - SALVADOR CENTRO/000012345-6', 'Saldo Anterior: Período: até', 'R$ 100,00 01/03/2026 31/03/2026',
               'Detalhamento do Extrato', 'Data Histórico Documento Valor R$ Saldo R$',
               'RECEBIVEIS CARTAO', '02/03/2026 10866 50,00 150,00', 'CREDITO',
               '02/03/2026 TEXTO ESTRANHO 0,00 RS',
               'PGTO TITULO INTERNET', 'BANK', '03/03/2026 5301 - 120,00 30,00', 'FORNECEDOR XIS', 'LTDA',
               '04/03/2026 APLICACAO FUNDO BN 52639 - 30,00 0,00',
               'Detalhamento do Saldo', 'Saldo Disponível R$ 9.999,00']])
    r = H2.process(s, 'bnb.pdf', 'bank')
    assert r['metadata']['count'] == 3 and r['metadata']['warnings'][0].startswith('Saldo conferido')
    assert any(w.startswith('ATENÇÃO') and 'não entendida' in w for w in r['metadata']['warnings'])
