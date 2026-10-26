"""v3.0.1: relatórios da Domínio com milhar com ponto (9.494,11) ou com espaço (9 494,11).

Depois do Razão (v1.3.1) e das Notas de Entradas/Saídas (v1.9.10), conferência dos outros relatórios: o Comparativo
de Movimento e o Balancete em PDF já liam os dois; a Relação de Líquidos recusava o ponto e o leitor da folha da
conciliação lia "3 180,40" como 180,40. PDFs fictícios gerados no próprio teste."""
import io
from decimal import Decimal

import pytest
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

SEP = pytest.mark.parametrize('sep', ['.', ' '], ids=['ponto', 'espaco'])


def _f(v, sep):
    return v.replace('.', sep)


def comparativo(linhas, meses=('01/2026', '02/2026', '03/2026')):
    buf = io.BytesIO(); W, H = landscape(A4); c = canvas.Canvas(buf, pagesize=(W, H)); c.setFont('Helvetica', 8)
    c.drawString(20, H - 20, 'EMPRESA EXEMPLO LTDA  CNPJ: 96.701.123/0001-29  COMPARATIVO DE MOVIMENTO  Período: 01/01/2026 - 31/03/2026')
    c.drawString(20, H - 32, 'Saldo acumulado')
    rights = [520 + 90 * i for i in range(len(meses))]
    for r, m in zip(rights, meses):
        c.drawRightString(r, H - 60, m)
    y = H - 90
    for cod, desc, vals in linhas:
        c.drawString(14, y, cod); c.drawString(40, y, desc)
        for r, v in zip(rights, vals):
            c.drawRightString(r, y, v)
        y -= 14
    c.save(); return buf.getvalue()


def balancete(linhas):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4); W, H = A4; c.setFont('Helvetica', 9)
    c.drawString(20, H - 30, 'BALANCETE  EMPRESA EXEMPLO LTDA  CNPJ: 96.701.123/0001-29')
    c.drawString(20, H - 44, 'Período: 01/01/2026 - 31/01/2026')
    c.setFont('Helvetica', 7); c.drawString(20, H - 70, 'Código Classificação Descrição Saldo anterior Débito Crédito Saldo atual')
    y = H - 90
    for cod, cl, desc, vals in linhas:
        c.drawString(20, y, cod); c.drawString(50, y, cl); c.drawString(120, y, desc)
        for x, v in zip((330, 400, 470, 540), vals):
            c.drawRightString(x + 50, y, v)
        y -= 12
    c.save(); return buf.getvalue()


def liquidos(linhas, total):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4); W, H = A4; c.setFont('Helvetica', 9)
    c.drawString(20, H - 30, 'EMPRESA EXEMPLO LTDA CNPJ: 96.701.123/0001-29')
    c.drawString(20, H - 44, 'RELAÇÃO GERAL DOS LÍQUIDOS'); c.drawString(20, H - 58, 'Competência: 09/2026')
    c.drawString(20, H - 80, 'Empregados'); y = H - 96
    for cod, nome, v in linhas:
        c.drawString(20, y, cod); c.drawString(60, y, nome); c.drawRightString(500, y, v); y -= 14
    c.drawString(20, y - 10, f'Total da Empresa: {total}')
    c.save(); return buf.getvalue()


FOLHA = [('101', 'MARIA SOUZA SANTOS', '3.180,40'), ('102', 'JOAO LIMA COSTA', '980,00'), ('103', 'ANA PAULA RIBEIRO', '1.000,00')]


@SEP
def test_comparativo_de_movimento(sep):
    from dominio_pdf import parse_dominio_pdf
    raw = comparativo([('11', 'CLIENTES', [_f('9.494,11D', sep), _f('1.234.567,89D', sep), '0,00']),
                       ('48', 'RECEITA', [_f('12.000,00C', sep), '5,10C', '999,99C'])])
    v = {(e['codigo'], e['competencia']): (e['valor'], e['natureza']) for e in parse_dominio_pdf(raw, 'c.pdf', 'contabil').entries}
    assert v[('11', '2026-01')] == (Decimal('9494.11'), 'D') and v[('11', '2026-02')] == (Decimal('1234567.89'), 'D')
    assert v[('48', '2026-01')] == (Decimal('12000.00'), 'C')


@SEP
def test_balancete_pdf(sep):
    from radar_v1 import balance_pdf
    plano = [{'code': '5', 'class_code': '1.1.1.02.001', 'analytical': True}]
    raw = balancete([('5', '1.1.1.02.001', 'BANCO EXEMPLO', [_f('1.000,00D', sep), _f('9.494,11', sep), _f('2.000,00', sep), _f('8.494,11D', sep)])])
    r = balance_pdf(raw, plano)
    assert not r['rejected'] and r['rows'][0]['debito'] == '9494.11' and r['rows'][0]['saldo_atual'] == '8494.11'


@SEP
def test_relacao_de_liquidos(sep):
    from hub_v08 import payroll_pdf
    r = payroll_pdf(liquidos([(c, n, _f(v, sep)) for c, n, v in FOLHA], _f('5.160,40', sep)))
    assert [x['amount'] for x in r['rows']] == ['3180.40', '980.00', '1000.00']
    assert r['metadata']['totals'][0]['amount'] == '5160.40'


@SEP
def test_folha_da_conciliacao(sep):
    from folha_v199 import ler_liquidos
    linhas, total = ler_liquidos(liquidos([(c, n, _f(v, sep)) for c, n, v in FOLHA], _f('5.160,40', sep)), 'liquidos.pdf')
    assert [x['valor'] for x in linhas] == [Decimal('3180.40'), Decimal('980.00'), Decimal('1000.00')]
    assert total == Decimal('5160.40')


def test_folha_so_com_valores_acima_de_mil_nao_perde_o_milhar():
    """Antes: "3 180,40" e "2 000,00" viravam 180,40 e 0,00, e o total "5 180,40" virava 180,40 — a soma batia
    e o valor errado passava sem aviso."""
    from folha_v199 import ler_liquidos
    linhas, total = ler_liquidos(liquidos([('101', 'MARIA SOUZA SANTOS', '3 180,40'), ('102', 'JOAO LIMA COSTA', '2 000,00')], '5 180,40'), 'l.pdf')
    assert [x['valor'] for x in linhas] == [Decimal('3180.40'), Decimal('2000.00')] and total == Decimal('5180.40')
