"""Leitor dos relatórios fiscais da Domínio (Acompanhamento de Entradas/Saídas).

Usa páginas SINTÉTICAS (empresa e valores inventados) que reproduzem as armadilhas
do layout real: tokens colados ("730,00ISS"), UF colada ao fim do nome ("LTDA.PE"),
série de 3 dígitos colada ao número da nota, "1" solto na margem, valor com espaço
como milhar, linha de FUNRURAL abaixo da nota e conferência de totais impressos.

O teste com PDFs reais é opcional (DMF_TEST_DOCUMENTS), pois os originais são
dados do cliente e nunca são versionados.
"""
import os
from decimal import Decimal
from pathlib import Path

import pytest

import fiscal_dominio as F


class Pagina:
    def __init__(self, texto, palavras, chars):
        self._texto, self._palavras, self.chars = texto, palavras, chars

    def extract_text(self, **kw):
        return self._texto

    def extract_words(self, **kw):
        return self._palavras


def _w(texto, x0, top):
    return {'text': texto, 'x0': x0, 'x1': x0 + 3 * len(texto), 'top': top}


def _chars(texto, x0, top):
    return [{'text': c, 'x0': x0 + 3 * i, 'top': top} for i, c in enumerate(texto)]


def _cabecalho(tipo):
    titulo = 'ACOMPANHAMENTO DE SAÍDAS' if tipo == 'saidas' else 'ACOMPANHAMENTO DE ENTRADAS'
    return ('EMPRESA TESTE LTDA Página: 0001\nCNPJ: 11.222.333/0001-81 Emissão: 20/10/2026\n'
            'Insc Est.: 123 Hora: 12:50\nPeríodo: 01/07/2026 até 31/07/2026\n' + titulo + '\n')


def _linha_saida(top, cod, data, nota, serie, cliente, valor_int, valor_dec):
    """Linha de saída: nota e série em colunas separadas; ICMS à parte; sem colagens."""
    ws = [_w(cod, 13, top), _w(data, 28, top), _w('36', 156, top), _w('436', 178, top)]
    ws += [_w('BA', 305, top), _w('5001', 291, top), _w('5-102', 274, top)]
    x = 189
    for parte in cliente.split():
        ws.append(_w(parte, x, top))
        x += 3 * len(parte) + 3
    if valor_int:
        ws += [_w(valor_int, 337, top), _w(valor_dec, 345, top)]
    else:
        ws += [_w(valor_dec, 345, top)]
    ws += [_w('ICMS', 363, top)] + [_w('0,00', 420, top), _w('0,00', 477, top),
                                     _w('0,00', 517, top), _w('0,00', 437, top)]
    ws += [_w('0,00', 548, top)]
    return ws, _chars(nota, 97, top) + _chars(serie, 114, top)


def _total(topo, valor_int, valor_dec, geral=False):
    ws = [_w('1Total', 0, topo), _w('Geral' if geral else 'Cliente', 17, topo)]
    v = [_w(valor_int, 337, topo + 9)] if valor_int else []
    v += [_w(valor_dec, 345, topo + 9), _w('ICMS', 363, topo + 9)]
    return ws + v


def _pagina_saidas(total_geral=('', '70,00')):
    ws, cs = [], []
    a, ca = _linha_saida(74, '7001', '05/07/2026', '12345', '2', 'CLIENTE UM LTDA', '60', '945,00')
    ws += a; cs += ca
    ws += _total(83, '60', '945,00')
    b, cb = _linha_saida(110, '7002', '08/07/2026', '12346', '2', 'CLIENTE DOIS', '', '70,00')
    ws += [_w('1', 0, 110)] + b; cs += cb       # "1" solto na margem
    c, cc = _linha_saida(119, '7003', '09/07/2026', '12347', '2', 'CLIENTE DOIS', '', '0,00')
    ws += c; cs += cc                             # nota zerada (cancelada/inutilizada)
    ws += _total(128, '', '70,00')
    ws += _total(150, total_geral[0] or '61', total_geral[1] if total_geral[0] else '015,00', geral=True)
    return Pagina(_cabecalho('saidas'), ws, cs)


def test_saidas_le_nota_serie_valor_e_confere_totais():
    r = F.parse_paginas([_pagina_saidas()])
    assert r['tipo'] == 'saidas'
    n = r['notas']
    assert [x['numero'] for x in n] == ['12345', '12346', '12347']
    assert n[0]['serie'] == '2'
    assert n[0]['valor'] == '60945.00'                 # milhar com espaço
    assert (n[0]['uf'], n[0]['acumulador'], n[0]['cfop']) == ('BA', '5001', '5-102')
    assert n[0]['parte_nome'] == 'CLIENTE UM LTDA' and n[0]['parte_codigo'] == '436'
    assert n[0]['sentido'] == 'emitida' and n[0]['data'] == '2026-07-05'
    assert n[1]['valor'] == '70.00'                    # "1" da margem não vira nota
    assert n[2]['zerada'] is True and n[0]['zerada'] is False
    m = r['metadata']
    assert m['cnpj'] == '11.222.333/0001-81'
    assert (m['start'], m['end']) == ('2026-07-01', '2026-07-31')
    assert m['total_geral'] == '61015.00' and m['blocos_conferidos'] == 2


def test_total_geral_divergente_bloqueia():
    with pytest.raises(ValueError, match='Total Geral'):
        F.parse_paginas([_pagina_saidas(total_geral=('61', '016,00'))])


def _pagina_entradas():
    top = 76
    ws = [_w('16602', 10, top), _w('05/03/2026'[:10], 27, top), _w('880', 178, top), _w('40', 156, top),
          _w('0,00', 560, top), _w('0,00', 521, top), _w('730,00', 411, top), _w('2,50', 434, top),
          _w('18,25', 475, top),
          # nome com a UF colada ("LTDA.PE") e AC/CFOP na ordem do fluxo: UF colada, AC, CFOP
          _w('30.183.942', 189, top), _w('FULANO', 217, top), _w('SERVICOS', 240, top),
          _w('LTDA.PE', 285, top), _w('8001', 288, top), _w('1-933', 270, top),
          _w('730,00ISS', 342, top)]                       # valor colado ao tipo
    cs = _chars('153', 106.7, top) + _chars('A', 117.7, top)
    # nota de produtor rural: série 930 colada ao número 480, FUNRURAL na linha de baixo
    t2 = 112
    ws += [_w('17509', 10, t2), _w('05/06/2026', 27, t2), _w('938', 178, t2), _w('36', 156, t2),
           _w('ABEL', 189, t2), _w('TESTE', 207, t2), _w('BA', 302, t2), _w('1020', 288, t2),
           _w('1-102', 270, t2), _w('61', 337, t2), _w('714,13', 345, t2), _w('ICMS', 365, t2),
           _w('0,00', 417, t2), _w('0,00', 434, t2), _w('0,00', 478, t2), _w('0,00', 521, t2),
           _w('61', 540, t2), _w('714,13', 548, t2)]
    cs += _chars('480', 106.7, t2) + _chars('930', 117.7, t2)
    ws += [_w('FUNRURAL', 340, t2 + 9), _w('61', 395, t2 + 9), _w('714,13', 405, t2 + 9),
           _w('1,63', 434, t2 + 9), _w('1', 470, t2 + 9), _w('005,94', 478, t2 + 9),
           _w('0,00', 521, t2 + 9), _w('0,00', 560, t2 + 9)]
    ws += [_w('Total', 0, 150), _w('Fornecedor', 17, 150),
           _w('62', 330, 159), _w('444,13', 345, 159)]
    ws += [_w('1Total', 0, 180), _w('Geral', 17, 180), _w('62', 330, 189), _w('444,13', 345, 189)]
    return Pagina(_cabecalho('entradas'), ws, cs)


def test_entradas_tokens_colados_uf_serie_e_retencao():
    pg = _pagina_entradas()
    # a 1ª nota é de serviço (ISS); fecha por soma com a 2ª no Total Geral
    pg._palavras = [w for w in pg._palavras if not (w['text'] == 'Fornecedor' or
                                                    (w['top'] == 159))]
    pg._palavras = [w for w in pg._palavras if w['top'] != 150]
    r = F.parse_paginas([pg])
    a, b = r['notas']
    assert a['sentido'] == 'recebida'
    assert (a['numero'], a['serie'], a['valor']) == ('153', 'A', '730.00')
    assert a['uf'] == 'PE' and a['parte_nome'] == '30.183.942 FULANO SERVICOS LTDA'
    assert a['impostos'][0]['tipo'] == 'ISS'
    assert (b['numero'], b['serie']) == ('480', '930')
    assert b['valor'] == '61714.13'
    fun = [i for i in b['impostos'] if i['tipo'] == 'FUNRURAL'][0]
    assert fun['valor'] == '1005.94'
    assert b['retencoes'] == '1005.94'
    assert Decimal(b['valor_liquido']) == Decimal('60708.19')   # pagamento sai líquido


def test_documento_estranho_recusado():
    pg = Pagina('RELATORIO QUALQUER\nCNPJ: 11.222.333/0001-81', [], [])
    with pytest.raises(ValueError, match='não reconhecido'):
        F.parse_paginas([pg])


REF = Path(os.environ.get('DMF_TEST_DOCUMENTS', '/nonexistent'))


def test_pdfs_reais_fecham_totais():
    achou = False
    for nome in ('Saídasvalidadas.pdf', 'Entradasvalidadas.pdf'):
        p = REF / nome
        if p.exists():
            achou = True
            r = F.parse_fiscal_dominio(p.read_bytes())
            assert r['metadata']['soma_notas'] == r['metadata']['total_geral']
    if not achou:
        pytest.skip('PDFs fiscais reais são externos; defina DMF_TEST_DOCUMENTS')
