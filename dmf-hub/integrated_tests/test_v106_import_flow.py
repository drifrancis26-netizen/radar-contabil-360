"""New read-only import flow and company-scoped XML preview smoke tests."""
import pytest
from fastapi.testclient import TestClient
from hub_crosscheck_v104 import _suggest_groups
from sieg_nf_parser import parse_nf_xml, sentido_para_empresa
from sieg_nf_match import sugerir_vinculos

@pytest.fixture
def api(tmp_path,monkeypatch):
    import hub_api,hub_setup
    monkeypatch.setattr(hub_api,'STORE',tmp_path/'data')
    monkeypatch.setattr(hub_api,'DB',tmp_path/'data'/'arquivos.db')
    monkeypatch.setattr(hub_setup,'STORE',hub_api.STORE)
    from server import app
    client=TestClient(app,base_url='http://127.0.0.1:8501')
    headers={'x-dmf-csrf':client.get('/api/bootstrap').json()['csrf']}
    for cid in ['a','b']:
        assert client.post('/api/v3/company',json={'company_id':cid,'cnpj':'96701123000129','name':'GRAOS DA TERRA LTDA'},headers=headers).status_code==200
        plan='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;SANTANDER;Analítica\n'
        r=client.post(f'/api/v3/company/{cid}/plan/save',files={'file':('plan.csv',plan.encode())},data={'confirm_all':'true'},headers=headers)
        assert r.status_code==200,r.text
    return client,headers


def test_library_only_saved_and_company_isolation(api):
    c,h=api
    r=c.get('/api/v9/company/a/imports');assert r.status_code==200,r.text
    assert r.json()['counts']=={'bank':0,'finance':0,'payroll':0,'support':0}
    text=b'Data Pagamento;Documento;Valor Pago;Descricao\n01/08/2026;ABC1;2.000,00;Teste\n'
    preview=c.post('/api/v7/company/a/finance/inspect',files={'file':('fin.csv',text)},headers=h)
    assert preview.status_code==200 and preview.json()['valid']
    assert c.get('/api/v9/company/a/imports').json()['counts']['finance']==0
    saved=c.post('/api/v4/company/a/sources/finance',files={'file':('fin.csv',text)},data={'confirm_company':'true'},headers=h)
    assert saved.status_code==200,saved.text
    a=c.get('/api/v9/company/a/imports').json()
    assert a['counts']['finance']==1
    row=a['sources']['finance'][0]
    assert row['saved'] and row['status'].startswith('SALVO') and row['count']==1
    assert row['filename']=='fin.csv' and row['original_url']
    assert c.get('/api/v9/company/b/imports').json()['counts']['finance']==0


def test_grouped_proposals_no_auto_remove_and_no_reuse():
    bank=[{'row':0,'date':'2026-07-10','amount':'-300,00'}, {'row':1,'date':'2026-07-10','amount':'-300,00'}]
    fin=[{'row':1,'date':'2026-07-10','amount':'-100,00'}, {'row':2,'date':'2026-07-10','amount':'-200,00'}]
    result=_suggest_groups(bank,fin)
    assert len(result)==1 and result[0]['status']=='AGRUPAMENTO_SUGERIDO'
    assert result[0]['finance_rows']==[1,2]
    assert len(bank)==2 and len(fin)==2  # no mutating pending rows
    assert _suggest_groups([bank[0]],[{'row':3,'date':'2026-07-12','amount':'-300,00'}])==[]


XML='''<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><infNFe Id="NFe35260712345678000190550010000001231000001234"><ide><nNF>123</nNF><tpNF>1</tpNF><dhEmi>2026-07-15T09:00:00-03:00</dhEmi></ide><emit><CNPJ>96701123000129</CNPJ></emit><dest><CNPJ>99888777000166</CNPJ></dest><total><ICMSTot><vNF>1500.00</vNF></ICMSTot></total></infNFe></NFe>'''

def test_read_only_xml_preview_and_cnpj_block(api):
    c,h=api
    good=c.post('/api/v9/company/a/nf/inspect',files={'file':('nota.xml',XML.encode())},headers=h)
    assert good.status_code==200,good.text
    info=good.json()
    assert info['note']['valor']=='1500.00' and info['preview_only'] and not info['saved']
    with_other=XML.replace('96701123000129','11701123000120')
    wrong=c.post('/api/v9/company/a/nf/inspect',files={'file':('nota.xml',with_other.encode())},headers=h)
    assert wrong.status_code==409
    assert c.get('/api/v9/company/a/imports').json()['counts']['support']==0


def test_nf_matches_do_not_use_substring_or_wrong_sign():
    note=parse_nf_xml(XML);note['sentido']='emitida'
    assert sentido_para_empresa(note,'96701123000129')=='emitida'
    lines=[{'id':'x','data':'2026-07-31','valor':'1500,00','documento':'NF9912345'}]
    s=sugerir_vinculos([note],lines)
    assert len(s)==1 and s[0]['vinculo']=='VALOR_E_SENTIDO'
    assert sugerir_vinculos([note],[dict(lines[0],valor='-1500,00')])==[]
