"""v3.0.20: financeiro "Extrato Bancário · Analítico" com várias contas (e meses) num PDF só.

PDF sintético no mesmo layout (nomes e valores inventados): loja com dois meses, caixa virtual, conta sem movimento.
"""
import io

import pytest
from reportlab.pdfgen import canvas

import sistema_controle_v320 as SC
from test_v109_motor import client  # noqa: F401

SECOES = [
    ('Itau - 02 Barra · Banco Itau', '1.000,00', '1.249,99', [
        ('28/03/26', 'Receita de Vendas Venda PIX', '500,00', '—', '1.500,00', [('001 - Faturamento / 00102 - Venda Pix', '500,00')]),
        ('30/03/26', 'Textil Teste Ltda Tecidos', '—', '300,01', '1.199,99', [('121 - Custo / 12101 - Tecidos', '300,01')]),
        ('02/04/26', 'Caixa Econômica Fed… Fgts Loja', '—', '100,00', '1.099,99',
         [('122 - Pessoal / 12207 - FGTS', '60,00'), ('221 - Pessoal / 22102 - Comissões', '40,00')]),
        ('10/04/26', 'Receita de Vendas Venda Cartão', '150,00', '—', '1.249,99', [('001 - Faturamento / 00104 - Cartão', '150,00')]),
    ]),
    ('Fundo Fixo - 02 Barra · Banco Virtual - Fundo Fixo', '50,00', '40,00', [
        ('05/04/26', 'Mercado Teste Compra de copos', '—', '10,00', '40,00', [('212 - Operacional / 21209 - Uso e Consumo', '10,00')]),
    ]),
    ('Itaú - Aplicação - 00 Matriz · Itaú', '0,00', '0,00', []),
]


def _fmt(v):
    inteiro, dec = f'{abs(v):.2f}'.split('.')
    return ('-' if v < 0 else '') + f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


def relatorio(secoes=SECOES, periodo=('01/03/2026', '30/04/2026'), centavo=False, quebra=False):
    linhas = ['17/06/2026, 13:21 Extrato Bancário', 'EXTRATO BANCÁRIO · ANALÍTICO',
              f'Período: {periodo[0]} a {periodo[1]} Gerado em 17/06/2026 13:21']
    menos = lambda v: _fmt(SC._d(v) - SC._d('0,01'))
    for k, (nome, ini, fim, movs) in enumerate(secoes):
        if centavo and k == 0:
            fim = menos(fim)                                # o sistema arredonda o acumulado e segue com ele
        linhas += [f'{nome} Inicial: {ini} Final: {fim}', 'Pagamento Vencimento Favorecido Descrição Crédito Débito Saldo',
                   f'Saldo inicial do período {ini}']
        if not movs:
            linhas.append('Nenhum lançamento no período')
        for i, (d, txt, c, db, s, cats) in enumerate(movs):
            if centavo and k == 0 and i >= 1:
                s = menos(s)
            if quebra and i == 0:
                linhas += [f'{d} {d} {txt}', f'{c} {db} {s}']
            else:
                linhas.append(f'{d} {d} {txt} {c} {db} {s}')
            linhas += [f'{cat} {v}' for cat, v in cats]
        linhas.append(f'Saldo final do período {fim}')
    linhas.append('Extrato Bancário · Analítico · Gerado em 17/06/2026 13:21')
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.setFont('Helvetica', 8)
    for i, t in enumerate(linhas):
        if i and i % 50 == 0:
            c.showPage(); c.setFont('Helvetica', 8)
        c.drawString(30, 800 - 15 * (i % 50), t)
    c.showPage(); c.save()
    return buf.getvalue()


# ------------------------------------------------------------------ leitor

def test_identifica_e_divide_por_conta_e_mes():
    from hub_imports import identify_document, process
    raw = relatorio()
    idn = identify_document(raw, 'Extratos_Sistema_de_Controle.pdf')
    assert idn['kind'] == 'finance' and idn['multi_contas']
    r = process(raw, 'Extratos_Sistema_de_Controle.pdf', 'finance')
    ps = {p['parte']: p for p in r['metadata']['partes']}
    assert set(ps) == {'s1|2026-03', 's1|2026-04', 's2|2026-04', 's3|2026-04'}
    mar, abr = ps['s1|2026-03'], ps['s1|2026-04']
    # o fechamento de março é a abertura de abril (saldo do próprio relatório)
    assert (mar['saldo_inicial'], mar['saldo_final'], mar['linhas']) == ('1000.00', '1199.99', 2)
    assert (abr['saldo_inicial'], abr['saldo_final'], abr['linhas']) == ('1199.99', '1249.99', 2)
    assert (mar['inicio'], mar['fim'], abr['inicio'], abr['fim']) == ('2026-03-01', '2026-03-31', '2026-04-01', '2026-04-30')
    assert ps['s2|2026-04']['caixa'] and ps['s3|2026-04']['sem_movimento'] and all(p['conferido'] for p in ps.values())
    linhas = r['partes']['s1|2026-04']['rows']
    assert [(x['data'], x['valor']) for x in linhas] == [('2026-04-02', '-100,00'), ('2026-04-10', '150,00')]
    assert linhas[0]['categorias'] == [{'categoria': '122 - Pessoal / 12207 - FGTS', 'valor': '60,00'},
                                       {'categoria': '221 - Pessoal / 22102 - Comissões', 'valor': '40,00'}]
    assert r['partes']['s1|2026-04']['metadata']['saldo_anterior'] == '1199,99'


def test_um_centavo_do_proprio_relatorio_e_aceito_com_aviso():
    lido = SC.ler(relatorio(centavo=True))
    p = SC.partes(lido)[0]
    assert p['conferido'] and p['centavos'] == 1
    res = SC.resultado_da_parte(lido, p)
    assert any('1 centavo' in a for a in res['metadata']['warnings'])
    assert res['rows'][1]['valor'] == '-300,01'            # valor nunca é corrigido


def test_lancamento_quebrado_em_duas_linhas():
    p = SC.partes(SC.ler(relatorio(quebra=True)))[0]
    assert p['conferido'] and len(p['itens']) == 2 and p['itens'][0]['credito'] == SC._d('500,00')


def test_saldo_que_nao_fecha_bloqueia_so_aquela_conta():
    ruim = [list(s) for s in SECOES]
    ruim[0][2] = '1.300,00'                                 # final do cabeçalho errado
    ps = SC.partes(SC.ler(relatorio([tuple(s) for s in ruim])))
    assert not ps[0]['conferido'] and not ps[1]['conferido'] and ps[2]['conferido']
    assert any('Saldo final não fecha' in a for a in ps[0]['avisos'])


def test_sugestao_de_conta_pelo_nome():
    p = {'conta': 'Itau - 02 Barra', 'chave_secao': 'X'}
    bancos = [('b1', 'Itaú Barra', '341', '', '', ''), ('b2', 'Itaú Matriz', '341', '', '', ''), ('b3', 'Bradesco Barra', '237', '', '', '')]
    assert SC.sugerir_conta(p, bancos, {})[0] == 'b1'
    assert SC.sugerir_conta(p, bancos, {'X': 'b2'})[0] == 'b2'          # vínculo guardado tem prioridade
    assert SC.sugerir_conta({'conta': 'Itau - 09 Nova', 'chave_secao': 'Y'}, bancos, {})[0] is None


# ------------------------------------------------------------------ fluxo pela API (lote)

def _bancos(t, h):
    ids = {}
    for nome, conta in (('Itaú Barra', '11111-1'), ('Itaú Matriz', '22222-2')):
        r = t.post('/api/v3/company/a/banks', json={'name': nome, 'compe': '341', 'branch': '0001', 'account_number': conta, 'dominio_code': '9'}, headers=h)
        assert r.status_code == 200, r.text
    from hub_api import _db
    with _db() as db:
        for bid, nome in db.execute('SELECT id,name FROM bank_accounts WHERE company_id=?', ('a',)):
            ids[nome] = bid
    return ids


def test_lote_grava_cada_conta_e_mes_e_guarda_o_vinculo(client):
    t, h = client
    ids = _bancos(t, h)
    raw = relatorio()
    r = t.post('/api/v18/company/a/lote/identificar', headers=h, files={'file': ('fin.pdf', raw)}).json()
    assert r['multi_contas'] and len(r['partes']) == 4
    ps = {p['parte']: p for p in r['partes']}
    assert ps['s1|2026-04']['bank_id'] == ids['Itaú Barra'] and 'confira' in ps['s1|2026-04']['motivo']
    assert ps['s2|2026-04']['bank_id'] is None and ps['s2|2026-04']['caixa']        # caixa fica de fora
    # sem parte não grava
    base = {'confirm_company': 'true', 'bank_id': ids['Itaú Barra'], 'confirm_bank_link': 'true'}
    assert t.post('/api/v4/company/a/sources/finance', headers=h, files={'file': ('fin.pdf', raw)}, data=base).status_code == 409
    gravadas = {}
    for parte in ('s1|2026-03', 's1|2026-04'):
        x = t.post('/api/v4/company/a/sources/finance', headers=h, files={'file': ('fin.pdf', raw)}, data={**base, 'parte': parte})
        assert x.status_code == 200, x.text
        gravadas[parte] = x.json()
        assert x.json()['metadata']['bank_id'] == ids['Itaú Barra'] and x.json()['metadata']['parte'] == parte
    assert gravadas['s1|2026-03']['source_id'] != gravadas['s1|2026-04']['source_id']
    assert [x['valor'] for x in gravadas['s1|2026-04']['rows']] == ['-100,00', '150,00']
    # a mesma parte de novo é duplicada; outra parte não
    de_novo = t.post('/api/v4/company/a/sources/finance', headers=h, files={'file': ('fin.pdf', raw)}, data={**base, 'parte': 's1|2026-04'}).json()
    assert de_novo['duplicate'] and de_novo['source_id'] == gravadas['s1|2026-04']['source_id']
    # o original continua baixável
    d = t.get(f'/api/v5/company/a/source/{gravadas["s1|2026-04"]["source_id"]}')
    assert d.status_code == 200 and d.content == raw
    # na próxima vez, a conta vem do vínculo guardado
    r2 = t.post('/api/v18/company/a/lote/identificar', headers=h, files={'file': ('fin_maio.pdf', relatorio(periodo=('01/03/2026', '30/04/2026')) + b' ')}).json()
    assert {p['parte']: p['motivo'] for p in r2['partes']}['s1|2026-04'].startswith('Vínculo guardado')
    # contas do mês enxergam o financeiro de abril na conta certa
    c = {x['bank_id']: x for x in t.get('/api/v18/company/a/contas?mes=2026-04').json()['contas']}
    assert c[ids['Itaú Barra']]['financeiro']['id'] == gravadas['s1|2026-04']['source_id']


def test_parte_que_nao_fecha_nao_grava(client):
    t, h = client
    ids = _bancos(t, h)
    ruim = [list(s) for s in SECOES]; ruim[0][2] = '1.300,00'
    raw = relatorio([tuple(s) for s in ruim])
    x = t.post('/api/v4/company/a/sources/finance', headers=h, files={'file': ('fin.pdf', raw)},
               data={'confirm_company': 'true', 'bank_id': ids['Itaú Barra'], 'confirm_bank_link': 'true', 'parte': 's1|2026-04'})
    assert x.status_code == 422


@pytest.mark.parametrize('parte', ['s9|2026-04', 'qualquer'])
def test_parte_inexistente(client, parte):
    t, h = client
    ids = _bancos(t, h)
    x = t.post('/api/v4/company/a/sources/finance', headers=h, files={'file': ('fin.pdf', relatorio())},
               data={'confirm_company': 'true', 'bank_id': ids['Itaú Barra'], 'confirm_bank_link': 'true', 'parte': parte})
    assert x.status_code == 404


def test_leitura_rapida_pdfium_igual_a_do_pdfplumber():
    import pdfplumber
    raw = relatorio()
    rapidas = SC.paginas_rapidas(raw)
    assert rapidas, 'pypdfium2 deve estar disponível junto com o pdfplumber'
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        lentas = [(p.extract_text() or '') for p in pdf.pages]
    assert SC.resumo_partes(SC.ler(raw, rapidas)) == SC.resumo_partes(SC.ler(raw, lentas))


def test_leitura_rapida_so_para_este_relatorio_e_com_reserva(monkeypatch):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.drawString(40, 800, 'Outro relatorio qualquer'); c.showPage(); c.save()
    assert SC.paginas_rapidas(buf.getvalue()) is None
    import sys
    monkeypatch.setitem(sys.modules, 'pypdfium2', None)            # sem a biblioteca: cai na leitura de sempre
    assert SC.paginas_rapidas(relatorio()) is None
    from hub_imports import process
    assert process(relatorio(), 'x.pdf', 'finance')['metadata']['multi_contas']
