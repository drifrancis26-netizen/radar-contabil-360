"""PDFs fictícios no layout da Receita (DARF da DCTFWeb e Comprovante de Arrecadação do e-CAC)."""
import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

W, H = A4


def _br(v):
    return f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def documento(c, origem, cnpj, numero, venc, itens, arrec='', total=None, periodo='Março/2026'):
    y = H - 50
    c.setFont('Helvetica-Bold', 11)
    c.drawString(40, y, 'Comprovante de Arrecadação' if origem == 'comprovante' else 'Documento de Arrecadação de Receitas Federais')
    c.setFont('Helvetica', 8)
    y -= 30
    c.drawString(40, y, 'CNPJ'); c.drawString(160, y, 'Razão Social')
    y -= 11
    c.drawString(40, y, cnpj); c.drawString(160, y, 'EMPRESA EXEMPLO LTDA')
    y -= 20
    c.drawString(40, y, 'Período de Apuração'); c.drawString(160, y, 'Data de Vencimento'); c.drawString(280, y, 'Número do Documento')
    y -= 11
    c.drawString(40, y, periodo); c.drawString(160, y, venc); c.drawString(280, y, numero)
    if arrec:
        y -= 20
        c.drawString(40, y, 'Data de Arrecadação'); c.drawString(160, y, 'Banco'); y -= 11
        c.drawString(40, y, arrec); c.drawString(160, y, '001 - BANCO EXEMPLO')
    else:
        y -= 20
        c.drawString(40, y, 'Pagar este documento até'); y -= 11; c.drawString(40, y, venc)
    y -= 26
    c.setFont('Helvetica-Bold', 9); c.drawString(40, y, 'Composição do Documento de Arrecadação'); c.setFont('Helvetica', 8)
    y -= 16
    for x, t in ((40, 'Código'), (85, 'Denominação'), (345, 'Principal'), (412, 'Multa'), (465, 'Juros'), (525, 'Total')):
        c.drawString(x, y, t)
    soma = 0
    for cod, nome, p, m, j in itens:
        y -= 13
        t = p + m + j; soma += t
        c.drawString(40, y, cod)
        partes = nome.split('|')
        c.drawString(85, y, partes[0])
        for xr, v in ((376, p), (432, m), (486, j), (546, t)):
            if v or xr in (376, 546):
                c.drawRightString(xr, y, _br(v))
        for extra in partes[1:]:
            y -= 10; c.drawString(85, y, extra)
    y -= 15
    c.drawString(40, y, 'Totais')
    c.drawRightString(546, y, _br(total if total is not None else soma))
    y -= 22
    c.drawString(40, y, 'Valor Total do Documento'); y -= 11
    c.drawString(40, y, _br(total if total is not None else soma))
    c.showPage()


def pdf(*docs):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4)
    for d in docs:
        documento(c, **d)
    c.save()
    return buf.getvalue()


GUIA = dict(origem='darf', cnpj='96.701.123/0001-29', numero='07.18.26093.1234567-8', venc='20/04/2026',
            itens=[('1082', 'CP SEGURADOS - CONTRIBUIÇÃO DOS SEGURADOS|EMPREGADOS', 8000.00, 0, 0),
                   ('0561', 'IRRF - RENDIMENTO DO TRABALHO ASSALARIADO', 2000.00, 0, 0)])
COMPROVANTE = dict(origem='comprovante', cnpj='96.701.123/0001-29', numero='07182609398765432', venc='20/03/2026', arrec='23/03/2026',
                   itens=[('1138', 'CP PATRONAL - EMPRESAS EM GERAL', 3000.00, 60.00, 9.30),
                          ('5952', 'RETENÇÃO CONTRIBUIÇÕES - PIS/COFINS/CSLL', 465.00, 0, 0)])
