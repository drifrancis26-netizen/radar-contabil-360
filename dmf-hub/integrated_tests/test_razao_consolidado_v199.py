"""v1.9.9 — Razão consolidado: a linha do CNPJ traz também "Emissão: dd/mm/aaaa"; a data não pode entrar no CNPJ.
Colunas "Cta.C.Part." e "Filial" lidas pela posição do cabeçalho. PDF sintético."""
import io

import pytest

import razao_dominio as R


def _pdf():
    pytest.importorskip('reportlab')
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(595, 842)); c.setFont('Helvetica', 7)
    def t(x, y, s, d=False): (c.drawRightString if d else c.drawString)(x, 842 - y, s)
    t(0, 20, 'Empresa:'); t(70, 20, 'EMPRESA TESTE LTDA'); t(475, 20, 'Folha:'); t(561, 20, '0001', True)
    t(0, 30, 'C.N.P.J.:'); t(70, 30, '11.222.333/0001-81'); t(475, 30, 'Emissão:'); t(561, 30, '23/10/2026', True)
    t(0, 40, 'Período:'); t(70, 40, '01/01/2026 - 30/09/2026'); t(0, 50, 'CONSOLIDADO')
    for x, s in ((10, 'Data'), (47, 'Número'), (90, 'Histórico'), (287, 'Cta.C.Part.'), (341, 'Filial'), (389, 'Débito'), (447, 'Crédito'), (506, 'Saldo-Exercício')):
        t(x, 70, s)
    t(0, 82, 'Conta:'); t(53, 82, '702'); t(69, 82, '-'); t(76, 82, '1.1.2.01.0102'); t(210, 82, 'CLIENTE ALFA LTDA')
    t(81, 92, 'SALDO ANTERIOR'); t(565, 92, '0,00', True)
    t(0, 104, '05/01/2026'); t(51, 104, '1161870'); t(81, 104, 'TRANSFERENCIA PIX'); t(328, 104, '550', True); t(362, 104, '52', True)
    t(476, 104, '98 219,30', True); t(565, 104, '98 219,30C', True)
    t(0, 116, '21/05/2026'); t(51, 116, '710565'); t(81, 116, 'VENDA NF 27621'); t(328, 116, '408', True); t(362, 116, '1363', True)
    t(415, 116, '100 000,00', True); t(565, 116, '1 780,70D', True)
    c.showPage(); c.save()
    return buf.getvalue()


def test_cnpj_com_data_de_emissao_na_mesma_linha_e_colunas_do_consolidado():
    r = R.ler(_pdf())
    assert r['metadata']['cnpj'] == '11222333000181'
    assert r['conferido'], r['avisos']
    l = r['contas'][0]['lancamentos']
    assert [(e['contrapartida'], e['filial']) for e in l] == [('550', '52'), ('408', '1363')]
    from decimal import Decimal
    assert l[1]['debito'] == Decimal('100000.00') and l[0]['credito'] == Decimal('98219.30')
