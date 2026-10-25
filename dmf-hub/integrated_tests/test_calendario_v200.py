"""v2.0.0 — calendário contábil: datas pelas regras federais (conferidas com a agenda da Receita de 2026) e
obrigações por regime de cada empresa."""
from datetime import date

import calendario_v200 as K
from test_radar_v2 import client  # noqa: F401


def v(oid, ano, mes):
    return K.vencimento(K.POR_ID[oid][5], ano, mes)


def test_datas_batem_com_a_agenda_da_receita_2026():
    assert v('efdcontrib', 2026, 6) == date(2026, 8, 14)        # 10º dia útil de agosto
    assert v('efdcontrib', 2026, 5) == date(2026, 7, 14)
    assert v('reinf', 2026, 7) == date(2026, 8, 17)             # 15/08 é sábado: prorroga
    assert v('reinf', 2026, 6) == date(2026, 7, 15)
    assert v('dctfweb', 2026, 7) == date(2026, 8, 31) and v('dctfweb', 2026, 6) == date(2026, 7, 31)
    assert v('das', 2026, 6) == date(2026, 7, 20) and v('das', 2026, 7) == date(2026, 8, 20)
    assert v('ecd', 2025, 12) == date(2026, 6, 30) and v('ecf', 2025, 12) == date(2026, 7, 31)


def test_feriados_moveis_e_ajustes():
    f = K.feriados(2026)
    assert {date(2026, 2, 16), date(2026, 2, 17), date(2026, 4, 3), date(2026, 6, 4), date(2026, 11, 20)} <= f   # Carnaval, Sexta Santa, Corpus Christi
    assert v('irrf', 2026, 3) == date(2026, 4, 20)
    assert v('piscofins', 2026, 3) == date(2026, 4, 24)          # 25/04/2026 é sábado: antecipa
    assert v('irpj_tri', 2026, 3) == date(2026, 4, 30) and v('irpj_tri', 2026, 12) == date(2027, 1, 29)


def _empresa(t, h, cid, cnpj, regime):
    assert t.post('/api/v4/company/upsert', json={'company_id': cid, 'cnpj': cnpj, 'name': cid.upper() + ' LTDA', 'tax_regime': regime}, headers=h).status_code == 200


def test_cada_regime_recebe_so_o_que_vale_e_marca_entregue(client):
    t, h = client
    _empresa(t, h, 'a', '11222333000181', 'Simples Nacional')
    _empresa(t, h, 'real', '11444777000161', 'Lucro Real')
    r = t.get('/api/v20/calendario?de=2026-03-01&ate=2026-08-31').json()
    por = lambda o: {e['id'] for i in r['itens'] if i['obrig'] == o for e in i['empresas']}
    assert por('defis') == {'a'} and por('das') == {'a'}
    assert por('ecd') == {'real'} and por('efdcontrib') == {'real'} and por('irpj_tri') == {'real'} and por('irpj_est') == set()
    assert por('dctfweb') == {'a', 'real'}
    # Lucro Real anual troca o trimestral pela estimativa mensal
    t.post('/api/v20/company/real/apuracao/config', json={'forma': 'anual'}, headers=h)
    r = t.get('/api/v20/calendario?de=2026-03-01&ate=2026-08-31').json()
    assert por('irpj_tri') == set() and por('irpj_est') == {'real'}
    it = next(i for i in r['itens'] if i['obrig'] == 'dctfweb' and i['competencia'] == '2026-06')
    assert it['data'] == '2026-07-31' and it['pendentes'] == 2
    assert t.post('/api/v20/calendario/marca', json={'company_id': 'a', 'obrig': 'dctfweb', 'competencia': '2026-06', 'status': 'entregue'}).status_code == 403
    assert t.post('/api/v20/calendario/marca', json={'company_id': 'a', 'obrig': 'dctfweb', 'competencia': '2026-6', 'status': 'entregue'}, headers=h).status_code == 422
    assert t.post('/api/v20/calendario/marca', json={'company_id': 'a', 'obrig': 'dctfweb', 'competencia': '2026-06', 'status': 'entregue'}, headers=h).json()['ok']
    r = t.get('/api/v20/calendario?de=2026-03-01&ate=2026-08-31').json()
    it = next(i for i in r['itens'] if i['obrig'] == 'dctfweb' and i['competencia'] == '2026-06')
    assert it['pendentes'] == 1 and {e['id']: e['status'] for e in it['empresas']}['a'] == 'entregue'


def test_desligar_ajustar_data_e_obrigacao_propria(client):
    t, h = client
    _empresa(t, h, 'a', '11222333000181', 'Lucro Presumido')
    t.post('/api/v20/calendario/obrigacao/informe', json={'ativo': False}, headers=h)
    t.post('/api/v20/calendario/obrigacao/ecf', json={'competencia': '2025', 'data': '2026-09-30'}, headers=h)    # prorrogação publicada
    p = t.post('/api/v20/calendario/proprias', json={'nome': 'ISS — Salvador', 'dia': 10, 'ajuste': 'prorroga', 'tipo': 'pagamento'}, headers=h).json()['id']
    assert t.post('/api/v20/calendario/proprias', json={'nome': 'X', 'dia': 10}, headers=h).status_code == 422
    assert t.post('/api/v20/calendario/proprias', json={'nome': 'ICMS', 'dia': 31}, headers=h).status_code == 422
    r = t.get('/api/v20/calendario?de=2026-01-01&ate=2026-12-31').json()
    assert not any(i['obrig'] == 'informe' for i in r['itens'])
    ecf = next(i for i in r['itens'] if i['obrig'] == 'ecf')
    assert ecf['data'] == '2026-09-30' and ecf['ajustada']
    iss = [i for i in r['itens'] if i['obrig'] == p]
    assert len(iss) == 12 and next(i for i in iss if i['competencia'] == '2026-09')['data'] == '2026-10-13'    # 10/10 sábado, 12/10 feriado
    assert t.post(f'/api/v20/calendario/proprias/{p}/excluir', headers=h).json()['ok']
    assert t.get('/api/v20/calendario?de=2027-01-01&ate=2026-01-01').status_code == 422


def test_atraso_so_conta_depois_do_primeiro_uso(client):
    t, h = client
    from hub_api import _db
    with _db() as db:
        K._schema(db)
        db.execute("INSERT OR REPLACE INTO cal_meta_v200 VALUES ('inicio', '2026-07-01')")
    _empresa(t, h, 'a', '11222333000181', 'Simples Nacional')
    r = t.get('/api/v20/calendario?de=2026-05-01&ate=2026-08-31').json()
    das = {i['competencia']: i for i in r['itens'] if i['obrig'] == 'das'}
    assert das['2026-04']['atrasada'] is False                 # venceu antes do primeiro uso
    assert das['2026-06']['atrasada'] is (date.today() > date(2026, 7, 20))
    assert r['inicio'] == '2026-07-01'
