"""v3.0.201 — leitura do relatório de estoque que o cliente manda (quantidades por produto, com prova).

Formatos lidos:
  * "Relatório de Histórico de Produtos" (Gerente MAX e parecidos): cabeçalho com empresa/CNPJ/período, quadro
    "Resumo" (saldo anterior, total de entradas, total de saídas, quantidade em estoque) e as movimentações
    (Tipo, Data, Nº Doc., Histórico, Vl. Unit., Entrada, Saída, Saldo). Um PDF pode trazer um ou mais produtos.
  * Planilha (CSV/XLSX) de posição de estoque: uma linha por produto, com colunas reconhecidas pelo cabeçalho
    (produto/descrição, código, quantidade, custo unitário, valor total).

Prova da leitura (sem ela nada é gravado): saldo anterior + entradas − saídas = quantidade em estoque do resumo,
e o saldo de cada linha confere com a linha anterior. Universal: nada aqui conhece um cliente específico.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from decimal import Decimal, InvalidOperation

Z = Decimal(0)
NUM = r'-?\d{1,3}(?:\.\d{3})*,\d+|-?\d+,\d+'
_LINHA = re.compile(rf'^\s*(?P<tipo>[A-Za-zÀ-ú][A-Za-zÀ-ú .\-/]{{1,40}}?)\s+(?P<data>\d{{2}}/\d{{2}}/\d{{4}})\s+(?P<doc>\S+)\s+(?P<hist>.*?)\s+'
                    rf'(?P<vu>{NUM})\s+(?P<ent>{NUM})\s+(?P<sai>{NUM})\s+(?P<sld>{NUM})\s*$')
_RES = {'anterior': re.compile(rf'Saldo Anterior:\s*({NUM})'), 'entradas': re.compile(rf'Total Entradas:\s*({NUM})'),
        'saidas': re.compile(rf'Total Sa[ií]das:\s*({NUM})'), 'final': re.compile(rf'Qtde\.? Estoque:\s*({NUM})')}
_PROD = re.compile(r'Produto:\s*(?P<nome>.+?)\s*-\s*Ref\.?:\s*(?P<ref>\S+)')
_PER = re.compile(r'Per[ií]odo:\s*(\d{2}/\d{2}/\d{4})\s*(?:à|a|até)\s*(\d{2}/\d{2}/\d{4})')
_CNPJ = re.compile(r'CNPJ:\s*(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2})')
ENTRADA_TIPOS = ('COMPRA', 'ENTRADA', 'DEVOLUCAO DE VENDA', 'DEV. VENDA', 'TRANSF. ENTRADA', 'PRODUCAO', 'AJUSTE ENTRADA')


class ErroLeitura(ValueError):
    pass


def dec(t) -> Decimal:
    if t is None or t == '': return Z
    if isinstance(t, (int, float, Decimal)): return Decimal(str(t))
    s = str(t).strip().replace('R$', '').replace(' ', '')
    if ',' in s: s = s.replace('.', '').replace(',', '.')
    try: return Decimal(s)
    except InvalidOperation: raise ErroLeitura(f'Número ilegível: {t}')


def sem_acento(t) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', str(t or '')) if unicodedata.category(c) != 'Mn').upper().strip()


def _iso(d):
    dd, mm, aa = d.split('/'); return f'{aa}-{mm}-{dd}'


def local_do_nome(filename: str) -> str:
    """Rótulo do local/estado a partir do caminho ou do nome do arquivo ("BA/BA - MILHO OUT.pdf" → "BA").
    Serve para separar relatórios do mesmo produto emitidos por local; vazio quando o nome não diz."""
    partes = [p for p in re.split(r'[\\/]', filename or '') if p]
    if len(partes) >= 2 and re.fullmatch(r'[A-Za-z0-9 _-]{1,20}', partes[-2]): return partes[-2].strip().upper()
    m = re.match(r'^\s*([A-Za-z0-9]{1,6})\s+-\s+', partes[-1] if partes else '')
    return m.group(1).upper() if m else ''


def ler_historico_produtos(texto: str, filename: str = '') -> list[dict]:
    """Lê o texto (pdftotext -layout) do Relatório de Histórico de Produtos. Devolve um item por produto."""
    if 'Hist' not in texto or 'Produto' not in texto:
        raise ErroLeitura('Este PDF não parece um relatório de histórico/movimentação de produtos')
    cnpj = (_CNPJ.search(texto) or [None, ''])[1]
    per = _PER.search(texto)
    if not per: raise ErroLeitura('Período do relatório não encontrado')
    inicio, fim = _iso(per.group(1)), _iso(per.group(2))
    # um bloco por produto: cada "Produto: ... Ref.:" novo abre um bloco (as páginas repetem o mesmo produto)
    blocos, atual = [], None
    resumo_pendente = {}
    for ln in texto.splitlines():
        for k, rx in _RES.items():
            m = rx.search(ln)
            if m: resumo_pendente[k] = dec(m.group(1))
        mp = _PROD.search(ln)
        if mp:
            chave = mp.group('ref')
            if not atual or atual['ref'] != chave:
                atual = {'nome': mp.group('nome').strip(), 'ref': chave, 'resumo': dict(resumo_pendente), 'linhas': []}
                blocos.append(atual)
            resumo_pendente = {}
            continue
        if not atual: continue
        m = _LINHA.match(ln)
        if m:
            tipo = re.sub(r'\s+', ' ', m.group('tipo')).strip()
            atual['linhas'].append({'tipo': tipo, 'data': _iso(m.group('data')), 'doc': m.group('doc'), 'historico': re.sub(r'\s+', ' ', m.group('hist')).strip(),
                                    'vl_unit': dec(m.group('vu')), 'entrada': dec(m.group('ent')), 'saida': dec(m.group('sai')), 'saldo': dec(m.group('sld'))})
    if not blocos: raise ErroLeitura('Nenhum produto encontrado no relatório')
    out = []
    for b in blocos:
        r = b['resumo']
        if not {'anterior', 'entradas', 'saidas', 'final'} <= set(r):
            raise ErroLeitura(f"Quadro Resumo incompleto no produto {b['nome']}")
        out.append(_provar({'formato': 'historico_produtos', 'cnpj': cnpj, 'local': local_do_nome(filename), 'inicio': inicio, 'fim': fim,
                            'produto': b['nome'], 'ref': b['ref'], 'unidade': '', 'qtd_anterior': r['anterior'], 'qtd_entradas': r['entradas'],
                            'qtd_saidas': r['saidas'], 'qtd_final': r['final'], 'linhas': b['linhas'], 'valor_final': None, 'custo_unit': None}))
    return out


def L_sem(t):
    return sem_acento(t)


def _casas(*vals) -> int:
    return max((max(-v.as_tuple().exponent, 0) for v in vals if isinstance(v, Decimal)), default=0)


def _provar(p: dict) -> dict:
    """Prova de saldo: o resumo fecha e cada linha confere com a anterior. Sem prova, nada é gravado.
    O relatório mostra as quantidades arredondadas (ex.: toneladas com 3 casas exibidas com 1); por isso a conta aceita
    até 2 unidades da última casa exibida em cada passo. Uma página faltando quebra a sequência e é recusada."""
    ls = p['linhas']
    u = Decimal(1).scaleb(-_casas(p['qtd_anterior'], p['qtd_final'], *(x['saldo'] for x in ls[:50])))
    tol = 2 * u
    if abs(p['qtd_anterior'] + p['qtd_entradas'] - p['qtd_saidas'] - p['qtd_final']) > tol:
        raise ErroLeitura(f"{p['produto']}: saldo anterior + entradas − saídas não dá a quantidade em estoque do relatório")
    if ls:
        s = p['qtd_anterior']
        for i, x in enumerate(ls):
            if abs(s + x['entrada'] - x['saida'] - x['saldo']) > tol:
                raise ErroLeitura(f"{p['produto']}: o saldo da linha {i + 1} ({x['data']} doc {x['doc']}) não confere com a linha anterior — confira se todas as páginas vieram")
            s = x['saldo']
        if abs(s - p['qtd_final']) > tol:
            raise ErroLeitura(f"{p['produto']}: o saldo da última linha não confere com a quantidade em estoque do Resumo")
        se, ss = sum((x['entrada'] for x in ls), Z), sum((x['saida'] for x in ls), Z)
        folga = max(tol, u * len(ls) / 2)
        if abs(se - p['qtd_entradas']) > folga or abs(ss - p['qtd_saidas']) > folga:
            raise ErroLeitura(f"{p['produto']}: a soma das linhas (entradas {se}, saídas {ss}) não confere com o Resumo do relatório — confira se todas as páginas vieram")
    p['arredondamento'] = str(u)
    neg = [x for x in ls if x['saldo'] < 0]
    p['negativo_no_mes'] = bool(neg) or p['qtd_final'] < 0
    p['valor_entradas'] = sum((x['entrada'] * x['vl_unit'] for x in ls if x['entrada']), Z).quantize(Decimal('0.01'))
    # custo de aquisição: só as compras (devolução de venda entra pelo preço de venda e distorce o custo médio);
    # sem compra no mês, usa todas as entradas
    compras = [x for x in ls if x['entrada'] and 'COMPRA' in L_sem(x['tipo'])]
    base = compras or [x for x in ls if x['entrada']]
    p['qtd_compras'] = sum((x['entrada'] for x in base), Z)
    p['valor_compras'] = sum((x['entrada'] * x['vl_unit'] for x in base), Z).quantize(Decimal('0.01'))
    p['valor_saidas_venda'] = sum((x['saida'] * x['vl_unit'] for x in ls if x['saida']), Z).quantize(Decimal('0.01'))
    return p


# ---------------------------------------------------------------- planilha de posição

_COL = {'produto': ('PRODUTO', 'DESCRICAO', 'DESCRICAO DO PRODUTO', 'ITEM', 'MERCADORIA'),
        'ref': ('CODIGO', 'COD', 'REF', 'REFERENCIA', 'COD. PRODUTO', 'CODIGO DO PRODUTO'),
        'qtd_final': ('QUANTIDADE', 'QTDE', 'QTD', 'SALDO', 'ESTOQUE', 'QTDE ESTOQUE', 'SALDO FINAL', 'QUANTIDADE FINAL'),
        'custo_unit': ('CUSTO UNITARIO', 'CUSTO MEDIO', 'VL. UNIT.', 'VALOR UNITARIO', 'CUSTO', 'PRECO MEDIO'),
        'valor_final': ('VALOR TOTAL', 'TOTAL', 'VALOR', 'VALOR DO ESTOQUE', 'CUSTO TOTAL', 'SALDO EM VALOR'),
        'local': ('LOCAL', 'DEPOSITO', 'FILIAL', 'UF', 'ARMAZEM'),
        'unidade': ('UN', 'UNIDADE', 'UND')}


def _cab(row):
    pos = {}
    for i, c in enumerate(row):
        t = sem_acento(c).rstrip(':')
        for k, nomes in _COL.items():
            if k not in pos and t in nomes: pos[k] = i
    return pos


def ler_planilha_posicao(linhas: list[list], filename: str = '', inicio: str = '', fim: str = '') -> list[dict]:
    for n, row in enumerate(linhas[:30]):
        pos = _cab(row)
        if 'produto' in pos and 'qtd_final' in pos: break
    else:
        raise ErroLeitura('Planilha sem cabeçalho de produto e quantidade (ex.: Produto | Quantidade | Valor total)')
    out, loc_padrao = [], local_do_nome(filename)
    pega = lambda r, k: r[pos[k]] if k in pos and pos[k] < len(r) else None
    for r in linhas[n + 1:]:
        nome = str(pega(r, 'produto') or '').strip()
        if not nome or sem_acento(nome).startswith('TOTAL'): continue
        q = dec(pega(r, 'qtd_final')); cu = pega(r, 'custo_unit'); vt = pega(r, 'valor_final')
        cu = dec(cu) if cu not in (None, '') else None; vt = dec(vt) if vt not in (None, '') else None
        if vt is None and cu is not None: vt = (q * cu).quantize(Decimal('0.01'))
        if cu is None and vt is not None and q: cu = vt / q
        out.append({'formato': 'planilha_posicao', 'cnpj': '', 'local': str(pega(r, 'local') or loc_padrao).strip().upper(), 'inicio': inicio, 'fim': fim,
                    'produto': nome, 'ref': str(pega(r, 'ref') or '').strip(), 'unidade': str(pega(r, 'unidade') or '').strip(),
                    'qtd_anterior': None, 'qtd_entradas': None, 'qtd_saidas': None, 'qtd_final': q, 'linhas': [], 'qtd_compras': None, 'valor_compras': None,
                    'valor_final': vt, 'custo_unit': cu, 'negativo_no_mes': q < 0, 'valor_entradas': None, 'valor_saidas_venda': None})
    if not out: raise ErroLeitura('Nenhum produto com quantidade na planilha')
    return out


def ler_arquivo(raw: bytes, filename: str, inicio: str = '', fim: str = '') -> list[dict]:
    """Detecta o formato pelo conteúdo. PDF → histórico de produtos; XLSX/CSV → posição de estoque."""
    nome = (filename or '').lower()
    if raw[:4] == b'%PDF':
        return ler_historico_produtos(texto_pdf(raw), filename)
    if raw[:2] == b'PK':
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        rows = [list(r) for r in wb.active.iter_rows(values_only=True)]
        return ler_planilha_posicao(rows, filename, inicio, fim)
    if nome.endswith(('.csv', '.txt')):
        try:
            from texto_v3180 import decodificar
            txt = decodificar(raw)
        except Exception:
            txt = raw.decode('utf-8-sig', errors='replace')
        if 'Hist' in txt and 'Produto:' in txt:
            return ler_historico_produtos(txt, filename)
        sep = ';' if txt.count(';') >= txt.count(',') else ','
        return ler_planilha_posicao(list(csv.reader(io.StringIO(txt), delimiter=sep)), filename, inicio, fim)
    raise ErroLeitura('Formato não reconhecido: envie o relatório em PDF, XLSX ou CSV')


def texto_pdf(raw: bytes) -> str:
    """Texto do PDF preservando colunas. Usa pdftotext quando existe; senão, pdfplumber."""
    import shutil
    import subprocess
    import tempfile
    exe = shutil.which('pdftotext')
    if exe:
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            f.write(raw); p = f.name
        try:
            r = subprocess.run([exe, '-layout', '-enc', 'UTF-8', p, '-'], capture_output=True, timeout=180)
            if r.returncode == 0 and r.stdout.strip(): return r.stdout.decode('utf-8', errors='replace')
        finally:
            import os
            try: os.unlink(p)
            except OSError: pass
    import pdfplumber
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        return '\n'.join((pg.extract_text(layout=True) or '') for pg in pdf.pages)
