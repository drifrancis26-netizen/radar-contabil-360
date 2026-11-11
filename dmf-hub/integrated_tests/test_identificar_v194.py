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


# ------------------------------------------------------------------ plano de contas (SC AGRO, v1.9.4)

def test_plano_aceita_classificacao_repetida_em_duas_analiticas_com_aviso():
    from hub_setup import normalize_plan
    rows = [('1', '1', 'ATIVO', 'SINTETICA'), ('2', '1.1', 'CIRCULANTE', 'SINTETICA'),
            ('489', '1.1.1', 'CONTRIBUICAO SOCIAL RETIDA', 'ANALITICA'), ('1657', '1.1.1', 'IRRF RETIDO', 'ANALITICA')]
    out = normalize_plan(rows, 't')
    assert {x['code'] for x in out if x['class_code'] == '1.1.1'} == {'489', '1657'}
    assert all(x['analytical'] for x in out if x['class_code'] == '1.1.1')


def test_plano_bloqueia_classificacao_repetida_com_subcontas_e_codigo_repetido():
    from hub_setup import normalize_plan
    with pytest.raises(ValueError, match='repetida em contas que têm subcontas'):
        normalize_plan([('1', '1', 'ATIVO', ''), ('2', '1', 'OUTRO ATIVO', ''), ('3', '1.1', 'FILHA', '')], 't')
    with pytest.raises(ValueError, match='Código reduzido duplicado'):
        normalize_plan([('1', '1', 'ATIVO', ''), ('1', '2', 'PASSIVO', '')], 't')


def test_plano_pdf_dominio_com_classificacao_repetida_traz_aviso():
    from hub_v08 import parse_pdf_plan
    # v3.0.19.1: desde a v3.0.18 o Plano Domínio exige o CNPJ da empresa no cabeçalho (sintético)
    linhas = ['EMPRESA SINTETICA LTDA', 'CNPJ: 11.222.333/0001-81', 'PLANO DE CONTAS', 'Código T Classificação Nome Grau',
              '1 S 1 ATIVO 1', '2 S 1.1 ATIVO CIRCULANTE 2']
    linhas += [f'{100 + i} 1.1.{i} CONTA {i} 3' for i in range(1, 50)]
    linhas += ['489 1.1.99 CONTRIBUICAO SOCIAL RETIDA 3', '1657 1.1.99 IRRF RETIDO 3']
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.setFont('Helvetica', 8)
    for i, t in enumerate(linhas):
        if i and i % 55 == 0:
            c.showPage(); c.setFont('Helvetica', 8)
        c.drawString(40, 800 - 14 * (i % 55), t)
    c.showPage(); c.save()
    r = parse_pdf_plan(buf.getvalue())
    assert r['metadata']['classificacoes_repetidas'] == ['1.1.99'] and '489 CONTRIBUICAO' in r['metadata']['warning']
    assert r['metadata']['count'] == 53


def _plano_pdf(cabecalho, contas):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.setFont('Helvetica', 8)
    for i, t in enumerate(cabecalho + ['PLANO DE CONTAS', 'Código T Classificação Nome Grau'] + contas):
        if i and i % 55 == 0:
            c.showPage(); c.setFont('Helvetica', 8)
        c.drawString(40, 800 - 14 * (i % 55), t)
    c.showPage(); c.save()
    return buf.getvalue()


_CONTAS = ['1 S 1 ATIVO 1', '2 S 1.1 ATIVO CIRCULANTE 2'] + [f'{100 + i} 1.1.{i} CONTA {i} 3' for i in range(1, 60)]


def test_plano_pdf_dominio_sem_cnpj_no_cabecalho_nao_importa():
    """v3.0.18: sem CNPJ no cabeçalho, nada é importado (não dá para conferir a empresa)."""
    import pytest
    from hub_v08 import parse_pdf_plan
    with pytest.raises(ValueError, match='CNPJ da empresa não identificado'):
        parse_pdf_plan(_plano_pdf(['EMPRESA SINTETICA LTDA'], _CONTAS))


def test_plano_pdf_dominio_ignora_cnpj_dentro_da_descricao_de_conta():
    """CNPJ de terceiro escrito numa conta não vira titular do plano."""
    from hub_v08 import parse_pdf_plan
    contas = _CONTAS + ['900 1.1.90 FUNDO XYZ CNPJ: 99.888.777/0001-66 3']
    r = parse_pdf_plan(_plano_pdf(['EMPRESA SINTETICA LTDA', 'CNPJ: 11.222.333/0001-81'], contas))
    assert r['metadata']['cnpj'] == '11.222.333/0001-81'


def test_plano_pdf_dominio_com_dois_cnpjs_no_cabecalho_nao_importa():
    import pytest
    from hub_v08 import parse_pdf_plan
    with pytest.raises(ValueError, match='CNPJs de empresas diferentes'):
        parse_pdf_plan(_plano_pdf(['CNPJ: 11.222.333/0001-81', 'CNPJ: 99.888.777/0001-66'], _CONTAS))
