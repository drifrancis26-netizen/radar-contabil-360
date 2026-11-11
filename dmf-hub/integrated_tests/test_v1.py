import os,sys,json,io,zipfile,hashlib
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bank_adapters import account_key,validate_identity,santander_ibpj
from hub_imports import parse_bank_pdf,dec
from radar_v1 import balance_pdf,analyze

REF=Path(os.environ.get('DMF_TEST_DOCUMENTS',str(Path(__file__).resolve().parents[2]/'reference')))
def real(name):
    p=REF/name
    if not p.exists():pytest.skip('Documento real externo não distribuído: configure DMF_TEST_DOCUMENTS')
    return p.read_bytes()

@pytest.fixture
def api(tmp_path,monkeypatch):
    import hub_api,hub_setup
    monkeypatch.setattr(hub_api,'STORE',tmp_path/'data');monkeypatch.setattr(hub_api,'DB',tmp_path/'data'/'arquivos.db');monkeypatch.setattr(hub_setup,'STORE',hub_api.STORE)
    from server import app
    c=TestClient(app,base_url='http://127.0.0.1:8501');h={'x-dmf-csrf':c.get('/api/bootstrap').json()['csrf']}
    for cid in ['one','two']:
        assert c.post('/api/v3/company',json={'company_id':cid,'cnpj':'96701123000129','name':'GRAOS DA TERRA LTDA'},headers=h).status_code==200
        plan='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;SANTANDER;Analítica\n'
        assert c.post(f'/api/v3/company/{cid}/plan/save',files={'file':('plan.csv',plan.encode())},data={'confirm_all':'true'},headers=h).status_code==200
    return c,h

def test_account_format_no_missing_check_digit():
    assert account_key('0013.002426-0')==account_key('130024260')
    meta={'account':'130024260','branch':'1788','compe':'033','company_detected':'GRAOS DA TERRA LTDA'}
    validate_identity(meta,('Santander','033','1788','0013002426-0'),'96701123000129','GRÃOS DA TERRA LTDA')
    for bank in [('Santander','033','1788','13002426'),('Santander','033','9999','130024260'),('BB','001','1788','130024260')]:
        with pytest.raises(ValueError):validate_identity(meta,bank,'96701123000129','GRAOS DA TERRA LTDA')
    with pytest.raises(ValueError):validate_identity(meta,('S','033','1788','130024260'),'96701123000129','OUTRA EMPRESA')

def test_real_santander():
    r=parse_bank_pdf(real('Extrato Corrente Santander_Agosto(1).pdf'));m=r['metadata']
    assert (m['count'],m['account'],m['branch'],m['netMovement'])==(240,'130024260','1788','42,06')
    assert m['competences']==['2026-08'];assert m['cnpj']==''
    assert len(m['daily_balances'])==21
    assert len({x['referencia'] for x in r['rows']})==240
    assert all(dec(x['valor'])<0 for x in r['rows'] if x['descricao'].startswith('Pix Enviado'))
    assert all(dec(x['valor'])>0 for x in r['rows'] if x['descricao'].startswith('Pix Recebido'))
    assert any('Aplicacao' in x['descricao'] for x in r['rows']);assert any('Resgate' in x['descricao'] for x in r['rows'])

def test_reject_unparsed_and_bad_pix():
    header='Internet Banking Empresarial\nGRAOS DA TERRA LTDA Agência: 1788 Conta: 130024260\n'
    with pytest.raises(ValueError):santander_ibpj([header+'01/08/2026 Pix Enviado TESTE R$ 10,00'])
    with pytest.raises(ValueError):santander_ibpj([header+'01/08/2026 Linha ambígua R$ erro'])

def test_real_balancete_and_plan():
    from hub_v08 import parse_pdf_plan
    p=parse_pdf_plan(real('Contas.pdf'))['rows'];assert len(p)==350
    r=balance_pdf(real('Balancete_atualizado.pdf'),p);assert len(r['rows'])==252;assert not r['rejected']
    assert r['metadata']['unmapped_count']==25
    assert next(x for x in r['rows'] if x['codigo']=='9')['saldo_atual']=='42.06'
    for x in r['rows']:assert dec(x['saldo_anterior_relatorio'])+dec(x['debito'])-dec(x['credito'])==dec(x['saldo_atual'])
    alerts=analyze(r['rows'],p);assert len([x for x in alerts if x['rule']=='CONTA_FORA_PLANO'])==25

def test_contra_parent():
    p=[{'code':'1','class_code':'1.2','description':'(-) DEPRECIAÇÃO ACUMULADA','analytical':False},{'code':'2','class_code':'1.2.01','description':'MÁQUINAS','analytical':True}]
    rows=[{'codigo':'2','classificacao':'1.2.01','descricao':'MÁQUINAS','saldo_atual':'-10','debito':'0','credito':'10'}]
    assert not any(x['rule']=='NATUREZA_INVERTIDA' for x in analyze(rows,p));assert rows[0]['natureza_esperada']=='C'

def test_preview_duplicate_wrong_company_and_persistence(api):
    c,h=api
    bank={'name':'Santander','compe':'033','branch':'1788','account_number':'0013002426-0','dominio_code':'9'}
    assert c.post('/api/v3/company/one/banks',json=bank,headers=h).status_code==200
    bid=c.get('/api/v3/company/one').json()['banks'][0]['id'];raw=real('Extrato Corrente Santander_Agosto(1).pdf')
    args={'files':{'file':('bank.pdf',raw)},'data':{'kind':'bank','bank_id':bid},'headers':h}
    assert c.post('/api/v3/company/one/upload',**args).status_code==409
    args['data']['action']='preview';r=c.post('/api/v3/company/one/upload',**args);assert r.status_code==200,r.text
    assert c.get('/api/v2/library/one').json()['documents']==[]
    args['data'].pop('action');args['data']['confirmed_hash']=r.json()['sha256']
    r=c.post('/api/v3/company/one/upload',**args);assert r.status_code==200,r.text
    assert c.post('/api/v3/company/one/upload',**args).json()['duplicate']
    assert c.post('/api/v3/company/two/upload',**args).status_code==409
    assert not any(x['kind']=='bank' for x in c.get('/api/v5/company/two/documents').json()['documents'])
    fresh=TestClient(c.app,base_url='http://127.0.0.1:8501');fresh.get('/api/bootstrap');assert len([x for x in fresh.get('/api/v5/company/one/documents').json()['documents'] if x['kind']=='bank'])==1

def test_audit_persist_restore(api,tmp_path):
    c,h=api
    r=c.post('/api/v3/company/one/plan/save',files={'file':('Contas.pdf',real('Contas.pdf'))},data={'confirm_all':'true'},headers=h);assert r.status_code==200
    r=c.post('/api/v5/company/one/audit',files={'file':('balance.pdf',real('Balancete_atualizado.pdf'))},headers=h);assert r.status_code==200,r.text
    assert c.get('/api/v5/company/one/audit/latest').json()['metadata']['count']==252
    assert c.get('/api/v5/company/two/audit/latest').json()['has_result'] is False
    b=c.get('/api/v5/backup');assert b.status_code==200
    p=tmp_path/'backup.zip';p.write_bytes(b.content)
    from backup_v1 import restore
    restore(p,tmp_path/'restored');assert (tmp_path/'restored'/'arquivos.db').exists()

def test_movement_actual():
    from hub_v08 import parse_pdf_plan,comparative_movement
    from dominio_pdf import parse_dominio_pdf
    p=parse_pdf_plan(real('Contas.pdf'))['rows'];r=comparative_movement(parse_dominio_pdf(real('Comparativo de Movimento grãos.pdf'),'movement.pdf','contabil'),p)
    assert len(r['periods'])==8;assert r['accounts'];assert next(a for a in r['accounts'] if a['code']=='408')['values']['2026-08']=='-4343039.70'

def test_approval_isolation_and_reuse(api):
    c,h=api
    import hub_api
    from hub_setup import make_tables
    from hub_v08 import source_tables
    with hub_api._db() as db:
        make_tables(db);source_tables(db)
        db.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?)',('u','one','bank','hash','fake.csv',10,'now',json.dumps({'bank_id':'bank'})))
        db.execute('INSERT INTO extractions VALUES (?,?,?)',('u','one',json.dumps([{'referencia':'r','data':'2026-08-01','valor':'-10,00'}])))
        db.execute('INSERT INTO v08_sources VALUES (?,?,?,?,?,?,?,?)',('f','one','finance','h1','f.csv','{}',json.dumps([{'data':'2026-08-01','valor':'-10,00','documento':'DOC'}]),'now'))
        db.execute('INSERT INTO v08_sources VALUES (?,?,?,?,?,?,?,?)',('s','one','support','h2','s.pdf','{}','[]','now'))
    body={'bank_ids':['u:r'],'finance_ids':['f:0'],'evidence_id':'s','reason':'Conferido documento original','confirmed':True}
    assert c.post('/api/v5/company/two/approve',json=body,headers=h).status_code==409
    assert c.post('/api/v5/company/one/approve',json={**body,'confirmed':False},headers=h).status_code==422
    assert c.post('/api/v5/company/one/approve',json=body,headers=h).status_code==200
    assert c.post('/api/v5/company/one/approve',json=body,headers=h).status_code==409
    assert len(c.get('/api/v5/company/one/reconciliation').json()['approvals'])==1

def test_n_to_one_and_partial():
    from reconciliation_v08 import suggest
    from reconciliation_v1 import enrich
    b=[{'id':str(i),'company_id':'c','account_id':'a','date':'2026-08-01','amount':v,'description':'REF001 fornecedor'} for i,v in enumerate(['-4','-6'])]
    f=[{'id':'f','company_id':'c','payment_date':'2026-08-01','amount':'-10','document_ref':'REF001'}]
    s=suggest(b,f);many,_=enrich(s,b,f)
    assert len(many)==1 and many[0]['type']=='2:1'
    assert all(x['partial_candidates'] for x in s)
    assert not any(x['approved'] for x in s)

def test_csv_bank_content_and_date():
    from hub_imports import process
    raw='data;valor;descricao;conta;banco;agencia;cnpj\n01/08/2026;-10,00;Tarifa;123-4;033;1788;96701123000129'.encode()
    r=process(raw,'bank.csv','bank');assert r['rows'][0]['valor']=='-10,00';assert r['metadata']['account']=='123-4'
    with pytest.raises(ValueError):process(raw.replace(b'01/08/2026',b'45/08/2026'),'bank.csv','bank')

def test_backup_path_traversal(tmp_path):
    from backup_v1 import restore
    raw=b'evil';p=tmp_path/'bad.zip'
    with zipfile.ZipFile(p,'w') as z:
        z.writestr('manifest.json',json.dumps({'arquivos.db':'none','../outside':hashlib.sha256(raw).hexdigest()}));z.writestr('arquivos.db',b'wrong');z.writestr('../outside',raw)
    with pytest.raises(ValueError):restore(p,tmp_path/'target')
    assert not (tmp_path/'outside').exists()

def test_pending_review_no_financial_rows(api):
    c,h=api
    r=c.post('/api/v5/company/one/review',files={'file':('unknown.pdf',b'unparsed original')},data={'reason':'Layout precisa homologação'},headers=h)
    assert r.status_code==200
    assert c.get('/api/v5/company/one/reconciliation').json()['bank_rows']==0
    assert any(d['kind']=='revisao_pendente' for d in c.get('/api/v5/company/one/documents').json()['documents'])

def test_movement_sign_change_not_lost():
    from hub_v08 import comparative_movement
    from types import SimpleNamespace
    parsed=SimpleNamespace(start='2026-01',end='2026-02',entries=[{'codigo':'1','competencia':'2026-01','valor':'10','natureza':'D'},{'codigo':'1','competencia':'2026-02','valor':'10','natureza':'C'}])
    r=comparative_movement(parsed,[{'code':'1','class_code':'3.1','description':'RECEITA','analytical':True}])
    assert any(x['rule']=='MUDANCA_SINAL' for x in r['alerts'])

def test_fiscal_persistence_with_synthetic_validated_engine(api,monkeypatch):
    c,h=api
    from test_dominio_pdf_050 import fake
    import dominio_pdf
    monkeypatch.setattr(dominio_pdf,'parse_dominio_pdf',lambda raw,name,kind:fake(kind))
    r=c.post('/api/v4/company/one/fiscal/reconcile',files={'fiscal':('f.pdf',b'f'),'contabil':('c.pdf',b'c')},data={'confirmed_scope':'true','confirmed_rules':'true'},headers=h)
    assert r.status_code==200,r.text
    latest=c.get('/api/v5/company/one/fiscal-latest').json()
    assert latest['has_result'] and len(latest['results'])==4
    assert c.get('/api/v5/company/two/fiscal-latest').json()['has_result'] is False


def _plano_pl(pai):
    return [{'code': '1', 'class_code': '2.3.5', 'description': pai, 'analytical': False},
            {'code': '266', 'class_code': '2.3.5.01.001', 'description': 'LUCROS ACUMULADOS', 'analytical': True}]


def _linha(saldo):
    return [{'codigo': '266', 'classificacao': '2.3.5.01.001', 'descricao': 'LUCROS ACUMULADOS', 'saldo_atual': saldo, 'debito': '0', 'credito': '0'}]


def test_lucros_acumulados_credora_sob_grupo_lucros_ou_prejuizos_nao_e_conta_virada():
    # caso real: 217.427,98 credor, com o grupo do plano chamado "LUCROS OU PREJUÍZOS ACUMULADOS"
    for pai in ('LUCROS OU PREJUÍZOS ACUMULADOS', 'LUCROS/PREJUÍZOS ACUMULADOS', 'LUCROS (PREJUÍZOS) ACUMULADOS'):
        rows = _linha('-217427.98')
        al = analyze(rows, _plano_pl(pai))
        assert not any(a['rule'] == 'NATUREZA_INVERTIDA' for a in al), pai
        assert rows[0]['natureza_esperada'] == 'C' and rows[0]['redutora'] == 'NAO'


def test_saldo_devedor_em_lucros_ou_prejuizos_acumulados_e_prejuizo_acumulado_informativo():
    rows = _linha('1000.00')
    al = analyze(rows, _plano_pl('LUCROS OU PREJUÍZOS ACUMULADOS'))
    assert not any(a['rule'] == 'NATUREZA_INVERTIDA' for a in al)
    pa = [a for a in al if a['rule'] == 'PREJUIZO_ACUMULADO']
    assert len(pa) == 1 and pa[0]['severity'] == 'INFORMATIVO' and 'prejuízo acumulado' in pa[0]['details']


def test_prejuizos_acumulados_isolado_continua_redutora_do_pl():
    p = [{'code': '1', 'class_code': '2.3.6', 'description': '(-) PREJUÍZOS ACUMULADOS', 'analytical': False},
         {'code': '267', 'class_code': '2.3.6.01.001', 'description': 'PREJUÍZOS DE EXERCÍCIOS ANTERIORES', 'analytical': True}]
    ok = [{'codigo': '267', 'classificacao': '2.3.6.01.001', 'descricao': 'PREJUÍZOS', 'saldo_atual': '500.00', 'debito': '0', 'credito': '0'}]
    assert not any(a['rule'] == 'NATUREZA_INVERTIDA' for a in analyze(ok, p)) and ok[0]['natureza_esperada'] == 'D'
    p2 = [{'code': '1', 'class_code': '2.3.6', 'description': 'PREJUÍZO ACUMULADO', 'analytical': False}, p[1]]
    assert ok[0]['redutora'] == 'SIM'
    ok2 = [dict(ok[0])]
    assert not any(a['rule'] == 'NATUREZA_INVERTIDA' for a in analyze(ok2, p2)) and ok2[0]['natureza_esperada'] == 'D'


def test_conta_de_pl_realmente_virada_continua_alertando():
    p = [{'code': '1', 'class_code': '2.3.1', 'description': 'CAPITAL SOCIAL', 'analytical': False},
         {'code': '300', 'class_code': '2.3.1.01.001', 'description': 'CAPITAL SUBSCRITO', 'analytical': True}]
    rows = [{'codigo': '300', 'classificacao': '2.3.1.01.001', 'descricao': 'CAPITAL SUBSCRITO', 'saldo_atual': '100.00', 'debito': '0', 'credito': '0'}]
    assert any(a['rule'] == 'NATUREZA_INVERTIDA' for a in analyze(rows, p))
