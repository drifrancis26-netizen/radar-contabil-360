"""Regressões do Comparativo: amostras sintéticas, sem documentos empresariais."""
import calendar
import io
from decimal import Decimal

import pytest
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from dominio_pdf import parse_dominio_pdf
from engine import ValidationError


def sample(months=10, accumulated=False, shift=0, pages=1, change_company=False):
    out = io.BytesIO()
    width, height = landscape(A4)
    pdf = canvas.Canvas(out, pagesize=(width, height))
    for page in range(pages):
        pdf.setFont("Helvetica", 7)
        cnpj = "12.345.678/0001-95" if not (page and change_company) else "98.765.432/0001-98"
        day = calendar.monthrange(2026, months)[1]
        pdf.drawString(14, height - 20, "AMOSTRA SINTETICA CNPJ: " + cnpj +
                       " COMPARATIVO DE MOVIMENTO CONSOLIDADO")
        pdf.drawString(14, height - 34, "Periodo: 01/01/2026 - %02d/%02d/2026" % (day, months))
        rights = [330 + 40 * i for i in range(months)]
        for month, right in enumerate(rights, 1):
            pdf.drawRightString(right, height - 60, "%02d/2026" % month)
        if accumulated:
            pdf.drawString(14, height - 72, "Saldo acumulado")
        pdf.drawString(14, height - 90, str(11 + page))
        pdf.drawString(40, height - 90, "CLIENTES 2026")
        for i, right in enumerate(rights):
            text = "127 494 782,10C" if i == 0 else "1 234,56D"
            pdf.drawRightString(right + (shift if i == months - 1 else 0), height - 90, text)
        pdf.showPage()
    pdf.save()
    return out.getvalue()


@pytest.mark.parametrize("months,accumulated", [(8, False), (9, True), (10, False), (12, True)])
def test_first_month_keeps_all_digits(months, accumulated):
    parsed = parse_dominio_pdf(sample(months, accumulated), "sintetico.pdf", "contabil")
    values = {e["competencia"]: e for e in parsed.entries}
    assert len(values) == months
    assert values["2026-01"]["valor"] == Decimal("127494782.10")
    assert values["2026-01"]["natureza"] == "C"
    assert values["2026-%02d" % months]["valor"] == Decimal("1234.56")
    assert parsed.scope == "CONSOLIDADO"


def test_misaligned_column_fails_closed():
    with pytest.raises(ValidationError):
        parse_dominio_pdf(sample(10, shift=8), "fora_coluna.pdf", "contabil")


def test_cnpj_change_between_pages_is_rejected():
    with pytest.raises(ValidationError, match="CNPJ"):
        parse_dominio_pdf(sample(10, pages=2, change_company=True), "misturado.pdf", "contabil")
