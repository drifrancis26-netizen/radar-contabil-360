"""v3.0.62: Acompanhamento de Entradas/Saídas da Domínio no layout paisagem. Páginas sintéticas com blocos posicionados
(texto, x0, x1, top), como os que o leitor monta a partir do PDF."""
from decimal import Decimal

import pytest

import fiscal_paisagem_v362 as P

# colunas do cabeçalho: texto → (x0, x1)
CAB = {'Código': (20, 45), 'Data Emissão': (60, 100), 'Data Entrada': (105, 145), 'Nota': (150, 172), 'Série': (180, 195),
       'Espécie': (200, 222), 'Fornecedor': (260, 300), 'CNPJ/CPF/CEI/CAEPF': (380, 440), 'Insc. Est.': (450, 490),
       'CFOP': (500, 520), 'AC.': (530, 548), 'UF': (560, 572), 'Valor Contábil': (580, 640), 'Base Cálculo': (660, 710),
       'Alíq.': (720, 740), 'Valor': (750, 790)}


def b(texto, x0, x1, top):
    return {'text': texto, 'x0': x0, 'x1': x1, 'top': top}


def cabecalho(top=100):
    return [b(t, x0, x1, top) for t, (x0, x1) in CAB.items()]


def nota(top, cod, emis, ent, numero, nome, cnpj, cfop, valor, imposto=None):
    """Linha de nota. imposto = (tipo, base, alíquota, valor) na mesma linha."""
    L = [b(cod, 20, 40, top), b(emis, 60, 100, top), b(ent, 105, 145, top), b(numero, 150, 170, top), b('1', 182, 186, top),
         b('36', 202, 210, top), b('77', 230, 240, top), b(nome, 262, 370, top), b(cnpj, 380, 445, top),
         b(cfop, 500, 518, top), b('1102', 530, 546, top), b('BA', 560, 570, top), b(valor, 600, 640, top)]
    if imposto:
        L += imposto_blocos(top, *imposto)
    return L


def imposto_blocos(top, tipo, base, aliq, valor):
    return [b(tipo, 645, 655, top), b(base, 670, 710, top), b(aliq, 725, 740, top), b(valor, 755, 790, top)]


def total(top, rotulo, valor):
    return [b(rotulo, 300, 360, top), b(valor, 600, 640, top + 8)]


class Pagina:
    def __init__(self, blocos):
        self.blocos = blocos


def relatorio(linhas_extra=None, total_geral='1.500,00', total_forn='1.500,00'):
    bl = cabecalho()
    bl += nota(120, '101', '01/08/2026', '03/08/2026', '5501', 'ALFA SERVICOS LTDA', '44.555.666/0001-99', '1-933', '1.000,00',
               ('ISS', '1.000,00', '5,00', '50,00'))
    bl += imposto_blocos(130, 'IRRF', '1.000,00', '1,50', '15,00')
    bl += nota(140, '102', '02/08/2026', '04/08/2026', '5502', 'ALFA SERVICOS LTDA', '44.555.666/0001-99', '1-933', '500,00')
    bl += linhas_extra or []
    bl += total(160, 'Total Fornecedor', total_forn)
    bl += total(190, 'Total Geral', total_geral)
    return [Pagina(bl)]


def test_reconhece_o_layout_pelo_cabecalho():
    assert P.eh_paisagem(Pagina(cabecalho()))
    assert not P.eh_paisagem(Pagina([b('Data Entrada', 105, 145, 100), b('Valor Contábil', 580, 640, 100)]))   # faltam colunas
    assert not P.eh_paisagem(object())


def test_le_notas_impostos_e_confere_os_totais():
    r = P.parse(relatorio(), 'entradas', '11222333000181', ('01/08/2026', '31/08/2026'), 'EMPRESA TESTE')
    assert r['kind'] == 'fiscal' and r['tipo'] == 'entradas'
    n1, n2 = r['notas']
    assert (n1['numero'], n1['data'], n1['data_emissao'], n1['cfop'], n1['uf']) == ('5501', '2026-08-03', '2026-08-01', '1-933', 'BA')
    assert n1['parte_nome'] == 'ALFA SERVICOS LTDA' and n1['parte_documento'] == '44555666000199' and n1['sentido'] == 'recebida'
    assert [(i['tipo'], i['valor']) for i in n1['impostos']] == [('ISS', '50.00'), ('IRRF', '15.00')]
    assert n1['retencoes'] == '15.00' and n1['valor_liquido'] == '985.00'          # ISS próprio não é retenção; IRRF é
    assert n2['valor'] == '500.00' and n2['impostos'] == []
    m = r['metadata']
    assert (m['start'], m['end'], m['count'], m['total_geral'], m['blocos_conferidos']) == ('2026-08-01', '2026-08-31', 2, '1500.00', 1)
    assert m['requires_review'] is True


def test_total_geral_diferente_bloqueia():
    with pytest.raises(ValueError, match='não fecha com o Total Geral'):
        P.parse(relatorio(total_geral='1.600,00'), 'entradas', 'x', ('01/08/2026', '31/08/2026'), '')


def test_total_do_fornecedor_diferente_bloqueia():
    with pytest.raises(ValueError, match='fornecedor encerrado'):
        P.parse(relatorio(total_forn='1.499,00'), 'entradas', 'x', ('01/08/2026', '31/08/2026'), '')


def test_linha_de_nota_sem_cfop_bloqueia_tudo():
    ruim = [x for x in nota(150, '103', '05/08/2026', '05/08/2026', '5503', 'BETA LTDA', '1', '1-556', '0,00') if x['text'] != '1-556']
    with pytest.raises(ValueError, match='colunas ambíguas'):
        P.parse(relatorio(ruim), 'entradas', 'x', ('01/08/2026', '31/08/2026'), '')


def test_sem_total_geral_bloqueia():
    pg = relatorio()[0]
    pg.blocos = [x for x in pg.blocos if x['top'] < 185]
    with pytest.raises(ValueError, match='Total Geral impresso não encontrado'):
        P.parse([pg], 'entradas', 'x', ('01/08/2026', '31/08/2026'), '')


def test_pagina_sem_cabecalho_bloqueia():
    with pytest.raises(ValueError, match='cabeçalho das colunas não encontrado na página 2'):
        P.parse(relatorio() + [Pagina([b('qualquer', 10, 20, 50)])], 'entradas', 'x', ('01/08/2026', '31/08/2026'), '')


def test_saidas_e_nota_zerada():
    zerada = nota(150, '103', '05/08/2026', '05/08/2026', '5503', 'ALFA SERVICOS LTDA', '44.555.666/0001-99', '5-949', '0,00')
    r = P.parse(relatorio(zerada), 'saidas', 'x', ('01/08/2026', '31/08/2026'), '')
    assert r['notas'][0]['sentido'] == 'emitida' and r['metadata']['zeradas'] == 1 and r['notas'][2]['zerada']
    assert Decimal(r['metadata']['soma_notas']) == Decimal('1500.00')
