"""v3.0.196 — visões da empresa: outro conjunto de dados da mesma empresa, lado a lado, sem apagar o que já existe."""
import pytest
from fastapi.testclient import TestClient

CID = 'company_11222333000181'


@pytest.fixture(scope='module')
def amb(tmp_path_factory):
    import hub_api, hub_setup, server
    d = tmp_path_factory.mktemp('visoes') / 'data'
    d.mkdir()
    antes = (hub_api.STORE, hub_api.DB, hub_setup.STORE)
    hub_api.STORE, hub_api.DB, hub_setup.STORE = d, d / 'arquivos.db', d
    server._SESSIONS.clear()
    c = TestClient(server.app, base_url='http://127.0.0.1', raise_server_exceptions=False)
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    assert c.post('/api/v4/company/upsert', json={'company_id': CID, 'cnpj': '11.222.333/0001-81', 'name': 'EMPRESA DAS VISOES LTDA',
                                                  'tax_regime': 'Lucro Real', 'dominio_company_code': '546'}, headers=h).status_code == 200
    with hub_api._db() as db:   # plano de contas e um arquivo já importado na visão principal
        db.execute("INSERT INTO plan_versions VALUES ('pv1',?,'h1','plano.txt','2026-01-01',2,'empresa')", (CID,))
        db.execute("INSERT INTO plan_accounts VALUES ('pv1',?,'504','1.1.1.02.01.001','BANCO',1)", (CID,))
        db.execute("INSERT INTO plan_accounts VALUES ('pv1',?,'17','1.1.2.03.06.003','ADIANTAMENTO',1)", (CID,))
        db.execute("INSERT INTO uploads VALUES ('u1',?,'razao','sha','razao.pdf',10,'2026-11-01','{}')", (CID,))
        import demonstrativos_v1 as DM
        DM._schema(db)
        db.execute("INSERT INTO dre_map_v1 VALUES (?,'17','ativo','2026-11-01')", (CID,))
    yield c, h, hub_api
    server._SESSIONS.clear()
    hub_api.STORE, hub_api.DB, hub_setup.STORE = antes


def test_empresa_sem_visao_fica_como_estava(amb):
    c, h, _ = amb
    r = c.get(f'/api/v3196/company/{CID}/visoes').json()
    assert r['base'] == CID and [v['nome'] for v in r['visoes']] == ['Principal']
    assert c.get('/api/v3196/visoes').json() == {'visoes': {}, 'principais': {}}


def test_criar_exige_csrf_e_nome(amb):
    c, h, _ = amb
    assert c.post(f'/api/v3196/company/{CID}/visoes', json={'nome': 'Sistema do cliente'}).status_code in (401, 403)
    assert c.post(f'/api/v3196/company/{CID}/visoes', json={'nome': 'x'}, headers=h).status_code == 422
    assert c.post(f'/api/v3196/company/{CID}/visoes', content=b'nao e json', headers=h).status_code == 422
    assert c.post('/api/v3196/company/nao_existe/visoes', json={'nome': 'Qualquer'}, headers=h).status_code == 404


def test_visao_nova_nasce_vazia_com_plano_e_nao_mexe_na_principal(amb):
    c, h, hub_api = amb
    r = c.post(f'/api/v3196/company/{CID}/visoes', json={'nome': '  Sistema do   cliente '}, headers=h)
    assert r.status_code == 200, r.text
    novo = r.json()['id']
    assert novo == CID + '_v2' and r.json()['nome'] == 'Sistema do cliente'
    with hub_api._db() as db:
        assert db.execute('SELECT cnpj,name FROM companies WHERE company_id=?', (novo,)).fetchone() == ('11222333000181', 'EMPRESA DAS VISOES LTDA')
        assert db.execute('SELECT tax_regime,dominio_company_code FROM v08_company_meta WHERE company_id=?', (novo,)).fetchone() == ('Lucro Real', '546')
        assert db.execute('SELECT COUNT(*) FROM plan_accounts WHERE company_id=?', (novo,)).fetchone()[0] == 2
        assert db.execute('SELECT COUNT(*) FROM uploads WHERE company_id=?', (novo,)).fetchone()[0] == 0          # nasce sem movimento
        assert db.execute('SELECT line FROM dre_map_v1 WHERE company_id=?', (novo,)).fetchall() == [('ativo',)]   # mesma configuração da DRE
        assert db.execute('SELECT COUNT(*) FROM uploads WHERE company_id=?', (CID,)).fetchone()[0] == 1           # principal intacta
        assert db.execute('SELECT COUNT(*) FROM plan_accounts WHERE company_id=?', (CID,)).fetchone()[0] == 2
    # as duas enxergam a mesma família, de qualquer lado
    for cid in (CID, novo):
        f = c.get(f'/api/v3196/company/{cid}/visoes').json()
        assert f['base'] == CID and [(v['id'], v['nome'], v['principal']) for v in f['visoes']] == [(CID, 'Principal', True), (novo, 'Sistema do cliente', False)]
    m = c.get('/api/v3196/visoes').json()
    assert m['visoes'] == {novo: {'base': CID, 'nome': 'Sistema do cliente'}} and m['principais'] == {CID: 'Principal'}
    # a lista de empresas mostra os dois cadastros e a visão tem o plano
    emp = {e['id']: e for e in c.get('/api/v13/companies').json()['companies']}
    assert emp[novo]['plan_count'] == 2 and emp[novo]['tax_regime'] == 'Lucro Real'


def test_nome_repetido_e_renomear(amb):
    c, h, _ = amb
    novo = CID + '_v2'
    assert c.post(f'/api/v3196/company/{CID}/visoes', json={'nome': 'sistema do CLIENTE'}, headers=h).status_code == 409
    assert c.post(f'/api/v3196/company/{novo}/visoes', json={'nome': 'Principal'}, headers=h).status_code == 409
    assert c.post(f'/api/v3196/company/{CID}/visao/nome', json={'nome': 'Consolidado'}, headers=h).status_code == 200
    assert c.post(f'/api/v3196/company/{novo}/visao/nome', json={'nome': 'Consolidado'}, headers=h).status_code == 409
    assert c.post(f'/api/v3196/company/{novo}/visao/nome', json={'nome': 'Só o sistema'}, headers=h).status_code == 200
    # visão criada a partir de outra visão continua ligada à principal
    r = c.post(f'/api/v3196/company/{novo}/visoes', json={'nome': 'Terceira'}, headers=h).json()
    assert r['id'] == CID + '_v3' and r['base'] == CID
    assert [v['nome'] for v in c.get(f'/api/v3196/company/{CID}/visoes').json()['visoes']] == ['Consolidado', 'Só o sistema', 'Terceira']


def test_excluir_a_visao_nao_toca_na_principal(amb):
    c, h, hub_api = amb
    alvo = CID + '_v3'
    r = c.post(f'/api/v13/company/{alvo}/excluir', json={'confirmacao': 'EMPRESA DAS VISOES LTDA'}, headers=h)
    assert r.status_code == 200, r.text
    assert [v['id'] for v in c.get(f'/api/v3196/company/{CID}/visoes').json()['visoes']] == [CID, CID + '_v2']
    with hub_api._db() as db:
        assert db.execute('SELECT COUNT(*) FROM uploads WHERE company_id=?', (CID,)).fetchone()[0] == 1
        assert db.execute('SELECT COUNT(*) FROM plan_accounts WHERE company_id=?', (CID,)).fetchone()[0] == 2


def test_telas_carregam_o_seletor():
    import pathlib
    raiz = pathlib.Path(__file__).resolve().parent.parent
    assert '/assets/visoes.js' in (raiz / 'assets' / 'nav.js').read_text(encoding='utf-8')
    assert '/assets/visoes.js' in (raiz / 'empresas.html').read_text(encoding='utf-8')
    js = (raiz / 'assets' / 'visoes.js').read_text(encoding='utf-8')
    assert 'window.confirm' not in js and 'prompt(' not in js      # v3.0.193: sem diálogos do navegador


def test_v3197_centros_de_custo_e_bancos_vao_para_a_visao_e_trazer_cadastros_depois(amb):
    c, h, hub_api = amb
    import notas_mv_v353 as NM
    with hub_api._db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS notas_setores_v359 (company_id TEXT, code TEXT, nome TEXT, em TEXT, PRIMARY KEY(company_id, code))')
        db.execute("INSERT INTO notas_setores_v359 VALUES (?,'10','LIMPEZA','2026-11-01')", (CID,))
        import hub_setup
        hub_setup.make_tables(db)
        db.execute("INSERT INTO bank_accounts VALUES ('b1',?,'ITAU','341','0001','99483','504','corrente','2026-11-01')", (CID,))
    r = c.post(f'/api/v3196/company/{CID}/visoes', json={'nome': 'Com centros'}, headers=h).json()
    nova = r['id']
    with hub_api._db() as db:
        assert db.execute('SELECT code,nome FROM notas_setores_v359 WHERE company_id=?', (nova,)).fetchall() == [('10', 'LIMPEZA')]
        assert db.execute('SELECT id,account_number FROM bank_accounts WHERE company_id=?', (nova,)).fetchall() == [('b1' + nova[len(CID):], '99483')]
        # cadastro que chegou na principal depois da visão criada
        db.execute("INSERT INTO notas_setores_v359 VALUES (?,'11','FARMACIA','2026-11-02')", (CID,))
    assert c.post(f'/api/v3196/company/{CID}/visao/cadastros', json={}, headers=h).status_code == 422          # a principal não traz de si mesma
    assert c.post(f'/api/v3196/company/{nova}/visao/cadastros', json={}).status_code in (401, 403)             # exige CSRF
    r = c.post(f'/api/v3196/company/{nova}/visao/cadastros', json={}, headers=h)
    assert r.status_code == 200 and r.json()['acrescentados'] == {'notas_setores_v359': 1}
    assert c.post(f'/api/v3196/company/{nova}/visao/cadastros', json={}, headers=h).json()['acrescentados'] == {}   # repetir não duplica
    with hub_api._db() as db:
        assert db.execute('SELECT COUNT(*) FROM uploads WHERE company_id=?', (nova,)).fetchone()[0] == 0


def test_v3197_pasta_de_entrada_importa_na_principal(amb):
    _, _, hub_api = amb
    import entrada_v3143 as E
    with hub_api._db() as db:
        assert E.empresa_do_cnpj(db, '11222333000181') == (CID, '')


def test_v3198_produtos_da_nota_numa_visao_vem_da_principal(amb):
    c, h, hub_api = amb
    import json as J
    nota = {'numero': '8733', 'fornecedor': 'MATRIZ DO MATERIAL COMERCIO VAREJISTA', 'emissao': '2026-10-15', 'total': '681.50', 'modelo': 'NF-e',
            'itens': [{'n': 1, 'produto': 'CAVADEIRA ARTICULADA', 'ncm': '82011000', 'quantidade': '1', 'unidade': 'UN', 'unitario': '81.50', 'valor': '81.50'}]}
    with hub_api._db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS notas_xml_v356 (company_id TEXT, chave TEXT, modelo TEXT, emissao TEXT, fornecedor_cod TEXT, '
                   'dados TEXT, arquivo TEXT, em TEXT, PRIMARY KEY(company_id, chave))')   # mesmo esquema de provisao_xml_v356
        db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, 'k8733', 'NF-e', '2026-10-15', '1', J.dumps(nota), 'x.xml', '2026-11-01'))
    hist = 'VALOR REF. NF 8733 - MATRIZ DO MATERIAL COMERCIO VAREJISTA DE MATERIAL DE CONSTRU'
    vis = CID + '_v2'
    r = c.get(f'/api/v22/company/{vis}/controladoria/nota-do-lancamento', params={'historico': hist})
    assert r.status_code == 200, r.text
    assert r.json()['achada'] and r.json()['da_principal'] and r.json()['itens'][0]['produto'] == 'CAVADEIRA ARTICULADA'
    p = c.get(f'/api/v22/company/{CID}/controladoria/nota-do-lancamento', params={'historico': hist}).json()
    assert p['achada'] and 'da_principal' not in p
