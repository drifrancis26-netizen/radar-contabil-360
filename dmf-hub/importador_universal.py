"""v2.0.1 — Importador universal determinístico de extratos bancários e relatórios financeiros.

Para que serve: ler arquivos de layouts que o Saldovera ainda não conhece (CSV, TXT, XLSX e PDF com texto) sem
IA e sem receita cadastrada, descobrindo as colunas pelo CONTEÚDO (datas, valores, D/C, saldos) e pelo cabeçalho.
Entra depois dos leitores específicos de cada banco (que continuam valendo) e antes do "não reconhecido".

Regras (REGRAS_DE_OURO):
- Valor em Decimal, exatamente como impresso; texto monetário sem duas casas decimais é recusado, e uma coluna que
  mistura separadores (1.234,56 e 1,234.56) é recusada: nada de arredondar ou adivinhar.
- Data inexistente (31/09) bloqueia; nunca é "corrigida".
- Saldos e totais impressos são CONTROLES, nunca movimentos: saldo anterior + movimentos = saldo final, saldo de cada
  linha, totais de entradas/saídas, total líquido e quantidade. Se a prova não fecha, o arquivo é bloqueado.
- Identidade: CNPJ, conta, agência e banco rotulados no documento. Duas contas (ou dois CNPJs) no mesmo arquivo
  bloqueiam. Nome sem rótulo não vira titular.
- Linhas canceladas (coluna de situação) não são movimentos; relatório de títulos previstos/sem baixa vai para revisão.
- Arquivo sem cabeçalho reconhecível, sem texto (imagem) ou com colunas ambíguas vai para REVISÃO (mapeamento manual).

Resultado: o mesmo formato dos outros leitores ({'kind', 'rows', 'metadata'}), só prévia: nada é aprovado ou lançado.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

Z = Decimal('0.00')
C2 = Decimal('0.01')


class RevisaoNecessaria(ValueError):
    """O arquivo pode ser válido, mas precisa de uma pessoa: mapeamento, OCR, títulos sem baixa.
    codigo: 'layout' (estrutura não reconhecida: ensinar o layout resolve), 'ocr', 'previsto', 'ambiguo'."""
    def __init__(self, msg, codigo='ambiguo'):
        super().__init__(msg)
        self.codigo = codigo


class Bloqueado(ValueError):
    """O arquivo é inconsistente ou arriscado: não pode ser importado como está.
    codigo: 'prova' (saldo/totais não fecham — pode ser leitura errada de um layout novo), 'identidade' (conta/CNPJ),
    'dados' (data inexistente, separadores, valor malformado), 'arquivo' (OFX truncado, FITID repetido)."""
    def __init__(self, msg, codigo='dados'):
        super().__init__(msg)
        self.codigo = codigo


class ArquivoIlegivel(ValueError):
    """O arquivo não abre: corrompido ('corrompido') ou protegido por senha ('senha'). Ensinar o layout não resolve."""
    def __init__(self, msg, codigo='corrompido'):
        super().__init__(msg)
        self.codigo = codigo


def _sem_acento(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(s or '')) if not unicodedata.combining(c))


def _n(s):
    return re.sub(r'\s+', ' ', _sem_acento(s).upper()).strip()


# ------------------------------------------------------------------ valores

_BR = re.compile(r'^(?:\d{1,3}(?:\.\d{3})+|\d{1,3}(?: \d{3})+|\d+),\d{2}$')
_US = re.compile(r'^(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}$')
_QUASE = re.compile(r'^\d[\d., ]*[.,]\d{1,3}$|^\d{1,3}(?:[.,]\d{3})+$')


class Valor:
    __slots__ = ('v', 'estilo', 'sinal', 'dc')

    def __init__(self, v, estilo, sinal, dc=None):
        self.v, self.estilo, self.sinal, self.dc = v, estilo, sinal, dc


def valor_texto(tok):
    """'R$ -1.234,56', '(1.234,56)', '1.234,56-', '12 500,00 C', '-79.90' → Valor; texto que não é dinheiro → None.
    Dinheiro malformado ('12.500,0', '12.500') → ValueError (o chamador decide bloquear)."""
    t = str(tok if tok is not None else '').replace('\xa0', ' ').strip()
    if not t:
        return None
    dc = None
    m = re.match(r'^(.*?\d)\s*([CD])$', t, re.I)
    if m:
        t, dc = m.group(1), m.group(2).upper()
    t = re.sub(r'(?i)R\$', '', t).strip()
    neg = sinal = False
    if t.startswith('(') and t.endswith(')'):
        neg, sinal, t = True, True, t[1:-1].strip()
    if t and t[0] in '+-':
        neg, sinal, t = t[0] == '-', True, t[1:].strip()
    if t and t[-1] in '+-':          # v3.0.92: texto que sobrou vazio ('-R$' sozinho) não derruba a leitura
        neg, sinal, t = t[-1] == '-', True, t[:-1].strip()
    t = re.sub(r'(?i)R\$', '', t).strip()
    if _BR.match(t):
        v, est = Decimal(t.replace(' ', '').replace('.', '').replace(',', '.')), 'BR'
    elif _US.match(t):
        v, est = Decimal(t.replace(',', '')), 'US'
    elif _QUASE.match(t):
        raise ValueError(f'valor sem duas casas decimais ou com separador ambíguo: "{tok}"')
    else:
        return None
    return Valor(-v if neg else v, est, sinal, dc)


def valor_celula(x):
    """Célula de planilha: número (float/int) vira Decimal se tiver no máximo 2 casas; texto vai para valor_texto."""
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, (int, float, Decimal)):
        d = Decimal(str(x))
        q = d.quantize(C2)
        if abs(d - q) > Decimal('0.000001'):
            raise ValueError(f'valor com mais de duas casas decimais: {x}')
        return Valor(q, 'NUM', d < 0)
    return valor_texto(x)


# ------------------------------------------------------------------ datas

_ISO = re.compile(r'^(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?$')
_DMY = re.compile(r'^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})$')


def forma_data(x):
    """('iso', y, m, d) | ('xy', a, b, ano) para dd/mm ou mm/dd | ('obj', date) | None."""
    if isinstance(x, datetime):
        return ('obj', x.date())
    if isinstance(x, date):
        return ('obj', x)
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return ('serial', float(x)) if 20000 <= float(x) <= 80000 and float(x) == int(x) else None
    s = str(x or '').strip()
    m = _ISO.match(s)
    if m:
        return ('iso', int(m[1]), int(m[2]), int(m[3]))
    m = _DMY.match(s)
    if m:
        ano = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        return ('xy', int(m[1]), int(m[2]), ano)
    return None


def para_data(f, ordem='DMY'):
    """Data real; data inexistente (31/09) → ValueError."""
    if f[0] == 'obj':
        return f[1]
    if f[0] == 'serial':
        return (datetime(1899, 12, 30) + timedelta(days=int(f[1]))).date()
    if f[0] == 'iso':
        return date(f[1], f[2], f[3])
    a, b, ano = f[1], f[2], f[3]
    d, m = (a, b) if ordem == 'DMY' else (b, a)
    return date(ano, m, d)


def ordem_datas(formas):
    """dd/mm ou mm/dd decidido pela própria coluna: um dia > 12 numa posição resolve; sem prova, padrão brasileiro."""
    xy = [f for f in formas if f and f[0] == 'xy']
    if any(f[1] > 12 for f in xy):
        if any(f[2] > 12 for f in xy):
            raise Bloqueado('Datas em formatos misturados (dia/mês e mês/dia) na mesma coluna.')
        return 'DMY'
    if any(f[2] > 12 for f in xy):
        return 'MDY'
    return 'DMY'


# ------------------------------------------------------------------ identidade e controles

# v3.0.1: "DEB C/C-1476" (débito em conta, lançamento 1476 — relatório do MV) é número de documento, não conta: "c/c"
# colado num hífen ou precedido de DEB/CRED não conta. E "Conta99483" (rótulo colado no número) passa a contar.
_CONTA = re.compile(r'(?i)(?<!deb )(?<!cred )(?<!d[ée]bito em )\b(?:conta(?:\s+corrente)?|c/c(?!-))(?![a-z])'
                    r'[^0-9\n|;]{0,22}?([0-9][0-9.]{2,}(?:-[0-9xX])?)')
_AG = re.compile(r'(?i)\bag[eê]ncia\b\s*:?\s*([0-9][0-9.]*(?:-[0-9xX])?)')
_CNPJ = re.compile(r'(?i)\bCNPJ\b[^0-9\n]{0,25}(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2})')
_COMPE = re.compile(r'(?i)\bbanco\b\s*(?:compe)?\s*:?\s*(\d{3})\b')
_TITULAR = re.compile(r'(?i)\b(?:titular|empresa|raz[aã]o social|cliente)\s*:\s*([^|\n;]+?)\s*(?:\||\bCNPJ\b|;|$)', re.M)
BANCOS = {'001': 'BANCO DO BRASIL', '033': 'SANTANDER', '077': 'INTER', '104': 'CAIXA', '208': 'BTG PACTUAL', '237': 'BRADESCO',
          '260': 'NUBANK', '336': 'C6 BANK', '341': 'ITAU', '422': 'SAFRA', '748': 'SICREDI', '756': 'SICOOB'}

_CTRL = [
    ('saldo_inicial', r'SALDO\s+(?:ANTERIOR|INICIAL|DE\s+ABERTURA)'),
    ('saldo_final', r'SALDO\s+(?:FINAL|DE\s+FECHAMENTO|ATUAL)'),
    ('total_creditos', r'TOTAL\s+(?:DE\s+|DOS\s+)?(?:ENTRADAS|CREDITOS|RECEBIMENTOS)'),
    ('total_debitos', r'TOTAL\s+(?:DE\s+|DOS\s+)?(?:SAIDAS|DEBITOS|PAGAMENTOS)'),
    ('total_liquido', r'(?:TOTAL|RESULTADO)\s+LIQUIDO'),
    ('quantidade', r'TOTAL\s+DE\s+(?:MOVIMENTOS|LANCAMENTOS)'),
]
_CTRL_RX = [(k, re.compile(r'\b' + p + r'\b\s*:?\s*')) for k, p in _CTRL]
_EH_CTRL = re.compile(r'^\s*(?:SALDO|TOTAL|SUBTOTAL|RESULTADO)\b')


def controles(textos):
    """Controles impressos (saldos e totais), cada um uma vez; valores diferentes para o mesmo controle bloqueiam."""
    achados = {}
    for t in textos:
        n = _n(t)
        for k, rx in _CTRL_RX:
            for m in rx.finditer(n):
                resto = n[m.end():].strip()
                if k == 'quantidade':
                    q = re.match(r'^\d+\b', resto)
                    if q:
                        achados.setdefault(k, set()).add(int(q.group()))
                    continue
                tok = re.match(r'^\(?[-+]?(?:R\$\s*)?[\d][\d.,\s]*\d\)?-?(?:\s*[CD]\b)?', resto)
                if not tok:
                    continue
                if k == 'quantidade':
                    q = re.match(r'^\d+', resto)
                    if q:
                        achados.setdefault(k, set()).add(int(q.group()))
                    continue
                try:
                    v = valor_texto(tok.group().strip())
                except ValueError:
                    v = None
                if v is None:
                    continue
                val = -abs(v.v) if v.dc == 'D' else v.v
                achados.setdefault(k, set()).add(val)
    out = {}
    for k, vs in achados.items():
        if len(vs) > 1:
            raise Bloqueado(f'O documento imprime valores diferentes para o mesmo controle ({k.replace("_", " ")}).')
        out[k] = next(iter(vs))
    return out


def identidade(textos):
    txt = '\n'.join(textos)
    contas = []
    for m in _CONTA.finditer(txt):
        d = re.sub(r'\D', '', m.group(1)).lstrip('0')
        if len(d) >= 4 and d not in [re.sub(r'\D', '', c).lstrip('0') for c in contas]:
            contas.append(m.group(1))
    if len(contas) > 1:
        raise Bloqueado(f'O arquivo traz mais de uma conta ({", ".join(contas)}): separe por conta antes de importar.', 'identidade')
    cnpjs = sorted({re.sub(r'\D', '', m.group(1)) for m in _CNPJ.finditer(txt)})
    if len(cnpjs) > 1:
        raise Bloqueado('O arquivo traz mais de um CNPJ de titular: não é possível importar como um documento só.', 'identidade')
    ag = _AG.search(txt)
    compe = _COMPE.search(txt)
    tit = _TITULAR.search(txt)
    meta = {'account': contas[0] if contas else '', 'branch': ag.group(1) if ag else '', 'cnpj': cnpjs[0] if cnpjs else '',
            'compe': compe.group(1) if compe else '', 'company_detected': tit.group(1).strip() if tit else ''}
    # banco não identificado fica vazio: um nome genérico seria comparado com o nome da conta cadastrada e recusaria
    # um extrato correto (a conta, a agência e o CNPJ continuam conferidos)
    meta['bank'] = BANCOS.get(meta['compe'], '') if meta['compe'] else ''
    return meta


# ------------------------------------------------------------------ prova e montagem

def _br(d):
    return f'{d:.2f}'.replace('.', ',')


def fechar(itens, ctrl, tipo, avisos, sinal_pelo_saldo=False):
    """itens: [{'data', 'valor'(Decimal|None), 'saldo'(Decimal|None), 'linha'}] já na ordem do arquivo.
    Coloca em ordem cronológica, confere saldos e totais. Devolve itens com valor definido."""
    if not itens:
        raise RevisaoNecessaria('Nenhum movimento reconhecido com data e valor.')
    if itens[0]['data'] > itens[-1]['data']:
        itens = itens[::-1]
        avisos.append('O arquivo vem do mais recente para o mais antigo; os movimentos foram postos em ordem de data.')
    tem_saldo = all(i.get('saldo') is not None for i in itens)
    si = ctrl.get('saldo_inicial')
    if tem_saldo:
        prev = si
        for k, it in enumerate(itens):
            v = it['valor']
            if prev is None:
                if v is None:
                    raise RevisaoNecessaria('Sem saldo inicial nem sinal do primeiro movimento: o sentido não pode ser provado.')
                prev = it['saldo'] - v
                si = prev if si is None else si
            delta = it['saldo'] - prev
            if v is None:
                if not sinal_pelo_saldo or abs(delta) != it.get('mag'):
                    raise Bloqueado(f'Linha {it["linha"]}: o saldo impresso não fecha com o valor {_br(it.get("mag") or Z)} '
                                    f'em nenhum sentido. Leitura ou documento inconsistente.', 'prova')
                it['valor'] = delta
            elif delta != v:
                raise Bloqueado(f'Linha {it["linha"]}: saldo impresso {_br(it["saldo"])} não fecha com o saldo anterior '
                                f'{_br(prev)} e o movimento {_br(v)}. Leitura ou documento inconsistente.', 'prova')
            prev = it['saldo']
        if ctrl.get('saldo_final') is not None and ctrl['saldo_final'] != prev:
            raise Bloqueado(f'Saldo final impresso ({_br(ctrl["saldo_final"])}) diferente do saldo da última linha ({_br(prev)}).', 'prova')
    elif any(i['valor'] is None for i in itens):
        raise RevisaoNecessaria('Há movimentos sem sentido (entrada ou saída) definido e o arquivo não traz saldo para provar.')
    soma = sum((i['valor'] for i in itens), Z)
    cred = sum((i['valor'] for i in itens if i['valor'] > 0), Z)
    deb = -sum((i['valor'] for i in itens if i['valor'] < 0), Z)
    if si is not None and ctrl.get('saldo_final') is not None and si + soma != ctrl['saldo_final']:
        raise Bloqueado(f'Saldo inicial {_br(si)} + movimentos {_br(soma)} = {_br(si + soma)}, mas o saldo final impresso é '
                        f'{_br(ctrl["saldo_final"])}. Nada foi ajustado: confira o documento.', 'prova')
    for k, calc, rot in (('total_creditos', cred, 'entradas'), ('total_debitos', deb, 'saídas')):
        if ctrl.get(k) is not None and abs(ctrl[k]) != calc:
            raise Bloqueado(f'Total de {rot} impresso ({_br(abs(ctrl[k]))}) diferente da soma das linhas ({_br(calc)}).', 'prova')
    if ctrl.get('total_liquido') is not None and ctrl['total_liquido'] != soma:
        raise Bloqueado(f'Total líquido impresso ({_br(ctrl["total_liquido"])}) diferente da soma das linhas ({_br(soma)}).', 'prova')
    if ctrl.get('quantidade') is not None and ctrl['quantidade'] != len(itens):
        raise Bloqueado(f'O documento diz {ctrl["quantidade"]} movimentos, mas {len(itens)} foram lidos.', 'prova')
    provas = [p for p, ok in (('saldo por linha', tem_saldo), ('saldo inicial e final', si is not None and ctrl.get('saldo_final') is not None),
                              ('totais impressos', any(k in ctrl for k in ('total_creditos', 'total_debitos', 'total_liquido', 'quantidade')))) if ok]
    if provas:
        avisos.append('Conferido com o próprio arquivo: ' + ', '.join(provas) + '.')
    elif tipo == 'bank':
        avisos.append('O arquivo não traz saldo nem totais: confira o saldo final com o banco antes de conciliar.')
    return itens, si, cred, deb


def montar(tipo, itens, meta, ctrl, avisos, formato):
    itens, si, cred, deb = fechar(itens, ctrl, tipo, avisos, meta.pop('_sinal_pelo_saldo', False))
    rows = []
    for k, it in enumerate(itens, 1):
        v = it['valor'].quantize(C2)
        r = {'data': it['data'].isoformat(), 'descricao': it['descricao'], 'valor': _br(v), 'linha': it['linha']}
        if tipo == 'bank':
            r.update(referencia=it.get('doc') or f'UNIV|{it["data"].isoformat()}|{k:05d}', natureza='C' if v > 0 else 'D',
                     conta_bancaria=it.get('conta') or meta.get('account', ''), estorno='SIM' if 'ESTORNO' in _n(it['descricao']) else 'NAO',
                     pagina=it.get('pagina', 0))
        else:
            r.update(documento=it.get('doc') or f'LINHA-{it["linha"]}')
            for extra in ('conta', 'banco'):
                if it.get(extra):
                    r[extra] = it[extra]
        rows.append(r)
    if tipo == 'finance' and not any(it.get('doc') for it in itens):
        avisos.append('Relatório sem número de documento: a conciliação usa data, valor e nome, sempre com aprovação humana.')
    sf = ctrl.get('saldo_final')
    # v3.0.33: saldo conferido linha a linha → o saldo da última linha é o saldo final (para o fechamento com o Balancete)
    if sf is None and itens and all(it.get('saldo') is not None for it in itens):
        sf = itens[-1]['saldo']
    meta = dict(meta)
    meta.update(count=len(rows), start=rows[0]['data'], end=rows[-1]['data'], netMovement=_br(cred - deb),
                format=formato, source='IMPORTADOR_UNIVERSAL', warnings=avisos,
                saldo_anterior=_br(si) if si is not None else None)
    if tipo == 'bank':
        meta['saldo_final'] = {'data': rows[-1]['data'], 'valor': _br(sf)} if sf is not None else None
    # v3.0.33: os mesmos nomes dos outros leitores (a tela de Conciliação lê liquido_movimento no financeiro)
    meta.setdefault('total_creditos', _br(cred)); meta.setdefault('total_debitos', _br(deb))
    if tipo == 'finance':
        meta.setdefault('liquido_movimento', _br(cred - deb))
    return {'kind': tipo, 'rows': rows, 'metadata': meta}


# ------------------------------------------------------------------ tabelas (CSV, TXT, XLSX)

def decodificar(raw):
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('cp1252')


_DATA_TXT = re.compile(r'(?<![\d/])(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{4}-\d{2}-\d{2})(?![\d/])')


def _largura_fixa(linhas):
    """Colunas pela posição dos caracteres: cortes onde TODAS as linhas de dados têm espaço (2+ seguidos)."""
    dados = [l for l in linhas if _DATA_TXT.search(l[:12])]
    if not dados:
        return None
    w = max(len(l) for l in dados)
    vazio = [all(i >= len(l) or l[i] == ' ' for l in dados) for i in range(w)]
    cortes, i = [], 0
    while i < w:
        if vazio[i]:
            j = i
            while j < w and vazio[j]:
                j += 1
            if j - i >= 2 or (i > 0 and j < w):
                cortes.append((i, j))
            i = j
        else:
            i += 1
    spans, ini = [], 0
    for a, b in cortes:
        if a > ini:
            spans.append((ini, a))
        ini = b
    if ini < w:
        spans.append((ini, w))
    return [[l[a:b].strip() for a, b in spans] if _DATA_TXT.search(l[:12]) else [l.strip()] for l in linhas]


def tabela_texto(raw):
    txt = decodificar(raw)
    linhas = [l.rstrip('\r') for l in txt.split('\n')]
    linhas = [l for l in linhas if l.strip()]
    dados = [l for l in linhas if _DATA_TXT.search(l)]
    melhor = None
    for sep in (';', '\t', '|', ','):
        cont = [len(next(csv.reader([l], delimiter=sep))) for l in dados[:400]]
        if not cont:
            continue
        moda = max(set(cont), key=cont.count)
        if moda >= 2 and cont.count(moda) >= 0.9 * len(cont) and (melhor is None or moda > melhor[1]):
            # o separador só serve se, separadas, as linhas tiverem uma data e um valor em células próprias
            amostra = [next(csv.reader([l], delimiter=sep)) for l in dados[:60]]
            tipos = [[_tipo_celula(c) for c in r] for r in amostra]
            if sum(1 for t in tipos if 'data' in t and ('dinheiro' in t or 'dinheiro_mal' in t)) >= 0.8 * len(tipos):
                melhor = (sep, moda)
    if melhor:
        return [next(csv.reader([l], delimiter=melhor[0])) for l in linhas], linhas
    fx = _largura_fixa(linhas)
    if fx:
        return fx, linhas
    raise RevisaoNecessaria('Não foi possível separar as colunas do arquivo de texto: mapeie as colunas manualmente.', 'layout')


def tabelas_xlsx(raw):
    from hub_imports import xlsx_rows            # mesmas travas de segurança (macro, vínculo externo, tamanho)
    xlsx_rows(raw)
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        return [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
    finally:
        wb.close()


_ROTULOS = {
    'data': r'^(DATA|DT|DATE|DIA)\b|^(DATA|DT)[ _.]|PAGAMENTO$|LIQUIDACAO|BAIXA|EFETIV|MOVIMENTO$',
    'vencimento': r'VENCIMENTO|EMISSAO|PREVIS',
    'credito': r'CREDITO|ENTRADA|RECEBID|RECEITA',
    'debito': r'DEBITO|SAIDA|\bPAGO\b|DESPESA',
    'saldo': r'^SALDO',
    'valor': r'VALOR|AMOUNT|LIQUIDO|MOVIMENTO|QUANTIA',
    'dc': r'^(D/?C|C/?D|NATUREZA|SINAL)$',
    'doc': r'DOCUMENTO|IDENTIFICADOR|^REF|REFERENCIA|NSU|NUMERO|^DOC|^N[O°º]|TITULO|CODIGO',
    'desc': r'HISTORICO|DESCRI|COMPLEMENTO|LANCAMENTO|NOME|FAVORECIDO|CLIENTE|RAZAO|DESCRIPTION|BENEFICIARIO|FORNECEDOR',
    'status': r'STATUS|SITUACAO|CATEGORIA|^TIPO$',
    'conta': r'^CONTA$|CONTA BANC|^C/C$',
    'banco': r'BANCO|COMPE',
    'competencia': r'COMPETENCIA',
}


def _papel(rotulo):
    n = _n(rotulo)
    return [p for p, rx in _ROTULOS.items() if re.search(rx, n)]


def _tipo_celula(x):
    if x is None or (isinstance(x, str) and not x.strip()):
        return 'vazio'
    if isinstance(x, (datetime, date)):
        return 'data'
    if isinstance(x, str):
        s = x.strip()
        if s.upper() in ('D', 'C'):
            return 'dc'
        if s in ('-', '—'):
            return 'vazio'
        if forma_data(s):
            return 'data'
        try:
            if valor_texto(s):
                return 'dinheiro'
        except ValueError:
            return 'dinheiro_mal'
        return 'texto'
    if isinstance(x, (int, float)):
        return 'numero'
    return 'texto'


def _rotulos_linha(l):
    """Rótulos de uma linha candidata a cabeçalho. Uma célula só ("DATA | HISTÓRICO | VALOR") é dividida pelos
    separadores visíveis; nesse caso o cabeçalho é 'solto' (não alinhado com as colunas dos dados)."""
    cel = [str(c) for c in l if c not in (None, '')]
    if len(cel) == 1:
        partes = [x for x in re.split(r'\s*[|/;\t]\s*|\s{2,}', cel[0]) if x.strip()]
        return [_papel(x) for x in partes], False
    return [_papel(c) if isinstance(c, str) else [] for c in l], True


def _achar_cabecalho(linhas, ate):
    for i in range(min(ate, len(linhas)) - 1, -1, -1):
        rot, alinhado = _rotulos_linha(linhas[i])
        papeis = [p for r in rot for p in r]
        if sum(1 for r in rot if r) >= 2 and 'data' in papeis and any(p in papeis for p in ('valor', 'credito', 'debito', 'saldo')):
            return i, rot, alinhado
    return None, None, False


def _texto_celula(c):
    if isinstance(c, float) or isinstance(c, int) and not isinstance(c, bool):
        return str(Decimal(str(c)).quantize(C2))
    if isinstance(c, (datetime, date)):
        return c.strftime('%d/%m/%Y')
    return str(c)


def ler_tabela(linhas, tipo, formato, xlsx=False):
    """linhas: listas de células. Descobre cabeçalho e colunas pelo conteúdo, lê e confere (ver o topo do módulo)."""
    # planilha: datas gravadas como número de série viram data quando a coluna é rotulada "data"
    if xlsx:
        ci, rot, al = _achar_cabecalho(linhas, 80)
        if ci is not None and al:
            cols = [j for j, r in enumerate(rot) if 'data' in r and 'vencimento' not in r and 'competencia' not in r]
            for l in linhas[ci + 1:]:
                for j in cols:
                    if j < len(l) and isinstance(l[j], (int, float)) and not isinstance(l[j], bool) and l[j] == int(l[j]) and 20000 <= l[j] <= 80000:
                        l[j] = (datetime(1899, 12, 30) + timedelta(days=int(l[j]))).date()
    tipos = [[_tipo_celula(c) for c in l] for l in linhas]
    dados = [i for i, t in enumerate(tipos) if 'data' in t and any(x in t for x in ('dinheiro', 'dinheiro_mal', 'numero'))]
    if not dados:
        raise RevisaoNecessaria('Nenhuma linha com data e valor foi reconhecida: mapeie as colunas manualmente.', 'layout')
    cab_i, cab, alinhado = _achar_cabecalho(linhas, dados[0])
    if cab_i is None:
        raise RevisaoNecessaria('Arquivo sem cabeçalho de colunas (Data, Histórico, Valor…): o Saldovera não adivinha o que é cada '
                                'coluna. Mapeie as colunas manualmente.', 'layout')
    ncol = max(len(linhas[i]) for i in dados)
    alinhado = alinhado and len(cab) >= ncol - 1
    texto_cab = _n(' '.join(_texto_celula(c) for c in linhas[cab_i] if c not in (None, '')))
    papeis = {}
    for j in range(ncol):
        cheios = [tipos[i][j] for i in dados if j < len(tipos[i]) and tipos[i][j] != 'vazio']
        if not cheios:
            continue
        frac = lambda k: sum(1 for t in cheios if t == k) / len(cheios)
        rot = cab[j] if alinhado and j < len(cab) else []
        if frac('data') >= 0.9 and 'competencia' not in rot:
            papeis.setdefault('datas', []).append(j)
        elif frac('dinheiro') + frac('dinheiro_mal') + frac('numero') >= 0.9 and not ({'doc', 'conta', 'banco'} & set(rot) and 'valor' not in rot):
            papeis.setdefault('dinheiro', []).append(j)
        elif frac('dc') >= 0.9:
            papeis['dc'] = j
        else:
            papeis.setdefault('texto', []).append(j)
    datas = papeis.get('datas') or []
    if not datas:
        raise RevisaoNecessaria('Coluna de data não identificada.')
    jd = datas[0]
    if len(datas) > 1 and alinhado:
        pref = [j for j in datas if j < len(cab) and 'data' in cab[j] and 'vencimento' not in cab[j]]
        jd = pref[0] if pref else datas[0]
    if tipo == 'finance' and alinhado and jd < len(cab) and 'vencimento' in cab[jd]:
        raise RevisaoNecessaria('A data do relatório é de vencimento/emissão: vencimento não comprova pagamento. Envie a data de baixa.')
    M = papeis.get('dinheiro') or []
    if not M:
        raise RevisaoNecessaria('Coluna de valor não identificada.')
    jv = jc = jdb = js = None
    pos = lambda rx: min((m.start() for m in re.finditer(rx, texto_cab)), default=None)
    if alinhado:
        for j in M:
            r = cab[j] if j < len(cab) else []
            if 'saldo' in r:
                js = j
            elif 'valor' in r and jv is None and not ({'credito', 'debito'} & set(r) and len(M) > 1):
                jv = j                     # "Valor pago", "Valor líquido": o sinal vem do próprio valor
            elif 'credito' in r and 'debito' not in r:
                jc = j
            elif 'debito' in r and 'credito' not in r:
                jdb = j
            elif jv is None:
                jv = j
    else:
        sem_saldo = [j for j in M]
        if pos(r'\bSALDO\b') is not None and len(M) >= 2:
            js = M[-1] if pos(r'\bSALDO\b') > (pos(r'VALOR|MOVIMENTO|CREDITO|DEBITO|ENTRADA|SAIDA') or -1) else M[0]
            sem_saldo = [j for j in M if j != js]
        if len(sem_saldo) == 1:
            jv = sem_saldo[0]
        elif len(sem_saldo) == 2:
            pc, pd = pos(r'CREDITO|ENTRADA|RECEBID'), pos(r'DEBITO|SAIDA|\bPAGO\b')
            if pc is None or pd is None:
                raise RevisaoNecessaria('Duas colunas de valor sem rótulo de entrada/saída: mapeie manualmente.')
            jc, jdb = (sem_saldo[0], sem_saldo[1]) if pc < pd else (sem_saldo[1], sem_saldo[0])
        else:
            raise RevisaoNecessaria('Colunas de valor ambíguas: mapeie manualmente.')
    if jv is None and (jc is None or jdb is None):
        raise RevisaoNecessaria('Não foi possível saber qual coluna é o valor do movimento.')
    T = [j for j in (papeis.get('texto') or []) if j != jd]
    rotulado = lambda p: [j for j in T if alinhado and j < len(cab) and p in cab[j]]
    jst = next(iter([j for j in T if alinhado and j < len(cab) and 'status' in cab[j] and 'desc' not in cab[j]]), None)
    jconta = next(iter(rotulado('conta')), None)
    jbanco = next(iter([j for j in rotulado('banco') if j != jconta]), None)
    jdesc = next(iter([j for j in rotulado('desc') if j not in (jst, jconta, jbanco)]), None)
    jdoc = next(iter([j for j in rotulado('doc') if j not in (jdesc, jst, jconta, jbanco)]), None)
    medias = {}
    for j in T:
        vals = [str(linhas[i][j]).strip() for i in dados if j < len(linhas[i]) and linhas[i][j] not in (None, '')]
        if vals:
            medias[j] = (sum(len(v) for v in vals) / len(vals), sum(1 for v in vals if ' ' not in v and re.search(r'\d', v)) / len(vals))
    livres = [j for j in medias if j not in (jdesc, jdoc, jst, jconta, jbanco)]
    if jdesc is None and livres:
        jdesc = max(livres, key=lambda j: medias[j][0])
    if jdoc is None:
        cands = [j for j in livres if j != jdesc and medias[j][1] >= 0.8]
        jdoc = cands[0] if cands else None
    if tipo == 'finance' and jdesc is None and jdoc is None:
        raise RevisaoNecessaria('Relatório sem identificação do título/documento e sem histórico: só data e valor não bastam para '
                                'conciliar com segurança. Inclua a coluna de documento ou de histórico.')
    for j in [x for x in (jv, jc, jdb, js) if x is not None]:
        estilos = {}
        for i in dados:
            c = linhas[i][j] if j < len(linhas[i]) else None
            try:
                v = valor_celula(c)
            except ValueError as e:
                raise Bloqueado(f'Linha {i + 1}: {e}. Nenhum valor é arredondado ou completado.')
            if v and v.estilo in ('BR', 'US'):
                estilos.setdefault(v.estilo, i + 1)
        if len(estilos) > 1:
            raise Bloqueado(f'Separadores decimais misturados na mesma coluna (linha {estilos["BR"]} no padrão 1.234,56 e linha '
                            f'{estilos["US"]} no padrão 1,234.56): o valor seria lido errado. Corrija a exportação.')
    ordem = ordem_datas([forma_data(linhas[i][jd]) for i in dados])
    jdc = papeis.get('dc')
    sinal_visto = jv is None or jdc is not None or any(
        (lambda v: v is not None and (v.sinal or v.dc))(valor_celula(linhas[i][jv] if jv < len(linhas[i]) else None)) for i in dados)
    if not sinal_visto and tipo == 'bank' and js is None:
        raise RevisaoNecessaria('Os valores não têm sinal nem coluna D/C, e não há saldo para provar o sentido: mapeie manualmente.')
    avisos = []
    itens, cancelados, abertos = [], 0, 0
    for i in dados:
        l = linhas[i]
        cel = lambda j: (l[j] if j is not None and j < len(l) else None)
        st = _n(cel(jst)) if jst is not None else ''
        if st and re.search(r'CANCEL|EXCLUID|ESTORNAD[OA]$|NAO LIQUID|ANULAD', st):
            cancelados += 1
            continue
        if st and re.search(r'PREVIST|EM ABERTO|^ABERTO|A PAGAR|A RECEBER|PENDENTE|NAO PAGO', st):
            abertos += 1
            continue
        try:
            d = para_data(forma_data(cel(jd)), ordem)
        except (ValueError, TypeError) as e:
            raise Bloqueado(f'Linha {i + 1}: data inexistente ou inválida ({cel(jd)}). A data nunca é corrigida por suposição.') from e
        desc = str(cel(jdesc) or '').strip() if jdesc is not None else ''
        if _EH_CTRL.match(_n(desc)):
            continue
        mag = None
        if jv is not None:
            v = valor_celula(cel(jv))
            if v is None:
                raise Bloqueado(f'Linha {i + 1}: movimento com data e sem valor.')
            val, mag = v.v, abs(v.v)
            dcv = v.dc or (_n(cel(jdc)) if jdc is not None else None)
            if dcv in ('D', 'C'):
                if v.sinal and ((dcv == 'D') != (val < 0)):
                    raise Bloqueado(f'Linha {i + 1}: sinal do valor e indicação D/C se contradizem.')
                val = -mag if dcv == 'D' else mag
            elif not sinal_visto:
                val = None if tipo == 'bank' else val
        else:
            vc, vd = valor_celula(cel(jc)), valor_celula(cel(jdb))
            if vc and vd and vc.v and vd.v:
                raise Bloqueado(f'Linha {i + 1}: a mesma linha tem entrada e saída.')
            if not (vc and vc.v) and not (vd and vd.v):
                raise Bloqueado(f'Linha {i + 1}: movimento com data e sem valor.')
            val = abs(vc.v) if vc and vc.v else -abs(vd.v)
        sd = valor_celula(cel(js)) if js is not None else None
        it = {'data': d, 'valor': val, 'mag': mag, 'saldo': sd.v if sd else None, 'descricao': desc, 'linha': i + 1,
              'doc': str(cel(jdoc) or '').strip() if jdoc is not None else ''}
        if jconta is not None:
            it['conta'] = str(cel(jconta) or '').strip()
        if jbanco is not None:
            it['banco'] = str(cel(jbanco) or '').strip()
        itens.append(it)
    if cancelados:
        avisos.append(f'{cancelados} linha(s) cancelada(s) não entraram como movimento.')
    if abertos:
        if not itens:
            raise RevisaoNecessaria('Todas as linhas estão em aberto/previstas: título sem baixa não comprova pagamento.')
        avisos.append(f'{abertos} linha(s) em aberto/prevista(s) ficaram fora: só liquidações entram.')
    dset = set(dados)
    soltos = [' '.join(_texto_celula(c) for c in l if c not in (None, '')) for k, l in enumerate(linhas) if k not in dset and k != cab_i]
    meta = identidade(soltos)
    if tipo == 'bank' and jconta is not None:
        cs = {re.sub(r'\D', '', x.get('conta', '')).lstrip('0') for x in itens if x.get('conta')}
        if len(cs) > 1:
            raise Bloqueado('O extrato mistura contas diferentes nas linhas.', 'identidade')
        if cs and not meta.get('account'):
            meta['account'] = next(x['conta'] for x in itens if x.get('conta'))
    if tipo == 'finance' and re.search(r'PREVIST|SEM BAIXA|EM ABERTO|NAO LIQUIDAD', _n(' '.join(soltos))):
        raise RevisaoNecessaria('O relatório se declara previsto/sem baixa: títulos a pagar não comprovam pagamento. Confirme a origem.', 'previsto')
    ctrl = controles(soltos)
    if tipo == 'finance' and 'saldo_final' in ctrl and 'saldo_inicial' not in ctrl:
        ctrl.pop('saldo_final')
        avisos.append('O "saldo final" do relatório financeiro não foi usado como prova: não há saldo inicial.')
    if not alinhado:
        avisos.append('Colunas reconhecidas pelo conteúdo (o cabeçalho não está alinhado com os dados): confira a prévia.')
    if ordem == 'MDY':
        avisos.append('Datas no formato mês/dia/ano, identificado pela própria coluna.')
    meta['_sinal_pelo_saldo'] = any(x['valor'] is None for x in itens)
    if meta['_sinal_pelo_saldo']:
        avisos.append('Os valores não trazem sinal: o sentido de cada movimento foi provado pelo saldo de cada linha.')
    nome_col = lambda j: (_sem_acento(str(linhas[cab_i][j])).strip().lower() if alinhado and j is not None and j < len(linhas[cab_i]) else None)
    meta['columns'] = {k: v for k, v in (('date', nome_col(jd)), ('amount', nome_col(jv)), ('credit', nome_col(jc)), ('debit', nome_col(jdb)),
                                         ('balance', nome_col(js)), ('reference', nome_col(jdoc)), ('description', nome_col(jdesc))) if v}
    return montar(tipo, itens, meta, ctrl, avisos, formato)


def ler_arquivo_tabular(raw, nome, tipo):
    ext = nome.lower().rsplit('.', 1)[-1] if '.' in nome else ''
    if raw.startswith(b'PK\x03\x04'):
        abas = tabelas_xlsx(raw)
        erros = []
        for titulo, linhas in abas:
            try:
                return ler_tabela(linhas, tipo, f'XLSX (aba {titulo})', xlsx=True)
            except RevisaoNecessaria as e:
                erros.append((titulo, e))
        raise erros[0][1] if erros else RevisaoNecessaria('Planilha sem abas legíveis.')
    linhas, brutas = tabela_texto(raw)
    return ler_tabela(linhas, tipo, 'TXT' if ext == 'txt' else 'CSV')


# ------------------------------------------------------------------ PDF com texto

_DT_PDF = re.compile(r'^(\d{2}/\d{2}/\d{4}|\d{2}/\d{2}/\d{2}|\d{4}-\d{2}-\d{2})$')
_COLS_PDF = {'debito': r'^(DEBITO|DEBITOS|SAIDA|SAIDAS)$', 'credito': r'^(CREDITO|CREDITOS|ENTRADA|ENTRADAS)$', 'saldo': r'^SALDO',
             'valor': r'^(VALOR|MOVIMENTO|QUANTIA)'}


def _linhas_pdf(pagina):
    ws = pagina.extract_words(keep_blank_chars=False, use_text_flow=False)
    ws.sort(key=lambda w: (round(w['top']), w['x0']))
    linhas, atual, topo = [], [], None
    for w in ws:
        if topo is None or abs(w['top'] - topo) > 2.5:
            if atual:
                linhas.append(sorted(atual, key=lambda w: w['x0']))
            atual, topo = [w], w['top']
        else:
            atual.append(w)
    if atual:
        linhas.append(sorted(atual, key=lambda w: w['x0']))
    out = []
    for ln in linhas:      # milhar com espaço ("12 500,00"): junta pedaços colados
        m = []
        for w in ln:
            if m and re.fullmatch(r'-?\(?\d{1,3}', m[-1]['text']) and re.match(r'^\d{3}(?:[ .]\d{3})*,\d{2}\)?-?$', w['text']) and w['x0'] - m[-1]['x1'] < 4:
                m[-1] = dict(m[-1], text=m[-1]['text'] + ' ' + w['text'], x1=w['x1'])
            else:
                m.append(dict(w))
        out.append(m)
    return out


def _fins_da_linha(ln):
    """Do fim da linha para o começo: valores (com D/C colado ao valor à esquerda), traços de célula vazia e 'R$'.
    Para no primeiro texto que não é dinheiro (o histórico)."""
    fins, k, dc_pend = [], len(ln) - 1, None
    while k > 0:
        t = ln[k]['text']
        if re.fullmatch(r'[CD]', t, re.I) and k > 1:
            dc_pend, k = t.upper(), k - 1
            continue
        if t in ('-', '—'):
            fins.append((None, ln[k]))      # célula vazia marcada com traço: ajuda a achar a coluna
            k -= 1
            continue
        if re.fullmatch(r'(?i)R\$', t):
            k -= 1
            continue
        if re.fullmatch(r'(?i)[-+]R\$', t):
            # v3.0.92: Banco XP imprime "-R$ 17.483,45": o sinal vem grudado no R$, separado do número (à direita, já lido)
            if fins and fins[-1][0] is not None and not fins[-1][0].sinal:
                fins[-1][0].sinal = True
                if t[0] == '-':
                    fins[-1][0].v = -fins[-1][0].v
            k -= 1
            continue
        try:
            v = valor_texto(t)
        except ValueError:
            v = None
        if v is None:
            break
        if dc_pend:
            v.dc, dc_pend = dc_pend, None
        fins.append((v, ln[k]))
        k -= 1
    fins.reverse()
    return fins, k


def _colunas(intervalos, minimo):
    """Agrupa as caixas [x0, x1] dos valores que se sobrepõem (colunas alinhadas à esquerda ou à direita)."""
    spans = []
    for x0, x1 in sorted(intervalos):
        if spans and x0 <= spans[-1][1] + 2:
            spans[-1][1] = max(spans[-1][1], x1)
            spans[-1][2] += 1
        else:
            spans.append([x0, x1, 1])
    return [(a, b) for a, b, n in spans if n >= minimo]


def ler_pdf(paginas_pdf, tipo):
    """Movimentos = linhas que começam com data; valores pelas colunas à direita (agrupadas pela posição na página);
    linhas seguintes sem data e sem valor continuam o histórico. Saldos e totais são só controles."""
    linhas = []
    for pn, p in enumerate(paginas_pdf, 1):
        for ln in _linhas_pdf(p):
            linhas.append((pn, ln))
    texto = [' '.join(w['text'] for w in ln) for _, ln in linhas]
    if sum(len(t) for t in texto) < 70:
        raise RevisaoNecessaria('PDF sem texto (imagem digitalizada): precisa de OCR conferido. Nada foi importado.', 'ocr')
    cab_rot, movs, soltos, ultimo_mov = None, [], [], False
    for (pn, ln), txt in zip(linhas, texto):
        palavras = [_n(w['text']) for w in ln]
        if 'DATA' in palavras[:2] and any(re.search(rx, p) for p in palavras for rx in _COLS_PDF.values()):
            rot = []
            for k, p in enumerate(palavras):
                if p == 'MOVIMENTO' and k and palavras[k - 1] in ('DO', 'DE'):
                    continue          # "DESCRIÇÃO DO MOVIMENTO" é o histórico
                for nome, rx in _COLS_PDF.items():
                    if re.search(rx, p):
                        rot.append(nome)
                        break
            if cab_rot is None:
                cab_rot = rot
            ultimo_mov = False
            continue
        if _DT_PDF.match(ln[0]['text']) and len(ln) > 1:
            fins, k = _fins_da_linha(ln)
            if any(v is not None for v, _ in fins):
                movs.append({'pagina': pn, 'data_txt': ln[0]['text'], 'fins': fins, 'desc': ' '.join(w['text'] for w in ln[1:k + 1]), 'texto': txt})
                ultimo_mov = True
                continue
        n = _n(txt)
        if (ultimo_mov and movs[-1]['pagina'] == pn and not _EH_CTRL.match(n) and not _DATA_TXT.search(txt)
                and not re.search(r'\d,\d{2}\b', txt) and not re.match(r'^(COMPETENCIA|SITUACAO|PAGINA|AMOSTRA|ARQUIVO)\b', n)):
            movs[-1]['desc'] += ' ' + txt      # continuação do histórico (não entra na leitura da identidade)
            continue
        ultimo_mov = False
        soltos.append(txt)
    if not movs:
        raise RevisaoNecessaria('PDF com texto, mas sem linhas de movimento reconhecíveis (data + valor): o layout precisa ser mapeado.', 'layout')
    if tipo == 'finance' and re.search(r'PREVIST|SEM BAIXA|EM ABERTO|NAO LIQUIDAD', _n(' '.join(soltos))):
        raise RevisaoNecessaria('O relatório se declara previsto/sem baixa: títulos a pagar não comprovam pagamento. Confirme a origem.', 'previsto')
    spans = _colunas([(w['x0'], w['x1']) for m in movs for _, w in m['fins']], 1 if len(movs) < 3 else max(2, int(0.15 * len(movs))))
    if not spans:
        raise RevisaoNecessaria('Valores sem colunas consistentes no PDF: mapeie o layout.')
    rot = list(cab_rot or [])
    if len(rot) != len(spans):
        if len(spans) == 2 and (not rot or 'saldo' in rot):
            rot = ['valor', 'saldo']
        elif len(spans) == 1 and (not rot or rot.count('saldo') == 0):
            rot = ['valor']
        else:
            raise RevisaoNecessaria(f'O cabeçalho do PDF tem {len(rot)} colunas de valor e os dados {len(spans)}: mapeie o layout.')
    estilos, cels = {}, []
    for m in movs:
        cel = {}
        for v, w in m['fins']:
            if v is None:
                continue
            c = next((i for i, (a, b) in enumerate(spans) if w['x0'] <= b + 2 and w['x1'] >= a - 2), None)
            if c is None:
                continue
            if rot[c] in cel:
                raise Bloqueado(f'Página {m["pagina"]}, {m["data_txt"]}: dois valores na mesma coluna.')
            cel[rot[c]] = v
            if v.estilo in ('BR', 'US'):
                estilos.setdefault(v.estilo, m['texto'])
        cels.append(cel)
    if len(estilos) > 1:
        raise Bloqueado('Separadores decimais misturados no documento (1.234,56 e 1,234.56): o valor seria lido errado.')
    sinal_doc = any(c.get('valor') is not None and (c['valor'].sinal or c['valor'].dc) for c in cels)
    itens = []
    for m, cel in zip(movs, cels):
        try:
            d = para_data(forma_data(m['data_txt']), 'DMY')
        except (ValueError, TypeError) as e:
            raise Bloqueado(f'Página {m["pagina"]}: data inexistente ({m["data_txt"]}). A data nunca é corrigida.') from e
        mag = None
        if 'valor' in rot:
            v = cel.get('valor')
            if v is None:
                raise Bloqueado(f'Página {m["pagina"]}, {m["data_txt"]}: movimento sem valor.')
            mag = abs(v.v)
            if v.dc:
                val = -mag if v.dc == 'D' else mag
            elif v.sinal or sinal_doc:
                val = v.v
            else:
                val = None              # sem sinal no documento inteiro: só o saldo da linha pode provar
        else:
            vc, vd = cel.get('credito'), cel.get('debito')
            if vc is not None and vd is not None and vc.v and vd.v:
                raise Bloqueado(f'Página {m["pagina"]}, {m["data_txt"]}: linha com entrada e saída.')
            if not (vc and vc.v) and not (vd and vd.v):
                raise Bloqueado(f'Página {m["pagina"]}, {m["data_txt"]}: movimento sem valor.')
            val = abs(vc.v) if vc is not None and vc.v else -abs(vd.v)
        sd = cel.get('saldo')
        saldo = None if sd is None else (-abs(sd.v) if sd.dc == 'D' else sd.v)
        itens.append({'data': d, 'valor': val, 'mag': mag, 'saldo': saldo, 'descricao': m['desc'].strip(),
                      'linha': len(itens) + 1, 'pagina': m['pagina']})
    if 'saldo' in rot and any(i['saldo'] is None for i in itens):
        raise Bloqueado('Há linhas de movimento sem o saldo da coluna de saldo: leitura incompleta.')
    meta = identidade(soltos)
    meta['_sinal_pelo_saldo'] = any(i['valor'] is None for i in itens)
    ctrl = controles(soltos)
    avisos = []
    if tipo == 'finance' and 'saldo_final' in ctrl and 'saldo_inicial' not in ctrl:
        ctrl.pop('saldo_final')
    if meta['_sinal_pelo_saldo']:
        avisos.append('O PDF não imprime o sinal: o sentido de cada movimento foi provado pelo saldo de cada linha.')
    if tipo == 'bank' and 'saldo' not in rot and not ({'saldo_final', 'total_creditos', 'total_debitos', 'total_liquido', 'quantidade'} & set(ctrl)):
        # colunas descobertas pela posição sem nenhuma prova impressa: não importa sem uma pessoa conferir
        raise RevisaoNecessaria('Extrato em PDF de layout novo sem saldo nem totais para conferir a leitura: ensine o layout '
                                'ou use o OFX/CSV do banco.', 'layout')
    return montar(tipo, itens, meta, ctrl, avisos, 'PDF com texto')


def ler_pdf_bytes(raw, tipo):
    import pdfplumber
    try:
        pdf = pdfplumber.open(io.BytesIO(raw))
        paginas = pdf.pages
    except Exception as e:                       # só falha AO ABRIR é arquivo corrompido
        raise abrir_erro(e, 'PDF') from e
    try:
        return ler_pdf(paginas, tipo)
    except (RevisaoNecessaria, Bloqueado):
        raise
    except Exception as e:
        # v3.0.92: erro do leitor num PDF que abre normalmente não é "arquivo corrompido" (Banco XP aparecia assim):
        # vira layout a ensinar, com o motivo técnico no detalhe
        import logging
        logging.getLogger('saldovera').exception('Leitor universal falhou num PDF que abre normalmente')
        raise RevisaoNecessaria(f'Não consegui ler este layout de PDF ({e.__class__.__name__}). Ensine o layout ou use o OFX/CSV do banco.', 'layout') from e
    finally:
        try:
            pdf.close()
        except Exception:
            pass


def abrir_erro(e, formato):
    """Arquivo que não abre: senha ou corrompido (mensagens próprias; ensinar layout não resolve)."""
    nome = type(e).__name__
    pistas = ' '.join(repr(x) for x in (e, e.__cause__, e.__context__, *getattr(e, 'args', ())) if x is not None)
    if re.search(r'Password|Encrypt', nome + ' ' + pistas, re.I):
        return ArquivoIlegivel(f'O {formato} está protegido por senha. Gere o arquivo de novo sem senha (ou abra e salve uma cópia sem '
                               'proteção) e importe outra vez.', 'senha')
    return ArquivoIlegivel(f'Não foi possível abrir o {formato}: o arquivo parece corrompido ou incompleto ({nome}). Baixe ou exporte de novo.',
                           'corrompido')
