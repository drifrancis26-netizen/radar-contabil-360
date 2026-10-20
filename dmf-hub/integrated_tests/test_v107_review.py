"""New review workflow, fast classification and append-only audit; never postings."""
import hashlib,json
import pytest
from fastapi.testclient import TestClient

@pytest.fixture
def client(tmp_path,monkeypatch):
    import hub_api,hub_setup
    monkeypatch.setattr(hub_api,'STORE',tmp_path/'data')
    monkeypatch.setattr(hub_api,'DB',tmp_path/'data'/'arquivos.db')
    monkeypatch.setattr(hub_setup,'STORE',hub_api.STORE)
    from server import app
    t=TestClient(app,base_url='http://127.0.0.1:8501')
    headers={'x-dmf-csrf':t.get('/api/bootstrap').json()['csrf']}
    for cid in ('a','b'):
        assert t.post('/api/v3/company',json={'company_id':cid,'cnpj':'96701123000129','name':'GRAOS DA TERRA LTDA'},headers=headers).status_code==200
        plan='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;SANTANDER;Analítica\n'
        assert t.post(f'/api/v3/company/{cid}/plan/save',files={'file':('plan.csv',plan.encode())},data={'confirm_all':'true'},headers=headers).status_code==200
    from hub_api import _db
    from hub_setup import make_tables
    from hub_v08 import source_tables
    bank=[{'data':'2026-07-10','valor':'-100,00','descricao':'PIX FORNECEDOR'},
          {'data':'2026-07-10','valor':'-200,00','descricao':'TRANSF ENTRE CONTAS'},
          {'data':'2026-07-10','valor':'-300,00','descricao':'PIX IGUAL'},
          {'data':'2026-07-11','valor':'-450,00','descricao':'PIX BANCO PENDENTE'}]
    fin=[{'data':'2026-07-10','valor':'-100,00','descricao':'PAGAMENTO A'},
         {'data':'2026-07-10','valor':'-200,00','descricao':'TRANSF. ENTRE CONTAS'},
         {'data':'2026-07-10','valor':'-300,00','descricao':'TITULO X'},
         {'data':'2026-07-10','valor':'-300,00','descricao':'TITULO Y'},
         {'data':'2026-07-11','valor':'-500,00','descricao':'TITULO SEM BANCO'}]
    with _db() as db:
        make_tables(db);source_tables(db)
        for cid in ('a','b'):
            db.execute('INSERT INTO bank_accounts VALUES (?,?,?,?,?,?,?,?,?)',('bank_'+cid,cid,'SANTANDER','033','1234','130024260','9','corrente','2026-01-01'))
            db.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?)',('upload_'+cid,cid,'bank','a'*64,'banco.pdf',1000,'2026-07-31',json.dumps({'bank_id':'bank_'+cid,'start':'2026-07-01','end':'2026-07-31'})))
            db.execute('INSERT INTO extractions VALUES (?,?,?)',('upload_'+cid,cid,json.dumps(bank)))
            db.execute('INSERT INTO v08_sources VALUES (?,?,?,?,?,?,?,?)',('fin_'+cid,cid,'finance','b'*64,'fin.pdf',json.dumps({'bank_id':'bank_'+cid,'start':'2026-07-01','end':'2026-07-31'}),json.dumps(fin),'2026-07-31'))
    return t,headers

def _get(c,cid='a'):
    return c.get(f'/api/v10/company/{cid}/review?bank_upload_id=upload_{cid}&finance_source_id=fin_{cid}')

def test_strong_review_transfer_ambiguous_no_autosave(client):
    t,h=client;r=_get(t);assert r.status_code==200,r.text
    j=r.json();assert len(j['strong'])==1 and len(j['review'])==1 and len(j['ambiguous'])==1
    assert j['strong'][0]['decision']['status']=='PENDENTE'
    assert j['review'][0]['status']=='REVISAO_OBRIGATORIA'
    assert len(j['only_bank'])==1 and len(j['only_finance'])==1
    assert j['confirmed_count']==0
    assert _get(t,'b').json()['confirmed_count']==0

def _body(j,pairs,action='CONFIRMAR',**kw):
    return dict(bank_upload_id=j['bank_upload_id'],finance_source_id=j['finance_source_id'],
        source_fingerprint=j['source_fingerprint'],action=action,confirmed=True,
        pairs=[dict(bank_row=p['bank_row'],finance_row=p['finance_row']) for p in pairs],
        rationale='Verifiquei empresa, conta, valor exato e data no extrato.',**kw)

def test_confirm_is_human_and_scoped_never_postings(client):
    t,h=client;j=_get(t).json();p=j['strong'][0];body=_body(j,[p])
    assert t.post('/api/v10/company/a/review/decision',json=body).status_code==403
    bad=dict(body,source_fingerprint='0'*64)
    assert t.post('/api/v10/company/a/review/decision',json=bad,headers=h).status_code==409
    ok=t.post('/api/v10/company/a/review/decision',json=body,headers=h);assert ok.status_code==200,ok.text
    again=_get(t).json();assert again['confirmed_count']==1 and again['strong'][0]['decision']['status']=='CONFIRMADO'
    assert _get(t,'b').json()['confirmed_count']==0
    from hub_api import _db
    with _db() as db:
        for table in ['matches_v1','allocations_v1','v08_approvals']:
            # v1 tables() is called by the review test to verify NO operational rows added.
            from hub_v1 import tables
            from hub_v08 import source_tables
            tables(db);source_tables(db)
            assert db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]==0
        assert db.execute('SELECT count(*) FROM review_audit_v107').fetchone()[0]==1
    csv=t.get('/api/v10/company/a/review/export?bank_upload_id=upload_a&finance_source_id=fin_a')
    assert csv.status_code==200 and 'CONFIRMADO' in csv.text

def test_manual_transfer_and_atomic_batch(client):
    t,h=client;j=_get(t).json();both=j['strong']+j['review']
    not_batch=t.post('/api/v10/company/a/review/decision',json=_body(j,both),headers=h)
    assert not_batch.status_code==409
    assert _get(t).json()['confirmed_count']==0
    transfer=t.post('/api/v10/company/a/review/decision',json=_body(j,[j['review'][0]]),headers=h)
    assert transfer.status_code==200
    reopen=t.post('/api/v10/company/a/review/decision',json=_body(j,[j['review'][0]],'REABRIR'),headers=h)
    assert reopen.status_code==200
    assert _get(t).json()['review'][0]['decision']['status']=='REABERTO'


def test_invalid_pair_blocked(client):
    t,h=client;j=_get(t).json();candidate=dict(bank_row=2,finance_row=2)
    bad=t.post('/api/v10/company/a/review/decision',json=_body(j,[candidate]),headers=h)
    assert bad.status_code==409 and _get(t).json()['confirmed_count']==0
