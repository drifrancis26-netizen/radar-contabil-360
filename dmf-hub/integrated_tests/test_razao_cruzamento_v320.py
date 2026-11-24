"""v3.0.20: Razão da Domínio em Excel (.xls/.xlsx) e cruzamento entre contas (Adiantamento × Fornecedores).

Dados sintéticos (integrated_tests/razao_sintetico.py e fixtures/razao_sintetico.xls, gerado do mesmo .xlsx).
"""
import io
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

import planilha_xls as PX
import razao_planilha as RP
import razao_v14 as RZ
import razao_cruzamento_v320 as X
import razao_sintetico as S
from test_radar_v2 import client  # noqa: F401

XLS = Path(__file__).resolve().parent / 'fixtures' / 'razao_sintetico.xls'            # as três contas
XLS_ADTO = Path(__file__).resolve().parent / 'fixtures' / 'razao_adto_sintetico.xls'  # só a 557


# ------------------------------------------------------------------ leitura

def test_xls_de_uma_conta_so():
    r = RP.ler(XLS_ADTO.read_bytes())
    assert r['conferido'] and [c['codigo'] for c in r['contas']] == ['557']


def test_xls_lido_igual_ao_xlsx_de_origem():
    g = PX.grade(XLS.read_bytes())
    ws = load_workbook(io.BytesIO(S.planilha()), read_only=True, data_only=True).active
    ref = [list(r) for r in ws.iter_rows(values_only=True)]
    norm = lambda v: v.date() if hasattr(v, 'hour') and not (v.hour or v.minute) else v
    for i, r in enumerate(ref):
        for j, v in enumerate(r):
            got = g[i][j] if i < len(g) and j < len(g[i]) else None
            if isinstance(v, float):
                assert got == pytest.approx(v), (i, j)
            else:
                assert got == norm(v), (i, j, got, v)


@pytest.mark.parametrize('formato', ['xls', 'xlsx'])
def test_razao_excel_confere_saldo_e_totais(formato):
    raw = XLS.read_bytes() if formato == 'xls' else S.planilha()
    r = RP.ler(raw)
    assert r['conferido'], r['avisos']
    assert r['metadata'] == {'empresa': 'EMPRESA SINTETICA LTDA', 'cnpj': '11222333000181', 'inicio': '01/01/2026', 'fim': '31/03/2026'}
    contas = {c['codigo']: c for c in r['contas']}
    assert set(contas) == {'557', '1630', '1631'}
    a = contas['557']
    assert (a['classificacao'], a['nome']) == ('1.1.3.05.001', 'ADIANTAMENTO DE FORNECEDOR')
    assert a['saldo_final'] == Decimal('2550.00') and contas['1631']['saldo_anterior'] == Decimal('-100.00')
    e = a['lancamentos'][1]
    assert (e['data'], e['numero'], e['contrapartida'], e['debito'], e['credito']) == ('20/01/2026', '901', '550', Decimal('1500.00'), Decimal('0'))
    assert all(isinstance(x['debito'], Decimal) and isinstance(x['credito'], Decimal) for c in r['contas'] for x in c['lancamentos'])


def test_saldo_impresso_diferente_bloqueia():
    r = RP.ler(S.planilha(saldo_errado=True))
    assert not r['conferido'] and any('difere do calculado' in a for a in r['avisos'])


def test_total_da_conta_diferente_bloqueia():
    contas = [(c, cl, n, ant, list(l)) for c, cl, n, ant, l in S.CONTAS]
    raw = S.planilha(contas)
    wb = load_workbook(io.BytesIO(raw)); ws = wb.active
    for row in ws.iter_rows():
        if row[4].value == 'Total da conta:':
            row[8].value = row[8].value + 1; break
    buf = io.BytesIO(); wb.save(buf)
    r = RP.ler(buf.getvalue())
    assert not r['conferido'] and any('Total da conta' in a for a in r['avisos'])


def test_arquivo_que_nao_e_planilha():
    with pytest.raises(ValueError):
        PX.grade(b'isto nao e excel' * 100)
    with pytest.raises(ValueError):
        RP.grade(b'%PDF-1.4 qualquer coisa')
    xls = bytearray(XLS.read_bytes()); xls[600:4000] = b'\x00' * 3400     # diretório/setores destruídos
    with pytest.raises(ValueError):
        PX.grade(bytes(xls))


# ------------------------------------------------------------------ cruzamento (função pura)

def _preparado():
    r = RP.ler(S.planilha())
    out = {}
    for c in r['contas']:
        itens = RZ.chaves(c['lancamentos'])
        out[c['codigo']] = {'conta': c['codigo'], 'nome': c['nome'], 'itens': itens, 'ocup': set()}
    return out


def test_notas_no_historico():
    assert X.notas('Pagamento do título 10/1 de ALFA referente a NFPE 1001.') == {'1001'}
    assert X.notas('PG. REF. <NFPE.4004> PAGAMENTO BETA') == {'4004'}
    assert X.notas('PG. REF. <7043229/1> DELL COMPUTADORES') == {'7043229'}
    assert X.notas('PG. REF. <9373 - 2/2> G R COMERCIO') == {'9373'}
    assert X.notas('VLR REF NF 0646665 ELETRICA BAHIANA') == {'646665'}
    assert X.notas('Pagamento de adiantamento a ALFA referente a PEDIDO 77') == set()


def test_sugere_pagamento_no_adiantamento_contra_nota_do_fornecedor():
    c = _preparado()
    a = c['557']
    s = X.sugerir(a, a['itens'], set(), [c['1630'], c['1631']])
    por_nota = {g['nota']: g for g in s['sugestoes']}
    assert set(por_nota) == {'1001', '2002', '4004'}
    assert por_nota['1001']['conta_b'] == '1630' and [x['numero'] for x in por_nota['1001']['a']] == ['901']
    # duas parcelas no adiantamento × uma nota no fornecedor
    assert por_nota['2002']['conta_b'] == '1631' and sorted(x['numero'] for x in por_nota['2002']['a']) == ['902', '903']
    assert por_nota['2002']['valor'] == '800.00'
    # mesma nota 4004 em dois fornecedores: o nome no histórico decide (BETA)
    assert por_nota['4004']['conta_b'] == '1631' and [y['numero'] for y in por_nota['4004']['b']] == ['811']
    # abatimento (as duas pernas do mesmo lançamento 950) não é cruzamento
    assert not any(x['numero'] == '950' for g in s['sugestoes'] for x in g['a'] + g['b'])


def test_ja_conciliado_dentro_da_conta_nao_e_sugerido():
    c = _preparado()
    a = c['557']
    k901 = next(x['k'] for x in a['itens'] if x['numero'] == '901')
    s = X.sugerir(a, a['itens'], {k901}, [c['1630'], c['1631']])
    assert '1001' not in {g['nota'] for g in s['sugestoes']}


def test_conferencia_de_espelho():
    c = _preparado()
    e = X.espelho(c['557'], c['557']['itens'], [c['1630'], c['1631']])
    assert e['conferidos'] == 1 and e['faltando_total'] == 0       # lançamento 950 está nos dois Razões
    e2 = X.espelho(c['557'], c['557']['itens'], [dict(c['1630'], itens=[x for x in c['1630']['itens'] if x['numero'] != '950'])])
    assert e2['conferidos'] == 0 and e2['faltando_total'] == 1 and e2['faltando'][0]['numero'] == '950'


# ------------------------------------------------------------------ fluxo pela API

def _planilha_de(*codigos):
    return S.planilha([c for c in S.CONTAS if c[0] in codigos])


def _importa(t, h, nome, raw):
    r = t.post('/api/v14/company/a/razao', files={'file': (nome, raw)}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_dois_razoes_em_excel_e_cruzamento_completo(client):
    t, h = client
    # dois relatórios: o do Adiantamento em .xls e o dos fornecedores em .xlsx
    adto = _importa(t, h, 'Razao_adto.xls', XLS_ADTO.read_bytes())
    forn = _importa(t, h, 'Razao_fornecedores.xlsx', _planilha_de(1630, 1631))
    assert [c['conta'] for c in adto['contas']] == ['557'] and {c['conta'] for c in forn['contas']} == {'1630', '1631'}
    assert {c['conta'] for c in t.get('/api/v14/company/a/razao').json()['contas']} == {'557', '1630', '1631'}

    v = t.get('/api/v14/company/a/razao/557/cruzamento').json()
    assert v['contas_cruzadas'] == 2 and v['valor_sugerido'] == '2550.00'
    assert {g['nota'] for g in v['sugestoes']} == {'1001', '2002', '4004'}
    assert v['espelho']['conferidos'] == 1 and v['espelho']['faltando_total'] == 0
    so_alfa = t.get('/api/v14/company/a/razao/557/cruzamento?com=1630').json()
    assert so_alfa['contas_cruzadas'] == 1 and {g['nota'] for g in so_alfa['sugestoes']} == {'1001'}

    # par inválido (soma diferente) é recusado; os válidos viram conciliação nas duas contas
    g = {x['nota']: x for x in v['sugestoes']}
    ruim = {'a': [x['k'] for x in g['2002']['a']][:1], 'conta_b': '1631', 'b': [y['k'] for y in g['2002']['b']]}
    pares = [{'a': [x['k'] for x in s['a']], 'conta_b': s['conta_b'], 'b': [y['k'] for y in s['b']], 'nota': 'NF ' + s['nota']} for s in v['sugestoes']]
    r = t.post('/api/v14/company/a/razao/557/cruzamento', json={'pares': [ruim] + pares}, headers=h).json()
    assert r == {'conciliados': 3, 'recusados': [0]}
    # repetir não duplica
    assert t.post('/api/v14/company/a/razao/557/cruzamento', json={'pares': pares}, headers=h).json()['conciliados'] == 0

    a = t.get('/api/v14/company/a/razao/557').json()
    entre = [m for m in a['conciliacoes'] if m['tipo'] == 'entre_contas']
    assert len(entre) == 3 and all('reclassificar no sistema contábil' in m['nota'] for m in entre)
    res = a['resumo']
    # saldo final = saldo anterior + (aberto D − aberto C) + diferenças das conciliações (cada lado entre contas)
    assert Decimal(res['saldo_final']) == (Decimal(res['saldo_anterior']) + Decimal(res['diferenca_aberta'])
                                           + Decimal(res['diferencas_justificadas']) + Decimal(res['entre_contas']))
    assert res['diferencas_justificadas'] == '0' and res['entre_contas'] == '2550.00'
    assert res['debito_aberto'] == '300.00' and res['credito_aberto'] == '300.00'
    # a conciliação de uma conta só continua funcionando: adiantamento 900 × abatimento 950 (mesmo valor)
    sug = [p for p in a['sugestoes'] if {a_['numero'] for a_ in a['itens'] if a_['k'] in (p['debito'], p['credito'])} == {'900', '950'}]
    assert len(sug) == 1
    assert t.post('/api/v14/company/a/razao/557/sugestoes', json={'pares': [{'debito': sug[0]['debito'], 'credito': sug[0]['credito']}]}, headers=h).json()['conciliados'] == 1
    assert t.get('/api/v14/company/a/razao/557').json()['resumo']['itens_abertos'] == 0

    b = t.get('/api/v14/company/a/razao/1631').json()
    assert {m['tipo'] for m in b['conciliacoes']} == {'entre_contas'} and b['resumo']['itens_abertos'] == 1   # sobra o pagamento 812
    # desfazer pelo lado do fornecedor desfaz os dois lados
    mid = next(m['id'] for m in b['conciliacoes'] if '2002' in m['nota'])
    assert t.delete(f'/api/v14/company/a/razao/1631/conciliacao/{mid}', headers=h).status_code == 200
    a2 = t.get('/api/v14/company/a/razao/557').json()
    assert len([m for m in a2['conciliacoes'] if m['tipo'] == 'entre_contas']) == 2
    assert {g['nota'] for g in t.get('/api/v14/company/a/razao/557/cruzamento').json()['sugestoes']} == {'2002'}
    trilha = [x['acao'] for x in t.get('/api/v14/company/a/razao/557').json()['trilha']]
    assert 'entre_contas' in trilha and 'desfeita' in trilha
    # Excel da composição do saldo continua saindo
    x = t.get('/api/v14/company/a/razao/557/abertos.xlsx')
    assert x.status_code == 200 and x.content[:2] == b'PK'
    wb = load_workbook(io.BytesIO(x.content))
    rotulos = {c.value: c.row for c in wb['Resumo']['A'] if c.value}
    assert 'Conciliado com outras contas' in rotulos
    assert wb['Resumo'].cell(rotulos['Conciliado com outras contas'], 2).value == 1750      # 1500 + 250 (a 2002 foi desfeita)
    tipos = {c.value for c in wb['Conciliações']['B'] if c.value}
    assert 'Entre contas (reclassificar no sistema contábil)' in tipos
    # relatório da empresa: um par por linha, com a reclassificação (débito no fornecedor, crédito no adiantamento)
    e = t.get('/api/v14/company/a/razao-entre-contas.xlsx')
    assert e.status_code == 200
    w = load_workbook(io.BytesIO(e.content))
    linhas = [r for r in w['Entre contas'].iter_rows(min_row=5, values_only=True) if r and isinstance(r[0], int)]
    assert len(linhas) == 2 and {r[1] for r in linhas} == {'NF 1001', 'NF 4004'}
    nf1001 = next(r for r in linhas if r[1] == 'NF 1001')
    assert nf1001[2] == 1500 and nf1001[3] == '557' and nf1001[7] == '1630'
    assert nf1001[11].startswith('1630 ') and nf1001[12].startswith('557 ')
    assert len([r for r in w['Lançamentos'].iter_rows(min_row=2, values_only=True) if r[0]]) == 4
    so_1631 = load_workbook(io.BytesIO(t.get('/api/v14/company/a/razao-entre-contas.xlsx?conta=1631').content))
    assert [r[1] for r in so_1631['Entre contas'].iter_rows(min_row=5, values_only=True) if r and isinstance(r[0], int)] == ['NF 4004']


def test_importacao_excel_recusa_erros(client):
    t, h = client
    r = t.post('/api/v14/company/a/razao', files={'file': ('r.xls', S.planilha(saldo_errado=True))}, headers=h)
    assert r.status_code == 422                                  # conteúdo .xlsx com nome .xls → aceito pelo conteúdo, saldo falha
    assert t.post('/api/v14/company/a/razao', files={'file': ('r.pdf', S.planilha())}, headers=h).status_code == 422
    assert t.post('/api/v14/company/a/razao', files={'file': ('r.csv', b'a;b')}, headers=h).status_code == 422
    outro = S.planilha(cnpj='99.888.777/0001-66')
    assert t.post('/api/v14/company/a/razao', files={'file': ('r.xlsx', outro)}, headers=h).status_code == 409
    assert t.get('/api/v14/company/a/razao').json() == {'contas': []}



# ------------------------------------------------------------------ v3.0.20.1: mais pares, sem perder precisão

def _conta(cod, nome, lancs, ocup_numeros=()):
    from decimal import Decimal as D
    ls = [{'data': d, 'numero': n, 'historico': h, 'contrapartida': '', 'filial': '', 'debito': D(db or 0), 'credito': D(cr or 0)}
          for d, n, h, db, cr in lancs]
    itens = RZ.chaves(ls)
    return {'conta': cod, 'nome': nome, 'itens': itens, 'ocup': {x['k'] for x in itens if x['numero'] in ocup_numeros}}


def test_mesmo_numero_de_nota_em_dois_fornecedores_resolve_cada_um():
    a = _conta('557', 'ADIANTAMENTO DE FORNECEDOR', [
        ('10/02/2026', '1', 'Pagamento referente a NFSE 35 do título 9/1 de JOSE CLEUDO ALMEIDA SOUZA', '3000.00', None),
        ('11/02/2026', '2', 'Pagamento referente a NFSE 35 do título 8/1 de MARLON SILVA MUNIZ', '1450.00', None)])
    b1 = _conta('2001', 'JOSE CLEUDO ALMEIDA SOUZA', [('01/02/2026', '10', 'VLR REF NF 35 JOSE CLEUDO ALMEIDA SOUZA', None, '3000.00')])
    b2 = _conta('2002', 'MARLON SILVA MUNIZ', [('01/02/2026', '11', 'VLR REF NF 35 MARLON SILVA MUNIZ', None, '1450.00')])
    s = X.sugerir(a, a['itens'], set(), [b1, b2])
    assert sorted((g['conta_b'], g['valor'], g['confianca']) for g in s['sugestoes']) == [('2001', '3000.00', 'forte'), ('2002', '1450.00', 'forte')]
    assert s['ambiguas'] == 0


def test_nome_abreviado_e_nome_raro_valem_como_mesmo_fornecedor():
    a = _conta('557', 'ADIANTAMENTO DE FORNECEDOR', [
        ('10/02/2026', '1', 'Pagamento do título 1/1 de INCOMAF COMERCIO DE MADEIRAS E FERRAGENS referente a NFPE 13947.', '193.70', None),
        ('12/02/2026', '2', 'PG. REF. <12300> POLIDIESEL', '180.00', None)])
    b1 = _conta('2001', 'INCOMAF COM DE MAD E FERR.LTDA', [('01/02/2026', '10', 'VLR REF NF 13947 INCOMAF COM DE MAD.E FERR.LTDA', None, '193.70')])
    b2 = _conta('2002', 'POLIDIESEL CENTRO DE REPARACAO AUTOMOTIVA', [('01/02/2026', '11', 'VLR REF NF 12300 POLIDIESEL CENTRO DE REPARACAO', None, '180.00')])
    s = X.sugerir(a, a['itens'], set(), [b1, b2])
    assert {(g['conta_b'], g['confianca']) for g in s['sugestoes']} == {('2001', 'forte'), ('2002', 'forte')}


def test_nome_diferente_vira_sugestao_fraca_e_nunca_se_o_historico_cita_outro_fornecedor():
    a = _conta('557', 'ADIANTAMENTO DE FORNECEDOR', [
        ('10/02/2026', '1', 'PG. REF. <1517> MERCADOLIVRE 2PRODUTOS', '75.99', None),
        ('11/02/2026', '2', 'PG. REF. <NFPE.4004> PAGAMENTO BETA TINTAS LTDA', '250.00', None)])
    disafe = _conta('2001', 'DISAFE INDUSTRIA E COMERCIO DE PRODUTOS', [('01/02/2026', '10', 'VLR REF NF 1517 DISAFE INDUSTRIA', None, '75.99')])
    alfa = _conta('2002', 'ALFA FERRAGENS LTDA', [('01/02/2026', '11', 'VLR REF NF 4004 ALFA FERRAGENS LTDA', None, '250.00')])
    s = X.sugerir(a, a['itens'], set(), [disafe, alfa], {'2001': disafe['nome'], '2002': alfa['nome'], '2003': 'BETA TINTAS LTDA'})
    assert [(g['conta_b'], g['confianca']) for g in s['sugestoes']] == [('2001', 'nome_diferente')]


def test_possivel_duplicidade_e_adiantamento_de_pedido_nao_e():
    a = _conta('557', 'ADIANTAMENTO DE FORNECEDOR', [
        ('10/02/2026', '1', 'Pagamento referente a NFPE 15 do título 1/1 de C E M RESTAURANTE E LANCHONETE', '2660.00', None),
        ('11/02/2026', '2', 'PG. REF. <ADFV.PEDIDO 929 - 5549> Adiantamento ATACADAO DE EQUIPAMENTOS', '462.01', None)])
    b = _conta('2001', 'C E M RESTAURANTE E LANCHONETE LTDA', [
        ('01/02/2026', '10', 'VLR REF NF 15 C E M RESTAURANTE E LANCHONETE LTDA', None, '2660.00'),
        ('02/02/2026', '11', 'PAGTO NF 15 C E M RESTAURANTE', '2660.00', None)], ocup_numeros=('10', '11'))
    c = _conta('2002', 'ATACADAO DE EQUIPAMENTOS DE PROTECAO', [
        ('01/02/2026', '12', 'VLR REF NF 5549 ATACADAO DE EQUIPAMENTOS', None, '462.01')], ocup_numeros=('12',))
    s = X.sugerir(a, a['itens'], set(), [b, c])
    assert not s['sugestoes'] and [d['nota'] for d in s['duplicidade']] == ['15']


def test_nota_entre_sinais_e_nota_do_pedido():
    assert X.notas('PG. REF. <25197 / 01-10> MULTIPLACAS 001/010') == {'25197'}
    assert X.notas('PG. REF. <ADFV.PEDIDO 774 - 190602> Adiantamento CREATIVE') == {'190602'}
    assert X.notas('PG. REF. <ADFV.PEDIDO 591> Adiantamento S E P') == set()


def test_adiantamento_com_abatimento_sem_prefixo_nf_fica_dentro_da_conta():
    a = _conta('557', 'ADIANTAMENTO DE FORNECEDOR', [
        ('15/05/2025', '1', 'PG. REF. <ADFV.PEDIDO 1068 - 196517> Adiantamento CREATIVE COPIAS LTDA', '320.44', None),
        ('31/05/2025', '2', 'Abatimento de adiantamento 196517 de CREATIVE COPIAS LTDA - Título 5248/1.', None, '320.44')])
    b = _conta('1447', 'CREATIVE COPIAS LTDA - FILIAL ES', [('30/05/2025', '10', 'VLR REF NF 196517 CREATIVE COPIAS LTDA', None, '320.44')])
    assert X.sugerir(a, a['itens'], set(), [b])['sugestoes'] == []


def test_acentuacao_quebrada_do_excel_da_dominio_e_corrigida_so_onde_quebrou():
    assert RP.texto_limpo('Pagamento do tÃ­tulo 4211/1 - DEVOLUÇÃO') == 'Pagamento do título 4211/1 - DEVOLUÇÃO'
    assert RP.texto_limpo('atravÃ©s de NFPE 1') == 'através de NFPE 1'
    assert RP.texto_limpo('SÃO PAULO · ÇÃO') == 'SÃO PAULO · ÇÃO'
