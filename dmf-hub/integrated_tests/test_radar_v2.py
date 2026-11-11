"""Radar 360 v2 — DRE mensal e acumulada, patrimônio, indicadores e conferência cruzada.
Dados sintéticos (contas e valores inventados)."""
import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

import radar_v2 as R

PLANO = [  # código, classificação, descrição, analítica
    ('1', '1', 'ATIVO', 0), ('2', '1.1', 'ATIVO CIRCULANTE', 0), ('3', '1.1.1', 'DISPONÍVEL', 0), ('10', '1.1.1.01', 'BANCO', 1),
    ('4', '1.1.5', 'ESTOQUES', 0), ('11', '1.1.5.01', 'MERCADORIAS', 1), ('5', '1.2', 'ATIVO NÃO CIRCULANTE', 0), ('12', '1.2.3.01', 'MAQUINAS', 1),
    ('20', '2', 'PASSIVO', 0), ('21', '2.1', 'PASSIVO CIRCULANTE', 0), ('22', '2.1.1', 'FORNECEDORES', 1), ('23', '2.2', 'PASSIVO NÃO CIRCULANTE', 0),
    ('24', '2.2.1', 'EMPRESTIMOS LP', 1), ('25', '2.3', 'PATRIMÔNIO LÍQUIDO', 0), ('26', '2.3.1', 'CAPITAL', 1),
    ('30', '3', 'CONTAS DE RESULTADO - RECEITAS', 0), ('31', '3.1', 'RECEITAS OPERACIONAIS', 0), ('32', '3.1.1', 'RECEITA BRUTA', 0),
    ('33', '3.1.1.01', 'VENDA DE MERCADORIAS', 1), ('34', '3.1.2', '(-) DEDUÇÕES DA RECEITA BRUTA', 0), ('35', '3.1.2.01', '(-) DEVOLUÇÕES', 1),
    ('36', '3.1.2.02', '(-) PIS', 1), ('37', '3.1.3', 'RECEITAS FINANCEIRAS', 0), ('38', '3.1.3.01', 'RENDIMENTOS', 1),
    ('40', '4', 'CONTAS DE RESULTADO - CUSTOS E DESPESAS', 0), ('41', '4.1', 'CUSTOS', 0), ('42', '4.1.1', 'CUSTO DAS MERCADORIAS', 1),
    ('43', '4.2', 'DESPESAS OPERACIONAIS', 0), ('44', '4.2.1', 'SALARIOS', 1), ('45', '4.2.2', 'DESPESAS FINANCEIRAS', 0), ('46', '4.2.2.01', 'JUROS', 1),
]


def test_classificacao_ignora_nome_do_grupo_e_le_a_hierarquia():
    anc = ['CONTAS DE RESULTADO - CUSTOS E DESPESAS', 'DESPESAS OPERACIONAIS']
    assert R.bucket('4.2.1', 'SALARIOS', anc) == 'despesas'              # "CUSTOS" do grupo 4 não conta
    assert R.bucket('4.1.1', 'CUSTO DAS MERCADORIAS', ['X', 'CUSTOS']) == 'custos'
    assert R.bucket('4.2.2.01', 'JUROS', anc + ['DESPESAS FINANCEIRAS']) == 'desp_fin'
    assert R.bucket('3.1.2.02', '(-) PIS', ['X', 'RECEITAS OPERACIONAIS', '(-) DEDUÇÕES']) == 'deducoes'
    assert R.bucket('3.1.3.01', 'RENDIMENTOS', ['X', 'RECEITAS OPERACIONAIS', 'RECEITAS FINANCEIRAS']) == 'rec_fin'
    assert R.bucket('3.1.1.01', 'VENDA DE MERCADORIAS', ['X', 'RECEITAS OPERACIONAIS', 'RECEITA BRUTA']) == 'receita_bruta'


def test_dre_montada_por_formula():
    d = R.montar_dre({'receita_bruta': Decimal(1000), 'deducoes': Decimal(100), 'custos': Decimal(500), 'despesas': Decimal(200),
                      'rec_fin': Decimal(10), 'desp_fin': Decimal(30), 'ir_csll': Decimal(20)})
    assert (d['receita_liquida'], d['lucro_bruto'], d['resultado_operacional'], d['resultado_antes'], d['resultado']) == (900, 400, 200, 180, 160)


def _linha(code, cls, desc, prev, deb, cred):
    cur = Decimal(prev) + Decimal(deb) - Decimal(cred)
    return {'codigo': code, 'classificacao': cls, 'descricao': desc, 'saldo_anterior_relatorio': prev, 'debito': deb, 'credito': cred,
            'saldo_atual': str(cur), 'plan_match': True}


BALANCETE = {'filename': 'b.pdf', 'metadata': {'start': '01/01/2026', 'end': '31/03/2026', 'scope': 'INDIVIDUAL', 'complete': True}, 'alerts': [],
             'rows': [
    _linha('1', '1', 'ATIVO', '1000', '3000', '2600'), _linha('2', '1.1', 'ATIVO CIRCULANTE', '600', '3000', '2600'),
    _linha('3', '1.1.1', 'DISPONÍVEL', '100', '2900', '2500'), _linha('10', '1.1.1.01', 'BANCO', '100', '2900', '2500'),
    _linha('4', '1.1.5', 'ESTOQUES', '500', '100', '100'), _linha('11', '1.1.5.01', 'MERCADORIAS', '500', '100', '100'),
    _linha('5', '1.2', 'ATIVO NÃO CIRCULANTE', '400', '0', '0'), _linha('12', '1.2.3.01', 'MAQUINAS', '400', '0', '0'),
    _linha('20', '2', 'PASSIVO', '-1000', '0', '0'), _linha('21', '2.1', 'PASSIVO CIRCULANTE', '-500', '0', '0'), _linha('22', '2.1.1', 'FORNECEDORES', '-500', '0', '0'),
    _linha('23', '2.2', 'PASSIVO NÃO CIRCULANTE', '-300', '0', '0'), _linha('24', '2.2.1', 'EMPRESTIMOS LP', '-300', '0', '0'),
    _linha('25', '2.3', 'PATRIMÔNIO LÍQUIDO', '-200', '0', '0'), _linha('26', '2.3.1', 'CAPITAL', '-200', '0', '0'),
    _linha('30', '3', 'CONTAS DE RESULTADO - RECEITAS', '0', '110', '3010'), _linha('31', '3.1', 'RECEITAS OPERACIONAIS', '0', '110', '3010'),
    _linha('32', '3.1.1', 'RECEITA BRUTA', '0', '0', '3000'), _linha('33', '3.1.1.01', 'VENDA DE MERCADORIAS', '0', '0', '3000'),
    _linha('34', '3.1.2', '(-) DEDUÇÕES DA RECEITA BRUTA', '0', '110', '0'), _linha('35', '3.1.2.01', '(-) DEVOLUÇÕES', '0', '100', '0'), _linha('36', '3.1.2.02', '(-) PIS', '0', '10', '0'),
    _linha('37', '3.1.3', 'RECEITAS FINANCEIRAS', '0', '0', '10'), _linha('38', '3.1.3.01', 'RENDIMENTOS', '0', '0', '10'),
    _linha('40', '4', 'CONTAS DE RESULTADO - CUSTOS E DESPESAS', '0', '2500', '0'), _linha('41', '4.1', 'CUSTOS', '0', '1800', '0'),
    _linha('42', '4.1.1', 'CUSTO DAS MERCADORIAS', '0', '1800', '0'), _linha('43', '4.2', 'DESPESAS OPERACIONAIS', '0', '700', '0'),
    _linha('44', '4.2.1', 'SALARIOS', '0', '650', '0'), _linha('45', '4.2.2', 'DESPESAS FINANCEIRAS', '0', '50', '0'), _linha('46', '4.2.2.01', 'JUROS', '0', '50', '0'),
]}


def test_balancete_estrutura_dre_e_indicadores():
    b = R.balancete(BALANCETE)
    assert b['dre_ytd']['receita_bruta'] == '3000.00' and b['dre_ytd']['deducoes'] == '110.00'
    assert b['dre_ytd']['custos'] == '1800.00' and b['dre_ytd']['despesas'] == '650.00' and b['dre_ytd']['desp_fin'] == '50.00'
    assert b['dre_ytd']['resultado'] == '400.00'                              # 3000-110-1800-650+10-50
    e = b['structure']['curr']
    assert (e['ac'], e['pc'], e['pnc'], e['pl'], e['estoques'], e['disponivel']) == ('1000.00', '500.00', '300.00', '200.00', '500.00', '500.00')
    assert e['resultado_periodo'] == '400.00'
    ind = {i['key']: i for i in b['indicators']}
    assert ind['liquidez_corrente']['value'] == '2.0000' and ind['liquidez_corrente']['start'] == '1.2000'
    assert ind['liquidez_seca']['value'] == '1.0000'
    assert ind['margem_liquida']['value'] == str((Decimal(400) / Decimal(2890)).quantize(Decimal('0.0001')))
    # ativo = passivo + PL + resultado
    assert Decimal(e['ativo']) == Decimal(e['pc']) + Decimal(e['pnc']) + Decimal(e['pl']) + Decimal(e['resultado_periodo'])


def test_comparativo_sem_grupo_4_nao_inventa_lucro():
    plano = {c: {'class_code': cl, 'description': d, 'analytical': bool(a)} for c, cl, d, a in PLANO}
    reg = {'sha256': '', 'periods': ['2026-01', '2026-02'], 'accounts': [
        {'code': '33', 'values': {'2026-01': '-1000', '2026-02': '-1500'}}, {'code': '35', 'values': {'2026-01': '50', '2026-02': '0'}}]}
    c = R.comparativo('x', plano, reg)
    keys = [l['key'] for l in c['dre']]
    assert keys == ['receita_bruta', 'deducoes', 'receita_liquida'] and c['coverage'] == {'receitas': True, 'custos_despesas': False}
    rl = next(l for l in c['dre'] if l['key'] == 'receita_liquida')
    assert rl['values'] == {'2026-01': '950.00', '2026-02': '1500.00'} and rl['total'] == '2450.00'


@pytest.fixture
def client(tmp_path, monkeypatch):
    import hub_api, hub_setup
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data')
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    from server import app
    t = TestClient(app, base_url='http://127.0.0.1:8501')
    h = {'x-dmf-csrf': t.get('/api/bootstrap').json()['csrf']}
    assert t.post('/api/v3/company', json={'company_id': 'a', 'cnpj': '11222333000181', 'name': 'EMPRESA TESTE LTDA'}, headers=h).status_code == 200
    plan = 'Código;Classificação;Descrição;Tipo\n' + ''.join(f'{c};{cl};{d};{"Analítica" if a else "Sintética"}\n' for c, cl, d, a in PLANO)
    assert t.post('/api/v3/company/a/plan/save', files={'file': ('plan.csv', plan.encode())}, data={'confirm_all': 'true'}, headers=h).status_code == 200
    return t, h


def test_rota_radar_junta_relatorios_e_confere(client):
    t, h = client
    vazio = t.get('/api/v12/company/a/radar').json()
    assert vazio['balancete'] is None and vazio['comparativo'] is None and vazio['check'] is None
    from hub_api import _db
    from hub_v1 import tables
    from hub_v08 import _movement_table
    with _db() as db:
        tables(db); _movement_table(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', ('b1', 'a', 'balancete', 'f' * 64, version, 'b.pdf', json.dumps(BALANCETE), '2026-04-01'))
        meses = {'2026-01': ('-1000', '40', '-5', '600', '200', '10'), '2026-02': ('-900', '30', '-5', '550', '200', '20'), '2026-03': ('-1100', '30', '0', '650', '250', '20')}
        contas = [{'code': c, 'values': {m: v[i] for m, v in meses.items()}} for i, c in enumerate(['33', '35', '38', '42', '44', '46'])]
        contas.append({'code': '36', 'values': {'2026-01': '10', '2026-02': '0', '2026-03': '0'}})
        reg = {'sha256': 'semarquivo', 'periods': list(meses), 'filename': 'c.pdf', 'start': '01/01/2026', 'end': '31/03/2026', 'accounts': contas}
        db.execute('INSERT INTO v082_movement_results VALUES (?,?,?,?,?,?)', ('a', 'semarquivo', version, 'c.pdf', json.dumps(reg), '2026-04-01'))
    d = t.get('/api/v12/company/a/radar').json()
    c = d['comparativo']
    assert c['periods'] == ['2026-01', '2026-02', '2026-03'] and c['coverage']['custos_despesas'] is True
    res = next(l for l in c['dre'] if l['key'] == 'resultado')
    assert res['values']['2026-01'] == '145.00' and res['total'] == '400.00'           # bate com o Balancete
    assert d['balancete']['dre_ytd']['resultado'] == '400.00'
    assert d['check'] is None or d['check']['status'] in ('OK', 'PERIODOS_DIFERENTES')
    assert t.get('/radar').status_code == 200


def test_radar_refaz_o_alerta_de_natureza_de_balancete_ja_importado(client):
    """Balancete importado antes da correção ainda trazia 'conta virada' para Lucros Acumulados credora; o Radar
    refaz os alertas de natureza com a regra atual, sem precisar reimportar."""
    t, h = client
    from hub_api import _db
    from hub_v1 import tables
    with _db() as db:
        tables(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        molde = db.execute('SELECT * FROM plan_accounts WHERE company_id=? AND version_id=? LIMIT 1', ('a', version))
        cols = [c[0] for c in molde.description]; base = dict(zip(cols, molde.fetchone()))
        for code, cls, desc, an in (('27', '2.3.5', 'LUCROS OU PREJUÍZOS ACUMULADOS', 0), ('28', '2.3.5.01.001', 'LUCROS ACUMULADOS', 1)):
            r = dict(base, code=code, class_code=cls, description=desc, analytical=an)
            db.execute(f'INSERT INTO plan_accounts({",".join(cols)}) VALUES ({",".join("?" * len(cols))})', [r[c] for c in cols])
        bal = json.loads(json.dumps(BALANCETE))
        bal['rows'] += [_linha('27', '2.3.5', 'LUCROS OU PREJUÍZOS ACUMULADOS', '-217427.98', '0', '0'),
                        _linha('28', '2.3.5.01.001', 'LUCROS ACUMULADOS', '-217427.98', '0', '0')]
        bal['rows'][-1]['natureza_esperada'] = 'D'                                   # gravado pela regra antiga
        bal['alerts'] = [{'code': '28', 'description': 'LUCROS ACUMULADOS', 'rule': 'NATUREZA_INVERTIDA', 'severity': 'REVISAR',
                          'details': 'Saldo incompatível com natureza D; verificar Razão e exceções.'},
                         {'code': '10', 'description': 'BANCO', 'rule': 'SEM_MOVIMENTO', 'severity': 'INFORMATIVO', 'details': 'x'}]
        db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', ('b1', 'a', 'balancete', 'f' * 64, version, 'b.pdf', json.dumps(bal), '2026-04-01'))
    d = t.get('/api/v12/company/a/radar').json()['balancete']
    regras = [(a['rule'], a['code']) for a in d['alerts']]
    assert ('NATUREZA_INVERTIDA', '28') not in regras and not any(r == 'NATUREZA_INVERTIDA' and c == '28' for r, c in regras)
    assert ('SEM_MOVIMENTO', '10') in regras                      # os outros alertas gravados continuam
