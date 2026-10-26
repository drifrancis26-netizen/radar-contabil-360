"""v3.0.1: Acompanhamento de Entradas que era recusado ("25 linhas de nota com colunas ambíguas").

Causas reproduzidas com páginas sintéticas (valores e nomes inventados):
- lançamento com código de 1 dígito: alinhado à direita, começa em x≈22 e o leitor exigia x<20 — a nota sumia e o
  total do fornecedor não fechava;
- código colado na data ("901/08/2026");
- INSS retido colado no valor ("106,85INSS-RET"): não era separado nem contado como retenção;
- nome longo impresso por cima das colunas de valor: lido campo a campo (blocos do PDF)."""
from decimal import Decimal

import pytest

import fiscal_dominio as F
from test_fiscal_dominio import Pagina, _chars, _w

CAB = ('EMPRESA TESTE LTDA Página: 0001\nCNPJ: 11.222.333/0001-81 Emissão: 20/10/2026\n'
       'Insc Est.: 123 Hora: 12:50\nPeríodo: 01/08/2026 até 30/09/2026\nACOMPANHAMENTO DE ENTRADAS\n')


def _nota(top, cod, data, nota, forn, vi, vd, tipo='', base=('', '0,00'), imp=('', '0,00'), colado_data=False, colado_tipo=False, x_cod=None):
    ws = [_w('1', 0, top)]
    if colado_data:
        ws.append({'text': cod + data, 'x0': 16.3, 'x1': 54.9, 'top': top})
    else:
        ws += [_w(cod, x_cod or (25.1 - 3 * len(cod)), top), _w(data, 27.4, top)]
    ws += [_w('40', 156, top), _w('36', 181, top)]
    x = 189
    for p in forn.split():
        ws.append(_w(p, x, top)); x += 3 * len(p) + 3
    ws += [_w('BA', 301.9, top), _w('8001', 287.8, top), _w('1-933', 270.4, top)]   # ordem do fluxo: UF, AC, CFOP
    if vi:
        ws.append(_w(vi, 334.6, top))
    if colado_tipo:
        ws.append({'text': vd + tipo, 'x0': 342.2, 'x1': 383.0, 'top': top})
    else:
        ws.append(_w(vd, 342.2, top))
        if tipo:
            ws.append(_w(tipo, 360.2, top))
    if base[0]:
        ws.append(_w(base[0], 403.3, top))
    ws += [_w(base[1], 410.8, top), _w('11,00' if tipo else '0,00', 431.5, top)]
    if imp[0]:
        ws.append(_w(imp[0], 467.3, top))
    ws += [_w(imp[1], 472.0, top), _w('0,00', 521.3, top), _w('0,00', 559.6, top)]
    return ws, _chars(nota, 104, top)


def _total(top, vi, vd, geral=False):
    ws = [_w('1Total', 0, top), _w('Geral' if geral else 'Fornecedor', 17, top)]
    return ws + ([_w(vi, 334.6, top + 9)] if vi else []) + [_w(vd, 342.2, top + 9), _w('0,00', 559.6, top + 9)]


def _pagina(**kw):
    ws, cs = [], []
    a, ca = _nota(74, '9', '01/08/2026', '54', 'ANA EXEMPLO', '3', '000,00', **kw.get('a', {}))
    ws += a; cs += ca
    ws += _total(83, '3', '000,00')
    b, cb = _nota(110, '49', '01/08/2026', '2523', 'LIMPEZA EXEMPLO LTDA', '37', '106,85', tipo='INSS-RET',
                  base=('37', '106,85'), imp=('1', '428,61'), colado_tipo=True)
    ws += b; cs += cb
    ws += _total(119, '37', '106,85')
    ws += _total(140, '40', '106,85', geral=True)
    return Pagina(CAB, ws, cs)


def test_lancamento_de_um_digito_e_inss_retido():
    r = F.parse_paginas([_pagina()])
    n = {x['lancamento_dominio']: x for x in r['notas']}
    assert set(n) == {'9', '49'} and r['metadata']['blocos_conferidos'] == 2
    assert n['9']['valor'] == '3000.00' and n['9']['parte_nome'] == 'ANA EXEMPLO'
    assert n['49']['impostos'][0]['tipo'] == 'INSS-RET'
    assert n['49']['retencoes'] == '1428.61' and n['49']['valor_liquido'] == '35678.24'


def test_codigo_colado_na_data():
    r = F.parse_paginas([_pagina(a={'colado_data': True})])
    assert {x['lancamento_dominio'] for x in r['notas']} == {'9', '49'}
    assert next(x for x in r['notas'] if x['lancamento_dominio'] == '9')['data'] == '2026-08-01'


def test_antes_o_codigo_de_um_digito_sumia():
    """Reprodução do erro: com o código em x<20 o leitor antigo achava a nota; em x=22,2 (1 dígito real) não."""
    r = F.parse_paginas([_pagina(a={'x_cod': 22.2})])
    assert any(x['lancamento_dominio'] == '9' for x in r['notas'])


def test_nome_longo_por_cima_das_colunas_e_lido_pelos_blocos():
    pg = Pagina(CAB, [], [])
    pg.blocos = [{'text': t, 'x0': x, 'x1': x + 10, 'top': 200.0} for t, x in (
        ('61', 19.3), ('01/08/2026', 27.4), ('40', 155.9), ('40', 181.1),
        ('BORDADOS EXEMPLO INDUSTRIA DE CONFECCOES, ACESSORIOS E SERVICOS EM GERAL LTDA', 189.2),
        ('BA', 301.9), ('8001', 287.8), ('1-933', 270.4), ('3 088,00', 337.6),
        ('0,00', 416.7), ('0,00', 434.4), ('0,00', 477.8), ('0,00', 521.3), ('0,00', 559.6))]
    r = F._linha_por_blocos(pg, 200.0)
    assert r['vals'][0] == Decimal('3088.00') and len(r['vals']) == 6
    assert (r['cfop'], r['ac'], r['uf'], r['cod']) == ('1-933', '8001', 'BA', '40')
    assert r['nome'].endswith('EM GERAL LTDA')
    pg.blocos = pg.blocos[:-1]                          # falta uma coluna: não adivinha, continua bloqueando
    assert F._linha_por_blocos(pg, 200.0) is None


def test_numero_de_nota_longo_comeca_antes_da_coluna():
    """Relatado (RSM, REDE LONGEVUS): "5625251A" começa em x=94,9 e "2026000017567" em x=77,3; o leitor só via
    a partir de x=95 e gravava 625251 e 026000017567."""
    pg = _pagina()
    pg.chars = [c for c in pg.chars if abs(c['top'] - 74) > 2] + _chars('2026000017567', 77.3, 74) + [{'text': 'A', 'x0': 117.7, 'top': 74}]
    n = {x['lancamento_dominio']: x for x in F.parse_paginas([pg])['notas']}
    assert (n['9']['numero'], n['9']['serie']) == ('2026000017567', 'A')
