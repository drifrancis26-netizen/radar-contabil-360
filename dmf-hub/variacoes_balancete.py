"""v3.0.135: o que mudou entre dois Balancetes (função pura) — conta nova, conta zerada, conta que mudou de lado e
variação relevante. Só contas patrimoniais analíticas (classificação 1 e 2): o Balancete é a fonte de saldo, e o saldo
de resultado acumula no ano, então a comparação mês a mês dele pertence ao Comparativo/DRE.

O critério de "relevante" é explícito e devolvido junto: variação de pelo menos `minimo` reais E de pelo menos
`percentual` do saldo anterior (conta que não existia ou estava zerada entra como nova, não como variação).
Tudo é indício para revisão: variação grande não é erro.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

Z = Decimal('0')
CENT = Decimal('0.005')


def D(v):
    if isinstance(v, Decimal):
        return v
    s = str(v if v is not None else '').replace('R$', '').replace('\xa0', '').replace(' ', '').strip()
    if not s:
        return Z
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return Decimal(s)
    except Exception:
        return Z


def _q(v):
    return str(D(v).quantize(Decimal('0.01')))


def _brl(v):
    return f'{D(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _n(s):
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()


def _analitica(r):
    a = r.get('analitica')
    return a is True or str(a).upper() in ('SIM', 'S', 'A', 'TRUE', '1')


def _lado_natural(cls, nome):
    lado = 'D' if cls[:1] == '1' else 'C'
    n = _n(nome)
    if n.startswith('(-)') or re.search(r'DEPRECIA|AMORTIZA|EXAUST|PERDAS? ESTIMAD|\bPDD\b|\bPECLD\b|CAPITAL A INTEGRALIZAR', n):
        lado = 'C' if lado == 'D' else 'D'
    return lado


def _mapa(rows):
    out = {}
    for r in rows or []:
        cls = str(r.get('classificacao') or '')
        cod = str(r.get('codigo') or '')
        if not cod or cls[:1] not in ('1', '2') or not _analitica(r):
            continue
        out[cod] = {'codigo': cod, 'classificacao': cls, 'descricao': str(r.get('descricao') or ''), 'saldo': D(r.get('saldo_atual'))}
    return out


def comparar(atual, anterior, minimo=Decimal('1000'), percentual=Decimal('0.20'), limite=60):
    """atual/anterior: linhas do Balancete (codigo, classificacao, descricao, saldo_atual com D positivo, analitica)."""
    a, b = _mapa(atual), _mapa(anterior)
    minimo, percentual = D(minimo), D(percentual)
    novas, zeradas, lado, variacoes = [], [], [], []
    for cod, x in a.items():
        ant = b.get(cod, {}).get('saldo', Z)
        s = x['saldo']
        base = {'codigo': cod, 'classificacao': x['classificacao'], 'descricao': x['descricao'], 'anterior': _q(ant), 'atual': _q(s), 'variacao': _q(s - ant)}
        if abs(ant) <= CENT and abs(s) > CENT:
            novas.append(base)
            continue
        if abs(s) <= CENT and abs(ant) > CENT:
            zeradas.append(base)
            continue
        if abs(s) <= CENT:
            continue
        if (s > 0) != (ant > 0):
            nat = _lado_natural(x['classificacao'], x['descricao'])
            contraria = (s > 0) != (nat == 'D')
            lado.append(dict(base, natureza=nat, agora_contraria=contraria,
                             texto=('Passou para o lado contrário à natureza: possível conta virada, revisar.' if contraria
                                    else 'Voltou para o lado natural.')))
            continue
        dif = s - ant
        if abs(dif) >= minimo and abs(dif) >= abs(ant) * percentual:
            variacoes.append(dict(base, percentual=_q(dif / abs(ant) * 100)))
    for cod, x in b.items():
        if cod not in a and abs(x['saldo']) > CENT:
            zeradas.append({'codigo': cod, 'classificacao': x['classificacao'], 'descricao': x['descricao'], 'anterior': _q(x['saldo']),
                            'atual': '0.00', 'variacao': _q(-x['saldo']), 'saiu_do_balancete': True})
    por_valor = lambda l: sorted(l, key=lambda r: -abs(D(r['variacao'])))
    total = {'novas': len(novas), 'zeradas': len(zeradas), 'mudou_de_lado': len(lado), 'variacoes': len(variacoes)}
    return {'criterio': {'minimo': _q(minimo), 'percentual': _q(percentual * 100),
                         'texto': f'Variação relevante: pelo menos R$ {_brl(minimo)} e pelo menos {int(percentual * 100)}% do saldo anterior. '
                                  'Só contas patrimoniais analíticas.'},
            'totais': total, 'novas': por_valor(novas)[:limite], 'zeradas': por_valor(zeradas)[:limite],
            'mudou_de_lado': por_valor(lado)[:limite], 'variacoes': por_valor(variacoes)[:limite]}
