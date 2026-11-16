"""v3.0.144: o Comparativo real do Domínio (Grãos da Terra, jan–out/26, consolidado) não traz "Saldo acumulado"."""
import io
from decimal import Decimal
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas


def _pdf():
    buf = io.BytesIO(); W, H = landscape(A4); c = canvas.Canvas(buf, pagesize=(W, H)); c.setFont('Helvetica', 7)
    c.drawString(20, H - 20, 'GRAOS DA TERRA LTDA  CNPJ: 96.701.123/0001-29  COMPARATIVO DE MOVIMENTO  CONSOLIDADO  Período: 01/01/2026 - 31/10/2026')
    meses = [f'{m:02d}/2026' for m in range(1, 11)]
    rights = [330 + 52 * i for i in range(10)]
    for r, m in zip(rights, meses):
        c.drawRightString(r, H - 60, m)
    c.drawString(14, H - 90, '11'); c.drawString(40, H - 90, 'CLIENTES')
    for i, r in enumerate(rights):
        c.drawRightString(r, H - 90, f'{i + 1} 234,56D')
    c.save(); return buf.getvalue()


def test_comparativo_sem_saldo_acumulado_com_dez_meses():
    from dominio_pdf import parse_dominio_pdf
    p = parse_dominio_pdf(_pdf(), 'c.pdf', 'contabil')
    v = {e['competencia']: e['valor'] for e in p.entries}
    assert len(v) == 10 and v['2026-10'] == Decimal('10234.56') and p.scope == 'CONSOLIDADO'
