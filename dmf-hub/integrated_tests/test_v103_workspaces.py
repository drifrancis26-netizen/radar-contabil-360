import pytest
from fastapi.testclient import TestClient
from hub_imports import parse_finance

@pytest.fixture
def api(tmp_path,monkeypatch):
    import hub_api,hub_setup
    monkeypatch.setattr(hub_api,'STORE',tmp_path/'data')
    monkeypatch.setattr(hub_api,'DB',tmp_path/'data'/'arquivos.db')
    monkeypatch.setattr(hub_setup,'STORE',hub_api.STORE)
    from server import app
    client=TestClient(app,base_url='http://127.0.0.1:8501')
    headers={'x-dmf-csrf':client.get('/api/bootstrap').json()['csrf']}
    for cid in ['primary','secondary']:
        assert client.post('/api/v3/company',json={'company_id':cid,'cnpj':'96701123000129','name':'GRAOS DA TERRA LTDA'},headers=headers).status_code==200
        plan='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;SANTANDER;Analítica\n'
        r=client.post(f'/api/v3/company/{cid}/plan/save',files={'file':('plan.csv',plan.encode())},data={'confirm_all':'true'},headers=headers)
        assert r.status_code==200,r.text
    return client,headers

def test_financial_export_column_variants_and_sums():
    sample='Data Pagamento;Número do Título;Valor Pago;Fornecedor\n01/08/2026;T001;1.234,56;Fornecedor A\n02/08/2026;T002;-45,01;Fornecedor B\n'
    r=parse_finance(sample.encode(),'financeiro.csv')
    assert r['metadata']['count']==2
    assert [x['valor'] for x in r['rows']]==['1234,56','-45,01']
    assert [x['data'] for x in r['rows']]==['2026-08-01','2026-08-02']
    assert r['metadata']['columns']['date']=='data pagamento'


def test_financial_rejects_only_due_date_and_missing_document():
    with pytest.raises(ValueError,match='Data de pagamento'):
        parse_finance(b'Vencimento;Referencia;Valor\n01/08/2026;123;10,00\n','financeiro.csv')
    with pytest.raises(ValueError,match='identificação'):
        parse_finance(b'Data Baixa;Valor Pago\n01/08/2026;10,00\n','financeiro.csv')


def test_finance_inspection_is_not_archiving_and_isolates_company(api):
    c,h=api
    url='/api/v7/company/primary/finance/inspect'
    good='Data Pagamento;Documento;Valor Pago;Descricao\n01/08/2026;ABC1;2.000,00;Teste\n'.encode()
    r=c.post(url,files={'file':('financial.csv',good)},headers=h)
    assert r.status_code==200,r.text
    assert r.json()['valid'] is True
    assert r.json()['rows_count']==1
    assert c.get('/api/v7/company/primary/readiness').json()['sources']['finance']==0
    invalid=c.post(url,files={'file':('broken.csv',b'Coluna;Valor\nx;10,00\n')},headers=h)
    assert invalid.status_code==200 and invalid.json()['valid'] is False
    saved=c.post('/api/v4/company/primary/sources/finance',files={'file':('financial.csv',good)},data={'confirm_company':'true'},headers=h)
    assert saved.status_code==200,saved.text
    ready=c.get('/api/v7/company/primary/readiness').json()
    assert ready['sources']['finance']==1
    assert ready['finance_rows']==1
    assert ready['full_reconciliation_verified'] is False
    assert c.get('/api/v7/company/secondary/readiness').json()['sources']['finance']==0
    assert c.get('/api/v7/company/secondary/readiness').json()['finance_rows']==0
