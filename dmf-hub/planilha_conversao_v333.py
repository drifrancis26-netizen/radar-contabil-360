"""v3.0.33 — extratos e relatórios em .xls (Excel 97-2003) e em "xls" que é HTML (exportação comum de bancos e ERPs).

Os dois são convertidos, só por dentro, para uma planilha .xlsx com as MESMAS células (texto, número e data como vieram),
e seguem pelo leitor de planilhas de sempre, com todas as provas (saldo, totais, datas, sinais). O arquivo original
guardado continua sendo o que o usuário enviou. Nada é arredondado nem adivinhado aqui.
"""
from __future__ import annotations

import io
import re
from html.parser import HTMLParser

OLE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'


_CRIPTO = ('EncryptedPackage'.encode('utf-16-le'), 'EncryptionInfo'.encode('utf-16-le'))


def eh_ole(raw: bytes, nome: str = '') -> bool:
    """Excel 97-2003 (.xls). XLSX com senha também é um contêiner OLE (EncryptedPackage): esse não é convertido, para
    seguir com a mensagem própria de arquivo protegido."""
    if raw[:8] != OLE or str(nome or '').lower().endswith(('.xlsx', '.xlsm')):
        return False
    return not any(m in raw for m in _CRIPTO)


def eh_html(raw: bytes) -> bool:
    ini = raw[:4096].lstrip().lower()
    return (ini.startswith(b'<html') or ini.startswith(b'<!doctype html') or ini.startswith(b'<?xml') and b'<html' in ini
            or ini.startswith(b'<table') or (b'<table' in raw[:65536].lower() and b'<tr' in raw[:65536].lower() and ini.startswith(b'<')))


class _Tabela(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.linhas, self.linha, self.celula, self.span = [], None, None, 1

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.linha = []
        elif tag in ('td', 'th') and self.linha is not None:
            self.celula = []
            try:
                self.span = max(1, min(30, int(dict(attrs).get('colspan') or 1)))
            except ValueError:
                self.span = 1
        elif tag == 'br' and self.celula is not None:
            self.celula.append(' ')

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.celula is not None and self.linha is not None:
            txt = re.sub(r'\s+', ' ', ''.join(self.celula).replace('\xa0', ' ')).strip()
            self.linha.append(txt)
            self.linha.extend([''] * (self.span - 1))
            self.celula = None
        elif tag == 'tr' and self.linha is not None:
            if any(c for c in self.linha):
                self.linhas.append(self.linha)
            self.linha = None
        elif tag == 'table' and self.linhas and self.linhas[-1] != []:
            self.linhas.append([])

    def handle_data(self, data):
        if self.celula is not None:
            self.celula.append(data)


def _texto(raw: bytes) -> str:
    m = re.search(rb'charset=["\']?([\w-]+)', raw[:4096], re.I)
    for enc in ([m.group(1).decode('ascii', 'ignore')] if m else []) + ['utf-8', 'cp1252']:
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode('latin-1')


def grade_html(raw: bytes) -> list[list]:
    p = _Tabela()
    p.feed(_texto(raw))
    p.close()
    linhas = [l for l in p.linhas]
    while linhas and not linhas[-1]:
        linhas.pop()
    if not any(len(l) >= 2 for l in linhas):
        raise ValueError('O arquivo HTML não tem uma tabela com colunas.')
    return linhas


def para_xlsx(raw: bytes, nome: str = '') -> bytes | None:
    """Converte .xls (OLE/BIFF8) ou HTML com tabela em .xlsx. None se não for nenhum dos dois."""
    if eh_ole(raw, nome):
        from planilha_xls import grade
        linhas = grade(raw)
    elif eh_html(raw):
        linhas = grade_html(raw)
    else:
        return None
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Planilha'
    for l in linhas:
        ws.append([c if c != '' else None for c in l] if l else [])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()
