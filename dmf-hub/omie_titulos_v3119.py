"""v3.0.119: relatório do Omie "Contas a Pagar" / "Contas a Receber" (exportado em Excel) como títulos que IDENTIFICAM o
fornecedor/cliente na conciliação.

Uso: o financeiro do Omie costuma estar sem baixa; o débito do boleto no banco ("DÉB.TIT.COMPE EFETIVADO") não diz quem
recebeu. Se o valor do débito é o de UM título em aberto, com vencimento a poucos dias do débito, a conciliação sugere o
fornecedor e cita a NF — com aviso de que o título continua em aberto no Omie. Nada é baixado nem aprovado sozinho.

Formato lido (cabeçalho na 2ª linha, como o Omie exporta): Minha Empresa (CNPJ), CNPJ/CPF, Razão Social, Emissão,
Vencimento, Previsão, Nota Fiscal, Parcela, Categoria, Conta Corrente, Valor Líquido, Valor Pago, A Pagar | A Receber.
Os valores vêm negativos em Contas a Pagar. A linha logo abaixo do cabeçalho traz os totais do Omie: a soma das linhas
tem que bater com ela; senão a importação é bloqueada.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from decimal import Decimal

Z = Decimal('0')


def _n(s):
    import unicodedata
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().strip().upper()


def _dec(v):
    if v is None or v == '':
        return Z
    if isinstance(v, (int, float)):
        return Decimal(str(v)).quantize(Decimal('0.01'))
    s = str(v).strip().replace('R$', '').replace(' ', '')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    return Decimal(s).quantize(Decimal('0.01'))


def _iso(v):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', str(v or ''))
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else ''


def eh_omie(raw: bytes) -> bool:
    if not raw.startswith(b'PK\x03\x04'):
        return False
    try:
        return _cabecalho(raw) is not None
    except Exception:
        return False


def _cabecalho(raw):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    linhas = list(ws.iter_rows(min_row=1, max_row=6, values_only=True))
    for i, r in enumerate(linhas):
        cols = [_n(c) for c in r]
        if 'RAZAO SOCIAL' in cols and 'VENCIMENTO' in cols and 'MINHA EMPRESA (CNPJ)' in cols and ('A PAGAR' in cols or 'A RECEBER' in cols):
            titulo = _n(next((c for c in (linhas[0] if i else []) if c), '')) if i else ''
            return wb, ws, i + 1, cols, titulo
    return None


def ler(raw: bytes) -> dict:
    cab = _cabecalho(raw)
    if not cab:
        raise ValueError('Planilha do Omie não reconhecida: esperava o relatório "Contas a Pagar" ou "Contas a Receber" exportado em Excel')
    wb, ws, lin_cab, cols, titulo = cab
    pagar = 'A PAGAR' in cols
    tipo = 'entradas' if pagar else 'saidas'       # a pagar = fornecedores; a receber = clientes
    ix = {c: k for k, c in enumerate(cols) if c}

    def col(r, nome):
        k = ix.get(nome)
        return r[k] if k is not None and k < len(r) else None
    aberto_col = 'A PAGAR' if pagar else 'A RECEBER'
    titulos, total_impresso, cnpjs = [], None, set()
    for r in ws.iter_rows(min_row=lin_cab + 1, values_only=True):
        if not any(c not in (None, '') for c in r):
            continue
        if col(r, 'MINHA EMPRESA (CNPJ)') in (None, '') and col(r, 'RAZAO SOCIAL') in (None, ''):
            if total_impresso is None:                      # linha de totais do Omie (logo abaixo do cabeçalho)
                total_impresso = abs(_dec(col(r, aberto_col)))
            continue
        cnpjs.add(re.sub(r'\D', '', str(col(r, 'MINHA EMPRESA (CNPJ)') or '')))
        nf = str(col(r, 'NOTA FISCAL') or '').strip()
        nf = '' if nf.upper() in ('N/D', '') else nf.lstrip('0')
        aberto = abs(_dec(col(r, aberto_col)))
        liquido = abs(_dec(col(r, 'VALOR LIQUIDO')))
        titulos.append({'data': _iso(col(r, 'VENCIMENTO')), 'vencimento': _iso(col(r, 'VENCIMENTO')),
                        'emissao': _iso(col(r, 'EMISSAO')), 'previsao': _iso(col(r, 'PREVISAO')),
                        'numero': nf, 'parcela': str(col(r, 'PARCELA') or ''), 'serie': '',
                        'parte_nome': re.sub(r'\s+', ' ', str(col(r, 'RAZAO SOCIAL') or '')).strip(),
                        'parte_documento': re.sub(r'\D', '', str(col(r, 'CNPJ/CPF') or '')),
                        'parte_codigo': '', 'categoria': str(col(r, 'CATEGORIA') or ''),
                        'conta_corrente': str(col(r, 'CONTA CORRENTE') or ''),
                        'valor': str(aberto), 'valor_liquido': str(liquido or aberto), 'valor_pago': str(abs(_dec(col(r, 'VALOR PAGO')))),
                        'cfop': '', 'zerada': aberto == 0, 'origem': 'Omie (título em aberto)'})
    wb.close()
    if not titulos:
        raise ValueError('Relatório do Omie sem títulos')
    soma = sum((Decimal(t['valor']) for t in titulos), Z)
    if total_impresso is not None and soma != total_impresso:
        raise ValueError(f'Relatório do Omie: soma dos títulos {soma} não bate com o total da planilha {total_impresso}; importação bloqueada')
    cnpjs.discard('')
    if len({c[:8] for c in cnpjs}) != 1:
        raise ValueError('Relatório do Omie com mais de uma empresa (raiz de CNPJ diferente); exporte uma empresa por vez')
    cnpj = sorted(cnpjs)[0]
    fmt = f'{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}'
    datas = sorted(t['vencimento'] for t in titulos if t['vencimento'])
    return {'kind': 'fiscal', 'tipo': tipo, 'notas': titulos, 'metadata': {
        'source': 'OMIE_CONTAS_A_' + ('PAGAR' if pagar else 'RECEBER'), 'relatorio': 'omie_titulos', 'cnpj': fmt,
        'cnpjs': sorted(cnpjs), 'company_detected': '', 'start': datas[0] if datas else '', 'end': datas[-1] if datas else '',
        'count': len(titulos), 'zeradas': sum(1 for t in titulos if t['zerada']), 'total_geral': str(soma), 'soma_notas': str(soma),
        'blocos_conferidos': 1 if total_impresso is not None else 0, 'linhas_sobrepostas': 0,
        'warnings': ['Títulos do Omie (em aberto): servem para identificar fornecedor/cliente e a NF quando o valor do banco é o de um '
                     'título com vencimento próximo. Não comprovam pagamento e nada é baixado.'],
        'requires_review': True}}
