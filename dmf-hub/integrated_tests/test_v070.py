"""Testes de integração v0.7; fontes reais são lidas SOMENTE durante a validação, não empacotadas."""
import os, sys, tempfile, importlib, io
from pathlib import Path
from fastapi.testclient import TestClient
import pytest

ROOT=Path(__file__).resolve().parents[1]
SAMPLES=Path('/mnt/data')

def cnpj():return '96.701.123/0001-29'

def boot(tmp_path,monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    import hub_api,hub_setup
    hub_api.STORE=tmp_path/'DMF_Contabil_Hub';hub_api.DB=hub_api.STORE/'arquivos.db'
    hub_setup.STORE=hub_api.STORE
    from server import app
    client=TestClient(app,base_url='http://127.0.0.1:8501')
    token=client.get('/api/bootstrap').json()['csrf']
    return client,{'x-dmf-csrf':token}

def register(client,h,id='test_comp'):
    return client.post('/api/v3/company',json={'company_id':id,'cnpj':cnpj(),'name':'GRAOS DA TERRA LTDA'},headers=h)

def makebank(client,h,compe,number,name,branch):
    # v0.8: new accounting contract requires an approved plan and an analytical code.
    state=client.get('/api/v3/company/test_comp').json()
    if not state['plan']:
        plan='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n2;1.1;BANCOS;Sintética\n8;1.1.01;BANCO DO BRASIL;Analítica\n9;1.1.02;SANTANDER;Analítica\n'
        result=client.post('/api/v3/company/test_comp/plan/save',files={'file':('plano_ficticio.csv',plan.encode())},data={'confirm_all':'true'},headers=h)
        assert result.status_code==200,result.text
    records=client.get('/api/v3/company/test_comp/plan/search').json()['accounts']
    code=next(x['code'] for x in records if x['analytical'])
    return client.post('/api/v3/company/test_comp/banks',json={'compe':compe,'account_number':number,'name':name,'branch':branch,'dominio_code':code},headers=h)

def test_create_company_banks_and_isolation(tmp_path,monkeypatch):
    c,h=boot(tmp_path,monkeypatch)
    assert register(c,h).status_code==200
    assert makebank(c,h,'033','130024260','Santander','1788').status_code==200
    assert makebank(c,h,'001','12356-0','Banco do Brasil','2997-1').status_code==200
    assert makebank(c,h,'033','130024260','Santander','1788').status_code==409
    assert makebank(c,h,'033','130024260','Santander','1550').status_code==200
    data=c.get('/api/v3/company/test_comp').json()
    assert len(data['banks'])==3
    assert c.get('/api/v3/company/wrong').status_code in (401,404)
    assert c.get('/api/v3/company/test_comp').status_code==200
    assert c.post('/api/v3/company',json={'company_id':'test_comp','cnpj':'11.111.111/1111-11','name':'Outro'},headers=h).status_code==422


def test_plan_csv_inspect_save_search_and_mapping(tmp_path,monkeypatch):
    c,h=boot(tmp_path,monkeypatch);register(c,h)
    body='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n2;1.1;CIRCULANTE;Sintética\n506;1.1.01;BANCO SANTANDER;Analítica\n'
    b=body.encode()
    url='/api/v3/company/test_comp/plan'
    i=c.post(url+'/inspect',files={'file':('plano.csv',b,'text/csv')},headers=h)
    assert i.status_code==200,i.text
    assert i.json()['metadata']['count']==3
    assert c.post(url+'/save',files={'file':('plano.csv',b)},headers=h).status_code==409
    saved=c.post(url+'/save',files={'file':('plano.csv',b)},data={'confirm_all':'true'},headers=h)
    assert saved.status_code==200,saved.text
    original=c.get('/api/v3/company/test_comp/plan/download/'+saved.json()['version_id'])
    assert original.status_code==200 and original.content==b
    q=c.get(url+'/search',params={'q':'SANTANDER'})
    assert len(q.json()['accounts'])==1 and q.json()['accounts'][0]['code']=='506'
    created=c.post('/api/v3/company/test_comp/banks',json={'compe':'033','account_number':'130024260','name':'Santander','branch':'1788','dominio_code':'506'},headers=h)
    assert created.status_code==200,created.text
    bad=c.post('/api/v3/company/test_comp/banks',json={'compe':'001','account_number':'12356-0','name':'Banco Brasil','branch':'2997-1','dominio_code':'998'},headers=h)
    assert bad.status_code==409
    dupbody='Código;Classificação;Descrição\n1;1.1;A\n1;1.2;B\n'
    assert c.post(url+'/inspect',files={'file':('x.csv',dupbody.encode())},headers=h).status_code==422


def test_pdf_banks_and_balancete_without_changing_client_data(tmp_path,monkeypatch):
    if not all((SAMPLES/x).exists() for x in ['Extrato Corrente Santander_Agosto.pdf','Banco do Brasil_Agosto.pdf','Balancete.xlsx']): pytest.skip('Dados reais de teste não distribuídos no instalador')
    c,h=boot(tmp_path,monkeypatch);register(c,h)
    for compe,no,name,branch in [('033','130024260','Santander','1788'),('001','12356-0','Banco do Brasil','2997-1')]:
        assert makebank(c,h,compe,no,name,branch).status_code==200
    banks=c.get('/api/v3/company/test_comp').json()['banks']
    for filename,code,expected in [('Extrato Corrente Santander_Agosto.pdf','033',240),('Banco do Brasil_Agosto.pdf','001',30)]:
        bk=next(b for b in banks if b['compe']==code)
        raw=(SAMPLES/filename).read_bytes()
        preview=c.post('/api/v3/company/test_comp/upload',files={'file':(filename,raw,'application/pdf')},data={'kind':'bank','bank_id':bk['id'],'action':'preview'},headers=h)
        assert preview.status_code==200,preview.text
        rsp=c.post('/api/v3/company/test_comp/upload',files={'file':(filename,raw,'application/pdf')},data={'kind':'bank','bank_id':bk['id'],'confirmed_hash':preview.json()['sha256']},headers=h)
        assert rsp.status_code==200,rsp.text
        assert rsp.json()['metadata']['count']==expected
        assert len(rsp.json()['rows'])==expected
        again=c.post('/api/v3/company/test_comp/upload',files={'file':(filename,raw,'application/pdf')},data={'kind':'bank','bank_id':bk['id'],'confirmed_hash':preview.json()['sha256']},headers=h)
        assert again.status_code==200 and again.json()['duplicate'] is True
        other=next(b for b in banks if b['compe']!=code)
        wrong=c.post('/api/v3/company/test_comp/upload',files={'file':(filename,raw,'application/pdf')},data={'kind':'bank','bank_id':other['id']},headers=h)
        assert wrong.status_code==409
    b=(SAMPLES/'Balancete.xlsx').read_bytes()
    r=c.post('/api/v3/company/test_comp/upload',files={'file':('Balancete.xlsx',b)},data={'kind':'balancete'},headers=h)
    assert r.status_code==409
    r=c.post('/api/v3/company/test_comp/upload',files={'file':('Balancete.xlsx',b)},data={'kind':'balancete','confirm_scope':'true'},headers=h)
    assert r.status_code==200,r.text
    assert r.json()['metadata']['count']==252
    assert 'CONSOLIDADO' in r.json()['metadata']['scope']
    assert len(c.get('/api/v3/company/test_comp').json()['documents'])==3
    r=c.get('/api/v3/company/test_comp/extraction/'+r.json()['upload_id'])
    assert r.status_code==200 and r.json()['count']==252


def test_pdf_plan_unknown_blocks(tmp_path,monkeypatch):
    if not (SAMPLES/'Banco do Brasil_Agosto.pdf').exists(): pytest.skip('PDF real não distribuído')
    c,h=boot(tmp_path,monkeypatch);register(c,h)
    b=(SAMPLES/'Banco do Brasil_Agosto.pdf').read_bytes()
    r=c.post('/api/v3/company/test_comp/plan/inspect',files={'file':('extrato.pdf',b)},headers=h)
    assert r.status_code==422 and 'Plano de Contas' in r.text


def test_auth_and_cross_company(tmp_path,monkeypatch):
    c,h=boot(tmp_path,monkeypatch);register(c,h)
    assert c.post('/api/v3/company',json={'company_id':'test_comp2','cnpj':'96.701.123/0001-29','name':'Outra Empresa'},headers=h).status_code==200
    assert c.post('/api/v3/company/test_comp/banks',json={'name':'Santander','compe':'033','branch':'1788','account_number':'130024260'},headers={}).status_code==403
    assert c.get('/api/v3/company/test_comp2/plan/search').json()['accounts']==[]
