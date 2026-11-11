"""Testes E2E com PDF inteiramente sintético; não usa dados operacionais."""
import io
import re
import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_balancete_soulmv import HDR, ROWS, pdf_data

CNPJ='11222333000181'  # exemplo sintético para testes; sem relação com cliente real
COMPANY='hospital_sintetico'

@pytest.fixture
def app_client(tmp_path,monkeypatch):
    import hub_api, hub_setup
    monkeypatch.setenv('SALDOVERA_MODO','local')
    monkeypatch.setattr(hub_api,'STORE',tmp_path)
    monkeypatch.setattr(hub_api,'DB',tmp_path/'testes.db')
    monkeypatch.setattr(hub_setup,'STORE',tmp_path)
    import server
    from fastapi.testclient import TestClient
    with TestClient(server.app,base_url='http://127.0.0.1') as c:
        response=c.get('/api/bootstrap')
        assert response.status_code==200
        c.headers['x-dmf-csrf']=response.json()['csrf']
        response=c.post('/api/v3/company',json={'company_id':COMPANY,'cnpj':CNPJ,'name':'HOSPITAL EXEMPLO LTDA'})
        assert response.status_code==200,response.text
        yield c

@pytest.fixture
def payload():
    return pdf_data(HDR+ROWS)

def arquivos(raw):
    return {'file':('SOULMV_sintetico.pdf',raw,'application/pdf')}

def previa(c,raw):
    return c.post(f'/api/v5/company/{COMPANY}/audit',files=arquivos(raw),data={'action':'preview'})

def salvar(c,raw,digest,cnpj=CNPJ,scope='true'):
    return c.post(f'/api/v5/company/{COMPANY}/audit',files=arquivos(raw),data={'confirmed_hash':digest,'confirmed_cnpj':cnpj,'confirm_scope':scope})

def test_sem_plano_aprovado_e_previa_nao_salva(app_client,payload):
    c=app_client
    assert c.get(f'/api/v13/company/{COMPANY}/dre').status_code==200
    direct=c.post(f'/api/v5/company/{COMPANY}/audit',files=arquivos(payload))
    assert direct.status_code==409
    p=previa(c,payload);assert p.status_code==200,p.text
    assert p.json()['metadata']['source_system']=='SOULMV'
    assert p.json()['metadata']['count']==6
    assert p.json()['saved'] is False
    assert c.get(f'/api/v13/company/{COMPANY}/reports').json()['balancetes']==[]

def test_cnpj_escopo_e_hash_sao_obrigatorios(app_client,payload):
    c=app_client;p=previa(c,payload).json()
    assert salvar(c,payload,'0'*64).status_code==409
    assert salvar(c,payload,p['sha256'],'11222333000182').status_code==409
    assert salvar(c,payload,p['sha256'],scope='false').status_code==409
    assert c.get(f'/api/v13/company/{COMPANY}/reports').json()['balancetes']==[]

def test_importacao_dre_sem_plano_e_duplicidade(app_client,payload):
    c=app_client;p=previa(c,payload).json()
    s=salvar(c,payload,p['sha256']);assert s.status_code==200,s.text
    assert s.json()['saved'] and s.json()['metadata']['analytic']==2
    d=c.get(f'/api/v13/company/{COMPANY}/dre');assert d.status_code==200,d.text
    obj=d.json();assert obj['complete'] and obj['preliminary']
    assert obj['statement'][-1]['value']=='70.00'
    assert obj['check']['by_groups']==obj['check']['by_accounts']=='70.00'
    assert c.get(f'/api/v13/company/{COMPANY}/dre.xlsx').content.startswith(b'PK')
    again=salvar(c,payload,p['sha256']);assert again.status_code==200 and again.json()['duplicate']
    assert len(c.get(f'/api/v13/company/{COMPANY}/reports').json()['balancetes'])==1

def test_escolha_de_classificacao_soulmv_isolada(app_client,payload):
    c=app_client;p=previa(c,payload).json();assert salvar(c,payload,p['sha256']).status_code==200
    d=c.get(f'/api/v13/company/{COMPANY}/dre').json()
    a=next(x for x in d['accounts'] if x['cls']=='3.1.01')
    bal=d['base']['id']
    r=c.post(f'/api/v13/company/{COMPANY}/dre/map',json={'balancete':bal,'code':a['code'],'line':'outras_receitas'})
    assert r.status_code==200,r.text
    d=c.get(f'/api/v13/company/{COMPANY}/dre').json()
    assert any(x['cls']=='3.1.01' and x['line']=='outras_receitas' and x['custom'] for x in d['accounts'])

def test_cadastro_nao_salva_balan_soulmv_sem_confirmacao(app_client,payload):
    c=app_client
    r=c.post(f'/api/v3/company/{COMPANY}/upload',files=arquivos(payload),data={'kind':'balancete'})
    assert r.status_code==409,r.text
    assert 'Demonstrativos' in r.text
