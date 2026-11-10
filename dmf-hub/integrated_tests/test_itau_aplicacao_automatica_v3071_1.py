"""v3.0.71.1 — Itaú "Extrato Unificado" com aplicação automática (SALDO MOVIMENTAÇÃO CONTA / SALDO APLIC. AUT.).
PDF sintético no mesmo leiaute (posições das colunas do extrato real). Nenhum dado de cliente."""
import io

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from bank_adapters import itau_lancamentos

TOPO = 841.875


def _pdf(linhas, anterior='0,00', periodo=('01/09/2026', '30/09/2026')):
    b = io.BytesIO(); c = canvas.Canvas(b, pagesize=A4); c.setFont('Helvetica', 8)
    t = lambda x, y, s, dir=False: (c.drawRightString if dir else c.drawString)(x, TOPO - y, s)
    t(34, 87, 'EMPRESA FICTICIA SAUDE LTDA CNPJ 11.222.333/0001-81'); t(436, 87, 'Agência 1234 Conta 0012345-6')
    t(34, 181, f'Lançamentos do período: {periodo[0]} até {periodo[1]}')
    for x, s in ((35, 'Data'), (89, 'Lançamentos'), (226, 'Razão Social'), (362, 'CNPJ/CPF')):
        t(x, 207, s)
    t(507, 207, 'Valor (R$)', True); t(560, 207, 'Saldo (R$)', True)
    t(35, 220, '31/08/2026'); t(89, 220, 'SALDO ANTERIOR'); t(560, 220, anterior, True)
    y = 233
    for data, lanc, valor, saldo in linhas:
        t(35, y, data); t(89, y, lanc)
        if valor: t(507, y, valor, True)
        if saldo: t(560, y, saldo, True)
        y += 12.5
    t(34, y + 20, 'Saldo da conta corrente'); t(34, y + 32, 'SALDO TOTAL DISPONÍVEL'); t(560, y + 32, '9.999,99', True)
    t(34, y + 44, 'Em caso de dúvidas acesse itau.com.br/empresas')
    c.save(); return b.getvalue()


SETEMBRO = [
    ('01/09/2026', 'SISPAG DIVERSOS', '-500,00', ''),
    ('01/09/2026', 'RES APLIC AUT MAIS', '499,90', ''),
    ('01/09/2026', 'RENDIMENTOS REND PAGO APLIC AUT MAIS', '0,10', ''),
    ('01/09/2026', 'SALDO TOTAL DISPONÍVEL DIA', '', '79.776,65'),
    ('01/09/2026', 'SALDO MOVIMENTAÇÃO CONTA', '', '1,00'),
    ('01/09/2026', 'SALDO APLIC. AUT.', '', '79.775,65'),
    ('02/09/2026', 'SALDO APLIC. AUT.', '', '79.775,65'),
    ('03/09/2026', 'PIX RECEBIDO CLIENTE', '10.000,00', ''),
    ('03/09/2026', 'APL APLIC AUT MAIS', '-10.000,00', ''),
    ('03/09/2026', 'SALDO TOTAL DISPONÍVEL DIA', '', '89.776,65'),
    ('03/09/2026', 'SALDO MOVIMENTAÇÃO CONTA', '', '1,00'),
    ('03/09/2026', 'SALDO APLIC. AUT.', '', '89.775,65'),
]


def test_saldo_anterior_da_conta_corrente():
    r = itau_lancamentos(_pdf(SETEMBRO, anterior='1,00'))
    m = r['metadata']
    assert len(r['rows']) == 5 and m['saldo_final'] == {'data': '2026-09-03', 'valor': '1,00'} and m['start'] == '2026-09-01'
    assert [x['valor'] for x in r['rows']] == ['-500,00', '499,90', '0,10', '10000,00', '-10000,00']
    assert any('aplicação automática' in w for w in m['warnings']) and any('79775,65' in w or '89775,65' in w for w in m['warnings'])


def test_saldo_anterior_impresso_como_total_ancora_a_conta():
    # setembro começa com o saldo TOTAL de 31/08 (conta 1,00 + aplicação 80.276,55 - 1,00): a cadeia do total confere;
    # a da conta corrente é ancorada no 1º saldo impresso dela, e isso fica dito
    r = itau_lancamentos(_pdf(SETEMBRO, anterior='80.276,55'))
    assert any('ancorado' in w for w in r['metadata']['warnings']) and r['metadata']['saldo_final']['valor'] == '1,00'


@pytest.mark.parametrize('troca,trecho', [
    (('01/09/2026', 'SALDO MOVIMENTAÇÃO CONTA', '', '2,00'), 'saldo'),          # conta não fecha (nem o total) no 1º dia
    (('03/09/2026', 'SALDO TOTAL DISPONÍVEL DIA', '', '89.776,75'), 'saldo total'),
    (('03/09/2026', 'SALDO APLIC. AUT.', '', '89.770,00'), 'aplicação'),        # total ≠ conta + aplicação
])
def test_qualquer_saldo_que_nao_fecha_bloqueia(troca, trecho):
    ls = [troca if (x[0], x[1]) == troca[:2] else x for x in SETEMBRO]
    with pytest.raises(ValueError, match='não fecha|≠') as e:
        itau_lancamentos(_pdf(ls, anterior='1,00'))
    assert trecho in str(e.value) or '≠' in str(e.value)


def test_linha_perdida_bloqueia():
    ls = [x for x in SETEMBRO if x[1] != 'RENDIMENTOS REND PAGO APLIC AUT MAIS']
    with pytest.raises(ValueError, match='não fecha'):
        itau_lancamentos(_pdf(ls, anterior='1,00'))


def test_extrato_sem_aplicacao_continua_igual():
    ls = [('01/09/2026', 'SISPAG DIVERSOS', '-500,00', ''), ('01/09/2026', 'PIX RECEBIDO CLIENTE', '1.000,00', ''),
          ('01/09/2026', 'SALDO TOTAL DISPONÍVEL DIA', '', '1.500,00')]
    r = itau_lancamentos(_pdf(ls, anterior='1.000,00'))
    assert r['metadata']['saldo_final']['valor'] == '1500,00' and not any('aplicação' in w for w in r['metadata']['warnings'])
    with pytest.raises(ValueError, match='não fecha'):
        itau_lancamentos(_pdf(ls[:2] + [('01/09/2026', 'SALDO TOTAL DISPONÍVEL DIA', '', '1.400,00')], anterior='1.000,00'))
