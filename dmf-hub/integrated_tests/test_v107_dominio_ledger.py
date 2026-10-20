"""Domínio fiscal PDF source: real text-layer reference, exact printed total, hash attestation."""
import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from dominio_entradas_saidas_v107 import parse_dominio_ledger_pdf

@pytest.fixture(scope='module')
def raw_report():
    path=Path(os.environ.get('DMF_TEST_DOCUMENTS','/unavailable'))/'Entradas.pdf'
    if not path.is_file():pytest.skip('Acompanhamento de Entradas PDF externo não fornecido')
    return path.read_bytes()

def test_dom_entradas_real_pdf_487_and_total(raw_report):
    r=parse_dominio_ledger_pdf(raw_report)
    assert r['kind']=='fiscal_entradas'
    assert r['metadata']['count']==487
    assert r['metadata']['total_valor_contabil']==r['metadata']['total_impresso']=='5774378.75'
    assert r['metadata']['cnpj']=='96701123000129'
    assert sum(x['valor_coluna']=='OUTRAS_CONDICIONAL' for x in r['rows'])==5
    assert all(x['natureza_fonte'].startswith('DOCUMENTO_FISCAL') for x in r['rows'])
    with pytest.raises(ValueError):parse_dominio_ledger_pdf(raw_report,expected_kind='saidas')

def test_fiscal_preview_then_confirmed_save_and_original(raw_report,tmp_path,monkeypatch):
    import hub_api,hub_setup,hub_fiscal_docs_v107
    base=tmp_path/'isolated'
    monkeypatch.setattr(hub_api,'STORE',base)
    monkeypatch.setattr(hub_api,'DB',base/'arquivos.db')
    monkeypatch.setattr(hub_setup,'STORE',base)
    monkeypatch.setattr(hub_fiscal_docs_v107,'STORE',base)
    from server import app
    t=TestClient(app,base_url='http://127.0.0.1:8501')
    h={'x-dmf-csrf':t.get('/api/bootstrap').json()['csrf']}
    assert t.post('/api/v3/company',json={'company_id':'fiscal','cnpj':'96701123000129','name':'GRAOS DA TERRA LTDA'},headers=h).status_code==200
    plan='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;SANTANDER;Analítica\n'
    assert t.post('/api/v3/company/fiscal/plan/save',files={'file':('p.csv',plan.encode())},data={'confirm_all':'true'},headers=h).status_code==200
    args={'files':{'file':('Entradas.pdf',raw_report,'application/pdf')},'data':{'kind':'entradas'},'headers':h}
    print('stage preview',flush=True)
    preview=t.post('/api/v10/company/fiscal/dominio/inspect',**args)
    print('preview returned',preview.status_code,flush=True)
    assert preview.status_code==200,preview.text
    obj=preview.json();assert obj['metadata']['count']==487
    assert t.get('/api/v10/company/fiscal/dominio/reports').json()['reports']==[]
    print('stage wrong hash',flush=True)
    wrong=t.post('/api/v10/company/fiscal/dominio/save',files=args['files'],data={'kind':'entradas','confirmed_hash':'b'*64,'confirm_review':'true'},headers=h)
    assert wrong.status_code==409
    print('stage save',flush=True)
    saved=t.post('/api/v10/company/fiscal/dominio/save',files=args['files'],data={'kind':'entradas','confirmed_hash':obj['sha256'],'confirm_review':'true'},headers=h)
    assert saved.status_code==200,saved.text
    info=t.get('/api/v10/company/fiscal/dominio/reports').json()['reports']
    assert len(info)==1 and info[0]['metadata']['total_impresso']=='5774378.75'
    orig=t.get('/api/v10/company/fiscal/dominio/document/'+info[0]['id'])
    assert orig.status_code==200 and orig.content==raw_report
    print('stage duplicate',flush=True)
    dup=t.post('/api/v10/company/fiscal/dominio/save',files=args['files'],data={'kind':'entradas','confirmed_hash':obj['sha256'],'confirm_review':'true'},headers=h)
    assert dup.status_code==200 and dup.json()['duplicate']
