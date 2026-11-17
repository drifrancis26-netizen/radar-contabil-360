"""v1.9.2 — modo só financeiro: o financeiro vira a lista de movimentos e o saldo do banco é a prova.
Dados sintéticos (reaproveita a empresa de teste do motor contábil: extrato real de julho com 3 movimentos,
financeiro com 1; o banco tem uma tarifa e um Pix que o financeiro não registra)."""
import json

from test_v109_motor import client, PARAMS  # noqa: F401  (fixture: empresa 'a')

from hub_api import _db

URL = '/api/v17/company/a/financeiro-unico'


def _periodo(db):
    """O relatório real traz o período impresso (a fixture do motor não traz)."""
    db.execute("UPDATE v08_sources SET metadata_json=? WHERE id='fn'", (json.dumps({'bank_id': 'bk', 'start': '2026-07-01', 'end': '2026-07-31'}),))


def _criar(t, h, **kw):
    body = {'finance_source_id': 'fn'}
    body.update(kw)
    return t.post(URL, json=body, headers=h)


def _balancete(db, rid, inicio, fim, codigo, saldo_atual, saldo_anterior='0'):
    import hub_v1
    hub_v1.tables(db)
    reg = {'metadata': {'start': inicio, 'end': fim}, 'rows': [
        {'codigo': codigo, 'classificacao': '1.1.1.02.002', 'descricao': 'BANCO TESTE', 'saldo_anterior_relatorio': saldo_anterior,
         'debito': '0', 'credito': '0', 'saldo_atual': saldo_atual, 'analitica': 'SIM'}]}
    db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', (rid, 'a', 'balancete', rid * 8, 'v', rid + '.pdf', json.dumps(reg), '2026-08-05'))


def test_exige_csrf_e_financeiro_vinculado_a_conta(client):
    t, h = client
    assert t.post(URL, json={'finance_source_id': 'fn'}).status_code == 403
    assert _criar(t, h, finance_source_id='nao-existe').status_code == 404
    with _db() as db:
        db.execute("UPDATE v08_sources SET metadata_json='{}' WHERE id='fn'")
    r = _criar(t, h)
    assert r.status_code == 409 and 'conta bancária' in r.json()['detail']


def test_saldo_invalido_e_extrato_real_recusados(client):
    t, h = client
    r = _criar(t, h, saldo_final={'valor': 'abc'})
    assert r.status_code == 422
    assert t.get(f'{URL}/up').status_code == 409      # extrato do banco não tem conferência de modo financeiro


def test_sem_saldo_fica_sem_dado_e_nada_e_aprovado(client):
    t, h = client
    r = _criar(t, h)
    assert r.status_code == 200
    c = r.json()['conferencia']
    assert c['status'] == 'sem_dado' and c['movimentos'] == 1 and c['saldo_banco'] is None
    assert 'nada' in r.json()['scope'].lower() or 'nenhum' in r.json()['scope'].lower()


def test_saldo_inicial_digitado_mais_movimento_igual_ao_banco(client):
    t, h = client
    c = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1.100,00', 'data': '2026-07-31'}).json()['conferencia']
    assert c['status'] == 'ok' and c['saldo_esperado'] == '1100.00' and c['saldo_inicial_origem'] == 'informado'
    assert c['diferenca'] == '0.00' and c['faltam'] == []


def test_diferenca_lista_o_que_so_o_banco_tem(client):
    """Banco mostra 1.020,04 (100 + 1000 - 2,96 - 77): o financeiro não tem a tarifa nem o Pix."""
    t, h = client
    c = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1020,04', 'data': '2026-07-31'}).json()['conferencia']
    assert c['status'] == 'divergente' and c['diferenca'] == '-79.96'
    assert c['faltam_qtd'] == 2 and c['faltam_total'] == '-79.96'
    assert {x['descricao'] for x in c['faltam']} == {'Tarifa Avulsa Envio Pix', 'Pix Enviado DESCONHECIDO'}


def test_saldo_inicial_vem_do_balancete_do_mes_anterior(client):
    t, h = client
    with _db() as db:
        _periodo(db)
        _balancete(db, 'b0', '01/06/2026', '30/06/2026', '9', '250.00')
    c = _criar(t, h, saldo_final={'valor': '1250,00'}).json()['conferencia']
    assert c['saldo_inicial'] == '250.00' and c['saldo_inicial_origem'] == 'balancete' and c['status'] == 'ok'
    # o valor digitado vale mais que o Balancete
    c = _criar(t, h, saldo_inicial='300,00').json()['conferencia']
    assert c['saldo_inicial_origem'] == 'informado' and c['status'] == 'divergente'


def test_saldo_inicial_impresso_no_financeiro_avisa_se_difere_do_balancete(client):
    t, h = client
    with _db() as db:
        _periodo(db)
        fin = [{'data': '2026-07-10', 'valor': '1000,00', 'saldo_informado': '1400,00', 'descricao': 'MERCADORIA', 'pessoa': 'ALFA ALIMENTOS S/A'}]
        db.execute('UPDATE v08_sources SET rows_json=? WHERE id=?', (json.dumps(fin), 'fn'))
    c = _criar(t, h, saldo_final={'valor': '1400,00'}).json()['conferencia']
    assert c['saldo_inicial'] == '400.00' and c['saldo_inicial_origem'] == 'financeiro' and c['status'] == 'ok'
    with _db() as db:
        _balancete(db, 'b0', '01/06/2026', '30/06/2026', '9', '350.00')
    c = t.get(f'{URL}/{_criar(t, h).json()["upload_id"]}').json()
    assert c['saldo_inicial_origem'] == 'balancete' and 'mas o Balancete tem' in c['aviso']


def test_atualizar_saldos_nao_duplica_o_extrato_virtual(client):
    t, h = client
    a = _criar(t, h, saldo_final={'valor': '1,00'}).json()['upload_id']
    b = _criar(t, h, saldo_final={'valor': '2,00'}).json()['upload_id']
    assert a == b
    with _db() as db:
        n = db.execute("SELECT count(*) FROM uploads WHERE kind='bank' AND id=?", (a,)).fetchone()[0]
        assert n == 1
    assert t.get(f'{URL}/{a}').json()['saldo_banco'] == '2.00'


def test_movimentos_vem_do_financeiro_com_a_pessoa_e_so_o_operador_aprova(client):
    t, h = client
    assert t.post('/api/v11/company/a/motor/params', json=PARAMS, headers=h).status_code == 200
    with _db() as db:   # duas linhas iguais no mesmo dia: cada uma precisa manter a própria pessoa
        fin = [{'data': '2026-07-10', 'valor': '1000,00', 'descricao': 'MERCADORIA', 'pessoa': 'ALFA ALIMENTOS S/A'},
               {'data': '2026-07-10', 'valor': '1000,00', 'descricao': 'MERCADORIA', 'pessoa': 'BETA DESCONHECIDA'},
               {'data': '2026-07-11', 'valor': '-2,96', 'descricao': 'TARIFA PIX', 'pessoa': 'BANCO TESTE'}]
        db.execute('UPDATE v08_sources SET rows_json=? WHERE id=?', (json.dumps(fin), 'fn'))
    uid = _criar(t, h, saldo_inicial='0', saldo_final={'valor': '1997,04'}).json()['upload_id']
    L = t.get(f'/api/v11/company/a/motor/lancamentos?bank_upload_id={uid}&finance_source_id=fn').json()
    assert [x['party'].split()[0] for x in L['items']] == ['ALFA', 'BETA', 'BANCO']
    assert [x['layer'] for x in L['items']] == ['CLIENTE', 'PENDENTE', 'PENDENTE']
    assert all(x['decision']['status'] == 'PENDENTE' for x in L['items'])
    assert t.get(f'/api/v11/company/a/motor/export?bank_upload_id={uid}&finance_source_id=fn', headers=h).status_code == 409
    ok = {'bank_upload_id': uid, 'finance_source_id': 'fn', 'action': 'APROVAR', 'items': [{'bank_row': 0}, {'bank_row': 2, 'contra': '880'}]}
    assert t.post('/api/v11/company/a/motor/decision', json=ok, headers=h).status_code == 200
    csv = t.get(f'/api/v11/company/a/motor/export?bank_upload_id={uid}&finance_source_id=fn&formato=csv', headers=h).text
    assert 'CLIENTES DIVERSOS' in csv and 'DESPESAS BANCARIAS' in csv and 'BETA' not in csv


def test_fechamento_conta_o_modo_so_financeiro_e_confere_o_saldo_no_balancete(client):
    t, h = client
    with _db() as db:
        _periodo(db)
        db.execute("DELETE FROM uploads WHERE id='up'")       # quem usa o modo só financeiro não importou o extrato
        _balancete(db, 'b1', '01/07/2026', '31/07/2026', '9', '1100.00')
    _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1.100,00', 'data': '2026-07-31'})
    d = t.get('/api/v16/company/a/fechamento?competencia=2026-07').json()
    it = {i['key']: i for i in d['itens']}
    assert it['extrato']['status'] == 'ok' and 'só pelo financeiro' in it['extrato']['detalhe']
    assert it['saldo_banco']['status'] == 'ok'


def test_centavos_pareados_nao_viram_movimento_que_falta(client):
    t, h = client
    with _db() as db:
        fin = [{'data': '2026-07-10', 'valor': '1000,01', 'descricao': 'MERCADORIA', 'pessoa': 'ALFA ALIMENTOS S/A'}]
        db.execute('UPDATE v08_sources SET rows_json=? WHERE id=?', (json.dumps(fin), 'fn'))
    c = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1020,04'}).json()['conferencia']
    assert c['status'] == 'divergente' and c['diferenca'] == '-79.97' and c['extrato_real'] is True
    assert c['faltam_total'] == '-79.96' and c['explicado_centavos'] == '-0.01'
    assert {x['descricao'] for x in c['faltam']} == {'Tarifa Avulsa Envio Pix', 'Pix Enviado DESCONHECIDO'}


# ------------------------------------------------------------------ v1.9.5: composição da diferença

def test_composicao_explica_a_diferenca_inteira(client):
    """100 + 1000 (financeiro) = 1100; banco 1020,04. Faltam a tarifa e o Pix (-79,96)."""
    t, h = client
    c = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1020,04'}).json()['conferencia']
    assert c['composicao'] == [{'motivo': '2 lançamentos só no banco (faltam no financeiro)', 'valor': '-79.96'}]
    assert c['nao_explicado'] == '0.00'


def test_lancamento_so_no_financeiro_e_saldo_inicial_diferente(client):
    t, h = client
    with _db() as db:
        fin = [{'data': '2026-07-10', 'valor': '1000,00', 'descricao': 'MERCADORIA', 'pessoa': 'ALFA ALIMENTOS S/A'},
               {'data': '2026-07-20', 'valor': '-500,00', 'descricao': 'PAGAMENTO QUE NAO SAIU', 'pessoa': 'BETO'}]
        db.execute('UPDATE v08_sources SET rows_json=? WHERE id=?', (json.dumps(fin), 'fn'))
        db.execute("UPDATE uploads SET metadata_json=? WHERE id='up'", (json.dumps(
            {'bank_id': 'bk', 'start': '2026-07-01', 'end': '2026-07-31', 'saldo_anterior': {'data': '2026-06-30', 'valor': '100,10'}}),))
    # esperado pelo financeiro: 100 + 1000 - 500 = 600; banco: 100,10 + 1000 - 2,96 - 77 = 1020,14
    c = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1020,14'}).json()['conferencia']
    assert c['diferenca'] == '420.14' and c['diferenca_saldo_inicial'] == '0.10'
    motivos = {p['motivo']: p['valor'] for p in c['composicao']}
    assert motivos['1 lançamento só no financeiro (não aparece no banco)'] == '500.00'
    assert motivos['2 lançamentos só no banco (faltam no financeiro)'] == '-79.96'
    assert c['sobram'][0]['descricao'] == 'PAGAMENTO QUE NAO SAIU' and c['nao_explicado'] == '0.00'


def test_extrato_de_outro_periodo_nao_acusa_o_mes_inteiro(client):
    t, h = client
    with _db() as db:
        _periodo(db)
        db.execute("UPDATE uploads SET metadata_json=? WHERE id='up'", (json.dumps({'bank_id': 'bk', 'start': '2026-07-31', 'end': '2026-08-03'}),))
    c = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1020,04'}).json()['conferencia']
    assert 'cobre 31/07/2026 a 03/08/2026' in c['extrato_parcial'] and c['faltam_qtd'] == 0 and 'composicao' not in c


# ------------------------------------------------------------------ v1.9.5: arquivo da Domínio fecha com o banco

LANC = '/api/v11/company/a/motor/lancamentos?finance_source_id=fn&bank_upload_id='


def test_com_extrato_o_arquivo_inclui_o_que_so_o_banco_tem_e_fecha_com_o_saldo(client):
    t, h = client
    with _db() as db:
        _periodo(db)
    vid = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1020,04'}).json()['upload_id']
    j = t.get(LANC + vid).json()
    assert [x['amount'] for x in j['items']] == ['1000', '-2.96', '-77']           # financeiro + 2 só no banco
    assert [x.get('origem') for x in j['items']] == [None, 'extrato', 'extrato']
    f = j['fechamento']
    assert f['saldo_com_tudo_aprovado'] == '1020.04' and f['diferenca_com_tudo_aprovado'] == '0.00'
    assert j['conferido_com_extrato']['so_no_banco'] == 2


def test_centavos_vao_pelo_valor_do_banco_e_lancamento_fora_do_banco_nao_aprova(client):
    t, h = client
    with _db() as db:
        _periodo(db)
        fin = [{'data': '2026-07-10', 'valor': '1000,01', 'descricao': 'MERCADORIA', 'pessoa': 'ALFA ALIMENTOS S/A'},
               {'data': '2026-07-20', 'valor': '-500,00', 'descricao': 'PAGAMENTO QUE NAO SAIU', 'pessoa': 'BETO'}]
        db.execute('UPDATE v08_sources SET rows_json=? WHERE id=?', (json.dumps(fin), 'fn'))
    vid = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1020,04'}).json()['upload_id']
    j = t.get(LANC + vid).json()
    it = {x['bank_row']: x for x in j['items']}
    assert it[0]['amount'] == '1000' and it[0]['ajuste_banco']['financeiro'] == '1000.01'
    assert it[1]['fora_do_banco'] is True
    assert j['fechamento']['diferenca_com_tudo_aprovado'] == '0.00'                # o "fora do banco" não conta
    r = t.post('/api/v11/company/a/motor/decision', headers=h, json={'action': 'APROVAR', 'bank_upload_id': vid,
               'finance_source_id': 'fn', 'items': [{'bank_row': 1, 'contra': '506'}]})
    assert r.status_code == 409 and 'não aparece no extrato' in r.json()['detail']


def test_sem_extrato_do_periodo_inteiro_nada_muda(client):
    t, h = client
    with _db() as db:
        _periodo(db)
        db.execute("UPDATE uploads SET metadata_json=? WHERE id='up'", (json.dumps({'bank_id': 'bk', 'start': '2026-07-15', 'end': '2026-07-31'}),))
    vid = _criar(t, h, saldo_inicial='100,00', saldo_final={'valor': '1020,04'}).json()['upload_id']
    j = t.get(LANC + vid).json()
    assert len(j['items']) == 1 and not j['conferido_com_extrato']
    assert j['fechamento']['diferenca_com_tudo_aprovado'] == '-79.96'


def test_v3034_saldo_do_banco_e_opcional_e_pode_ser_apagado(client):
    """v3.0.34: saldo do banco opcional no modo só financeiro; informado e depois apagado, volta a 'sem dado' sem travar."""
    t, h = client
    assert _criar(t, h, saldo_final={'valor': '1.100,00', 'data': '2026-07-31'}).status_code == 200
    r = _criar(t, h, saldo_final={'valor': '', 'data': ''})
    assert r.status_code == 200
    c = r.json()['conferencia']
    assert c['status'] == 'sem_dado' and c['saldo_banco'] is None


def test_v3034_saldo_do_leitor_universal_em_texto_nao_derruba_o_modo_so_financeiro():
    """O leitor universal entrega saldo_anterior como texto; os outros leitores como {'valor': ...}. Os dois valem."""
    from financeiro_unico_v19 import _vs
    assert _vs('1000,00') == '1000,00' and _vs({'valor': '1000,00', 'data': '2026-01-01'}) == '1000,00' and _vs(None) is None
