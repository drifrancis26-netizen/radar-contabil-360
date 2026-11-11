"""CPC 51 e observações: dados sintéticos, sem valores de clientes."""
import copy
import io
import json
import sys
from decimal import Decimal as D
from pathlib import Path
import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dre_cpc51_v319 as CPC
import demonstrativos_v1 as DM
from test_integracao_soulmv_v3016 import app_client, payload, previa, salvar, COMPANY


def montado(items):
    accounts = [{'code':str(i), 'cls':str(i), 'desc':key, 'line':key, 'default':key,
                 'custom':False, 'parent':'', 'effect':D(value)} for i,(key,value) in enumerate(items)]
    return {'accounts':accounts, 'check':{'by_accounts':sum((a['effect'] for a in accounts),D(0))},
            'coverage':{'receitas':True,'custos_despesas':True},'complete':True}


def test_cinco_categorias_e_subtotais_preservam_centavos_e_estornos():
    m=montado([('receita_bruta','1000.01'),('devolucoes','-10.01'),('impostos_vendas','-90'),
               ('custos','-300'),('desp_admin','-200'),('equivalencia','-20'),('rec_fin','30'),
               ('desp_fin','-40'),('ir_csll','5'),('descontinuadas','-15'),('participacoes','-10')])
    before=copy.deepcopy(m)
    mapping={a['code']:a['line'] for a in m['accounts']}
    mapping['6']='rec_invest'; mapping['7']='desp_financiamento'
    c=CPC.classificar(m,mapping)
    rows=CPC.demonstracao(c); v={r['key']:r['value'] for r in rows if 'value' in r}
    assert v['resultado_operacional']=='390.00'
    assert v['antes_financiamento_tributos']=='400.00'
    assert v['antes_tributos']=='360.00'
    assert v['continuadas']=='365.00'
    assert v['resultado_liquido']=='350.00'
    assert v['equivalencia']=='-20.00' and v['ir_csll']=='5.00'
    assert sum(c['sums'].values())==m['check']['by_accounts']
    assert m==before


def test_financeiras_nao_sao_migradas_automaticamente():
    m=montado([('rec_fin','100'),('desp_fin','-30'),('desp_admin','-20')])
    c=CPC.classificar(m,{})
    assert [a['line'] for a in c['accounts']]==['pendente','pendente','desp_admin']
    assert c['unconfirmed']==3
    assert CPC.demonstracao(c)[-1]['value']=='50.00'


def test_subtotais_requeridos_nao_somem_quando_iguais():
    m=montado([('receita_bruta','100'),('desp_admin','-50')])
    c=CPC.classificar(m,{'0':'receita_bruta','1':'desp_admin'})
    rows=CPC.demonstracao(c)
    assert {'resultado_operacional','antes_financiamento_tributos','resultado_liquido'} <= {r.get('key') for r in rows}
    assert all(r['value']=='50.00' for r in rows if r.get('key') in {'resultado_operacional','antes_financiamento_tributos','resultado_liquido'})
    assert 'antes_financiamento_tributos' not in {r.get('key') for r in CPC.demonstracao(c,perfil='item73')}


def test_conta_exclusiva_do_comparativo_aparece_e_reconcilia():
    a=CPC.classificar(montado([('receita_bruta','100')]),{'0':'receita_bruta','1':'desp_admin'})
    b=CPC.classificar(montado([('receita_bruta','70'),('desp_admin','-10')]),{'0':'receita_bruta','1':'desp_admin'})
    accounts=CPC.contas_comparadas(a,b)
    assert accounts[1]['only_compare'] and D(accounts[1]['effect'])==0
    assert D(accounts[1]['compare'])==-10
    assert sum(D(r['compare']) for r in accounts)==D(CPC.demonstracao(a,b)[-1]['compare'])


def test_chaves_isolam_origem_plano_e_perfil():
    mv={'metadata':{'source_system':'SOULMV','source_plan':'PL_001'}}
    assert len({CPC.source_key({},'v1'),CPC.source_key({},'v2'),CPC.source_key(mv,'v1'),CPC.source_key(mv,'v1','item73')})==4


def importado(c,p):
    response=salvar(c,p,previa(c,p).json()['sha256']);assert response.status_code==200
    return c.get(f'/api/v13/company/{COMPANY}/dre').json()['base']['id']


def test_api_confirma_cpc51_sem_alterar_classico_e_exporta(app_client,payload):
    c=app_client;bid=importado(c,payload);root=f'/api/v13/company/{COMPANY}'
    old=c.get(root+'/dre').json()
    d=c.get(root+'/dre?modelo=cpc51').json()
    assert d['mapping_pending_count']==2 and not d['complete']
    assert c.get(root+'/dre.xlsx?modelo=cpc51').status_code==409
    items=[{'code':a['code'],'line':'rec_invest' if a['legacy_line']=='rec_fin' else a['line']} for a in d['accounts']]
    saved=c.post(root+'/dre/map',json={'modelo':'cpc51','balancete':bid,'items':items})
    assert saved.status_code==200,saved.text
    after=c.get(root+'/dre?modelo=cpc51').json()
    assert after['complete'] and after['statement'][-1]['value']=='70.00'
    assert after['mapping_pending_count']==0
    assert c.get(root+'/dre').json()['statement']==old['statement']
    excel=c.get(root+'/dre.xlsx?modelo=cpc51');assert excel.status_code==200
    wb=load_workbook(io.BytesIO(excel.content));assert 'CPC 51' in wb['DRE']['A6'].value
    labels=[r[0].value for r in wb['DRE']]
    assert 'Lucro (prejuízo) operacional' in labels
    assert any('notas explicativas' in str(v) for v in labels)
    assert c.get(root+'/dre?modelo=cpc51&perfil=item73').json()['mapping_pending_count']==2
    # A exportação clássica e o balanço não dependem das opções novas.
    assert c.get(root+'/dre.xlsx').status_code==200
    assert c.get(root+'/balanco.xlsx').status_code==200


def test_classificacao_invalida_lote_atomico_e_csrf(app_client,payload):
    c=app_client;bid=importado(c,payload);root=f'/api/v13/company/{COMPANY}'
    d=c.get(root+'/dre?modelo=cpc51').json();code=d['accounts'][0]['code']
    args={'modelo':'cpc51','balancete':bid,'items':[{'code':code,'line':'rec_invest'},{'code':'inexistente','line':'desp_admin'}]}
    assert c.post(root+'/dre/map',json=args).status_code==422
    assert c.get(root+'/dre?modelo=cpc51').json()['mapping_pending_count']==2
    args['items']=args['items'][:1]
    assert c.post(root+'/dre/map',json=args,headers={'x-dmf-csrf':'invalido'}).status_code==403
    assert c.get(root+'/dre?modelo=invalido').status_code==422
    assert c.get(root+'/dre?modelo=cpc51&perfil=invalido').status_code==422


def test_empresa_nao_herda_mapa_e_nao_aceita_balancete_de_outra(app_client,payload):
    c=app_client;bid=importado(c,payload)
    r=c.post('/api/v3/company',json={'company_id':'outra','cnpj':'11444777000161','name':'Outra empresa sintética'});assert r.status_code==200
    r=c.post('/api/v13/company/outra/dre/map',json={'modelo':'cpc51','balancete':bid,'code':'3.1.01','line':'rec_invest'})
    assert r.status_code==422


def test_observacao_inteira_persistente_por_empresa_periodo_e_situacao(app_client):
    import hub_api
    c=app_client;url=f'/api/v14/company/{COMPANY}/contas-balancete/marca'
    text='Aguardando extratos bancários.\n' + 'Documento e justificativa para a revisão da equipe. '*8
    body={'fim':'31/08/2026','conta':'123','situacao':'analise','obs':text}
    assert len(text)<500
    assert c.post(url,json=body).status_code==200
    assert c.post(url,json={'fim':'31/08/2026','conta':'123','situacao':'conciliada'}).status_code==200
    with hub_api._db() as db:
        saved=db.execute('SELECT obs,situacao FROM contas_balancete_v301 WHERE company_id=? AND fim=? AND conta=?',(COMPANY,'31/08/2026','123')).fetchone()
    assert saved==(text.strip(),'conciliada')
    assert c.post(url,json={**body,'obs':'x'*501}).status_code==422
    with hub_api._db() as db:
        assert db.execute('SELECT obs FROM contas_balancete_v301 WHERE company_id=?',(COMPANY,)).fetchone()[0]==text.strip()
    assert c.post(url,json={**body,'fim':'30/09/2026','obs':'Outro mês'}).status_code==200
    with hub_api._db() as db:
        assert db.execute('SELECT count(*) FROM contas_balancete_v301 WHERE company_id=?',(COMPANY,)).fetchone()[0]==2


def test_excel_contas_balancete_filtros_observacao_completa_e_textos_seguros(app_client,payload):
    import hub_api, hub_setup
    c=app_client;bid=importado(c,payload)
    with hub_api._db() as db:
        hub_setup.make_tables(db)
        db.execute('INSERT INTO plan_versions VALUES (?,?,?,?,?,?,?)',('plano_qa',COMPANY,'hash_qa','sintetico.csv','2026-10-28',2,'empresa'))
    root=f'/api/v14/company/{COMPANY}/contas-balancete'
    data=c.get(root).json();assert len(data['contas'])==2
    code=data['contas'][0]['codigo']; note='=Teste sintético: revisão\n'+'Observação completa sem corte. '*12
    assert c.post(root+'/marca',json={'fim':data['base']['end'],'conta':code,'situacao':'analise','obs':note}).status_code==200
    response=c.get(root+'.xlsx',params={'balancete':bid,'grupo':'todas','situacao':'analise','q':'REVISAO','com_saldo':'true'})
    assert response.status_code==200
    ws=load_workbook(io.BytesIO(response.content)).active
    assert ws.max_row==7 and ws['G7'].value=="'"+note.strip() and ws['G7'].data_type=='s'
    assert ws['F7'].value=='Em análise' and ws['A7'].value==code
    assert ws['D7'].data_type=='n' and ws['G7'].alignment.wrap_text
    empty=c.get(root+'.xlsx',params={'grupo':'todas','situacao':'conciliada'})
    assert load_workbook(io.BytesIO(empty.content)).active.max_row==6
    assert c.get(root+'.xlsx?balancete=de_outra_empresa').status_code==422
    assert c.get(root+'.xlsx?grupo=invalido').status_code==422
