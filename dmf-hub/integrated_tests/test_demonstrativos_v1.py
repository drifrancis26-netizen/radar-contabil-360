"""Demonstrativos — DRE a partir do Balancete, mapeamento editável, comparação e gestão de
relatórios importados. Dados sintéticos."""
import io
import json

from openpyxl import load_workbook

import demonstrativos_v1 as M
from test_radar_v2 import BALANCETE, PLANO, client, _linha  # noqa: F401  (fixture e dados sintéticos)


def test_regras_de_classificacao():
    anc = ['CONTAS DE RESULTADO - CUSTOS E DESPESAS', 'DESPESAS OPERACIONAIS', 'DESPESAS ADMINISTRATIVAS']
    assert M.linha_padrao('4.2.2.01', 'SALÁRIOS', anc) == 'desp_admin'
    assert M.linha_padrao('4.2.2.08', 'JUROS DE MORA', anc + ['DESPESAS FINANCEIRAS']) == 'desp_fin'
    assert M.linha_padrao('4.2.1.01', 'PROPAGANDA', ['X', 'DESPESAS OPERACIONAIS', 'DESPESAS COM VENDAS']) == 'desp_vendas'
    assert M.linha_padrao('4.3.1', 'IRPJ', ['X', 'PROVISÕES']) == 'ir_csll'
    assert M.linha_padrao('4.3.2', 'CSLL', ['X', 'PROVISÕES']) == 'ir_csll'
    assert M.linha_padrao('3.1.2.03', '(-) COFINS', ['X', 'RECEITAS', '(-) DEDUÇÕES']) == 'impostos_vendas'
    assert M.linha_padrao('3.1.2.01', '(-) DEVOLUÇÕES', ['X', 'RECEITAS', '(-) DEDUÇÕES']) == 'devolucoes'
    assert M.linha_padrao('4.1.1', 'CUSTO DAS MERCADORIAS', ['X', 'CUSTOS']) == 'custos'
    assert M.tipo_periodo('01/04/2026', '30/06/2026') == '2º trimestre de 2026'
    assert M.tipo_periodo('01/01/2025', '31/12/2025') == 'Exercício de 2025'
    assert M.tipo_periodo('01/03/2026', '31/03/2026') == 'Mensal · março de 2026'


def test_dre_confere_com_o_balancete_e_aceita_reclassificacao():
    m = M.montar(BALANCETE, {})
    assert m['check']['ok'] and m['check']['by_groups'] == 400
    s = {l['label']: l['value'] for l in M.demonstracao(m) if l['kind'] != 'title'}
    assert s['Receita operacional bruta'] == '3000.00'
    assert s['Receita operacional líquida'] == '2890.00' and s['Lucro bruto'] == '1090.00'
    assert s['Resultado antes do resultado financeiro'] == '440.00'
    assert s['Lucro (prejuízo) líquido do período'] == '400.00'
    # salários reclassificados como despesa com vendas: muda a linha, não o resultado
    m2 = M.montar(BALANCETE, {'44': 'desp_vendas'})
    s2 = {l['label']: l['value'] for l in M.demonstracao(m2) if l['kind'] != 'title'}
    assert s2['Despesas com vendas'] == '-650.00' and 'Despesas gerais e administrativas' not in s2
    assert s2['Lucro (prejuízo) líquido do período'] == '400.00'


def test_balancete_com_encerramento_gera_aviso():
    zerado = json.loads(json.dumps(BALANCETE))
    for r in zerado['rows']:
        if r['classificacao'] in ('3', '4'):
            r['debito'] = r['credito'] = '5000'
    assert any('encerramento' in w for w in M.montar(zerado, {})['warnings'])


def _grava(db, version, rid, reg, quando):
    db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', (rid, 'a', 'balancete', rid * 8, version, rid + '.pdf', json.dumps(reg), quando))


def test_rotas_dre_comparacao_excel_e_exclusao(client):
    t, h = client
    assert t.get('/api/v13/company/a/dre').json()['statement'] is None
    from hub_api import _db
    import demonstrativos_v1
    anterior = json.loads(json.dumps(BALANCETE))
    anterior['metadata'].update(start='01/10/2025', end='31/12/2025')
    for r in anterior['rows']:
        if r['classificacao'] in ('3.1.1.01', '3.1.1', '3.1', '3'):
            r['credito'] = str(float(r['credito']) - 500)            # receita menor no período anterior
    with _db() as db:
        demonstrativos_v1._schema(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        _grava(db, version, 'q4', anterior, '2026-01-10')
        _grava(db, version, 'q1', BALANCETE, '2026-04-10')
    d = t.get('/api/v13/company/a/dre?compare=q4').json()
    assert d['base']['id'] == 'q1' and d['compare']['id'] == 'q4' and d['check']['ok']
    final = d['statement'][-1]
    assert final['label'].startswith('Lucro') and final['value'] == '400.00' and final['compare'] == '-100.00'
    rb = next(l for l in d['statement'] if l['label'] == 'Receita operacional bruta')
    assert rb['ah'] == '20.00' and rb['av'] == str(round(3000 / 2890 * 100, 2))
    # reclassificação gravada e desfeita
    assert t.post('/api/v13/company/a/dre/map', json={'code': '44', 'line': 'desp_vendas'}).status_code == 403
    assert t.post('/api/v13/company/a/dre/map', json={'code': '44', 'line': 'xxx'}, headers=h).status_code == 422
    assert t.post('/api/v13/company/a/dre/map', json={'code': '44', 'line': 'desp_vendas'}, headers=h).status_code == 200
    assert next(a for a in t.get('/api/v13/company/a/dre').json()['accounts'] if a['code'] == '44')['line'] == 'desp_vendas'
    t.post('/api/v13/company/a/dre/map', json={'code': '44', 'line': ''}, headers=h)
    assert next(a for a in t.get('/api/v13/company/a/dre').json()['accounts'] if a['code'] == '44')['custom'] is False
    # Excel
    x = t.get('/api/v13/company/a/dre.xlsx?compare=q4')
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ['DRE', 'Contas'] and wb['DRE']['A4'].value == 'Demonstração do Resultado do Exercício'
    assert wb['DRE']['A8'].value == 'Descrição' and wb['DRE'].page_setup.fitToHeight == 1   # cabe numa folha ao imprimir
    # assinaturas
    assert t.post('/api/v13/company/a/dre/settings', json={'contador': 'Fulana de Tal', 'crc': 'CRC-PR 000000/O-0'}, headers=h).json()['settings']['crc'] == 'CRC-PR 000000/O-0'
    # relatórios importados: lista e exclusão
    r = t.get('/api/v13/company/a/reports').json()
    assert [b['id'] for b in r['balancetes']] == ['q1', 'q4']
    assert t.delete('/api/v13/company/a/reports/balancete/q1').status_code == 403
    assert t.delete('/api/v13/company/a/reports/balancete/q1', headers=h).json() == {'deleted': True}
    assert t.get('/api/v13/company/a/dre').json()['base']['id'] == 'q4'          # passa a usar o anterior
    assert t.delete('/api/v13/company/a/reports/balancete/q1', headers=h).status_code == 404
    assert t.delete('/api/v13/company/a/reports/outro/x', headers=h).status_code == 422


def test_lista_de_empresas_da_tela_de_entrada(client):
    t, h = client
    c = t.get('/api/v13/companies').json()['companies']
    assert len(c) == 1 and c[0]['id'] == 'a' and c[0]['plan_count'] == len(PLANO) and c[0]['last_activity']
    assert t.get('/').status_code == 200 and 'empresas.js' in t.get('/').text
    assert t.get('/demonstrativos').status_code == 200 and t.get('/empresa').status_code == 200


def test_dre_so_com_receitas_e_incompleta_e_nao_exporta(client):
    t, h = client
    from hub_api import _db
    import demonstrativos_v1
    so_receita = json.loads(json.dumps(BALANCETE))
    so_receita['rows'] = [r for r in so_receita['rows'] if not r['classificacao'].startswith('4')]
    m = M.montar(so_receita, {})
    assert not m['complete'] and 'custos e despesas' in m['warnings'][0]
    labels = [l['label'] for l in M.demonstracao(m) if l['kind'] != 'title']
    assert labels[-1] == 'Receita operacional líquida' and not any('Lucro' in x for x in labels)
    with _db() as db:
        demonstrativos_v1._schema(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        _grava(db, version, 'sr', so_receita, '2026-04-10')
    d = t.get('/api/v13/company/a/dre').json()
    assert d['complete'] is False and d['check']['ok'] is False
    x = t.get('/api/v13/company/a/dre.xlsx')
    assert x.status_code == 409 and 'incompleta' in x.json()['detail']


def test_reclassificacao_da_dre_vale_no_radar(client):
    t, h = client
    from hub_api import _db
    import demonstrativos_v1
    with _db() as db:
        demonstrativos_v1._schema(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        _grava(db, version, 'b1', BALANCETE, '2026-04-10')
    antes = t.get('/api/v12/company/a/radar').json()['balancete']['dre_ytd']
    assert antes['custos'] == '1800.00' and antes['despesas'] == '650.00'
    # salários passam a ser custo (ex.: mão de obra direta): Radar e DRE mostram o mesmo
    assert t.post('/api/v13/company/a/dre/map', json={'code': '44', 'line': 'custos'}, headers=h).status_code == 200
    radar = t.get('/api/v12/company/a/radar').json()['balancete']['dre_ytd']
    dre = {l['label']: l['value'] for l in t.get('/api/v13/company/a/dre').json()['statement'] if l['kind'] != 'title'}
    assert radar['custos'] == '2450.00' and 'despesas' not in radar
    assert dre['Custo das mercadorias, produtos e serviços vendidos'] == '-2450.00'
    assert radar['lucro_bruto'] == dre['Lucro bruto'] == '440.00'


def test_balanco_patrimonial_rota_e_excel(client):
    t, h = client
    assert t.get('/api/v13/company/a/balanco').status_code == 409          # sem Balancete
    from hub_api import _db
    import demonstrativos_v1
    with _db() as db:
        demonstrativos_v1._schema(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        _grava(db, version, 'q1', BALANCETE, '2026-04-10')
    d = t.get('/api/v13/company/a/balanco?nivel=2').json()['balanco']
    assert d['end'] == '31/03/2026' and d['nivel'] == 2
    assert all(l['level'] <= 2 for l in d['linhas'])
    assert d['total_ativo']['curr'] is not None and 'ok' in d['check']
    # o resultado do período (grupos 3 e 4 sem encerramento) entra à parte para o balanço fechar
    assert d['resultado']['curr'] is not None
    x = t.get('/api/v13/company/a/balanco.xlsx?nivel=3')
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ['Balanço'] and wb['Balanço']['A4'].value == 'Balanço Patrimonial'
    assert wb['Balanço'].page_setup.fitToHeight == 1
    textos = [str(c.value) for row in wb['Balanço'].iter_rows() for c in row if c.value]
    assert 'Total do ativo' in textos and 'Total do passivo e patrimônio líquido' in textos


def test_balanco_confere_ativo_com_passivo_mais_resultado():
    reg = {'metadata': {'start': '01/01/2026', 'end': '31/03/2026'}, 'rows': [
        {'classificacao': '1', 'descricao': 'ATIVO', 'saldo_anterior_relatorio': '100', 'saldo_atual': '150'},
        {'classificacao': '2', 'descricao': 'PASSIVO', 'saldo_anterior_relatorio': '-100', 'saldo_atual': '-120'},
        {'classificacao': '3', 'descricao': 'RECEITAS', 'saldo_anterior_relatorio': '0', 'saldo_atual': '-50'},
        {'classificacao': '4', 'descricao': 'DESPESAS', 'saldo_anterior_relatorio': '0', 'saldo_atual': '20'}]}
    b = M.balanco(reg, 3)
    assert b['resultado']['curr'] == '30.00' and b['total_passivo_pl']['curr'] == '150.00' and b['check']['ok'] is True
    reg['rows'][0]['saldo_atual'] = '160'
    assert M.balanco(reg, 3)['check'] == {'ok': False, 'diferenca': '10.00'}


def test_comparacao_padrao_e_o_mesmo_periodo_do_ano_anterior(client):
    t, h = client
    from hub_api import _db
    import demonstrativos_v1
    ant = json.loads(json.dumps(BALANCETE)); ant['metadata'].update(start='01/01/2025', end='31/03/2025')
    out = json.loads(json.dumps(BALANCETE)); out['metadata'].update(start='01/10/2025', end='31/12/2025')
    with _db() as db:
        demonstrativos_v1._schema(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        _grava(db, version, 'q4', out, '2026-01-10')
        _grava(db, version, 'q1', BALANCETE, '2026-04-10')
    d = t.get('/api/v13/company/a/dre?balancete=q1').json()
    assert d['compare'] is None and d['compare_rule'] == 'sem_regra' and d['compare_suggest'] is None   # sem o 1º tri de 2025
    with _db() as db:
        _grava(db, version, 'a1', ant, '2026-04-11')
    d = t.get('/api/v13/company/a/dre?balancete=q1').json()
    assert d['compare']['id'] == 'a1' and d['compare_rule'] == 'ano_anterior'
    d = t.get('/api/v13/company/a/dre?balancete=q1&compare=q4').json()                  # escolha manual continua valendo
    assert d['compare']['id'] == 'q4' and d['compare_rule'] == 'manual' and d['compare_suggest'] == 'a1'
    assert t.get('/api/v13/company/a/dre?balancete=q1&compare=nenhum').json()['compare'] is None
    # balanço: mesma data do ano anterior por regra; sem ela, o início do período
    b = t.get('/api/v13/company/a/balanco?balancete=q1').json()
    assert b['compare']['id'] == 'a1' and b['balanco']['comparacao'] == 'balancete' and b['balanco']['start'] == '31/03/2025'
    b = t.get('/api/v13/company/a/balanco?balancete=q1&compare=inicio').json()
    assert b['compare'] is None and b['balanco']['comparacao'] == 'inicio' and b['balanco']['start'] == '01/01/2026'
    assert t.get('/api/v13/company/a/balanco.xlsx?balancete=q1').status_code == 200


def test_menos_um_ano_trata_29_de_fevereiro():
    assert M._menos_um_ano('29/02/2028') == '28/02/2027' and M._menos_um_ano('31/03/2026') == '31/03/2025'
