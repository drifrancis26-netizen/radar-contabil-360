"""Conciliador de Razão — leitura do PDF da Domínio (com a camada cinza duplicada), conferência
do saldo, conciliação automática, sugestões, combinações, conciliação manual N×M, desfazer e
reimportação. PDF sintético gerado aqui mesmo (sem dados de clientes)."""
import io
from decimal import Decimal

import pytest
from openpyxl import load_workbook

import razao_dominio as R
import razao_v14 as V
from test_radar_v2 import client  # noqa: F401

W = {**{d: .556 for d in '0123456789'}, ' ': .278, ',': .278, '.': .278, 'D': .722, 'C': .722}
ALTURA = 841.89


def _larg(s, size):
    return sum(W.get(ch, .5) for ch in s) * size


MILHAR = [' ']


def _br(v):
    return f'{abs(v):,.2f}'.replace(',', '#').replace('.', ',').replace('#', MILHAR[0])


def _sld(v):
    return _br(v) + ('D' if v >= 0 else 'C')


def _pdf(paginas):
    """Cada página: lista de (x, top, tamanho, texto, alinhar_direita). Gera texto preto e a
    camada fantasma cinza 0,91 que a Domínio grava por cima."""
    objs, kids = [], []
    font_id = 3
    objs.append(None); objs.append(None)
    objs.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>')
    for linhas in paginas:
        ops = []
        for cor in ('0.91 g', '0 g'):
            ops.append(cor)
            for x, top, size, txt, direita in linhas:
                x0 = x - _larg(txt, size) if direita else x
                y = ALTURA - top - size * .8
                t = txt.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
                ops.append(f'BT /F1 {size} Tf 1 0 0 1 {x0:.2f} {y:.2f} Tm ({t}) Tj ET')
        stream = '\n'.join(ops).encode('cp1252')
        objs.append(b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream')
        content_id = len(objs)
        objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.27 841.89] /Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>'.encode())
        kids.append(len(objs))
    objs[0] = b'<< /Type /Catalog /Pages 2 0 R >>'
    objs[1] = f'<< /Type /Pages /Kids [{" ".join(f"{k} 0 R" for k in kids)}] /Count {len(kids)} >>'.encode()
    out = io.BytesIO(); out.write(b'%PDF-1.4\n'); offs = []
    for i, o in enumerate(objs, 1):
        offs.append(out.tell()); out.write(f'{i} 0 obj\n'.encode() + o + b'\nendobj\n')
    xref = out.tell()
    out.write(f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n'.encode() + ''.join(f'{o:010d} 00000 n \n' for o in offs).encode())
    out.write(f'trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode())
    return out.getvalue()


# (data, número, histórico em linhas, contrapartida, débito, crédito)
LANC = [
    ('05/01/2026', '1001', ['VENDAS DE MERCADORIAS NESTA DATA', 'REF NF 1 CLIENTE ALFA'], '408', Decimal('1500'), None),
    ('05/01/2026', '1002', ['PIX RECEBIDO 12345678000199'], '9', None, Decimal('300')),
    ('10/01/2026', '1003', ['PIX RECEBIDO ALFA'], '9', None, Decimal('1000')),
    ('12/01/2026', '1004', ['PIX RECEBIDO ALFA'], '9', None, Decimal('500')),
    ('20/01/2026', '1005', ['VENDAS DE MERCADORIAS NESTA DATA', 'REF NF 2 GAMA'], '408', Decimal('250'), None),
    ('20/01/2026', '1006', ['TED RECEBIDA GAMA'], '9', None, Decimal('250')),
    ('25/01/2026', '1007', ['VENDAS DE MERCADORIAS NESTA DATA', 'REF NF 3 BETA COMERCIO'], '408', Decimal('800'), None),
    ('02/02/2026', '1008', ['RECEBIMENTO BETA COMERCIO'], '9', None, Decimal('800')),
    ('03/02/2026', '1009', ['VENDAS DE MERCADORIAS NESTA DATA', 'REF NF 4 DELTA'], '408', Decimal('300'), None),
]


def razao_pdf(lanc=LANC, anterior=Decimal('1000'), cnpj='11.222.333/0001-81', quebra=7, estraga=None, sem_saldo=False):
    def cab(folha):
        return [(10, 20, 7.68, f'Empresa: EMPRESA TESTE LTDA', False), (500, 20, 7.68, f'Folha: {folha:04d}', False),
                (10, 30, 7.68, f'C.N.P.J.: {cnpj}', False), (10, 40, 7.68, 'Período: 01/01/2026 - 28/02/2026', False),
                (250, 50, 7.68, 'RAZÃO', False),
                (10, 70, 7.68, 'Data', False), (50, 70, 7.68, 'Número', False), (81, 70, 7.68, 'Histórico', False),
                (273, 70, 7.68, 'Cta.C.Part.', True), (304, 70, 7.68, 'Filial', True), (359, 70, 7.68, 'Débito', True),
                (413, 70, 7.68, 'Crédito', True)] + ([(490, 70, 7.68, 'Saldo-Exercício', True)] if sem_saldo else [(490, 70, 7.68, 'Saldo', True), (565, 70, 7.68, 'Saldo-Exercício', True)]) + [
                (10, 82, 7.68, 'Conta: 504 - 1.1.2.01.001 CLIENTES DIVERSOS', False)]
    paginas, linhas, top, folha = [], cab(1), 100, 1
    xse = 490 if sem_saldo else 565       # "Omitir coluna Saldo": o Saldo-Exercício ocupa o lugar do Saldo
    linhas.append((81, top, 6.72, 'SALDO ANTERIOR', False)); linhas.append((xse, top, 6.72, _sld(anterior), True)); top += 12
    saldo, acum = anterior, Decimal(0)
    for n, (data, num, hist, cp, d, c) in enumerate(LANC if lanc is None else lanc):
        if n == quebra:
            linhas.append((10, 800, 6.72, 'Sistema licenciado para DMF SERVICOS LTDA', False))
            paginas.append(linhas); folha += 1; linhas = cab(folha); top = 100
        saldo += (d or 0) - (c or 0); acum += (d or 0) - (c or 0)
        mostrado = saldo + (Decimal('0.10') if estraga == n else 0)
        linhas += [(81, top - 1, 6.72, hist[0], False), (10, top, 6.72, data, False), (77, top, 6.72, num, True), (273, top, 6.72, cp, True),
                   (307, top + 1, 6.72, '743', True)]
        if d: linhas.append((359, top, 6.72, _br(d), True))
        if c: linhas.append((413, top, 6.72, _br(c), True))
        linhas += ([] if sem_saldo else [(490, top + 1, 6.72, _sld(acum), True)]) + [(xse, top, 6.72, _sld(mostrado), True)]
        top += 9
        for h in hist[1:]:
            linhas.append((81, top, 6.72, h, False)); top += 9
    linhas.append((10, 800, 6.72, 'Sistema licenciado para DMF SERVICOS LTDA', False))
    paginas.append(linhas)
    return _pdf(paginas)


def test_leitura_do_razao_confere_saldo_e_junta_historico():
    d = R.ler(razao_pdf())
    assert d['conferido'], d['avisos']
    assert d['metadata'] == {'empresa': 'EMPRESA TESTE LTDA', 'cnpj': '11222333000181', 'inicio': '01/01/2026', 'fim': '28/02/2026', 'por_centro': False}
    c = d['contas'][0]
    assert (c['codigo'], c['classificacao'], c['nome']) == ('504', '1.1.2.01.001', 'CLIENTES DIVERSOS')
    assert c['saldo_anterior'] == Decimal('1000') and len(c['lancamentos']) == 9
    e = c['lancamentos'][0]
    assert e['historico'] == 'VENDAS DE MERCADORIAS NESTA DATA REF NF 1 CLIENTE ALFA'
    assert (e['debito'], e['credito'], e['contrapartida'], e['filial'], e['numero']) == (Decimal('1500.00'), 0, '408', '743', '1001')
    assert c['lancamentos'][1]['credito'] == Decimal('300.00') and c['lancamentos'][1]['debito'] == 0
    # histórico que continua na página seguinte não se perde; camada cinza não duplica texto
    assert c['lancamentos'][6]['historico'] == 'VENDAS DE MERCADORIAS NESTA DATA REF NF 3 BETA COMERCIO'
    assert c['total_debito'] == Decimal('2850') and c['total_credito'] == Decimal('2850') and c['saldo_final'] == Decimal('1000')


def test_saldo_que_nao_fecha_vira_aviso():
    d = R.ler(razao_pdf(estraga=3))
    assert not d['conferido'] and 'difere do calculado' in d['avisos'][0]
    assert R.valor('2 763 087,23D') == Decimal('2763087.23') and R.valor('20 000,00C') == Decimal('-20000.00')


def test_motor_automatico_sugestoes_e_combinacoes():
    itens = V.chaves(R.ler(razao_pdf())['contas'][0]['lancamentos'])
    k = {x['numero']: x['k'] for x in itens}
    # 05/01 tem débito 1.500 e crédito 300: valores diferentes, nada automático; 20/01 tem par único
    assert V.automaticas(itens, {}) == [(k['1005'], k['1006'])]
    oc = {k['1005']: 1, k['1006']: 1}
    sug = V.sugestoes(itens, oc)
    pares = {(s['debito'], s['credito']) for s in sug}
    assert (k['1007'], k['1008']) in pares and (k['1009'], k['1002']) in pares
    beta = next(s for s in sug if s['debito'] == k['1007'])
    assert beta['afinidade'] >= 1 and beta['dias'] == 8
    # 1.500 = 1.000 + 500 (e não 1.000 + 300 + ...)
    alvo = [x for x in itens if x['k'] == k['1001']]
    outros = [x for x in itens if x['lado'] == 'C' and x['k'] not in oc]
    comb = V.combinacoes(alvo, outros, af=V.afinidade(itens))
    assert comb[0] == [k['1003'], k['1004']]


def test_rotas_do_conciliador(client):
    t, h = client
    assert t.get('/api/v14/company/a/razao').json() == {'contas': []}
    pdf = razao_pdf()
    assert t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', pdf)}).status_code == 403
    r = t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', pdf)}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()['contas'][0]['automaticas'] == 1 and r.json()['contas'][0]['lancamentos'] == 9
    # outro CNPJ e saldo que não fecha não entram
    assert t.post('/api/v14/company/a/razao', files={'file': ('x.pdf', razao_pdf(cnpj='99.999.999/0001-99'))}, headers=h).status_code == 409
    ruim = t.post('/api/v14/company/a/razao', files={'file': ('x.pdf', razao_pdf(estraga=2))}, headers=h)
    assert ruim.status_code == 422 and ruim.json()['detail']['avisos']

    d = t.get('/api/v14/company/a/razao/504').json()
    k = {x['numero']: x['k'] for x in d['itens']}
    assert d['resumo']['itens_abertos'] == 7 and d['resumo']['debito_aberto'] == '3600.00'   # inclui o saldo anterior
    # 1.000 + 500 contra a venda de 1.500
    m = t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [k['1001']], 'creditos': [k['1003'], k['1004']]}, headers=h)
    assert m.status_code == 200 and m.json()['diferenca'] == '0.00'
    # lançamento já conciliado não entra de novo
    assert t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [k['1001']], 'creditos': [k['1002']]}, headers=h).status_code == 409
    # diferença exige justificativa
    assert t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [k['1009']], 'creditos': [k['1002'], k['1008']]}, headers=h).status_code == 422
    # combinação procurada pelo servidor
    comb = t.post('/api/v14/company/a/razao/504/combinar', json={'chaves': [k['1007']]}, headers=h).json()
    assert comb['lado_alvo'] == 'D' and [k['1008']] in comb['combinacoes']
    # sugestões aceitas em lote (par inválido é ignorado)
    s = t.post('/api/v14/company/a/razao/504/sugestoes', json={'pares': [{'debito': k['1007'], 'credito': k['1008']}, {'debito': k['1009'], 'credito': k['1003']}]}, headers=h).json()
    assert s == {'conciliados': 1}
    m2 = t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [k['1009']], 'creditos': [k['1002']], 'nota': 'mesmo valor, conferido'}, headers=h)
    d = t.get('/api/v14/company/a/razao/504').json()
    assert d['resumo']['itens_abertos'] == 0 and d['sugestoes'] == []
    assert {m['tipo'] for m in d['conciliacoes']} == {'automatica', 'manual', 'sugestao'}
    # desfazer volta para em aberto, com trilha
    assert t.delete(f"/api/v14/company/a/razao/504/conciliacao/{m2.json()['id']}", headers=h).json() == {'desfeita': True}
    assert t.delete(f"/api/v14/company/a/razao/504/conciliacao/{m2.json()['id']}", headers=h).status_code == 404
    d = t.get('/api/v14/company/a/razao/504').json()
    assert d['resumo']['itens_abertos'] == 2 and d['trilha'][0]['acao'] == 'desfeita'
    # Excel do saldo em aberto
    x = t.get('/api/v14/company/a/razao/504/abertos.xlsx')
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ['Resumo', 'Em aberto', 'Por pessoa', 'Conciliações', 'Lançamentos conciliados']
    ab = wb['Em aberto']
    assert ab['D7'].value == 'Saldo anterior ainda não abatido' and ab['F7'].value == 1000 and ab['D8'].value.startswith('PIX RECEBIDO 1234')
    assert ab['J7'].value == 'Saldo anterior ao período' and isinstance(ab['C8'].value, int)   # número como número, não texto
    assert any(str(c.value or '').startswith('=IF(ROUND(') for row in wb['Resumo'].iter_rows() for c in row)   # conferência com o saldo final
    assert wb['Conciliações']['B7'].value in ('Automática', 'Sugestão aceita', 'Manual', 'Combinação')
    # reimportar (mesmo Razão) mantém o que foi conciliado; excluir e reimportar também
    assert t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', pdf)}, headers=h).json()['contas'][0]['automaticas'] == 0
    assert t.delete('/api/v14/company/a/razao/504', headers=h).json() == {'excluido': True}
    assert t.get('/api/v14/company/a/razao/504').status_code == 404
    t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', pdf)}, headers=h)
    assert t.get('/api/v14/company/a/razao/504').json()['resumo']['itens_abertos'] == 2
    # desfazer automáticas
    assert t.post('/api/v14/company/a/razao/504/desfazer-automaticas', headers=h).json() == {'desfeitas': 1}
    lst = t.get('/api/v14/company/a/razao').json()['contas'][0]
    assert lst['lancamentos'] == 9 and lst['conciliados'] == 5
    assert t.get('/razao').status_code == 200 and 'razao.js' in t.get('/razao').text


def test_conciliacao_de_lancamento_que_sumiu_fica_guardada(client):
    t, h = client
    t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', razao_pdf())}, headers=h)
    k = {x['numero']: x['k'] for x in t.get('/api/v14/company/a/razao/504').json()['itens']}
    t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [k['1001']], 'creditos': [k['1003'], k['1004']]}, headers=h)
    # Razão novo sem o lançamento 1004 (ex.: excluído na Domínio): a conciliação vira "órfã", não some
    menor = [l for l in LANC if l[1] != '1004']
    menor = [l if l[1] != '1009' else (l[0], l[1], l[2], l[3], Decimal('800'), None) for l in menor]
    t.post('/api/v14/company/a/razao', files={'file': ('r2.pdf', razao_pdf(menor))}, headers=h)
    d = t.get('/api/v14/company/a/razao/504').json()
    assert len(d['orfas']) == 1 and next(x for x in d['itens'] if x['numero'] == '1001')['conciliacao'] is None


def test_saldo_anterior_abatido_aos_poucos(client):
    t, h = client
    t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', razao_pdf())}, headers=h)
    d = t.get('/api/v14/company/a/razao/504').json()
    ant = d['itens'][0]; k = {x['numero']: x['k'] for x in d['itens']}
    assert ant['anterior'] and ant['k'] == 'ANT|2026-01-01' and ant['lado'] == 'D' and ant['restante'] == '1000.00'
    assert all(s['debito'] != ant['k'] for s in d['sugestoes'])
    # recebimentos de janeiro de vendas do ano anterior: 300 e depois 500, sem exigir diferença zero
    assert t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [ant['k']], 'creditos': [k['1002']]}, headers=h).status_code == 200
    assert t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [ant['k'], k['1001']], 'creditos': [k['1004']]}, headers=h).status_code == 422
    assert t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [ant['k']], 'creditos': [k['1003']]}, headers=h).status_code == 422   # 1.000 > 700
    assert t.post('/api/v14/company/a/razao/504/conciliar', json={'debitos': [ant['k']], 'creditos': [k['1004']]}, headers=h).json()['diferenca'] == '0'
    d = t.get('/api/v14/company/a/razao/504').json()
    a = d['itens'][0]
    assert a['restante'] == '200.00' and a['abatido'] == '800.00' and a['conciliacao'] is None
    r = d['resumo']
    # saldo em aberto = saldo final (sem diferenças justificadas)
    from decimal import Decimal as D
    assert D(r['debito_aberto']) - D(r['credito_aberto']) == D(r['saldo_final']) and r['anterior_restante'] == '200.00'
    assert t.post('/api/v14/company/a/razao/504/combinar', json={'chaves': [ant['k']]}, headers=h).status_code == 422


def test_mesma_data_e_valor_com_nomes_diferentes_nao_e_automatico():
    base = [('10/03/2026', str(2000 + i), [f'VENDAS DE MERCADORIAS REF NF {i} CLIENTE{chr(65 + i % 20)}XYZ'], '408', Decimal(100 + i), None) for i in range(40)]
    base += [('15/03/2026', '3001', ['VENDAS REF NF 90 ANTONIO CARLOS MACIEL'], '408', Decimal('513.59'), None),
             ('15/03/2026', '3002', ['DEVOLUCAO REF NF 91 FARIAS COMERCIO'], '417', None, Decimal('513.59')),
             ('16/03/2026', '3003', ['VENDAS REF NF 92 AVIGRO AGROINDUSTRIA'], '408', Decimal('77.00'), None),
             ('16/03/2026', '3004', ['DEVOLUCAO REF NF 93 AVIGRO AGROINDUSTRIAL'], '417', None, Decimal('77.00'))]
    lanc = [{'data': d, 'numero': n, 'historico': h[0], 'contrapartida': cp, 'filial': '', 'debito': db or Decimal(0), 'credito': cr or Decimal(0)} for d, n, h, cp, db, cr in base]
    itens = V.chaves(lanc); k = {x['numero']: x['k'] for x in itens}
    assert V.automaticas(itens, {}) == [(k['3003'], k['3004'])]
    assert {(s['debito'], s['credito']) for s in V.sugestoes(itens, {})} >= {(k['3001'], k['3002'])}


def test_razao_com_milhar_em_ponto():
    """Algumas instalações da Domínio exportam 2.763.087,23 em vez de 2 763 087,23."""
    MILHAR[0] = '.'
    try:
        raw = razao_pdf(anterior=Decimal('22763087.23'))
    finally:
        MILHAR[0] = ' '
    assert b'22.763.087,23D' in raw
    d = R.ler(raw)
    assert d['conferido'], d['avisos']
    c = d['contas'][0]
    assert c['saldo_anterior'] == Decimal('22763087.23') and c['lancamentos'][0]['debito'] == Decimal('1500.00')
    assert c['saldo_final'] == Decimal('22763087.23')


def test_anotacoes_e_revisao_da_conta(client):
    t, h = client
    t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', razao_pdf())}, headers=h)
    d = t.get('/api/v14/company/a/razao/504').json()
    k = next(x['k'] for x in d['itens'] if x['numero'] == '1001')
    assert d['notas'] == {} and d['revisao'] is None
    assert t.post('/api/v14/company/a/razao/504/nota', json={'k': k, 'status': 'cliente'}).status_code == 403
    assert t.post('/api/v14/company/a/razao/504/nota', json={'k': k, 'status': 'xx'}, headers=h).status_code == 422
    assert t.post('/api/v14/company/a/razao/504/nota', json={'k': 'inexistente', 'status': 'cliente'}, headers=h).status_code == 404
    assert t.post('/api/v14/company/a/razao/504/nota', json={'k': k, 'status': 'cliente', 'nota': '  pediu comprovante  '}, headers=h).json() == {'salvo': True}
    n = t.get('/api/v14/company/a/razao/504').json()['notas'][k]
    assert n['status'] == 'cliente' and n['nota'] == 'pediu comprovante'
    # revisão exige o nome de quem revisou e avisa quando algo muda depois
    assert t.post('/api/v14/company/a/razao/504/revisao', json={'revisor': ''}, headers=h).status_code == 422
    assert t.post('/api/v14/company/a/razao/504/revisao', json={'revisor': 'Maria'}, headers=h).json() == {'revisada': True}
    r = t.get('/api/v14/company/a/razao/504').json()['revisao']
    assert r['revisor'] == 'Maria' and r['mudou'] is False
    t.post('/api/v14/company/a/razao/504/desfazer-automaticas', headers=h)
    assert t.get('/api/v14/company/a/razao/504').json()['revisao']['mudou'] is True
    # a anotação sai no Excel
    wb = load_workbook(io.BytesIO(t.get('/api/v14/company/a/razao/504/abertos.xlsx').content))
    assert any('pediu comprovante' in str(c.value) for row in wb['Em aberto'].iter_rows() for c in row)
    assert t.delete('/api/v14/company/a/razao/504/revisao', headers=h).json() == {'desfeita': True}
    assert t.post('/api/v14/company/a/razao/504/nota', json={'k': k, 'status': '', 'nota': ''}, headers=h).json() == {'salvo': True}
    assert t.get('/api/v14/company/a/razao/504').json()['notas'] == {}


def test_pessoa_do_historico_e_saldo_por_pessoa(client):
    from razao_v14 import pessoa_do_historico as P
    assert P('VENDAS DE MERCADORIAS NESTA DATAVLR REF NF 11424 NUTRANE NUTRICAO ANIMAL LTDA') == 'NUTRANE NUTRICAO ANIMAL LTDA'
    assert P('RECEBIMENTO - NUTRANE NUTRICAO ANIMAL - NF 12061') == 'NUTRANE NUTRICAO ANIMAL'
    assert P('PIX RECEBIDO 45555840000159') == 'CNPJ 45.555.840/0001-59'
    assert P('RECEBIMENTO FRETE - FUTURO LOGISTICA LTDA - CNPJ 19.171.528/0001-51') == 'FUTURO LOGISTICA LTDA'
    assert P('TED RECEBIDA - 123.456.789-01') == 'CPF 123.456.789-01'
    assert P('Ted Recebida') == '' and P('VLR. REF. AJUSTE 2') == ''
    t, h = client
    t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', razao_pdf())}, headers=h)
    d = t.get('/api/v14/company/a/razao/504/pessoas').json()
    assert d['lado_natural'] == 'D' and d['pessoas']
    total = sum(Decimal(g['saldo']) for g in d['pessoas'])
    r = t.get('/api/v14/company/a/razao/504').json()['resumo']
    assert total == Decimal(r['diferenca_aberta'])                     # o agrupamento não perde nem duplica valor
    assert d['pessoas'][-1]['anterior'] is True                         # saldo anterior fica por último, separado
    wb = load_workbook(io.BytesIO(t.get('/api/v14/company/a/razao/504/abertos.xlsx').content))
    assert 'Por pessoa' in wb.sheetnames


def test_razao_emitido_com_omitir_coluna_saldo():
    """Configuração comum na Domínio: "Omitir coluna Saldo" marcado. O Saldo-Exercício continua sendo conferido
    linha a linha, mesmo quando ocupa o lugar da coluna Saldo."""
    d = R.ler(razao_pdf(sem_saldo=True))
    assert d['conferido'], d['avisos']
    assert d['contas'][0]['total_debito'] == Decimal('2850') and len(d['contas'][0]['lancamentos']) == 9
    d = R.ler(razao_pdf(sem_saldo=True, estraga=3))
    assert not d['conferido'] and 'difere do calculado' in d['avisos'][0]


def _it(k, lado, valor, hist, data='2024-05-24'):
    return {'k': k, 'lado': lado, 'valor': str(Decimal(valor)), 'historico': hist, 'data': data}


def test_numero_da_nota_no_historico():
    assert V.numero_nota('Prestação de serviço cfe. nf 202400000000015 rsm saude - gestao') == '202400000000015'
    assert V.numero_nota('Baixa de receitas de serviços cfe. NF-e 001520 SGE') == '1520'
    assert V.numero_nota('PAGTO NOTA FISCAL Nº 33 FORNECEDOR X') == '33'
    assert V.numero_nota('NFS-e 4410 ref. serviços') == '4410'
    assert V.numero_nota('VENDA CONF NF 7') == ''                      # um dígito: ignorado
    assert V.numero_nota('NF 120 E NF 121 BAIXA CONJUNTA') == ''       # duas notas: ambíguo
    assert V.numero_nota('CONFERENCIA 2024') == '' and V.numero_nota('PIX RECEBIDO 12345678000199') == ''


def test_concilia_automatico_pela_nota():
    """Pedido da usuária: venda "cfe. nf 15" (24/05) e baixa "cfe. nf 15" (23/04): datas diferentes, mesma nota."""
    itens = [
        _it('d15', 'D', '10000.00', 'Prestação de serviço cfe. nf 202400000000015 rsm saude - gestao executiva em saude & servicos'),
        _it('c15', 'C', '10000.00', 'Baixa de receitas de serviços cfe. nf 202400000000015 rsm saude - gestao executiva em saude & servicos', '2024-04-23'),
        # nota baixada em duas vezes: 2 créditos somam o débito
        _it('d16', 'D', '2500.00', 'Prestação de serviço cfe. nf 202400000000016 sge saude - gestao executiva'),
        _it('c16a', 'C', '1500.00', 'Baixa de receitas de serviços cfe. nf 202400000000016 sge saude', '2024-05-15'),
        _it('c16b', 'C', '1000.00', 'Baixa de receitas de serviços cfe. nf 202400000000016 sge saude', '2024-06-01'),
        # baixa parcial: soma diferente, fica em aberto
        _it('d13', 'D', '9823.28', 'Prestação de serviço cfe. nf 202400000000013 zukk servicos em tecnologia ltda'),
        _it('c13', 'C', '9000.00', 'Baixa de receitas de serviços cfe. nf 202400000000013 zukk servicos', '2024-06-05'),
        # mesmo número de nota, fornecedores diferentes: não concilia
        _it('d20', 'D', '300.00', 'Compra cfe. nf 4410 ALFA MATERIAIS'),
        _it('c20', 'C', '300.00', 'Pagamento cfe. nf 4410 BETA TRANSPORTES', '2024-06-10'),
    ] + [_it(f'x{i}', 'D', '1.00', f'OUTRO LANCAMENTO {i}') for i in range(20)]
    g = {x['nota']: (x['debitos'], x['creditos']) for x in V.por_nota(itens, {})}
    assert g == {'202400000000015': (['d15'], ['c15']), '202400000000016': (['d16'], ['c16a', 'c16b'])}
    sem_nome = [_it('a', 'D', '50.00', 'Venda nf 1234'), _it('b', 'C', '50.00', 'Recebimento nf 1234', '2024-06-01')]
    assert [x['nota'] for x in V.por_nota(sem_nome, {})] == ['1234']                # sem nome nos históricos: vale a nota
    assert V.por_nota(itens, {'c15': 'x'}) and '202400000000015' not in {x['nota'] for x in V.por_nota(itens, {'c15': 'x'})}


def test_importacao_concilia_pela_nota_e_desfaz(tmp_path, monkeypatch):
    import hub_api, hub_setup
    from fastapi.testclient import TestClient
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'd'); monkeypatch.setattr(hub_api, 'DB', tmp_path / 'd' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    from server import app
    t = TestClient(app, base_url='http://127.0.0.1:8501'); h = {'x-dmf-csrf': t.get('/api/bootstrap').json()['csrf']}
    assert t.post('/api/v3/company', json={'company_id': 'a', 'cnpj': '11222333000181', 'name': 'EMPRESA TESTE LTDA'}, headers=h).status_code == 200
    lanc = [('10/01/2026', '2001', ['SERVICO NF 202600000000015 RSM'], '411', Decimal('10000'), None),
            ('05/02/2026', '2002', ['BAIXA NF 202600000000015 RSM'], '679', None, Decimal('10000'))]
    r = t.post('/api/v14/company/a/razao', files={'file': ('razao.pdf', razao_pdf(lanc=lanc, anterior=Decimal('0')))}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()['contas'][0]['automaticas'] == 1
    v = t.get('/api/v14/company/a/razao/504').json()
    m = list(v['conciliacoes'].values())[0] if isinstance(v.get('conciliacoes'), dict) else v['conciliacoes'][0]
    assert m['tipo'] == 'nota' and m['nota'] == 'NF 202600000000015'
    assert t.post('/api/v14/company/a/razao/504/desfazer-automaticas', headers=h).json()['desfeitas'] == 1
