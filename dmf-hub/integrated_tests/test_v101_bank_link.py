"""v1.0.1 focused regression tests. Documents external: not distributed with ZIP."""
import hashlib
import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from bank_adapters import validate_identity,account_key
from hub_imports import parse_bank_pdf

REF=Path(os.environ.get('DMF_TEST_DOCUMENTS','/nonexistent'))
SAMPLES=['Extrato Corrente Santander_Agosto(1).pdf','Extrato_Santander_Julho.pdf','Extrato_BB_Julho.pdf']

@pytest.fixture
def api(tmp_path,monkeypatch):
    import hub_api,hub_setup
    monkeypatch.setattr(hub_api,'STORE',tmp_path/'fresh')
    monkeypatch.setattr(hub_api,'DB',tmp_path/'fresh'/'arquivos.db')
    monkeypatch.setattr(hub_setup,'STORE',hub_api.STORE)
    from server import app
    c=TestClient(app,base_url='http://127.0.0.1:8501')
    h={'x-dmf-csrf':c.get('/api/bootstrap').json()['csrf']}
    assert c.get('/api/v4/companies').json()['companies']==[]
    for cid in ('alpha','beta'):
        r=c.post('/api/v3/company',json={'company_id':cid,'cnpj':'96701123000129','name':'GRAOS DA TERRA LTDA'},headers=h)
        assert r.status_code==200,r.text
        plan='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;SANTANDER;Analítica\n8;1.1.1.02.001;BANCO DO BRASIL;Analítica\n'
        r=c.post(f'/api/v3/company/{cid}/plan/save',files={'file':('plan.csv',plan.encode())},data={'confirm_all':'true'},headers=h)
        assert r.status_code==200,r.text
    return c,h

def sample(filename):
    file=REF/filename
    if not file.exists():pytest.skip('Documento bancário real é externo ao ZIP; defina DMF_TEST_DOCUMENTS')
    return file.read_bytes()

def test_blank_bank_identity_is_not_mislabelled_bad_pdf():
    m={'bank':'SANTANDER','compe':'033','account':'130024260','branch':'1788','company_detected':'GRAOS DA TERRA LTDA'}
    bank=('Santander','','','')
    with pytest.raises(ValueError,match='Cadastro bancário incompleto'):
        validate_identity(m,bank,'96701123000129','GRAOS DA TERRA LTDA')
    result=validate_identity(m,bank,'96701123000129','GRAOS DA TERRA LTDA',allow_unlinked=True)
    assert result['account']=='VINCULO_PENDENTE'
    with pytest.raises(ValueError,match='Conta diferente'):
        validate_identity(m,('Santander','033','1788','130024261'),'96701123000129','GRAOS DA TERRA LTDA',allow_unlinked=True)
    with pytest.raises(ValueError,match='instituição'):
        validate_identity(m,('Banco do Brasil','','',''),'96701123000129','GRAOS DA TERRA LTDA',allow_unlinked=True)

def test_parse_three_bank_pdf_documents_and_balances():
    for filename,bank,account,count in [(SAMPLES[0],'SANTANDER','130024260',240),(SAMPLES[1],'SANTANDER','130024260',262),(SAMPLES[2],'BANCO DO BRASIL','12356-0',142)]:
        data=parse_bank_pdf(sample(filename))
        assert data['metadata']['bank']==bank
        assert account_key(data['metadata']['account'])==account_key(account)
        assert len(data['rows'])==count
        assert all('valor' in r and 'data' in r and 'referencia' in r for r in data['rows'])
        assert len({r['referencia'] for r in data['rows']})==len(data['rows'])
    assert len(parse_bank_pdf(sample(SAMPLES[0]))['metadata']['daily_balances'])==21
    assert len(parse_bank_pdf(sample(SAMPLES[1]))['metadata']['daily_balances'])==21

def test_explicit_link_preview_recheck_import_isolation(api):
    c,h=api
    # register UNNUMBERED bank, as occurred in the screenshot
    r=c.post('/api/v3/company/alpha/banks',json={'name':'Santander','compe':'','branch':'','account_number':'','dominio_code':'9'},headers=h)
    assert r.status_code==200,r.text
    bid=c.get('/api/v3/company/alpha').json()['banks'][0]['id']
    raw=sample(SAMPLES[0]);digest=hashlib.sha256(raw).hexdigest()
    def post(cid='alpha',action='',confirmed_hash='',bank_id=bid):
        return c.post(f'/api/v3/company/{cid}/upload',files={'file':('extrato.pdf',raw)},data={'kind':'bank','bank_id':bank_id,'action':action,'confirmed_hash':confirmed_hash},headers=h)
    # explicit preview is permissible while account is not yet attached
    result=post(action='preview')
    assert result.status_code==200,result.text
    assert result.json()['requires_bank_link'] is True
    assert result.json()['metadata']['count']==240
    assert result.json()['metadata']['identity_validation']['account']=='VINCULO_PENDENTE'
    # Cannot import or link silently
    assert post(confirmed_hash=digest).status_code==409
    endpoint=f'/api/v3/company/alpha/banks/{bid}/link-statement'
    args={'files':{'file':('extrato.pdf',raw)},'data':{'confirmed_hash':digest,'confirmed_link':'true'},'headers':h}
    assert c.post(endpoint,files=args['files'],data={'confirmed_hash':digest,'confirmed_link':'false'},headers=h).status_code==409
    assert c.post(endpoint,files=args['files'],data={'confirmed_hash':'different','confirmed_link':'true'},headers=h).status_code==409
    assert c.post(f'/api/v3/company/beta/banks/{bid}/link-statement',**args).status_code==404
    result=c.post(endpoint,**args)
    assert result.status_code==200,result.text
    assert result.json()['account_number']=='130024260'
    assert result.json()['branch']=='1788'
    assert result.json()['compe']=='033'
    assert c.post(endpoint,**args).status_code==409  # no account replacements
    # Strict identity check after linkage; final posting requires preview hash
    again=post(action='preview')
    assert again.status_code==200 and again.json()['requires_bank_link'] is False
    saved=post(confirmed_hash=digest)
    assert saved.status_code==200,saved.text
    assert len(saved.json()['rows'])==240
    assert post(confirmed_hash=digest).json()['duplicate'] is True
    assert c.get('/api/v2/library/beta').json()['documents']==[]
    assert len(c.get('/api/v2/library/alpha').json()['documents'])==1
    # register different number then refuse same statement even in preview
    r=c.post('/api/v3/company/alpha/banks',json={'name':'Santander','compe':'033','branch':'1788','account_number':'130024261','dominio_code':'9'},headers=h)
    assert r.status_code==200
    wrong=[b['id'] for b in c.get('/api/v3/company/alpha').json()['banks'] if b['account_number']=='130024261'][0]
    assert post(action='preview',bank_id=wrong).status_code==409
