"""Regressão: consolidado é regime legítimo por empresa, não uma falha obrigatória."""
from pathlib import Path
import pytest
from test_v070 import boot, register

BALANCETE=Path('/mnt/data/Balancete.xlsx')


def test_policy_scoped_with_consolidated_balancete(tmp_path,monkeypatch):
    if not BALANCETE.is_file():pytest.skip('Fonte real não distribuída')
    client,h=boot(tmp_path,monkeypatch)
    assert register(client,h).status_code==200
    endpoint='/api/v3/company/test_comp/accounting-policy'
    assert client.post(endpoint,json={'accounting_policy':'centralized_in_matrix'},headers=h).status_code==422
    assert client.post(endpoint,json={'accounting_policy':'invalid','confirmed':True},headers=h).status_code==422
    assert client.get('/api/v3/company/test_comp').json()['accounting_policy']=='not_configured'
    content=BALANCETE.read_bytes()
    url='/api/v3/company/test_comp/upload'
    no=client.post(url,files={'file':('Balancete.xlsx',content)},data={'kind':'balancete'},headers=h)
    assert no.status_code==409
    changed=client.post(endpoint,json={'accounting_policy':'centralized_in_matrix','confirmed':True},headers=h)
    assert changed.status_code==200,changed.text
    yes=client.post(url,files={'file':('Balancete.xlsx',content)},data={'kind':'balancete'},headers=h)
    assert yes.status_code==200,yes.text
    assert yes.json()['metadata']['count']==252
    assert yes.json()['metadata']['accounting_policy']=='centralized_in_matrix'
    assert 'CONSOLIDADO' in yes.json()['metadata']['scope']
    duplicate=client.post(url,files={'file':('Balancete.xlsx',content)},data={'kind':'balancete'},headers=h)
    assert duplicate.status_code==200 and duplicate.json()['duplicate'] is True
    assert len(duplicate.json()['rows'])==252
    assert len(client.get('/api/v3/company/test_comp').json()['documents'])==1
    # Reconfigure: API preserves prior files and correctly reapplies the confirmation guard
    switched=client.post(endpoint,json={'accounting_policy':'separate','confirmed':True},headers=h)
    assert switched.status_code==200
    assert client.post(url,files={'file':('Balancete.xlsx',content)},data={'kind':'balancete'},headers=h).status_code==409
    confirmed=client.post(url,files={'file':('Balancete.xlsx',content)},data={'kind':'balancete','confirm_scope':'true'},headers=h)
    assert confirmed.status_code==200 and confirmed.json()['duplicate']


def test_company_isolation_for_policy(tmp_path,monkeypatch):
    client,h=boot(tmp_path,monkeypatch)
    assert register(client,h).status_code==200
    assert client.post('/api/v3/company/test_comp2/accounting-policy',json={'accounting_policy':'centralized_in_matrix','confirmed':True},headers=h).status_code==404
    assert client.post('/api/v3/company',json={'company_id':'test_comp2','cnpj':'96.701.123/0001-29','name':'UNIDADE FICTICIA'},headers=h).status_code==200
    r=client.post('/api/v3/company/test_comp/accounting-policy',json={'accounting_policy':'centralized_in_matrix','confirmed':True},headers=h)
    assert r.status_code==200
    assert client.get('/api/v3/company/test_comp2').json()['accounting_policy']=='not_configured'
    assert client.post('/api/v3/company/test_comp2/accounting-policy',json={'accounting_policy':'centralized_in_matrix','confirmed':True}).status_code==403
