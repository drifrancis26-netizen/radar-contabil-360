"""v3.0.32 — mais sugestões no confronto extrato × financeiro, para os erros mais comuns do dia a dia. SOMENTE LEITURA.

Atua só sobre o que sobrou sem par depois das regras exatas (1:1, N:1) e das residuais (centavos, soma no dia).
Cada tipo exige candidato ÚNICO dos dois lados (um movimento do banco com um só candidato no financeiro e vice-versa);
empate não vira sugestão. Nada aqui confirma, baixa título, ajusta valor ou gera lançamento: é sugestão para revisar.

- NOME_NO_HISTORICO: mesmo dia e valor repetidos (hoje "ambíguo"), mas o nome da pessoa do financeiro aparece no
  histórico de um único movimento do banco (PIX ENVIADO MARIA SILVA ↔ pessoa MARIA SILVA).
- DATA_PROXIMA: mesmo valor e sinal, até 4 dias de distância (compensação de boleto, fim de semana, feriado);
  com o mesmo número de documento, até 10 dias.
- DIFERENCA_TARIFA: mesmo sinal, até 1 dia, o banco tem menos que o financeiro por até 3% e R$ 30,00 (tarifa de TED,
  taxa de boleto, desconto), e o histórico do banco traz o nome da pessoa do financeiro (ou o mesmo nº de documento).
- SINAL_INVERTIDO: mesmo valor, sinal oposto, até 1 dia (recebimento lançado como pagamento ou o contrário).
- DIGITACAO: mesmo sinal; dígitos trocados (1.520 × 1.250) no mesmo dia, ou, com o nome da pessoa no histórico do
  banco, dígitos trocados ou um dígito diferente (1.580 × 1.530) até 1 dia.
SINAL_INVERTIDO e DIGITACAO não orientam a contrapartida (o motor não herda a pessoa): servem de aviso.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import date
from decimal import Decimal

JANELA_DIAS = 4
JANELA_DOCUMENTO = 10
# v3.0.48: valor alto, igual e único dos dois lados, no mesmo mês: até 15 dias (folha lançada no financeiro no fim do mês
#   e paga antes no banco: FOL PAGTO 20/02 × FOLHA ADIANTAMENTO 28/02, R$ 30.655,18)
JANELA_MESMO_MES = 15
VALOR_MESMO_MES = 100000            # centavos (R$ 1.000,00)
TARIFA_MAX_CENTAVOS = 3000
TARIFA_MAX_PERC = Decimal('0.03')
TIPOS_SEM_VINCULO = {'SINAL_INVERTIDO', 'DIGITACAO'}
_GENERICAS = {'LTDA', 'EIRELI', 'EPP', 'COMERCIO', 'SERVICOS', 'SERVICO', 'DISTRIBUIDORA', 'INDUSTRIA', 'EMPRESA', 'BRASIL',
              'PAGAMENTO', 'PIX', 'TED', 'DOC', 'ENVIADO', 'RECEBIDO', 'TRANSF', 'BOLETO', 'PAG', 'REF', 'NF', 'CONTA', 'BANCO'}
_OPERACAO = re.compile(r'\b(TED|DOC|PIX|BOLETO|COBRANCA|CARTAO|TRANSF\w*|LIQUIDACAO|ANTECIP\w*|REDE|CIELO|STONE|GETNET)\b')


def _cent(v) -> int:
    return int((Decimal(str(v)) * 100).to_integral_value())


def _dia(s) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _norm(s) -> str:
    s = unicodedata.normalize('NFD', str(s or '').upper())
    return re.sub(r'[^A-Z0-9 ]', ' ', ''.join(c for c in s if unicodedata.category(c) != 'Mn'))


def _tokens(nome) -> set:
    return {w for w in _norm(nome).split() if len(w) >= 3 and not w.isdigit() and w not in _GENERICAS}


def _nome_bate(pessoa, historico) -> bool:
    """O nome da pessoa está no histórico: todos os nomes significativos (até 3) ou um nome raro e longo."""
    tp = _tokens(pessoa)
    if not tp:
        return False
    th = set(_norm(historico).split())
    principais = sorted(tp, key=len, reverse=True)[:3]
    return all(w in th for w in principais) if len(principais) > 1 else (len(principais[0]) >= 5 and principais[0] in th)


def _digitacao(a: int, b: int) -> str:
    sa, sb = str(abs(a)), str(abs(b))
    if sa == sb or len(sa) != len(sb) or len(sa) < 4:
        return ''
    if sorted(sa) == sorted(sb):                                   # dígitos trocados de lugar
        dif = [i for i in range(len(sa)) if sa[i] != sb[i]]
        return 'troca' if len(dif) == 2 and sa[dif[0]] == sb[dif[1]] and sa[dif[1]] == sb[dif[0]] else ''
    return 'um' if sum(1 for x, y in zip(sa, sb) if x != y) == 1 else ''   # um dígito diferente


def _item(tipo, b, f, nota):
    tb, tf = b['c'], f['c']
    return {'tipo': tipo, 'date': b['data'], 'bank_rows': [b['row']], 'finance_rows': [f['row']],
            'bank_total': str(Decimal(tb) / 100), 'finance_total': str(Decimal(tf) / 100), 'diferenca': str(Decimal(tb - tf) / 100),
            'finance_date': f['data'], 'status': 'SUGESTAO_REVISAR', 'vincula': tipo not in TIPOS_SEM_VINCULO, 'note': nota}


def _unicos(pares):
    """Mantém só os pares (b, f) em que b tem um único f e f tem um único b."""
    pb, pf = defaultdict(set), defaultdict(set)
    for b, f, *_ in pares:
        pb[b['row']].add(f['row']); pf[f['row']].add(b['row'])
    return [p for p in pares if len(pb[p[0]['row']]) == 1 and len(pf[p[1]['row']]) == 1]


def sugerir(only_bank, only_fin, braw, fraw, ambiguos=(), usados_b=(), usados_f=()):
    """only_bank/only_fin: listas do confronto (row, date, amount, description, document); braw/fraw: linhas originais
    (para pessoa e documento). usados_*: linhas já em grupos/residuais. Devolve a lista de sugestões."""
    ub, uf = set(usados_b), set(usados_f)
    B = [{'row': x['row'], 'data': x['date'], 'd': _dia(x['date']), 'c': _cent(x['amount']), 'desc': x.get('description', ''),
          'doc': str(x.get('document') or '').strip()} for x in only_bank if x['row'] not in ub]
    Fi = [{'row': x['row'], 'data': x['date'], 'd': _dia(x['date']), 'c': _cent(x['amount']), 'desc': x.get('description', ''),
           'doc': str(x.get('document') or '').strip(), 'pessoa': (fraw[x['row']].get('pessoa') if x['row'] < len(fraw) else '') or ''}
          for x in only_fin if x['row'] not in uf]
    out = []
    # 1) ambíguos (mesmo dia e valor repetidos) resolvidos pelo nome no histórico
    for a in ambiguos or ():
        bs = [{'row': i, 'data': a['date'], 'c': _cent(a['amount']), 'desc': (braw[i].get('descricao') or '')} for i in a['bank_rows']]
        fs = [{'row': i, 'data': a['date'], 'c': _cent(a['amount']), 'pessoa': (fraw[i].get('pessoa') or fraw[i].get('descricao') or '')} for i in a['finance_rows']]
        pares = _unicos([(b, f) for b in bs for f in fs if _nome_bate(f['pessoa'], b['desc'])])
        for b, f in pares:
            out.append(_item('NOME_NO_HISTORICO', b, f, f'Mesmo dia e valor se repetem; o nome "{f["pessoa"]}" do financeiro está no histórico do banco. '
                                                          'Confira antes de aceitar.'))
    usados_b2, usados_f2 = set(), set()

    def livres():
        return [b for b in B if b['row'] not in usados_b2], [f for f in Fi if f['row'] not in usados_f2]

    def aplica(tipo, pares, nota):
        for b, f, *extra in _unicos(pares):
            out.append(_item(tipo, b, f, nota(b, f, *extra)))
            usados_b2.add(b['row']); usados_f2.add(f['row'])

    # 2) data próxima (mesmo valor e sinal)
    bl, fl = livres()
    por_c = defaultdict(list)
    for f in fl:
        por_c[f['c']].append(f)
    pares = []
    for b in bl:
        for f in por_c.get(b['c'], ()):
            if not (b['d'] and f['d']):
                continue
            dd = (b['d'] - f['d']).days
            mesmo_doc = bool(b['doc']) and b['doc'] == f['doc']
            mesmo_mes = b['d'].month == f['d'].month and b['d'].year == f['d'].year and abs(b['c']) >= VALOR_MESMO_MES
            if dd and abs(dd) <= (JANELA_DOCUMENTO if mesmo_doc else JANELA_MESMO_MES if mesmo_mes else JANELA_DIAS):
                pares.append((b, f, dd, mesmo_doc))
    aplica('DATA_PROXIMA', pares, lambda b, f, dd, md: (
        f'Mesmo valor e sinal; o banco registrou {abs(dd)} {"dia" if abs(dd) == 1 else "dias"} {"depois" if dd > 0 else "antes"} do financeiro '
        f'({f["data"][8:10]}/{f["data"][5:7]} → {b["data"][8:10]}/{b["data"][5:7]})' + (', com o mesmo nº de documento' if md else '') +
        '. Compensação, fim de semana ou feriado: confira e aceite.'))

    def perto(b, f, dias=1):
        return b['d'] and f['d'] and abs((b['d'] - f['d']).days) <= dias

    from datetime import timedelta

    def vizinhos(fl):
        por = defaultdict(list)
        for f in fl:
            if f['d']:
                por[f['d']].append(f)
        return lambda b: [f for k in (-1, 0, 1) for f in por.get(b['d'] + timedelta(days=k), ())] if b['d'] else []

    # 3) tarifa/desconto retido pelo banco
    bl, fl = livres()
    pares = []
    viz = vizinhos(fl)
    for b in bl:
        for f in viz(b):
            if (b['c'] > 0) != (f['c'] > 0) or not perto(b, f):
                continue
            dif = abs(f['c']) - abs(b['c'])
            if 10 < dif <= TARIFA_MAX_CENTAVOS and Decimal(dif) <= TARIFA_MAX_PERC * abs(f['c']):
                if _nome_bate(f['pessoa'], b['desc']) or (b['doc'] and b['doc'] == f['doc']):
                    pares.append((b, f, dif))
    aplica('DIFERENCA_TARIFA', pares, lambda b, f, dif: (
        f'O banco tem R$ {Decimal(dif) / 100:.2f} a menos que o financeiro'.replace('.', ',') +
        ': possível tarifa, taxa ou desconto retido. Lance a diferença como tarifa/desconto se for o caso; o valor não é ajustado.'))

    # 4) sinal invertido
    bl, fl = livres()
    viz = vizinhos(fl)
    pares = [(b, f) for b in bl for f in viz(b) if b['c'] == -f['c'] and b['c']]
    aplica('SINAL_INVERTIDO', pares, lambda b, f: (
        f'Mesmo valor com sinal oposto: o banco tem {"saída" if b["c"] < 0 else "entrada"} e o financeiro {"entrada" if f["c"] < 0 else "saída"}... '
        .replace('financeiro saída', 'financeiro uma saída').replace('financeiro entrada', 'financeiro uma entrada').replace('... ', '. ') +
        'Corrija o lançamento no financeiro; nada é ligado automaticamente.'))

    # 5) erro de digitação
    bl, fl = livres()
    viz = vizinhos(fl)
    def dig_ok(b, f):
        if (b['c'] > 0) != (f['c'] > 0):
            return False
        tipo = _digitacao(b['c'], f['c'])
        if not tipo:
            return False
        nome = _nome_bate(f['pessoa'], b['desc']) or (b['doc'] and b['doc'] == f['doc'])
        return nome or (tipo == 'troca' and b['d'] == f['d'])     # troca de dígitos no mesmo dia, ou com o nome
    pares = [(b, f) for b in bl for f in viz(b) if dig_ok(b, f)]
    aplica('DIGITACAO', pares, lambda b, f: (
        f'Valores parecidos (banco {Decimal(b["c"]) / 100:,.2f} × financeiro {Decimal(f["c"]) / 100:,.2f}): possível erro de digitação. '
        .replace(',', 'X').replace('.', ',').replace('X', '.') + 'Confira o comprovante; nada é ligado automaticamente.'))
    return out
