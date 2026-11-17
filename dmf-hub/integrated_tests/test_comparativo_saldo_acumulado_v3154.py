"""v3.0.154: Comparativo de poucos meses traz a coluna "Saldo acumulado" depois do último mês (3 meses + acumulado).
Ela não é mês: serve só para conferir a linha (soma dos meses = acumulado). Dados fictícios."""
import io
from decimal import Decimal
import pytest
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas


def _pdf(linha=('0,00', '3 000,00D', '1 000,00C', '2 000,00D'), titulo_acumulado=True):
    buf = io.BytesIO(); W, H = landscape(A4); c = canvas.Canvas(buf, pagesize=(W, H)); c.setFont('Helvetica', 7)
    c.drawString(20, H - 20, 'EMPRESA FICTICIA LTDA  CNPJ: 96.701.123/0001-29  COMPARATIVO DE MOVIMENTO  Período: 01/08/2026 - 31/10/2026')
    rights = [330, 390, 450]
    for r, m in zip(rights, ('08/2026', '09/2026', '10/2026')):
        c.drawRightString(r, H - 60, m)
    if titulo_acumulado:
        c.drawRightString(540, H - 60, 'Saldo acumulado')
    c.drawString(14, H - 90, '620'); c.drawString(40, H - 90, 'FUNDO FIXO')
    for r, v in zip(rights + [540], linha):
        c.drawRightString(r, H - 90, v)
    c.save(); return buf.getvalue()


def test_le_os_meses_e_confere_pelo_saldo_acumulado():
    from dominio_pdf import parse_dominio_pdf
    p = parse_dominio_pdf(_pdf(), 'c.pdf', 'contabil')
    v = {e['competencia']: (e['valor'], e['natureza']) for e in p.entries}
    assert list(v) == ['2026-08', '2026-09', '2026-10']            # o acumulado não vira um 4º mês
    assert v['2026-09'] == (Decimal('3000.00'), 'D') and v['2026-10'] == (Decimal('1000.00'), 'C')


def test_recusa_linha_em_que_a_soma_dos_meses_nao_bate_com_o_acumulado():
    from dominio_pdf import parse_dominio_pdf
    from engine import ValidationError
    with pytest.raises(ValidationError, match='saldo acumulado'):
        parse_dominio_pdf(_pdf(('0,00', '3 000,00D', '1 000,00C', '2 500,00D')), 'c.pdf', 'contabil')


def test_valor_a_mais_sem_a_coluna_acumulado_continua_recusado():
    from dominio_pdf import parse_dominio_pdf
    from engine import ValidationError
    with pytest.raises(ValidationError, match='valores lidos'):
        parse_dominio_pdf(_pdf(titulo_acumulado=False), 'c.pdf', 'contabil')
