"""v1.0.9 — motor contábil: contrapartida sugerida por movimento, aprovação humana e
exportação Domínio. Dados sintéticos (nomes e valores inventados)."""
import json

import pytest
from fastapi.testclient import TestClient

import classifier_v109 as C

PARAMS = {'client_mode': 'unica', 'client_account': '504', 'supplier_mode': 'unica',
          'supplier_account': '506', 'transit_account': '2237'}
CLIENTES = C.Partes([{'parte_nome': 'ALFA ALIMENTOS S/A', 'numero': '12010'}])
FORNECEDORES = C.Partes([{'parte_nome': 'BETO PRODUTOR RURAL', 'numero': '480'}])


def mov(v, d, data='2026-07-10'):
    return {'data': data, 'valor': v, 'descricao': d}


def run(movs, links=None, fin=None, **kw):
    return C.classificar(movs, '9', links or {}, fin or [], kw.pop('params', PARAMS), kw.pop('partes', []),
                         CLIENTES, FORNECEDORES, kw.pop('regras', []), kw.pop('outros', []),
                         {'name': 'EMPRESA TESTE LTDA', 'cnpj': '11222333000181'})


def test_entrada_de_cliente_vai_para_clientes_e_debita_banco():
    s = run([mov('1000,00', 'Ted Recebida 123')], {0: [0]},
            [{'pessoa': 'ALFA ALIMENTOS S/A', 'descricao': 'MERCADORIA REF NF 12010', 'documento': '12010'}])[0]
    assert s['layer'] == 'CLIENTE' and s['confidence'] == 'ALTA'      # nº da nota bate
    assert s['lines'] == [{'debit': '9', 'credit': '504', 'value': '1000', 'history': s['history']}]


def test_saida_para_fornecedor_pelo_nome_do_extrato_sem_financeiro():
    s = run([mov('-500,00', 'Pix Enviado BETO PRODUTOR RURAL')])[0]
    assert s['layer'] == 'FORNECEDOR' and s['confidence'] == 'MEDIA'
    assert s['lines'][0]['debit'] == '506' and s['lines'][0]['credit'] == '9'


def test_sentido_decide_papel_mesmo_nome_cliente_e_fornecedor():
    # ALFA é cliente: uma SAÍDA para ALFA não vira cliente (nem fornecedor, pois não está nas entradas)
    s = run([mov('-50,00', 'Pix Enviado ALFA ALIMENTOS S/A')])[0]
    assert s['layer'] == 'PENDENTE' and s['lines'] == []


def test_transferencia_confirmada_pelos_dois_bancos_e_alta():
    s = run([mov('-300,00', 'Pix Enviado conta 2')], outros=[('2026-07-10', 30000)])[0]
    assert s['layer'] == 'TRANSFERENCIA' and s['confidence'] == 'ALTA' and s['contra'] == '2237'


def test_historico_de_transferencia_sozinho_nao_vira_transitoria():
    s = run([mov('500,00', 'Pix Recebido 999')], {0: [0]}, [{'pessoa': 'TRANSFERENCIA ENTRE CONTAS', 'descricao': 'TRANSF. ENTRE CONTAS'}])[0]
    assert s['layer'] == 'PENDENTE' and s['contra'] == ''


def test_regra_casa_por_palavras_fora_de_ordem():
    regras = [{'id': 1, 'pattern': 'TARIFA PIX', 'sign': '-', 'account': '880'}]
    s = run([mov('-2,96', 'Tarifa Avulsa Envio Pix')], regras=regras)[0]
    assert s['layer'] == 'REGRA' and s['contra'] == '880'


def test_empresa_do_grupo_nao_usa_transitoria():
    partes = [{'role': 'grupo', 'name': 'EMPRESA TESTE TRANSPORTES LTDA', 'account_in': '1030', 'account_out': '1491'}]
    s = run([mov('-14000,00', 'Pix Enviado EMPRESA TESTE TRANSPORTE')], partes=partes)[0]
    assert s['layer'] == 'GRUPO' and s['contra'] == '1491'


def test_conta_analitica_da_excecao_e_modo_analitico_sem_cadastro():
    partes = [{'role': 'cliente', 'name': 'ALFA ALIMENTOS S/A', 'account_in': '7001', 'account_out': ''}]
    s = run([mov('10,00', 'Ted Recebida ALFA ALIMENTOS S/A')], partes=partes)[0]
    assert s['contra'] == '7001'
    p = dict(PARAMS, client_mode='analitica', client_account='')
    s = run([mov('10,00', 'Ted Recebida ALFA ALIMENTOS S/A')], params=p)[0]
    assert s['layer'] == 'CLIENTE' and s['status'] == 'PENDENTE' and 'cadastre' in s['reason']


def test_regra_por_historico_respeita_sentido():
    regras = [{'id': 1, 'pattern': 'TARIFA', 'sign': '-', 'account': '880', 'label': 'Tarifas'}]
    a, b = run([mov('-2,96', 'Tarifa Avulsa Envio Pix'), mov('2,96', 'Estorno Tarifa')], regras=regras)
    assert a['layer'] == 'REGRA' and a['contra'] == '880'
    assert b['layer'] == 'PENDENTE'


def test_nome_truncado_do_financeiro_reconhece_parte():
    assert C.mesmo_nome('INDUSTRIA DE ALIMENTOS GUA', 'INDUSTRIA DE ALIMENTOS GUARANI LTDA')
    assert not C.mesmo_nome('JOAO', 'JOAO SILVA COMERCIO')


# ------------------------------------------------------------------ rotas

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
    plan = ('Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;BANCO TESTE;Analítica\n'
            '12;1.1.2;CLIENTES;Sintética\n504;1.1.2.01.001;CLIENTES DIVERSOS;Analítica\n506;2.1.3.01.002;FORNECEDORES DIVERSOS;Analítica\n'
            '2237;1.2.2.02.002;TRANSFERENCIA ENTRE CONTAS;Analítica\n880;4.2.2.08.009;DESPESAS BANCARIAS;Analítica\n')
    assert t.post('/api/v3/company/a/plan/save', files={'file': ('plan.csv', plan.encode())}, data={'confirm_all': 'true'}, headers=h).status_code == 200
    from hub_api import _db
    from hub_setup import make_tables
    from hub_v08 import source_tables
    bank = [{'data': '2026-07-10', 'valor': '1000,00', 'descricao': 'Ted Recebida ALFA ALIMENTOS'},
            {'data': '2026-07-11', 'valor': '-2,96', 'descricao': 'Tarifa Avulsa Envio Pix'},
            {'data': '2026-07-12', 'valor': '-77,00', 'descricao': 'Pix Enviado DESCONHECIDO'}]
    fin = [{'data': '2026-07-10', 'valor': '1000,00', 'descricao': 'MERCADORIA', 'pessoa': 'ALFA ALIMENTOS S/A'}]
    with _db() as db:
        make_tables(db); source_tables(db)
        db.execute('INSERT INTO bank_accounts VALUES (?,?,?,?,?,?,?,?,?)', ('bk', 'a', 'BANCO', '033', '1', '123', '9', 'corrente', '2026-01-01'))
        db.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?)', ('up', 'a', 'bank', 'a' * 64, 'b.pdf', 1, '2026-07-31', json.dumps({'bank_id': 'bk', 'start': '2026-07-01', 'end': '2026-07-31'})))
        db.execute('INSERT INTO extractions VALUES (?,?,?)', ('up', 'a', json.dumps(bank)))
        db.execute('INSERT INTO v08_sources VALUES (?,?,?,?,?,?,?,?)', ('fn', 'a', 'finance', 'b' * 64, 'f.pdf', json.dumps({'bank_id': 'bk'}), json.dumps(fin), '2026-07-31'))
        db.execute('CREATE TABLE IF NOT EXISTS motor_fiscal_v109 (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, tipo TEXT NOT NULL, sha256 TEXT NOT NULL, filename TEXT NOT NULL, metadata_json TEXT NOT NULL, notes_json TEXT NOT NULL, imported_at TEXT NOT NULL, UNIQUE(company_id,tipo,sha256))')
        db.execute('INSERT INTO motor_fiscal_v109 VALUES (?,?,?,?,?,?,?,?)', ('fs', 'a', 'saidas', 'c' * 64, 's.pdf', '{}', json.dumps([{'parte_nome': 'ALFA ALIMENTOS S/A', 'numero': '1'}]), '2026-07-31'))
    return t, h


Q = 'bank_upload_id=up&finance_source_id=fn'


def test_conta_sintetica_e_csrf_recusados(client):
    t, h = client
    body = dict(PARAMS, client_account='12')
    assert t.post('/api/v11/company/a/motor/params', json=PARAMS).status_code == 403
    r = t.post('/api/v11/company/a/motor/params', json=body, headers=h)
    assert r.status_code == 422 and 'sintética' in r.json()['detail']


def test_fluxo_completo_sugere_aprova_e_exporta_somente_aprovados(client):
    t, h = client
    assert t.post('/api/v11/company/a/motor/params', json=PARAMS, headers=h).status_code == 200
    assert t.post('/api/v11/company/a/motor/rules', json={'pattern': 'TARIFA', 'sign': '-', 'account': '880'}, headers=h).status_code == 200
    L = t.get(f'/api/v11/company/a/motor/lancamentos?{Q}').json()
    lay = [x['layer'] for x in L['items']]
    assert lay == ['CLIENTE', 'REGRA', 'PENDENTE']
    assert all(x['decision']['status'] == 'PENDENTE' for x in L['items'])     # nada aprovado sozinho
    assert t.get(f'/api/v11/company/a/motor/export?{Q}', headers=h).status_code == 409   # sem aprovados, sem arquivo
    base = {'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR'}
    ok = dict(base, items=[{'bank_row': 0}, {'bank_row': 2, 'contra': '880'}])          # sem justificativa
    assert t.post('/api/v11/company/a/motor/decision', json=ok, headers=h).status_code == 200
    r = t.get(f'/api/v11/company/a/motor/export?{Q}', headers=h)
    assert r.status_code == 422 and 'código da empresa' in r.json()['detail']       # sem código Domínio, sem arquivo
    assert t.post('/api/v11/company/a/motor/export-settings', json={'dominio_company_code': '546'}, headers=h).status_code == 200
    raw = t.get(f'/api/v11/company/a/motor/export?{Q}&repetir=1', headers=h).content
    assert raw[:2] == b'01'                                                   # sem BOM, como o modelo validado
    linhas = raw.decode('ascii').split('\r\n')
    assert linhas[-1] == '' and all(linhas[:-1])
    linhas = linhas[:-1]
    assert linhas[0] == '01' + '0000546' + '11222333000181' + '10/07/2026' + '12/07/2026' + 'N0500000117'
    assert [l[:2] for l in linhas] == ['01', '02', '03', '02', '03']
    assert [len(l) for l in linhas] == [54, 150, 664, 150, 664]
    assert linhas[1][:20] == '020000001X10/07/2026' and linhas[1][20:27] == 'GERENTE'
    assert linhas[2][:38] == '03' + '0000002' + '0000009' + '0000504' + '000000000100000'
    assert linhas[3][:9] == '020000003'                                       # numeração contínua 1,2 · 3,4
    assert linhas[4][:38] == '03' + '0000004' + '0000880' + '0000009' + '000000000007700'
    assert linhas[2][557:564] == '0000000' and linhas[2][564:] == ' ' * 100
    assert 'TARIFA' not in raw.decode('ascii')                              # sugestão não aprovada fica fora
    csv = t.get(f'/api/v11/company/a/motor/export?{Q}&formato=csv', headers=h).text
    assert 'CLIENTES DIVERSOS' in csv and csv.count('\n') == 3
    from hub_api import _db
    with _db() as db:
        assert db.execute("SELECT count(*) FROM motor_audit_v109 WHERE action<>'EXPORTADO_DOMINIO'").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM motor_audit_v109 WHERE action='EXPORTADO_DOMINIO'").fetchone()[0] == 1


def test_conta_inexistente_na_aprovacao_recusada(client):
    t, h = client
    t.post('/api/v11/company/a/motor/params', json=PARAMS, headers=h)
    r = t.post('/api/v11/company/a/motor/decision', json={'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR',
               'items': [{'bank_row': 2, 'contra': '99999'}], 'rationale': 'Conta escolhida pelo operador.'}, headers=h)
    assert r.status_code == 422 and 'não existe' in r.json()['detail']


def test_editar_conta_bancaria_e_exclusao_protegida(client):
    t, h = client
    # corrige número digitado errado; só nome e conta no plano são obrigatórios
    r = t.post('/api/v11/company/a/motor/banks/bk', json={'name': 'BANCO', 'compe': '', 'branch': '', 'account_number': '', 'dominio_code': '9'}, headers=h)
    assert r.status_code == 200, r.text
    assert t.post('/api/v11/company/a/motor/banks/bk', json={'name': '', 'dominio_code': '9'}, headers=h).status_code == 422
    assert t.post('/api/v11/company/a/motor/banks/bk', json={'name': 'BANCO', 'dominio_code': '12'}, headers=h).status_code == 422  # sintética
    assert t.post('/api/v11/company/a/motor/banks/bk', json={'name': 'BANCO', 'dominio_code': '9'}).status_code == 403            # sem CSRF
    banks = t.get('/api/v3/company/a').json()['banks']
    assert banks[0]['account_number'] == '' and banks[0]['dominio_code'] == '9'
    # conta com extrato importado não pode ser excluída
    r = t.delete('/api/v11/company/a/motor/banks/bk', headers=h)
    assert r.status_code == 409 and 'importado' in r.json()['detail']
    assert t.post('/api/v3/company/a/banks', json={'name': 'OUTRO BANCO', 'compe': '001', 'dominio_code': '9'}, headers=h).status_code == 200
    novo = [b for b in t.get('/api/v3/company/a').json()['banks'] if b['id'] != 'bk'][0]['id']
    assert t.delete(f'/api/v11/company/a/motor/banks/{novo}', headers=h).status_code == 200


def test_lancamentos_aparecem_sem_contrapartidas_e_parametros_opcionais(client):
    t, h = client
    L = t.get(f'/api/v11/company/a/motor/lancamentos?{Q}').json()
    assert len(L['items']) == 3 and L['params_ok'] is False
    cli = L['items'][0]
    assert cli['layer'] == 'CLIENTE' and cli['contra'] == '' and cli['status'] == 'PENDENTE'
    # só a transitória vazia (um banco só) é aceita
    assert t.post('/api/v11/company/a/motor/params', json={'client_mode': 'unica', 'client_account': '504',
                  'supplier_mode': 'unica', 'supplier_account': '', 'transit_account': ''}, headers=h).status_code == 200
    L = t.get(f'/api/v11/company/a/motor/lancamentos?{Q}').json()
    assert L['params_ok'] is True and L['items'][0]['contra'] == '504'


def test_incluir_conta_criada_na_dominio_e_aprovar(client):
    t, h = client
    base = {'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR', 'items': [{'bank_row': 2, 'contra': '4321'}]}
    assert t.post('/api/v11/company/a/motor/decision', json=base, headers=h).status_code == 422
    assert t.post('/api/v11/company/a/motor/plan/accounts', json={'code': '4321', 'description': 'X'}).status_code == 403
    assert t.post('/api/v11/company/a/motor/plan/accounts', json={'code': '504', 'description': 'X'}, headers=h).status_code == 409
    assert t.post('/api/v11/company/a/motor/plan/accounts', json={'code': '12', 'description': 'X'}, headers=h).status_code == 409
    r = t.post('/api/v11/company/a/motor/plan/accounts', json={'code': '4321', 'class_code': '4.2.2.08.050',
               'description': 'PIX DIVERSOS'}, headers=h)
    assert r.status_code == 200, r.text
    assert t.post('/api/v11/company/a/motor/decision', json=base, headers=h).status_code == 200
    accs = t.get('/api/v3/company/a/plan/search?q=4321').json()['accounts']
    assert any(a['code'] == '4321' for a in accs)
    # desaprovar devolve o movimento para a sugestão do motor e tira do arquivo
    reab = dict(base, action='REABRIR', items=[{'bank_row': 2}])
    assert t.post('/api/v11/company/a/motor/decision', json=reab, headers=h).status_code == 200
    L = t.get(f'/api/v11/company/a/motor/lancamentos?{Q}').json()
    assert L['items'][2]['decision']['status'] == 'PENDENTE' and L['approved'] == 0


def test_layout_txt_validacoes():
    import export_dominio_txt as X
    ok = [{'date': '2026-07-10', 'debit': '546', 'credit': '909', 'value': '9472.62', 'history': 'H' * 600}]
    body, info = X.gerar('546', '11.222.333/0001-81', '2026-07-01', '2026-07-31', ok, {'546', '909'})
    l = body.decode('ascii').split('\r\n')
    assert X.gerar('546', '11222333000181', '2026-07-01', '2026-07-31', ok, {'546', '909'}, bom=True)[0][:3] == b'\xef\xbb\xbf'
    h = X.gerar('546', '11222333000181', '2026-07-01', '2026-07-31', [dict(ok[0], history='Adto nº 12 – Pagto Açúcar')], {'546', '909'})[0]
    assert h.decode('ascii').split('\r\n')[2][45:70] == 'ADTO N. 12 - PAGTO ACUCAR'
    assert l[2][9:38] == '0000546' + '0000909' + '000000000947262' and len(l[2]) == 664   # exemplos do leiaute
    assert l[2][38:45] == ' ' * 7 and l[2][45:557] == 'H' * 512                          # histórico truncado em 512
    b2, _ = X.gerar('1', '11222333000181', '2026-07-01', '2026-07-31', ok * 2, {'546', '909'}, sequencia='pareada')
    assert [x[2:9] for x in b2.decode().split('\r\n')[1:5]] == ['0000001', '0000001', '0000002', '0000002']
    ruins = [
        ([dict(ok[0], date='2026-08-01')], 'fora do período'),
        ([dict(ok[0], credit='777')], 'não existe'),
        ([dict(ok[0], value='0')], 'positivo'),
        ([dict(ok[0], value='99999999999999')], 'não cabe'),
        ([dict(ok[0], credit='546')], 'mesma conta'),
    ]
    for lancs, msg in ruins:
        with pytest.raises(ValueError, match=msg):
            X.gerar('546', '11222333000181', '2026-07-01', '2026-07-31', lancs, {'546', '909'})
    with pytest.raises(ValueError, match='7 dígitos'):
        X.gerar('12345678', '11222333000181', '2026-07-01', '2026-07-31', ok, {'546', '909'})


def test_reproduz_o_txt_validado_no_dominio():
    """Opcional (arquivo de cliente, nunca versionado): DMF_TEST_DOCUMENTS/modelo_dominio.txt.
    Lê o TXT que a Domínio aceitou, gera de novo a partir dos próprios lançamentos e compara."""
    import os
    from pathlib import Path
    import export_dominio_txt as X
    p = Path(os.environ.get('DMF_TEST_DOCUMENTS', '/nonexistent')) / 'modelo_dominio.txt'
    if not p.exists():
        pytest.skip('defina DMF_TEST_DOCUMENTS com modelo_dominio.txt')
    raw = p.read_bytes(); L = [l for l in raw.decode('utf-8-sig').split('\r\n') if l]
    iso = lambda d: f'{d[6:]}-{d[3:5]}-{d[:2]}'
    lancs = [{'date': iso(a[10:20]), 'debit': str(int(b[9:16])), 'credit': str(int(b[16:23])),
              'value': f'{int(b[23:38]) // 100}.{int(b[23:38]) % 100:02d}', 'history': b[45:557].rstrip()}
             for a, b in zip(L[1::2], L[2::2])]
    contas = {x[k] for x in lancs for k in ('debit', 'credit')}
    h = L[0]
    out, _ = X.gerar(h[2:9], h[9:23], iso(h[23:33]), iso(h[33:43]), lancs, contas)
    mine = out.decode('ascii').split('\r\n')[:-1]
    assert len(mine) == len(L)
    iguais = sum(1 for a, b in zip(mine, L) if a == b)
    assert all(a == b or b != X.limpar(b) for a, b in zip(mine, L))     # só difere onde o modelo tinha acento/símbolo
    assert iguais / len(L) > 0.99


def test_planilha_de_pendencias_ida_e_volta_do_cliente(client):
    import io
    from openpyxl import load_workbook
    t, h = client
    t.post('/api/v11/company/a/motor/params', json=PARAMS, headers=h)       # cliente 504 -> sobram tarifa e PIX desconhecido
    r = t.get(f'/api/v11/company/a/motor/pendencias.xlsx?{Q}')
    assert r.status_code == 200 and r.headers['x-dmf-linhas'] == '2'
    wb = load_workbook(io.BytesIO(r.content))
    ws = wb['Lançamentos']
    assert wb['_dmf'].sheet_state == 'hidden' and ws.protection.sheet
    linhas = [row for row in ws.iter_rows(min_row=11, values_only=True) if row[0] is not None]
    assert [x[0] for x in linhas] == [1, 2] and linhas[1][5] == 77.0       # saída de 77,00
    assert ws['H11'].protection.locked is False and ws['C11'].protection.locked is True
    ws['G12'] = 'Despesa da empresa'; ws['H12'] = 'Conserto do caminhão'; ws['I12'] = '553'
    ws['H11'] = 'Tarifa'
    ws['F11'] = 999                                                            # linha adulterada: valor não confere
    buf = io.BytesIO(); wb.save(buf)
    r = t.post('/api/v11/company/a/motor/pendencias/import', files={'file': ('p.xlsx', buf.getvalue())}, headers=h)
    assert r.status_code == 200 and r.json() == {'saved': 1, 'rejected': 1, 'bank_upload_id': 'up'}
    L = t.get(f'/api/v11/company/a/motor/lancamentos?{Q}').json()['items']
    assert L[2]['client_note']['descricao'] == 'Conserto do caminhão'
    assert L[2]['history'].startswith('Conserto do caminhão - DOC 553 - ')
    assert 'client_note' not in L[1]
    # a descrição do cliente vai para o histórico do lançamento aprovado
    t.post('/api/v11/company/a/motor/decision', json={'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR',
           'items': [{'bank_row': 2, 'contra': '880'}]}, headers=h)
    t.post('/api/v11/company/a/motor/export-settings', json={'dominio_company_code': '1'}, headers=h)
    assert 'CONSERTO DO CAMINHAO - DOC 553' in t.get(f'/api/v11/company/a/motor/export?{Q}', headers=h).text
    # planilha de outro tipo é recusada
    assert t.post('/api/v11/company/a/motor/pendencias/import', files={'file': ('x.xlsx', b'nada')}, headers=h).status_code == 422


def test_par_rejeitado_no_confronto_nao_orienta_a_contrapartida(client):
    t, h = client
    L = t.get(f'/api/v11/company/a/motor/lancamentos?{Q}').json()['items']
    assert L[0]['finance_rows'] == [0]                                  # par extrato × financeiro do mesmo dia e valor
    from hub_api import _db
    from hub_review_v107 import _schema
    with _db() as db:
        _schema(db)
        db.execute('INSERT INTO review_decisions_v107 VALUES (?,?,?,?,?,?,?,?,?)', ('a', 'up', 'fn', 0, 0, 'REJEITADO', 'não é este título', '2026-08-01', 'OPERADOR'))
    L = t.get(f'/api/v11/company/a/motor/lancamentos?{Q}').json()['items']
    assert L[0]['finance_rows'] == [] and L[0]['decision']['status'] == 'PENDENTE'   # segue exigindo aprovação


def test_financeiro_csv_guarda_o_vinculo_com_a_conta(client):
    t, h = client
    csv = 'Data pagamento;Documento;Historico;Valor pago\n10/07/2026;123;ALFA ALIMENTOS;1000,00\n'.encode()
    base = {'confirm_company': 'true', 'bank_id': 'bk'}
    r = t.post('/api/v4/company/a/sources/finance', files={'file': ('fin.csv', csv)}, data=base, headers=h)
    assert r.status_code == 409 and 'Confirme o vínculo' in r.json()['detail']
    r = t.post('/api/v4/company/a/sources/finance', files={'file': ('fin.csv', csv)}, data={**base, 'bank_id': 'nao-existe', 'confirm_bank_link': 'true'}, headers=h)
    assert r.status_code == 404
    r = t.post('/api/v4/company/a/sources/finance', files={'file': ('fin.csv', csv)}, data={**base, 'confirm_bank_link': 'true'}, headers=h)
    assert r.status_code == 200 and r.json()['metadata']['bank_id'] == 'bk'
    fin = t.get('/api/v9/company/a/imports').json()['sources']['finance']
    assert any(x['bank_id'] == 'bk' and x['filename'] == 'fin.csv' for x in fin)   # aparece no confronto da conta


# ------------------------------------------------------------------ v1.9: memória das aprovações

def test_chave_da_memoria_ignora_numeros_e_respeita_sentido():
    assert C.chave_memoria('Pix Enviado RUDI GERTZ 12345', False) == C.chave_memoria('PIX ENVIADO RUDI GERTZ', False) == '-RUDI GERTZ'
    assert C.chave_memoria('Pix Recebido RUDI GERTZ', True) == '+RUDI GERTZ'
    assert C.chave_memoria('PIX 123', False) == ''                       # sem nome, sem memória


def test_memoria_sugere_depois_da_regra_e_nunca_aprova():
    mem = {C.chave_memoria('Pix Enviado DESCONHECIDO', False): {'conta': '880', 'vezes': 3, 'ultima': '12/06/2026'}}
    out = C.classificar([mov('-77,00', 'Pix Enviado DESCONHECIDO 991'), mov('77,00', 'Pix Recebido DESCONHECIDO')], '9', {}, [], PARAMS, [],
                        CLIENTES, FORNECEDORES, [], [], None, mem)
    assert out[0]['layer'] == 'MEMORIA' and out[0]['contra'] == '880' and out[0]['confidence'] == 'MEDIA'
    assert '3 vezes' in out[0]['reason'] and out[0]['status'] == 'SUGERIDO'
    assert out[1]['layer'] == 'PENDENTE'                                   # outro sentido não herda
    # regra explícita vence a memória
    r = C.classificar([mov('-77,00', 'Pix Enviado DESCONHECIDO')], '9', {}, [], PARAMS, [], CLIENTES, FORNECEDORES,
                      [{'id': 'r', 'pattern': 'DESCONHECIDO', 'sign': '-', 'account': '506'}], [], None, mem)
    assert r[0]['layer'] == 'REGRA'


def test_memoria_aprende_com_outro_extrato_e_cala_quando_ambigua(client):
    t, h = client
    t.post('/api/v11/company/a/motor/params', json=PARAMS, headers=h)
    base = {'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR'}
    assert t.post('/api/v11/company/a/motor/decision', json=dict(base, items=[{'bank_row': 1, 'contra': '880'}, {'bank_row': 2, 'contra': '880'}]), headers=h).status_code == 200
    from hub_api import _db
    import hub_motor_v109 as M
    with _db() as db:
        mem = M.memoria(db, 'a', 'outro')
        assert mem['-TARIFA AVULSA ENVIO PIX']['conta'] == '880' and mem['-TARIFA AVULSA ENVIO PIX']['ultima'] == '11/07/2026'
        assert M.memoria(db, 'a', 'up') == {}                                # o próprio extrato não ensina a si mesmo
        # mesma chave aprovada com outra conta em outro extrato: ambígua, fica de fora
        bank2 = [{'data': '2026-08-11', 'valor': '-2,96', 'descricao': 'Tarifa Avulsa Envio Pix'}]
        db.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?)', ('up2', 'a', 'bank', 'd' * 64, 'b2.pdf', 1, '2026-08-31', json.dumps({'bank_id': 'bk'})))
        db.execute('INSERT INTO extractions VALUES (?,?,?)', ('up2', 'a', json.dumps(bank2)))
        db.execute('INSERT INTO motor_decisions_v109 VALUES (?,?,?,?,?,?,?)', ('a', 'up2', 0, 'APROVADO', json.dumps([{'debit': '506', 'credit': '9', 'value': '2.96'}]), 'x', '2026-09-01'))
        assert '-TARIFA AVULSA ENVIO PIX' not in M.memoria(db, 'a', 'nenhum')
        assert '-DESCONHECIDO' in M.memoria(db, 'a', 'nenhum')


def test_usuario_da_dominio_no_arquivo(client):
    """v3.0.1: o usuário gravado no registro 02 pode ser o padrão (GERENTE) ou o de quem importa, para auditoria."""
    t, h = client
    t.post('/api/v11/company/a/motor/params', json=PARAMS, headers=h)
    t.post('/api/v11/company/a/motor/decision', json={'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR',
                                                      'items': [{'bank_row': 0}]}, headers=h)
    t.post('/api/v11/company/a/motor/export-settings', json={'dominio_company_code': '546'}, headers=h)
    padrao = t.get(f'/api/v11/company/a/motor/export?{Q}', headers=h).content.decode('ascii').split('\r\n')[1]
    assert padrao[20:50] == 'GERENTE'.ljust(30) and len(padrao) == 150
    r = t.get(f'/api/v11/company/a/motor/export?{Q}&usuario=adriana.souza&repetir=1', headers=h)
    l02 = r.content.decode('ascii').split('\r\n')[1]
    assert r.headers['x-dmf-usuario-dominio'] == 'ADRIANA.SOUZA'
    assert l02[20:50] == 'ADRIANA.SOUZA'.ljust(30) and len(l02) == 150 and l02[:20] == padrao[:20]
    assert t.get(f'/api/v11/company/a/motor/export?{Q}&usuario=' + 'X' * 31 + '&repetir=1', headers=h).status_code == 422
    assert t.get(f'/api/v11/company/a/motor/export?{Q}&usuario=a%3Bb&repetir=1', headers=h).status_code == 422
    # cada pessoa guarda o próprio usuário da Domínio
    assert t.get('/api/v11/meu-usuario-dominio').json() == {'usuario': ''}
    assert t.post('/api/v11/meu-usuario-dominio', json={'usuario': 'adriana'}, headers=h).json() == {'usuario': 'ADRIANA'}
    assert t.get('/api/v11/meu-usuario-dominio').json() == {'usuario': 'ADRIANA'}
    assert t.post('/api/v11/meu-usuario-dominio', json={'usuario': 'adriana'}).status_code in (401, 403)   # sem CSRF
    from hub_api import _db
    with _db() as db:
        usados = [r[0] for r in db.execute("SELECT rationale FROM motor_audit_v109 WHERE action='EXPORTADO_DOMINIO' ORDER BY reviewed_at")]
    assert usados == ['Arquivo do sistema contábil com usuário GERENTE', 'Arquivo do sistema contábil com usuário ADRIANA.SOUZA']


def test_exportar_duas_vezes_nao_duplica(client):
    """v3.0.49: o mesmo lançamento não vai duas vezes para a Domínio, a menos que se peça 'gerar de novo'."""
    t, h = client
    t.post('/api/v11/company/a/motor/params', json=PARAMS, headers=h)
    t.post('/api/v11/company/a/motor/decision', json={'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR',
                                                      'items': [{'bank_row': 0}]}, headers=h)
    t.post('/api/v11/company/a/motor/export-settings', json={'dominio_company_code': '546'}, headers=h)
    assert t.get(f'/api/v11/company/a/motor/export?{Q}', headers=h).status_code == 200
    r = t.get(f'/api/v11/company/a/motor/export?{Q}', headers=h)
    assert r.status_code == 409 and 'já foram' in r.json()['detail']
    assert t.get(f'/api/v11/company/a/motor/export?{Q}&repetir=1', headers=h).status_code == 200
