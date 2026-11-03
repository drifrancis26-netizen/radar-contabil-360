"""v3.0.26 — dois relatórios financeiros de base para cruzar com o extrato bancário.

1) "Contas a pagar por plano de contas (analítico)" — PDF, situação pago (ex.: Tortareli).
   O mesmo título aparece em vários planos de contas (rateio); para o banco vale UM pagamento por
   título/parcela: valor bruto + ajuste. Provas: soma de cada plano = total impresso do plano,
   soma geral = "Total de contas a pagar no período". Divergência bloqueia.

2) "Movimentações" — planilha XLSX com Conta de Pagamento (ex.: Lalua). As linhas vêm rateadas por
   centro de custo; linhas do mesmo documento, pagamento e conta viram um movimento. Uma parte por
   conta de pagamento e mês (mesmo fluxo do lote do Extrato Analítico). Caixas/dinheiro ficam de fora.

Nenhum valor é inventado: tudo sai do relatório, em Decimal; categoria é só informativa.
"""
from __future__ import annotations

import hashlib
import io
import re
from collections import OrderedDict
from decimal import Decimal, ROUND_HALF_UP

Z = Decimal('0')
C = Decimal('0.01')


def _br(v: Decimal) -> str:
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


def _d(s: str) -> Decimal:
    return Decimal(s.replace('.', '').replace(',', '.'))


def _iso(d: str) -> str:
    return f'{d[6:10]}-{d[3:5]}-{d[0:2]}'


# ====================================================================== 1) contas a pagar (PDF)

def eh_contas_pagar(texto: str) -> bool:
    t = texto.upper()
    return 'CONTAS A PAGAR POR PLANO DE CONTAS' in t and 'PGTO' in t


V = r'-?\d{1,3}(?:\.\d{3})*,\d{2}'
DT = r'\d{2}/\d{2}/\d{4}'
_PLANO = re.compile(rf'^(?P<cod>\d{{2}}(?:\.\d{{2,3}})*) - (?P<nome>.+?) (?P<v>{V}) [\d.,]+ %$')
_ITEM = re.compile(rf'^(?P<doc>\S+) (?P<credor>.+?) (?P<venc>{DT}) (?P<emi>{DT}) (?P<pgto>{DT}) (?:(?P<parte>\d+/\d+) )?'
                   rf'(?P<bruto>{V}) (?P<aj>{V}) (?P<rel>{V}) (?P<sit>\S+)(?: (?P<obs>.*))?$')
_TOTAL = re.compile(rf'Total de contas a pagar no per[ií]odo:\s*(?P<v>{V})')
_FILTRO = re.compile(rf'Pagamento: de (?P<i>{DT}) at[ée] (?P<f>{DT})')
_FORMA = re.compile(r'\(pago com ([^)]*)\)?\s*$', re.I)
_IGNORA = ('Contas a pagar por plano', '*** Lojas', 'Datas Valores', 'Nº Doc Credor', 'contas a pagar por plano')


def ler_contas_pagar(raw: bytes, paginas: list[str] | None = None) -> dict:
    if paginas is None:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            paginas = [(p.extract_text() or '') for p in pdf.pages]
    cab = paginas[0] if paginas else ''
    f = _FILTRO.search(cab)
    if not f:
        raise ValueError('Contas a pagar sem o filtro "Pagamento: de ... até ...": nada foi importado.')
    if 'Situação: pago' not in cab and 'Situacao: pago' not in cab:
        raise ValueError('O relatório de contas a pagar precisa ser emitido com "Situação: pago" '
                         '(título em aberto não é pagamento): nada foi importado.')
    planos, itens, avisos, total = [], [], [], None
    atual = None
    for pn, txt in enumerate(paginas, 1):
        for l in txt.splitlines():
            l = l.strip()
            if not l or l.startswith(_IGNORA) or re.search(r'\.rtm P[aá]gina \d+ de \d+$', l):
                continue
            mt = _TOTAL.search(l)
            if mt:
                total = _d(mt.group('v'))
                continue
            mp = _PLANO.match(l)
            if mp:
                atual = {'cod': mp.group('cod'), 'nome': mp.group('nome'), 'total': _d(mp.group('v')), 'itens': []}
                planos.append(atual)
                continue
            mi = _ITEM.match(l)
            if mi and atual is not None:
                obs = (mi.group('obs') or '').strip()
                fm = _FORMA.search(obs)
                it = {'doc': mi.group('doc'), 'credor': mi.group('credor').strip(), 'vencimento': _iso(mi.group('venc')),
                      'emissao': _iso(mi.group('emi')), 'pagamento': _iso(mi.group('pgto')), 'parcela': mi.group('parte') or '',
                      'bruto': _d(mi.group('bruto')), 'ajuste': _d(mi.group('aj')), 'relativo': _d(mi.group('rel')),
                      'situacao': mi.group('sit'), 'obs': obs, 'forma': (fm.group(1).strip() if fm else ''),
                      'plano': f'{atual["cod"]} - {atual["nome"]}', 'pagina': pn}
                atual['itens'].append(it)
                itens.append(it)
                continue
            if re.search(V, l) and re.search(DT, l):
                avisos.append(f'Página {pn}: linha com valor não entendida ({l[:90]}).')
    if not itens:
        raise ValueError('Nenhum título pago encontrado no contas a pagar.')
    # ---- provas
    # o "Vl relativo" de um título rateado é arredondado linha a linha e o total do plano vem do valor sem
    # arredondar: aceita-se até 1 centavo por linha rateada do plano (avisado); acima disso bloqueia.
    rateada = lambda i: i['relativo'] != i['bruto'] + i['ajuste']
    arred = Z
    for p in planos:
        if p['itens']:
            s = sum((i['relativo'] for i in p['itens']), Z)
            lim = C * sum(1 for i in p['itens'] if rateada(i))
            if abs(s - p['total']) > lim:
                avisos.append(f'Plano {p["cod"]}: soma das linhas {_br(s)} difere do total impresso {_br(p["total"])}.')
            arred += p['total'] - s
    soma = sum((i['relativo'] for i in itens), Z)
    raiz = sum((p['total'] for p in planos if '.' not in p['cod']), Z)
    if total is None:
        avisos.append('Relatório sem "Total de contas a pagar no período" (arquivo incompleto?).')
    elif raiz != total or abs(soma - total) > C * sum(1 for i in itens if rateada(i)):
        avisos.append(f'Total geral não fecha: linhas {_br(soma)}, grupos {_br(raiz)}, impresso {_br(total)}.')
    nao_pago = [i for i in itens if i['situacao'].lower() != 'pago']
    if nao_pago:
        avisos.append(f'{len(nao_pago)} título(s) com situação diferente de "pago" ficaram de fora.')
    if avisos:
        raise ValueError('Contas a pagar não conferiu; nada foi importado. ' + ' | '.join(avisos[:4]))
    # ---- um pagamento por título/parcela (o rateio entre planos não é outro pagamento)
    grupos = OrderedDict()
    for i in itens:
        if i['situacao'].lower() != 'pago':
            continue
        k = (i['doc'], i['credor'], i['parcela'], i['pagamento'])
        g = grupos.setdefault(k, {'base': i, 'planos': [], 'relativo': Z, 'brutos': set()})
        g['planos'].append(i['plano'])
        g['relativo'] += i['relativo']
        g['brutos'].add((i['bruto'], i['ajuste']))
    pagamentos, incompletos, conflito = [], 0, []
    for k, g in grupos.items():
        b = g['base']
        if len(g['brutos']) > 1:
            conflito.append(f'{b["doc"]} {b["credor"][:30]}')
            continue
        bruto, aj = next(iter(g['brutos']))
        pago = bruto + aj
        if abs(g['relativo'] - pago) > C * len(g['planos']):
            incompletos += 1
        pagamentos.append(b | {'valor_pago': pago, 'valor_no_relatorio': g['relativo'], 'planos': g['planos']})
    if conflito:
        raise ValueError('Mesmo título com valor bruto diferente entre planos; nada foi importado: ' + '; '.join(conflito[:3]))
    return {'periodo': (_iso(f.group('i')), _iso(f.group('f'))), 'pagamentos': pagamentos, 'linhas': len(itens),
            'planos': len(planos), 'total': total, 'soma_linhas': soma, 'incompletos': incompletos, 'hash': hashlib.sha256(raw).hexdigest()}


def resultado_contas_pagar(lido: dict) -> dict:
    rows, cartao, dinheiro = [], Z, Z
    for k, p in enumerate(lido['pagamentos'], 1):
        v = p['valor_pago']
        if 'cart' in p['forma'].lower():
            cartao += v
        if 'dinheiro' in p['forma'].lower():
            dinheiro += v
        rows.append({'data': p['pagamento'], 'vencimento': p['vencimento'], 'descricao': f'{p["credor"]} · {p["doc"]} {p["parcela"]}',
                     'pessoa': p['credor'], 'credito': '0,00', 'debito': _br(v), 'valor': _br(-v), 'natureza': 'D',
                     'documento': p['doc'], 'parcela': p['parcela'], 'forma_pagamento': p['forma'], 'observacao': p['obs'],
                     'valor_bruto': _br(p['bruto']), 'ajuste': _br(p['ajuste']), 'valor_no_relatorio': _br(p['valor_no_relatorio']),
                     'categoria': ' | '.join(OrderedDict.fromkeys(p['planos'])), 'linha': k, 'pagina': p['pagina']})
    deb = sum((p['valor_pago'] for p in lido['pagamentos']), Z)
    av = [f'Contas a pagar conferido: {lido["linhas"]} linhas em {lido["planos"]} planos somam o total impresso '
          f'{_br(lido["total"])}; viraram {len(rows)} pagamentos (um por título/parcela, valor bruto + ajuste).',
          'Só pagamentos: este relatório não traz recebimentos nem a conta bancária de saída.']
    if lido['soma_linhas'] != lido['total']:
        av.append(f'Arredondamento do próprio relatório no rateio: linhas somam {_br(lido["soma_linhas"])} '
                  f'e o total impresso é {_br(lido["total"])} (até 1 centavo por linha rateada).')
    if lido['incompletos']:
        av.append(f'{lido["incompletos"]} título(s) só têm parte do valor neste relatório (rateio com outra loja/plano fora do filtro); '
                  'para o banco vale o valor do título inteiro.')
    if cartao:
        av.append(f'{_br(cartao)} pagos com cartão de crédito: no banco aparecem dentro da fatura do cartão, não título a título.')
    if dinheiro:
        av.append(f'{_br(dinheiro)} pagos em dinheiro: não passam pelo banco.')
    if deb != lido['total']:
        av.append(f'Pagamentos (bruto + ajuste) somam {_br(deb)}; total impresso {_br(lido["total"])}: confira.')
    return {'kind': 'finance', 'rows': rows, 'metadata': {
        'source': 'CONTAS_A_PAGAR_PLANO_ANALITICO', 'format': 'PDF - Contas a pagar por plano de contas (analítico), pagos',
        'cnpj': '', 'start': lido['periodo'][0], 'end': lido['periodo'][1], 'count': len(rows),
        'total_creditos': '0,00', 'total_debitos': _br(deb), 'liquido_movimento': _br(-deb), 'netMovement': _br(-deb),
        'total_impresso_plano': _br(lido['total']), 'hash': lido['hash'], 'warnings': av, 'requires_review': True,
        'kind_scope': 'PAGAMENTOS (CONTAS A PAGAR)'}}


# ====================================================================== 2) Movimentações (XLSX)

_COLS = ('Pagamento', 'Conta de Pagamento', 'Favorecido / Cliente', 'Despesa', 'Receitas', 'Nº Doc', 'Valor total')


def _cabecalho(linhas):
    for n, r in enumerate(linhas[:10]):
        nomes = [str(c).strip() if c is not None else '' for c in r]
        if all(c in nomes for c in _COLS):
            return n, {c: i for i, c in enumerate(nomes) if c}
    return None, None


def _linhas_xlsx(raw: bytes):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        return [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    finally:
        wb.close()


def eh_movimentacoes(raw: bytes) -> bool:
    if not raw.startswith(b'PK\x03\x04'):
        return False
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        try:
            topo = [list(r) for r in wb.worksheets[0].iter_rows(max_row=10, values_only=True)]
        finally:
            wb.close()
    except Exception:
        return False
    return _cabecalho(topo)[0] is not None


def _num(v) -> Decimal:
    if v is None or v == '' or v == '-':
        return Z
    if isinstance(v, (int, float)):
        return Decimal(repr(float(v)))
    s = str(v).strip()
    return _d(s) if ',' in s else Decimal(s)


def _txt(v) -> str:
    return re.sub(r'[\s   ]+', ' ', str(v if v is not None else '')).strip()


def _data(v) -> str:
    if hasattr(v, 'strftime'):
        return v.strftime('%Y-%m-%d')
    s = _txt(v)
    if re.fullmatch(DT, s):
        return _iso(s)
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}.*', s):
        return s[:10]
    raise ValueError(f'Data de pagamento não entendida: "{s}"')


def _caixa(conta: str) -> bool:
    u = conta.upper()
    return 'DINHEIRO' in u or u.startswith('VT ') or 'CAIXA' in u.split(' - ')[0]


def _vazio(s: str) -> bool:
    return s in ('', '-', '0')


def ler_movimentacoes(raw: bytes) -> dict:
    linhas = _linhas_xlsx(raw)
    n, I = _cabecalho(linhas)
    if n is None:
        raise ValueError('Planilha de Movimentações sem as colunas Pagamento / Conta de Pagamento / Despesa / Receitas.')
    g = lambda r, c: r[I[c]] if c in I and I[c] < len(r) else None
    brutas, avisos = [], []
    tot_d = tot_r = Z
    for k, r in enumerate(linhas[n + 1:], n + 2):
        if not any(c not in (None, '') for c in r):
            continue
        if g(r, 'Pagamento') in (None, ''):
            avisos.append(f'Linha {k}: sem data de pagamento (título em aberto) — fora.')
            continue
        d, rc = _num(g(r, 'Despesa')), _num(g(r, 'Receitas'))
        tot_d += d
        tot_r += rc
        if d and rc:
            raise ValueError(f'Linha {k}: Despesa e Receita preenchidas na mesma linha; nada foi importado.')
        if d < 0 or rc < 0:                       # estorno: valor negativo muda de lado (mesmo valor, sinal do banco)
            d, rc = (Z, -d) if d < 0 else (-rc, Z)
            avisos.append(f'Linha {k}: valor negativo ({_txt(g(r, "Descrição"))[:40]}) tratado como estorno, do outro lado.')
        brutas.append({'linha': k, 'pagamento': _data(g(r, 'Pagamento')), 'conta': _txt(g(r, 'Conta de Pagamento')),
                       'favorecido': _txt(g(r, 'Favorecido / Cliente')), 'doc': _txt(g(r, 'Nº Doc')),
                       'boleto': _txt(g(r, 'Nº Cheque ou Boleto')), 'parcela': _txt(g(r, 'Parcela')),
                       'tipo': _txt(g(r, 'T. de Lcto')), 'tipo_doc': _txt(g(r, 'Tipo de Doc.')),
                       'descricao': _txt(g(r, 'Descrição')), 'categoria': _txt(g(r, 'Sub-Categoria')) or _txt(g(r, 'Categoria')),
                       'centro': _txt(g(r, 'Centro de Custo')), 'forma': _txt(g(r, 'Foma de Pagamento') or g(r, 'Forma de Pagamento')),
                       'vencimento': g(r, 'Vencimento'), 'debito': d, 'credito': rc})
    if not brutas:
        raise ValueError('Nenhuma movimentação paga na planilha.')
    # rateio: mesmo documento + pagamento + conta + favorecido + parcela = um movimento no banco
    mov = OrderedDict()
    for b in brutas:
        tem_doc = not _vazio(b['doc']) or not _vazio(b['boleto'])
        lado = 'D' if b['debito'] else 'C'
        k = ((b['pagamento'], b['conta'], b['favorecido'], b['doc'], b['boleto'], b['parcela'], lado) if tem_doc
             else ('L', b['linha']))
        m = mov.setdefault(k, b | {'debito': Z, 'credito': Z, 'linhas': [], 'centros': [], 'categorias': []})
        m['debito'] += b['debito']
        m['credito'] += b['credito']
        m['linhas'].append(b['linha'])
        m['centros'].append(b['centro'])
        m['categorias'].append(b['categoria'])
    itens, meio = [], 0
    for m in mov.values():
        for lado in ('debito', 'credito'):
            q = m[lado].quantize(C, ROUND_HALF_UP)
            if m[lado] != q:
                meio += 1
            m[lado] = q
        itens.append(m)
    soma_d = sum((i['debito'] for i in itens), Z)
    soma_r = sum((i['credito'] for i in itens), Z)
    dif = abs((soma_r - soma_d) - (tot_r - tot_d))
    if dif > Decimal('0.01') * max(1, meio):
        raise ValueError(f'Movimentos agrupados (líquido {_br(soma_r - soma_d)}) diferem das colunas Despesa/Receitas '
                         f'(líquido {_br((tot_r - tot_d).quantize(C, ROUND_HALF_UP))}); nada foi importado.')
    datas = sorted(i['pagamento'] for i in itens)
    return {'periodo': (datas[0], datas[-1]), 'itens': itens, 'linhas': len(brutas), 'meio_centavo': meio,
            'totais': (tot_d, tot_r), 'avisos': avisos, 'hash': hashlib.sha256(raw).hexdigest()}


def _ultimo_dia(mes: str) -> str:
    import calendar
    return f'{mes}-{calendar.monthrange(int(mes[:4]), int(mes[5:7]))[1]:02d}'


def chave_secao(nome: str) -> str:
    return 'MOV|' + re.sub(r'\s+', ' ', nome.upper()).strip()


def partes_mov(lido: dict) -> list[dict]:
    contas = OrderedDict()
    for it in sorted(lido['itens'], key=lambda i: (i['pagamento'], i['linhas'][0])):
        contas.setdefault(it['conta'], OrderedDict()).setdefault(it['pagamento'][:7], []).append(it)
    out = []
    for i, (conta, meses) in enumerate(contas.items(), 1):
        banco = conta.split(' - ')[1].strip() if conta.count(' - ') >= 1 and conta[:3].isdigit() else ''
        for mes, its in meses.items():
            out.append({'parte': f'm{i}|{mes}', 'secao': conta, 'chave_secao': chave_secao(conta), 'conta': conta, 'banco': banco,
                        'mes': mes, 'inicio': max(lido['periodo'][0], mes + '-01'), 'fim': min(lido['periodo'][1], _ultimo_dia(mes)),
                        'caixa': _caixa(conta), 'sem_movimento': not its, 'saldo_inicial': None, 'saldo_final': None,
                        'itens': its, 'avisos': [], 'centavos': 0, 'conferido': True})
    return out


def resultado_mov(lido: dict, p: dict) -> dict:
    rows = []
    for k, it in enumerate(p['itens'], 1):
        c, d = it['credito'], it['debito']
        cats = list(OrderedDict.fromkeys(x for x in it['categorias'] if x))
        rows.append({'data': it['pagamento'], 'descricao': it['descricao'] or it['favorecido'], 'pessoa': it['favorecido'],
                     'credito': _br(c), 'debito': _br(d), 'valor': _br(c - d), 'natureza': 'C' if c else 'D',
                     'documento': '' if _vazio(it['doc']) else it['doc'], 'boleto': '' if _vazio(it['boleto']) else it['boleto'],
                     'parcela': '' if _vazio(it['parcela']) else it['parcela'], 'tipo_documento': it['tipo_doc'],
                     'forma_pagamento': it['forma'], 'centros_custo': ' | '.join(OrderedDict.fromkeys(it['centros'])),
                     'categoria': ' | '.join(cats), 'linhas_planilha': ','.join(map(str, it['linhas'])), 'linha': k, 'pagina': 1})
    cred = sum((i['credito'] for i in p['itens']), Z)
    deb = sum((i['debito'] for i in p['itens']), Z)
    av = ['Planilha sem saldo bancário: o cruzamento confere valor a valor com o extrato; o saldo vem do extrato.']
    agrup = sum(1 for i in p['itens'] if len(i['linhas']) > 1)
    if agrup:
        av.append(f'{agrup} movimento(s) juntaram linhas rateadas por centro de custo (mesmo documento, data e conta).')
    if lido['meio_centavo']:
        av.append(f'{lido["meio_centavo"]} rateio(s) com fração de centavo arredondados ao centavo no movimento.')
    return {'kind': 'finance', 'rows': rows, 'metadata': {
        'source': 'MOVIMENTACOES_XLSX', 'format': 'XLSX - Movimentações (conta de pagamento)', 'parte': p['parte'],
        'secao': p['secao'], 'chave_secao': p['chave_secao'], 'account_printed': '', 'bank_printed': p['banco'],
        'conta_relatorio': p['conta'], 'cnpj': '', 'start': p['inicio'], 'end': p['fim'], 'count': len(rows),
        'total_creditos': _br(cred), 'total_debitos': _br(deb), 'liquido_movimento': _br(cred - deb), 'netMovement': _br(cred - deb),
        'hash': lido['hash'], 'warnings': av, 'requires_review': True, 'kind_scope': 'CAIXA POR CONTA BANCARIA'}}


def resumo_mov(lido: dict) -> list[dict]:
    return [{k: (str(v) if isinstance(v, Decimal) else v) for k, v in p.items() if k != 'itens'} | {'linhas': len(p['itens'])}
            for p in partes_mov(lido)]


def processar_mov(raw: bytes) -> dict:
    lido = ler_movimentacoes(raw)
    ps = partes_mov(lido)
    td, tr = lido['totais']
    return {'kind': 'finance', 'rows': [], 'partes': {p['parte']: resultado_mov(lido, p) for p in ps}, 'metadata': {
        'source': 'MOVIMENTACOES_XLSX', 'format': 'XLSX - Movimentações (conta de pagamento)', 'multi_contas': True,
        'partes': resumo_mov(lido), 'start': lido['periodo'][0], 'end': lido['periodo'][1], 'cnpj': '',
        'count': len(lido['itens']), 'hash': lido['hash'],
        'warnings': [f'Planilha com {len({p["conta"] for p in ps})} contas de pagamento ({lido["linhas"]} linhas; '
                     f'despesas {_br(td.quantize(C, ROUND_HALF_UP))}, receitas {_br(tr.quantize(C, ROUND_HALF_UP))}): '
                     'importe por Conciliação › "Importar vários arquivos" (ou solte o arquivo na tela).'] + lido['avisos'][:5]}}
