"""v3.0.135: conferência do Razão importado (função pura): o que costuma sobrar depois de lançar o mês.

Três conferências, todas como indício para revisão (nada é alterado nem lançado):

  possíveis duplicidades   dois lançamentos com número diferente e todo o resto igual (data, conta, lado, valor,
                           histórico e contrapartida). Com banco no meio, o extrato pode mesmo ter dois movimentos
                           iguais no dia: a tela pede para conferir no extrato. Sem banco, é mais provável que o mesmo
                           lançamento tenha entrado duas vezes;
  transitórias             conta de transferência/transitória que não fecha em zero no dia (ou no fim do período);
  pendências               conta de pendência / a classificar / a identificar com saldo no fim do período.

As contas transitórias e de pendência são reconhecidas pelo nome do plano; o usuário pode informar outras.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from decimal import Decimal

Z = Decimal('0')
CENT = Decimal('0.005')
_TRANSITORIA = re.compile(r'TRANSFERENCIAS? ENTRE CONTAS|TRANSITORI|TRANSF\.? ENTRE|NUMERARIOS? EM TRANSITO')
_PENDENCIA = re.compile(r'PENDENCIA|A CLASSIFICAR|A IDENTIFICAR|NAO IDENTIFICAD|A REGULARIZAR|A APROPRIAR|SEM IDENTIFICACAO|LANCAMENTOS? A CONCILIAR')


def _n(s):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()).strip()


def D(v):
    if isinstance(v, Decimal):
        return v
    s = str(v if v is not None else '').strip()
    if not s:
        return Z
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    return Decimal(s)


def _q(v):
    return str(D(v).quantize(Decimal('0.01')))


def tipo_da_conta(conta):
    nome = _n(conta.get('nome'))
    if _TRANSITORIA.search(nome):
        return 'transitoria'
    if _PENDENCIA.search(nome):
        return 'pendencia'
    return ''


def _no_periodo(conta, inicio, fim):
    return [x for x in conta['itens'] if (not inicio or x['data'] >= inicio) and (not fim or x['data'] <= fim)]


def duplicidades(contas, bancos=(), inicio='', fim=''):
    """Grupos de lançamentos iguais com números diferentes. Cada lançamento aparece nas duas contas do Razão: o grupo
    é contado uma vez (pelo conjunto de números)."""
    bancos = {str(b) for b in bancos if b}
    vistos, out = set(), []
    for c in contas:
        grupos = defaultdict(list)
        for x in _no_periodo(c, inicio, fim):
            if not str(x.get('numero') or ''):
                continue
            grupos[(x['data'], x['lado'], str(D(x['valor'])), _n(x.get('historico')), str(x.get('contrapartida') or ''))].append(x)
        for (data, lado, valor, hist, cp), itens in grupos.items():
            nums = sorted({str(i['numero']) for i in itens})
            if len(nums) < 2:
                continue
            chave = (data, valor, frozenset(nums))
            if chave in vistos:
                continue
            vistos.add(chave)
            com_banco = c['conta'] in bancos or cp in bancos
            out.append({'data': data, 'valor': valor, 'historico': itens[0].get('historico') or '', 'numeros': nums, 'vezes': len(nums),
                        'conta': c['conta'], 'conta_nome': c.get('nome', ''), 'contrapartida': cp, 'lado': lado,
                        'com_banco': com_banco,
                        'texto': (f'{len(nums)} lançamentos iguais no banco em {data[8:10]}/{data[5:7]}: confira no extrato se o banco também tem {len(nums)} movimentos.'
                                  if com_banco else
                                  f'{len(nums)} lançamentos iguais sem banco: possível lançamento em duplicidade.')})
    out.sort(key=lambda d: (d['com_banco'], -D(d['valor'])))
    return out


def transitorias(contas, extras=(), inicio='', fim=''):
    """Contas transitórias: saldo no fim do período e dias em que o movimento não fecha em zero."""
    extras = {str(e) for e in extras if e}
    out = []
    for c in contas:
        if tipo_da_conta(c) != 'transitoria' and c['conta'] not in extras:
            continue
        por_dia = defaultdict(lambda: Z)
        for x in _no_periodo(c, inicio, fim):
            por_dia[x['data']] += D(x['valor']) if x['lado'] == 'D' else -D(x['valor'])
        dias = [{'data': d, 'diferenca': _q(v)} for d, v in sorted(por_dia.items()) if abs(v) > CENT]
        saldo = D(c['saldo_anterior']) + sum((D(x['valor']) if x['lado'] == 'D' else -D(x['valor'])
                                              for x in c['itens'] if not fim or x['data'] <= fim), Z)
        out.append({'conta': c['conta'], 'nome': c.get('nome', ''), 'saldo': _q(saldo), 'dias_abertos': dias,
                    'ok': abs(saldo) <= CENT and not dias})
    return out


def pendencias(contas, extras=(), fim=''):
    """Contas de pendência com saldo no fim do período, com os lançamentos mais recentes que formam o saldo."""
    extras = {str(e) for e in extras if e}
    out = []
    for c in contas:
        if tipo_da_conta(c) != 'pendencia' and c['conta'] not in extras:
            continue
        itens = [x for x in c['itens'] if not fim or x['data'] <= fim]
        saldo = D(c['saldo_anterior']) + sum((D(x['valor']) if x['lado'] == 'D' else -D(x['valor']) for x in itens), Z)
        if abs(saldo) <= CENT:
            continue
        lado = 'D' if saldo > 0 else 'C'
        resto, comp = abs(saldo), []
        for x in sorted(itens, key=lambda i: i['data'], reverse=True):    # os mais recentes do lado do saldo, até cobrir
            if x['lado'] != lado:
                continue
            comp.append({'data': x['data'], 'numero': str(x.get('numero') or ''), 'valor': _q(x['valor']), 'historico': x.get('historico') or '',
                         'contrapartida': str(x.get('contrapartida') or ''), 'k': x.get('k') or ''})
            resto -= D(x['valor'])
            if resto <= CENT or len(comp) >= 200:
                break
        out.append({'conta': c['conta'], 'nome': c.get('nome', ''), 'saldo': _q(saldo), 'lancamentos': comp,
                    'anterior_sem_detalhe': _q(max(resto, Z)),
                    'texto': f'{len(comp)} lançamento(s) mais recentes somam o saldo' + (
                        f'; R$ {_q(max(resto, Z))} vêm de antes do Razão importado (sem composição detalhada).' if resto > CENT else '.')})
    out.sort(key=lambda p: -abs(D(p['saldo'])))
    return out


def conferir(contas, bancos=(), transit_extras=(), pend_extras=(), inicio='', fim=''):
    dup = duplicidades(contas, bancos, inicio, fim)
    tra = transitorias(contas, transit_extras, inicio, fim)
    pen = pendencias(contas, pend_extras, fim)
    return {'duplicidades': dup, 'transitorias': tra, 'pendencias': pen,
            'resumo': {'duplicidades': len(dup), 'duplicidades_sem_banco': sum(1 for d in dup if not d['com_banco']),
                       'transitorias_abertas': sum(1 for t in tra if not t['ok']), 'transitorias': len(tra),
                       'pendencias': len(pen), 'valor_pendencias': _q(sum((abs(D(p['saldo'])) for p in pen), Z))}}
