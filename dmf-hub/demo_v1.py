"""Creates an isolated demo database. Does not touch the user's operational data."""
import os,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.environ['DMF_DATA_DIR']=str(ROOT/'demo_data')
import hub_api
from hub_setup import make_tables
from hub_v1 import tables
from radar_v1 import analyze,dashboard
from hub_v08 import ratios_from_complete_balancete

def create():
    cid='demo_ficticia';version='demo_plan_v1';stamp='2026-08-31T12:00:00+00:00'
    specs=[('1','1','ATIVO',False,'150000','20000','10000','160000'),('2','1.1','ATIVO CIRCULANTE',False,'150000','20000','10000','160000'),('3','1.1.1','DISPONÍVEL',False,'50000','20000','10000','60000'),('9','1.1.1.01','Banco demonstração',True,'50000','20000','10000','60000'),('12','1.1.2','CLIENTES',False,'50000','0','0','50000'),('13','1.1.2.01','Clientes fictícios',True,'50000','0','0','50000'),('53','1.1.5','ESTOQUES',False,'50000','0','0','50000'),('55','1.1.5.01','Mercadorias fictícias',True,'50000','0','0','50000'),('149','2','PASSIVO',False,'-150000','0','0','-150000'),('150','2.1','PASSIVO CIRCULANTE',False,'-40000','0','0','-40000'),('151','2.1.1','Fornecedores fictícios',True,'-40000','0','0','-40000'),('242','2.3','PATRIMÔNIO LÍQUIDO',False,'-110000','0','0','-110000'),('243','2.3.1','Capital fictício',True,'-110000','0','0','-110000'),('402','3','CONTAS DE RESULTADO - RECEITAS',False,'0','0','100000','-100000'),('408','3.1','Vendas fictícias',True,'0','0','100000','-100000'),('269','4','CONTAS DE RESULTADO - CUSTOS E DESPESAS',False,'0','90000','0','90000'),('361','4.1','Custos fictícios',True,'0','90000','0','90000')]
    from decimal import Decimal
    for c,cl,n,a,b,d,k,z in specs:
        assert Decimal(b)+Decimal(d)-Decimal(k)==Decimal(z),c
    plan=[dict(code=c,class_code=cl,description=n,analytical=a) for c,cl,n,a,*_ in specs]
    rows=[dict(codigo=c,classificacao=cl,descricao=n,analitica='SIM' if a else 'NAO',saldo_anterior_relatorio=b,debito=d,credito=k,saldo_atual=z,page=1,plan_match=True) for c,cl,n,a,b,d,k,z in specs]
    result={'rows':rows,'metadata':{'count':len(rows),'scope':'DEMONSTRAÇÃO FICTÍCIA','start':'01/08/2026','end':'31/08/2026','complete':True,'rejected_count':0,'unmapped_count':0,'warning':'Dados fictícios, sem vínculo com cliente real.'},'alerts':analyze(rows,plan),'ratios':ratios_from_complete_balancete(rows),'dashboard':dashboard(rows),'filename':'DADOS_FICTICIOS.csv','company_id':cid}
    csv='codigo;classificacao;descricao;saldo_anterior;debito;credito;saldo_atual\n'+'\n'.join(';'.join([c,cl,n,b,d,k,z]) for c,cl,n,a,b,d,k,z in specs)
    digest=hashlib.sha256(csv.encode()).hexdigest()
    for folder in ('plans','analysis_files'):
        target=hub_api.STORE/folder/cid;target.mkdir(parents=True,exist_ok=True);(target/(digest+'.bin')).write_bytes(csv.encode())
    with hub_api._db() as db:
        make_tables(db);tables(db)
        db.execute('INSERT OR IGNORE INTO companies VALUES (?,?,?,?)',(cid,'00000000000000','Empresa Demonstração — DADOS FICTÍCIOS',stamp))
        db.execute('INSERT OR IGNORE INTO plan_versions VALUES (?,?,?,?,?,?,?)',(version,cid,digest,'DADOS_FICTICIOS.csv',stamp,len(plan),'FICTICIO'))
        db.executemany('INSERT OR IGNORE INTO plan_accounts VALUES (?,?,?,?,?,?)',[(version,cid,p['code'],p['class_code'],p['description'],int(p['analytical'])) for p in plan])
        db.execute('INSERT OR IGNORE INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)',('demo_analysis',cid,'balancete',digest,version,'DADOS_FICTICIOS.csv',json.dumps(result),stamp))
        db.execute('UPDATE plan_versions SET hash=? WHERE id=?',(digest,version))
        db.execute('UPDATE analysis_v1 SET sha256=?,result_json=? WHERE id=?',(digest,json.dumps(result),'demo_analysis'))
    return hub_api.STORE
if __name__=='__main__':
    print('Base fictícia isolada:',create())
