"""v3.0.1: Relação Geral dos Líquidos da Domínio com identidade antes do líquido, código de 1 dígito e o total no fim
da linha "Empregados: 42 ... Total da Empresa: 68 023,00". PDF fictício gerado no teste.

Erros que este arquivo provocava: "0922489343 677,00" lido como 343 677,00 (leitor da conciliação), total não
encontrado ("sem total", soma sem conferência) e funcionários com código de 1 dígito fora da soma (Relação de
Líquidos, que bloqueava o arquivo)."""
import io
from decimal import Decimal

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

EMPREGADOS = [('44', 'ANA PAULA EXEMPLO', '0922489343', '677,00'), ('30', 'BRUNO EXEMPLO JUNIOR', '85799485505', '1 201,00'),
              ('12', 'CARLA EXEMPLO', '', '1 015,00'), ('9', 'DIEGO EXEMPLO DA CRUZ', '075297450', '2 407,00'),
              ('22', 'ELISA EXEMPLO DE SOUZA', '5481546', '3 768,00'), ('1', 'FABIO EXEMPLO BEZERRA', '0921389930', '1 553,00')]
TOTAL = Decimal('10621.00')


def relacao(sep=' '):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4); W, H = A4; c.setFont('Helvetica', 8)
    y = H - 30
    for t in ('Empresa: EMPRESA EXEMPLO LTDA Página: 1 / 1', 'CNPJ: 96.701.123/0001-29 Emissão: 26/10/2026',
              'Cálculo: Folha Mensal', 'Competência: 08/2026', 'RELAÇÃO GERAL DOS LÍQUIDOS', 'Código Nome do empregado Identidade Valor', 'Empregados'):
        c.drawString(20, y, t); y -= 14
    for cod, nome, ident, valor in EMPREGADOS:
        c.drawRightString(40, y, cod); c.drawString(50, y, nome)
        if ident:
            c.drawString(330, y, ident)
        c.drawRightString(520, y, valor.replace(' ', sep)); y -= 12
    c.drawString(20, y - 6, 'Empregados: 6 Estagiários: 0 Contribuintes: 0 Total da Empresa: ' + '10 621,00'.replace(' ', sep))
    c.drawString(20, y - 20, '(dez mil seiscentos e vinte e um reais )')
    c.save(); return buf.getvalue()


@pytest.mark.parametrize('sep', [' ', '.'], ids=['espaco', 'ponto'])
def test_leitor_da_conciliacao(sep):
    from folha_v199 import ler_liquidos
    linhas, total = ler_liquidos(relacao(sep), 'liquidos.pdf')
    assert total == TOTAL and sum(x['valor'] for x in linhas) == TOTAL and len(linhas) == 6
    v = {x['nome']: x['valor'] for x in linhas}
    assert v['ANA PAULA EXEMPLO'] == Decimal('677.00') and v['FABIO EXEMPLO BEZERRA'] == Decimal('1553.00')


@pytest.mark.parametrize('sep', [' ', '.'], ids=['espaco', 'ponto'])
def test_relacao_de_liquidos(sep):
    from hub_v08 import payroll_pdf
    r = payroll_pdf(relacao(sep))
    assert r['metadata']['totals'] == [{'competence': '2026-08', 'amount': '10621.00', 'count': 6}]
    nomes = {x['code']: x['name'] for x in r['rows']}
    assert nomes['1'] == 'FABIO EXEMPLO BEZERRA' and nomes['22'] == 'ELISA EXEMPLO DE SOUZA'
