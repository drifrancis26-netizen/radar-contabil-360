"""v1.9.4 (protótipo) — reconhecimento do tipo de arquivo para "soltar em qualquer lugar":
notas da Domínio (Acompanhamento de Entradas/Saídas) e Razão não podem cair como financeiro."""
import io

import pytest

pytest.importorskip('reportlab')


def _pdf(*linhas):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.setFont('Helvetica', 9)
    for i, t in enumerate(linhas):
        c.drawString(40, 800 - 14 * i, t)
    c.drawString(40, 400, 'texto suficiente para o leitor considerar o PDF nativo e com conteúdo extraível de verdade')
    c.showPage(); c.save(); return buf.getvalue()


def test_notas_de_saida_e_entrada_sao_notas():
    from hub_imports import identify_document
    assert identify_document(_pdf('GRAOS DA TERRA LTDA', 'ACOMPANHAMENTO DE SAÍDAS', 'RELATÓRIO FINANCEIRO'), 's.pdf')['kind'] == 'notas'
    assert identify_document(_pdf('ACOMPANHAMENTO DE ENTRADAS'), 'e.pdf')['kind'] == 'notas'


def test_razao_da_dominio_nao_e_financeiro():
    from hub_imports import identify_document
    raw = _pdf('Empresa: GRAOS DA TERRA LTDA Folha: 0001', 'RAZÃO', 'Data Número Histórico Cta.C.Part. Filial Débito Crédito Saldo',
               'MOVIMENTAÇÃO FINANCEIRA')
    assert identify_document(raw, 'r.pdf')['kind'] == 'razao'
