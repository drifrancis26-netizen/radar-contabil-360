"""v3.0.33 — bateria de leitura (gerador, rodado por test_leitura_universal_v333.py). Gera a bateria de extratos e relatórios financeiros: o MESMO conjunto de movimentos em muitos formatos e variações.
Saldo anterior 1.000,00; 5 movimentos; saldo final 151,99. Nomes e valores fictícios."""
import io, os, subprocess, datetime as dt
from decimal import Decimal as D

OUT = os.environ.get('BATERIA_OUT', '/tmp/bateria_leitura')
os.makedirs(OUT, exist_ok=True)
MOV = [('2026-01-02', 'PIX RECEBIDO CLIENTE ALFA LTDA', '1001', D('1500.00')),
       ('2026-01-03', 'PAG BOLETO FORNECEDOR BETA', '2002', D('-320.45')),
       ('2026-01-05', 'TARIFA PACOTE SERVICOS', '', D('-39.90')),
       ('2026-01-06', 'TED ENVIADA GAMA COMÉRCIO', '3003', D('-2000.00')),
       ('2026-01-07', 'RENDIMENTO APLICAÇÃO AUTOMÁTICA', '', D('12.34'))]
SI = D('1000.00')
saldos, s = [], SI
for m in MOV:
    s += m[3]; saldos.append(s)
SF = s


def br(v, mil=True):
    t = f'{abs(v):,.2f}' if mil else f'{abs(v):.2f}'
    return t.replace(',', 'X').replace('.', ',').replace('X', '.')


def dbr(iso, ano4=True):
    y, m, d = iso.split('-'); return f'{d}/{m}/{y if ano4 else y[2:]}'


def w(nome, txt, enc='utf-8'):
    open(os.path.join(OUT, nome), 'wb').write(txt.encode(enc) if isinstance(txt, str) else txt)


CAB = 'BANCO EXEMPLO S.A.\nEXTRATO DE CONTA CORRENTE\nCliente: EMPRESA TESTE LTDA  CNPJ: 11.222.333/0001-81\nAgência: 1234  Conta: 56789-0\nPeríodo: 01/01/2026 a 07/01/2026\n\n'

# ---------------- CSV / TXT
w('b01_ponto_virgula_saldo.csv', 'Data;Histórico;Documento;Valor;Saldo\n' + f'01/01/2026;SALDO ANTERIOR;;;{br(SI)}\n' +
  ''.join(f'{dbr(d)};{h};{doc};{"-" if v < 0 else ""}{br(v)};{br(sd)}\n' for (d, h, doc, v), sd in zip(MOV, saldos)))
w('b02_virgula_ponto_iso.csv', 'Data,Valor,Identificador,Descrição\n' + ''.join(f'{d},{v:.2f},{doc or "x"+d},"{h}"\n' for d, h, doc, v in MOV))
w('b03_credito_debito.csv', 'Data;Descrição;Crédito;Débito;Saldo\n' + ''.join(
    f'{dbr(d)};{h};{br(v) if v > 0 else ""};{br(v) if v < 0 else ""};{br(sd)}\n' for (d, h, doc, v), sd in zip(MOV, saldos)))
w('b04_sufixo_dc.csv', 'Data;Lançamento;Valor\n' + ''.join(f'{dbr(d)};{h};{br(v)} {"D" if v < 0 else "C"}\n' for d, h, doc, v in MOV))
w('b05_menos_no_fim.csv', 'Data;Histórico;Valor\n' + ''.join(f'{dbr(d)};{h};{br(v)}{"-" if v < 0 else ""}\n' for d, h, doc, v in MOV))
w('b06_parenteses.csv', 'Data;Histórico;Valor\n' + ''.join(f'{dbr(d)};{h};{"(" + br(v) + ")" if v < 0 else br(v)}\n' for d, h, doc, v in MOV))
w('b07_cifrao.csv', 'Data;Histórico;Valor (R$)\n' + ''.join(f'{dbr(d)};{h};{"-" if v < 0 else ""}R$ {br(v)}\n' for d, h, doc, v in MOV))
w('b08_tabulacao.txt', 'Data\tHistórico\tValor\n' + ''.join(f'{dbr(d)}\t{h}\t{"-" if v < 0 else ""}{br(v)}\n' for d, h, doc, v in MOV))
w('b09_ano_2_digitos.csv', 'Data;Histórico;Valor\n' + ''.join(f'{dbr(d, False)};{h};{"-" if v < 0 else ""}{br(v)}\n' for d, h, doc, v in MOV))
w('b10_latin1.csv', 'Data;Histórico;Valor\n' + ''.join(f'{dbr(d)};{h};{"-" if v < 0 else ""}{br(v)}\n' for d, h, doc, v in MOV), 'latin-1')
w('b11_utf8_bom.csv', '﻿Data;Histórico;Valor\n' + ''.join(f'{dbr(d)};{h};{"-" if v < 0 else ""}{br(v)}\n' for d, h, doc, v in MOV))
w('b12_cabecalho_saldos_rodape.csv', CAB.replace('\n', ';\n') + 'Data;Histórico;Documento;Valor;Saldo\n' + f';SALDO ANTERIOR;;;{br(SI)}\n' +
  ''.join(f'{dbr(d)};{h};{doc};{"-" if v < 0 else ""}{br(v)};\n{dbr(d)};SALDO DO DIA;;;{br(sd)}\n' for (d, h, doc, v), sd in zip(MOV, saldos)) +
  f';SALDO FINAL;;;{br(SF)}\n;Total de créditos;;{br(D("1512.34"))};\n;Total de débitos;;-{br(D("2360.35"))};\n')
w('b13_coluna_tipo_dc.csv', 'Data;Histórico;Tipo;Valor\n' + ''.join(f'{dbr(d)};{h};{"D" if v < 0 else "C"};{br(v)}\n' for d, h, doc, v in MOV))
w('b14_aspas_virgula_no_texto.csv', 'Data,Descricao,Valor\n' + ''.join(f'{d},"{h}, REF. 01/2026",{v:.2f}\n' for d, h, doc, v in MOV))
w('b15_linhas_vazias_espacos.csv', '\n\nData ; Histórico ; Valor \n\n' + ''.join(f' {dbr(d)} ; {h} ; {"-" if v < 0 else ""}{br(v)} \n\n' for d, h, doc, v in MOV))

# ---------------- XLSX / XLS / HTML
import openpyxl
def planilha(nome, numerico=True, cabecalho=False):
    wb = openpyxl.Workbook(); ws = wb.active
    if cabecalho:
        for l in CAB.strip().split('\n'): ws.append([l])
        ws.append([])
    ws.append(['Data', 'Histórico', 'Documento', 'Valor', 'Saldo'])
    for (d, h, doc, v), sd in zip(MOV, saldos):
        if numerico: ws.append([dt.date.fromisoformat(d), h, doc, float(v), float(sd)])
        else: ws.append([dbr(d), h, doc, ('-' if v < 0 else '') + br(v), br(sd)])
    p = os.path.join(OUT, nome); wb.save(p); return p
planilha('b16_xlsx_numerico.xlsx'); planilha('b17_xlsx_texto.xlsx', numerico=False); p18 = planilha('b18_xlsx_cabecalho.xlsx', cabecalho=True)
for src, dst in (((p18, 'b19_xls_antigo.xls'),) if __import__('shutil').which('soffice') else ()):
    subprocess.run(['soffice', '--headless', '--convert-to', 'xls', '--outdir', '/tmp/xlsconv', src], capture_output=True, timeout=120)
    os.replace('/tmp/xlsconv/' + os.path.basename(src).replace('.xlsx', '.xls'), os.path.join(OUT, dst))
w('b20_html_disfarcado.xls', '<html><head><meta charset="utf-8"></head><body><table><tr><td>Agência: 1234 Conta: 56789-0</td></tr>'
  '<tr><th>Data</th><th>Histórico</th><th>Documento</th><th>Valor</th><th>Saldo</th></tr>' + ''.join(
    f'<tr><td>{dbr(d)}</td><td>{h}</td><td>{doc}</td><td>{"-" if v < 0 else ""}{br(v)}</td><td>{br(sd)}</td></tr>' for (d, h, doc, v), sd in zip(MOV, saldos)) + '</table></body></html>')

# ---------------- OFX
def ofx(v2=False, virgula=False):
    tr = ''.join(f'<STMTTRN><TRNTYPE>{"DEBIT" if v < 0 else "CREDIT"}<DTPOSTED>{d.replace("-", "")}120000[-3:BRT]<TRNAMT>{(f"{v:.2f}").replace(".", ",") if virgula else f"{v:.2f}"}'
                 f'<FITID>{i}{d}<MEMO>{h}' + ('</STMTTRN>' if True else '') for i, (d, h, doc, v) in enumerate(MOV))
    if v2:
        tr = ''.join(f'<STMTTRN><TRNTYPE>{"DEBIT" if v < 0 else "CREDIT"}</TRNTYPE><DTPOSTED>{d.replace("-", "")}</DTPOSTED><TRNAMT>{v:.2f}</TRNAMT>'
                     f'<FITID>{i}{d}</FITID><MEMO>{h}</MEMO></STMTTRN>' for i, (d, h, doc, v) in enumerate(MOV))
        return ('<?xml version="1.0" encoding="UTF-8"?><?OFX OFXHEADER="200" VERSION="211"?><OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>BRL</CURDEF>'
                '<BANKACCTFROM><BANKID>0341</BANKID><BRANCHID>1234</BRANCHID><ACCTID>567890</ACCTID></BANKACCTFROM><BANKTRANLIST><DTSTART>20260101</DTSTART><DTEND>20260107</DTEND>'
                + tr + f'</BANKTRANLIST><LEDGERBAL><BALAMT>{SF:.2f}</BALAMT><DTASOF>20260107</DTASOF></LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>')
    return ('OFXHEADER:100\nDATA:OFXSGML\nVERSION:102\nENCODING:USASCII\nCHARSET:1252\n\n<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>BRL'
            '<BANKACCTFROM><BANKID>0341<BRANCHID>1234<ACCTID>567890</BANKACCTFROM><BANKTRANLIST><DTSTART>20260101<DTEND>20260107\n'
            + tr.replace('<STMTTRN>', '\n<STMTTRN>') + f'\n</BANKTRANLIST><LEDGERBAL><BALAMT>{SF:.2f}<DTASOF>20260107</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>')
w('b21_ofx_sgml.ofx', ofx(), 'cp1252'); w('b22_ofx_xml.ofx', ofx(v2=True)); w('b23_ofx_virgula.ofx', ofx(virgula=True), 'cp1252')

# ---------------- PDF
from reportlab.pdfgen import canvas
def pdf(nome, colunas_cd=False):
    b = io.BytesIO(); c = canvas.Canvas(b); y = 800
    for l in CAB.strip().split('\n'):
        c.setFont('Helvetica', 9); c.drawString(40, y, l); y -= 13
    y -= 8; c.setFont('Helvetica-Bold', 8)
    hdr = ['Data', 'Histórico', 'Documento'] + (['Crédito', 'Débito'] if colunas_cd else ['Valor']) + ['Saldo']
    xs = [40, 100, 330] + ([400, 460] if colunas_cd else [430]) + [520]
    for x, t in zip(xs, hdr): c.drawString(x, y, t)
    y -= 13; c.setFont('Helvetica', 8)
    c.drawString(100, y, 'SALDO ANTERIOR'); c.drawRightString(560, y, br(SI)); y -= 12
    for (d, h, doc, v), sd in zip(MOV, saldos):
        c.drawString(40, y, dbr(d)); c.drawString(100, y, h); c.drawString(330, y, doc)
        if colunas_cd: c.drawRightString(440 if v > 0 else 500, y, br(v))
        else: c.drawRightString(480, y, br(v) + (' D' if v < 0 else ' C'))
        c.drawRightString(560, y, br(sd)); y -= 12
    c.drawString(100, y, 'SALDO FINAL'); c.drawRightString(560, y, br(SF))
    c.showPage(); c.save(); w(nome, b.getvalue())
pdf('b24_pdf_valor_dc.pdf'); pdf('b25_pdf_credito_debito.pdf', colunas_cd=True)

# ---------------- RELATÓRIOS FINANCEIROS (contas pagas/recebidas)
FIN = [('2026-01-02', '2026-01-02', 'CLIENTE ALFA LTDA', 'NF 1001', D('1500.00')), ('2026-01-03', '2025-12-30', 'FORNECEDOR BETA', 'NF 2002', D('-320.45')),
       ('2026-01-06', '2026-01-05', 'GAMA COMERCIO', 'NF 3003', D('-2000.00'))]
w('f01_pagos_recebidos.csv', 'Data pagamento;Pessoa;Documento;Valor\n' + ''.join(f'{dbr(p)};{n};{doc};{"-" if v < 0 else ""}{br(v)}\n' for p, ve, n, doc, v in FIN))
w('f02_colunas_recebido_pago.csv', 'Data;Favorecido;Documento;Recebido;Pago\n' + ''.join(f'{dbr(p)};{n};{doc};{br(v) if v > 0 else ""};{br(v) if v < 0 else ""}\n' for p, ve, n, doc, v in FIN))
wb = openpyxl.Workbook(); ws = wb.active; ws.append(['Vencimento', 'Pagamento', 'Fornecedor/Cliente', 'Documento', 'Valor', 'Situação'])
for p, ve, n, doc, v in FIN: ws.append([dt.date.fromisoformat(ve), dt.date.fromisoformat(p), n, doc, float(v), 'Pago'])
ws.append([dt.date(2026, 1, 9), None, 'DELTA SERVICOS', 'NF 4004', -999.0, 'Cancelado'])
wb.save(os.path.join(OUT, 'f03_xlsx_vencimento_pagamento_cancelado.xlsx'))
w('f04_so_vencimento_sem_baixa.csv', 'Vencimento;Fornecedor;Documento;Valor\n' + ''.join(f'{dbr(ve)};{n};{doc};{br(v)}\n' for p, ve, n, doc, v in FIN))

