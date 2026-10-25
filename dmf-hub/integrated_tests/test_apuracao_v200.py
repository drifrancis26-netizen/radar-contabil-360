"""v2.0.0 — apuração estimada do IRPJ/CSLL no Lucro Real (memória do LALUR; só estimativa para revisão)."""
import json
from decimal import Decimal as Dc

import apuracao_v200 as A
from test_radar_v2 import client  # noqa: F401


def _v(calc, trib, rotulo):
    return next(x['valor'] for x in calc[trib]['memoria'] if x['rotulo'].startswith(rotulo))


def test_trimestre_sem_ajustes_adicional_sobre_60_mil():
    c = A.calcular(Dc('500000'), 3)
    assert _v(c, 'irpj', 'IRPJ 15%') == '75000.00'
    assert _v(c, 'irpj', 'Adicional') == '44000.00'                 # 10% de (500.000 − 60.000)
    assert c['irpj']['a_pagar'] == '119000.00' and c['csll']['a_pagar'] == '45000.00' and c['total'] == '164000.00'


def test_compensacao_limitada_a_30_por_cento_e_ajustes_por_tributo():
    aj = [{'tipo': 'adicao', 'tributo': 'ambos', 'valor': Dc('10000')}, {'tipo': 'exclusao', 'tributo': 'irpj', 'valor': Dc('20000')},
          {'tipo': 'deducao', 'tributo': 'irpj', 'valor': Dc('1500')}]
    c = A.calcular(Dc('500000'), 3, aj, prejuizo=Dc('1000000'), base_negativa=Dc('30000'))
    # IRPJ: 500.000 + 10.000 − 20.000 = 490.000; compensa 147.000 (30%); lucro real 343.000
    assert c['irpj']['compensacao'] == '147000.00' and c['irpj']['base'] == '343000.00'
    assert c['irpj']['devido'] == str(Dc('51450.00') + Dc('28300.00')) and c['irpj']['a_pagar'] == '78250.00'
    # CSLL: 510.000; compensa só o saldo de 30.000; base 480.000 × 9%
    assert c['csll']['compensacao'] == '30000.00' and c['csll']['a_pagar'] == '43200.00'


def test_prejuizo_no_periodo_nao_gera_imposto_e_aliquota_15():
    c = A.calcular(Dc('-80000'), 3, aliq_csll=Dc('15'))
    assert c['total'] == '0.00' and c['irpj']['saldo_negativo'] == '80000.00' and c['csll']['compensacao'] == '0.00'
    c = A.calcular(Dc('100000'), 12, aliq_csll=Dc('15'))
    assert _v(c, 'irpj', 'Adicional') == '0.00' and c['csll']['a_pagar'] == '15000.00'     # limite anual 240 mil


def test_estimativa_mensal_pela_receita():
    e = A.estimativa_receita(Dc('1000000'), Dc('5000'), Dc('8'), Dc('12'))
    # base IRPJ 85.000 → 12.750 + 6.500; base CSLL 125.000 → 11.250
    assert e['irpj'] == '19250.00' and e['csll'] == '11250.00' and e['total'] == '30500.00'


def test_sugestoes_de_adicao_e_exclusao():
    contas = [{'code': '1', 'cls': '4.2.1.01', 'desc': 'MULTAS DE TRÂNSITO', 'mov': Dc('900'), 'bucket': 'despesas'},
              {'code': '2', 'cls': '4.2.1.02', 'desc': 'PROVISÃO PARA FÉRIAS', 'mov': Dc('5000'), 'bucket': 'despesas'},
              {'code': '3', 'cls': '4.2.1.03', 'desc': 'PROVISÃO PARA CONTINGÊNCIAS', 'mov': Dc('7000'), 'bucket': 'despesas'},
              {'code': '4', 'cls': '3.2.1.01', 'desc': 'RESULTADO DE EQUIVALÊNCIA PATRIMONIAL', 'mov': Dc('-3000'), 'bucket': 'outras_rec'},
              {'code': '5', 'cls': '3.2.1.02', 'desc': 'DIVIDENDOS RECEBIDOS', 'mov': Dc('-1200'), 'bucket': 'outras_rec'},
              {'code': '6', 'cls': '4.9.1.01', 'desc': 'CONTRIBUIÇÃO SOCIAL SOBRE O LUCRO', 'mov': Dc('4000'), 'bucket': 'ir_csll'},
              {'code': '7', 'cls': '4.2.1.04', 'desc': 'BRINDES', 'mov': Dc('-10'), 'bucket': 'despesas'}]
    s = {x['conta']: (x['tipo'], x['valor']) for x in A.sugerir(contas)}
    assert s == {'1': ('adicao', '900.00'), '3': ('adicao', '7000.00'), '4': ('exclusao', '3000.00'), '5': ('exclusao', '1200.00')}


# ------------------------------------------------------------------ rota, com o Comparativo do teste do Radar

def _relatorios():
    """Mesmo Balancete e Comparativo (jan–mar/2026, resultado 400,00) do teste do Radar."""
    from hub_api import _db
    from hub_v1 import tables
    from hub_v08 import _movement_table
    from test_radar_v2 import BALANCETE
    with _db() as db:
        tables(db); _movement_table(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', ('b1', 'a', 'balancete', 'f' * 64, version, 'b.pdf', json.dumps(BALANCETE), '2026-04-01'))
        meses = {'2026-01': ('-1000', '40', '-5', '600', '200', '10'), '2026-02': ('-900', '30', '-5', '550', '200', '20'), '2026-03': ('-1100', '30', '0', '650', '250', '20')}
        contas = [{'code': c, 'values': {m: v[i] for m, v in meses.items()}} for i, c in enumerate(['33', '35', '38', '42', '44', '46'])]
        contas.append({'code': '36', 'values': {'2026-01': '10', '2026-02': '0', '2026-03': '0'}})
        reg = {'sha256': 'semarquivo', 'periods': list(meses), 'filename': 'c.pdf', 'start': '01/01/2026', 'end': '31/03/2026', 'accounts': contas}
        db.execute('INSERT INTO v082_movement_results VALUES (?,?,?,?,?,?)', ('a', 'semarquivo', version, 'c.pdf', json.dumps(reg), '2026-04-01'))


def test_sem_relatorios_explica(client):
    t, h = client
    r = t.get('/api/v20/company/a/apuracao').json()
    assert r['periodos'] == [] and 'Comparativo' in r['vazio'] and r['simulacao'] is True


def test_rota_trimestral_ajuste_confirmado_e_desfeito(client):
    t, h = client
    _relatorios()
    r = t.get('/api/v20/company/a/apuracao').json()
    assert r['simulacao'] is True and r['forma'] == 'trimestral'
    assert r['periodo'] == '2026-T1' and r['fonte'].startswith('Comparativo') and r['meses'] == 3
    assert r['lucro_antes'] == '400.00' and r['calculo']['irpj']['a_pagar'] == '60.00' and r['calculo']['csll']['a_pagar'] == '36.00'
    per = r['periodo']
    antes = A.D(r['calculo']['irpj']['base'])
    assert t.post('/api/v20/company/a/apuracao/ajustes', json={'periodo': per, 'tipo': 'adicao', 'descricao': 'Multa', 'valor': '1000'}).status_code == 403
    assert t.post('/api/v20/company/a/apuracao/ajustes', json={'periodo': '2026-T9', 'tipo': 'adicao', 'descricao': 'Multa', 'valor': '1000'}, headers=h).status_code == 422
    assert t.post('/api/v20/company/a/apuracao/ajustes', json={'periodo': per, 'tipo': 'adicao', 'descricao': 'Multa', 'valor': '0'}, headers=h).status_code == 422
    aid = t.post('/api/v20/company/a/apuracao/ajustes', json={'periodo': per, 'tipo': 'adicao', 'descricao': 'Multa de trânsito', 'valor': '1.000,00'}, headers=h).json()['id']
    r = t.get('/api/v20/company/a/apuracao?periodo=' + per).json()
    assert A.D(r['calculo']['irpj']['memoria'][1]['valor']) == 1000
    assert t.post(f'/api/v20/company/a/apuracao/ajustes/{aid}/excluir', headers=h).json()['ok']
    assert A.D(t.get('/api/v20/company/a/apuracao?periodo=' + per).json()['calculo']['irpj']['base']) == antes


def test_config_valida_e_muda_forma(client):
    t, h = client
    _relatorios()
    assert t.post('/api/v20/company/a/apuracao/config', json={'forma': 'mensal'}, headers=h).status_code == 422
    assert t.post('/api/v20/company/a/apuracao/config', json={'forma': 'anual', 'aliq_csll': '12'}, headers=h).status_code == 422
    assert t.post('/api/v20/company/a/apuracao/config', json={'forma': 'anual', 'prejuizo': '-1'}, headers=h).status_code == 422
    c = t.post('/api/v20/company/a/apuracao/config', json={'forma': 'anual', 'atividade': 'servicos', 'prejuizo': '50.000,00'}, headers=h).json()['config']
    assert c['forma'] == 'anual' and c['pres_irpj'] == '32' and c['prejuizo'] == '50000.00'
    r = t.get('/api/v20/company/a/apuracao').json()
    assert r['forma'] == 'anual' and r['periodo'] == '2026-A03' and r['meses'] == 3
    assert [p['key'] for p in r['periodos']] == ['2026-A03', '2026-A02', '2026-A01']
    assert r['estimativa_mes']['mes'] == 'março de 2026' and r['estimativa_mes']['total'] is not None
    assert r['calculo']['irpj']['compensacao'] == '120.00'                      # 30% de 400 (saldo 50 mil)
    jan = t.get('/api/v20/company/a/apuracao?periodo=2026-A01').json()
    assert jan['meses'] == 1 and jan['lucro_antes'] == '145.00'


def test_painel_muda_so_a_forma_sem_perder_parte_b(client):
    t, h = client
    t.post('/api/v20/company/a/apuracao/config', json={'forma': 'anual', 'prejuizo': '10.000,00', 'aliq_csll': '15'}, headers=h)
    c = t.post('/api/v20/company/a/apuracao/config', json={'forma': 'trimestral'}, headers=h).json()['config']
    assert c['forma'] == 'trimestral' and c['prejuizo'] == '10000.00' and c['aliq_csll'] == '15'
    g = t.get('/api/v20/company/a/apuracao/config').json()
    assert g['config']['forma'] == 'trimestral' and 'regime' in g
    assert t.get('/apuracao').status_code == 200
