"""Tests run against external real PDF fixtures; proprietary files are NOT packed."""
import hashlib
import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

ROOT=Path(os.environ.get('DMF_TEST_DOCUMENTS','/nonexistent'))
FIN=ROOT/'Financeiro_Caixa_CC13002426-0_SANTANDER.pdf'
BANK=ROOT/'Extrato Corrente Santander_Agosto.pdf'

def fixture_bytes():
    if not FIN.exists() or not BANK.exists():pytest.skip('Real PDFs not available in test runtime')
    return FIN.read_bytes(),BANK.read_bytes()

def test_parse_gerente_max_ledger_is_exact_and_detected():
    finance,_=fixture_bytes()
    from hub_imports import process,identify_document
    assert identify_document(finance,'financial.pdf')['kind']=='finance'
    data=process(finance,'finance.pdf','finance')
    m=data['metadata']
    assert m['count']==len(data['rows'])==278
    assert m['start']=='2026-08-01' and m['end']=='2026-08-31'
    assert m['saldo_atual_impresso']=='42,07'
    assert m['total_creditos']=='5977520,43'
    assert m['total_debitos']=='5977478,36'
    assert any('DIVERGÊNCIA DE IMPRESSÃO' in x for x in m['warnings'])
    assert data['rows'][0]['documento']=='12130'
    assert len(set(r['referencia'] for r in data['rows']))==278
    assert all(r['valor']!= '0,00' for r in data['rows'])

def test_bank_financial_join_end_to_end(tmp_path,monkeypatch):
    finance,bank=fixture_bytes()
    import hub_api,hub_setup
    monkeypatch.setattr(hub_api,'STORE',tmp_path/'new')
    monkeypatch.setattr(hub_api,'DB',tmp_path/'new'/'arquivos.db')
    monkeypatch.setattr(hub_setup,'STORE',tmp_path/'new')
    from server import app
    c=TestClient(app,base_url='http://127.0.0.1:8501')
    h={'x-dmf-csrf':c.get('/api/bootstrap').json()['csrf']}
    assert c.get('/api/v4/companies').json()['companies']==[]
    r=c.post('/api/v3/company',json={'company_id':'alpha','cnpj':'96701123000129','name':'GRAOS DA TERRA LTDA'},headers=h)
    assert r.status_code==200,r.text
    plan=b'C\xc3\xb3digo;Classifica\xc3\xa7\xc3\xa3o;Descri\xc3\xa7\xc3\xa3o;Tipo\n1;1;ATIVO;Sint\xc3\xa9tica\n9;1.1.1.02.002;BANCO SANTANDER;Anal\xc3\xadtica\n'
    r=c.post('/api/v3/company/alpha/plan/save',files={'file':('plan.csv',plan)},data={'confirm_all':'true'},headers=h)
    assert r.status_code==200,r.text
    r=c.post('/api/v3/company/alpha/banks',json={'name':'Santander','compe':'033','branch':'1788','account_number':'130024260','dominio_code':'9'},headers=h)
    assert r.status_code==200,r.text
    bid=c.get('/api/v3/company/alpha').json()['banks'][0]['id']
    upload='/api/v3/company/alpha/upload'
    bdigest=hashlib.sha256(bank).hexdigest()
    data={'kind':'bank','bank_id':bid,'action':'preview'}
    r=c.post(upload,files={'file':('bank.pdf',bank)},data=data,headers=h)
    assert r.status_code==200,r.text
    assert r.json()['metadata']['count']==240
    r=c.post(upload,files={'file':('bank.pdf',bank)},data={'kind':'bank','bank_id':bid,'confirmed_hash':bdigest},headers=h)
    assert r.status_code==200,r.text
    inspect=c.post('/api/v7/company/alpha/finance/inspect',files={'file':('fin.pdf',finance)},headers=h)
    assert inspect.status_code==200,inspect.text
    assert inspect.json()['valid'] and inspect.json()['rows_count']==278
    url='/api/v4/company/alpha/sources/finance'
    r=c.post(url,files={'file':('fin.pdf',finance)},data={'confirm_company':'true'},headers=h)
    assert r.status_code==409,r.text
    r=c.post(url,files={'file':('fin.pdf',finance)},data={'confirm_company':'true','bank_id':bid,'confirm_bank_link':'true'},headers=h)
    assert r.status_code==200,r.text
    assert r.json()['metadata']['bank_id']==bid
    r=c.get('/api/v8/company/alpha/crosscheck')
    assert r.status_code==200,r.text
    obj=r.json()
    assert obj['ready'] and obj['confirmed'] is False
    assert obj['bank_count']==240 and obj['finance_count']==278
    assert obj['unique_same_date_amount']==193
    assert obj['balance_difference']=='0,01'
    assert obj['unmatched_bank_count']>0
    assert obj['sources']['banks'] and obj['sources']['financial']
    # Protect company isolation and duplicate imports.
    r=c.post('/api/v3/company',json={'company_id':'beta','cnpj':'96701123000129','name':'GRAOS DA TERRA LTDA'},headers=h)
    assert r.status_code==200
    plan=c.post('/api/v3/company/beta/plan/save',files={'file':('plan.csv',plan)},data={'confirm_all':'true'},headers=h)
    assert plan.status_code==200
    other=c.get('/api/v8/company/beta/crosscheck')
    assert other.status_code==200 and other.json()['ready'] is False
    assert not other.json()['sources']['banks']
    dup=c.post(url,files={'file':('fin.pdf',finance)},data={'confirm_company':'true','bank_id':bid,'confirm_bank_link':'true'},headers=h)
    assert dup.status_code==200 and dup.json()['duplicate'] is True
