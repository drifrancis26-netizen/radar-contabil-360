"""Additive v1 APIs. Isolated company history; no accounting postings."""
from texto_pt import plur
import hashlib,json,secrets,re,io,zipfile
from balancete_soulmv_v302 import eh_balancete_soulmv, parse_balancete_soulmv
from datetime import datetime,timezone
from pathlib import Path
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import Response,FileResponse
import hub_api
from hub_api import _db,_local
from hub_setup import only,company_record,make_tables
from hub_v08 import ensure_plan,source_tables,ratios_from_complete_balancete
from hub_imports import MAX_BYTES,process,dec
from radar_v1 import balance_pdf,analyze,dashboard
router=APIRouter(prefix='/api/v5')

def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY,applied_at TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS analysis_v1 (id TEXT PRIMARY KEY,company_id TEXT NOT NULL,kind TEXT NOT NULL,sha256 TEXT NOT NULL,plan_version TEXT NOT NULL,filename TEXT NOT NULL,result_json TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(company_id,kind,sha256,plan_version))')
    db.execute('CREATE TABLE IF NOT EXISTS matches_v1 (id TEXT PRIMARY KEY,company_id TEXT NOT NULL,bank_ids TEXT NOT NULL,finance_ids TEXT NOT NULL,evidence_id TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS allocations_v1 (company_id TEXT NOT NULL,kind TEXT NOT NULL,reference TEXT NOT NULL,match_id TEXT NOT NULL,PRIMARY KEY(company_id,kind,reference))')
    db.execute('INSERT OR IGNORE INTO schema_migrations VALUES (1,?)',(datetime.now(timezone.utc).isoformat(),))
    # Migração 2 (aditiva, idempotente): índices para consultas quentes que ainda
    # faziam varredura completa. As demais tabelas já são cobertas por índices
    # UNIQUE/PRIMARY KEY existentes; aqui só o que o EXPLAIN QUERY PLAN apontou.
    # matches_v1 era SCAN por company_id (recon_data, reconciliation, readiness).
    db.execute('CREATE INDEX IF NOT EXISTS idx_matches_v1_company ON matches_v1(company_id)')
    # analysis_v1: elimina o TEMP B-TREE do ORDER BY created_at nas buscas "latest".
    db.execute('CREATE INDEX IF NOT EXISTS idx_analysis_v1_latest ON analysis_v1(company_id,kind,plan_version,created_at)')
    db.execute('INSERT OR IGNORE INTO schema_migrations VALUES (2,?)',(datetime.now(timezone.utc).isoformat(),))

@router.post('/company/{company_id}/audit')
async def audit(company_id:str,req:Request):
    _local(req);cid=only(company_id)
    form=await req.form(max_files=1,max_fields=12)
    try:
        f=form.get('file')
        if not f or not f.filename:raise HTTPException(422,'Selecione um balancete')
        raw=await f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise HTTPException(413,'Máximo 15 MB')
        digest=hashlib.sha256(raw).hexdigest()
        # Fonte isolada e reconhecida por cabeçalho, não por nome do arquivo.
        soulmv=False
        if raw.startswith(b'%PDF-'):
            from hub_imports import _pdf_text
            soulmv=eh_balancete_soulmv(_pdf_text(raw)[:2])
        with _db() as db:
            tax,nome=company_record(db,cid)
        if soulmv:
            try:
                data=parse_balancete_soulmv(raw)
            except ValueError as ex:raise HTTPException(422,str(ex)) from ex
            meta=data['metadata']
            do_pdf=re.sub(r'\D','',meta.get('cnpj') or '')
            if do_pdf and do_pdf!=tax:
                raise HTTPException(409,'CNPJ do Balancete SoulMV não corresponde à empresa selecionada. Nada foi gravado.')
            # Previa totalmente sem escrita, inclusive sem exigir plano da Domínio.
            if str(form.get('action') or '').lower()=='preview':
                return {'preview':True,'saved':False,'sha256':digest,'metadata':meta,
                        'company':{'id':cid,'name':nome,'cnpj':tax},'rows':data['rows'][:15],
                        'message':'Confira identificação, período, escopo e alertas. O PDF não traz CNPJ: confirme o CNPJ da empresa cadastrada antes de salvar.'}
            if str(form.get('confirmed_hash') or '')!=digest:
                raise HTTPException(409,'Primeiro confira a prévia do SoulMV e confirme o mesmo arquivo. Nenhum dado foi gravado.')
            if not do_pdf and re.sub(r'\D','',str(form.get('confirmed_cnpj') or ''))!=tax:
                raise HTTPException(409,'Digite o CNPJ da empresa cadastrada para vincular o Balancete SoulMV sem CNPJ impresso.')
            if meta['scope']=='CONSOLIDADO' and str(form.get('confirm_scope') or '').lower()!='true':
                raise HTTPException(409,'Confirme expressamente que o Balancete Consolidado pertence à empresa selecionada.')
            version='SOULMV:'+str(meta.get('source_plan') or 'SEM_PLANO')[:40]
            meta['identity_confirmed_by_user']=not bool(do_pdf)
            meta['source_account_type']='CLASSIFICACAO_SOULMV'
            meta['complete']=True
            data['alerts']=[{'code':'','description':'SOULMV','rule':'REVISAR_ORIGEM','details':x,'severity':'ATENÇÃO'} for x in meta['warnings']]
            # Sem códigos reduzidos Domínio no documento, não confrontar indevidamente
            # contra plano reduzido de outro ERP e não publicar índices como homologados.
            data['ratios']={'status':'NAO_HOMOLOGADO','reason':'Plano e sinal do Balancete SOULMV não foram homologados para índices patrimoniais. DRE de resultado permitida com alerta de balanço.'}
            data['dashboard']=dashboard(data['rows'],True)
        else:
            version=ensure_plan(cid)['version_id']
            with _db() as db:
                plan=[dict(zip(('code','class_code','description','analytical'),x)) for x in db.execute('SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?',(cid,version))]
            try:
                data=balance_pdf(raw,plan) if raw.startswith(b'%PDF-') else process(raw,f.filename,'balancete')
                if re.sub(r'\D','',data['metadata'].get('cnpj',''))!=tax:raise ValueError('CNPJ do balancete diferente da empresa ativa')
                data['alerts']=analyze(data['rows'],plan)
                complete=data['metadata'].get('complete',True) and not any(x['rule']=='CONTA_FORA_PLANO' for x in data['alerts'])
                data['ratios']=ratios_from_complete_balancete(data['rows'],complete)
                if not complete:
                    rejected=int(data['metadata'].get('rejected_count') or 0)
                    unmapped=sum(a['rule']=='CONTA_FORA_PLANO' for a in data['alerts'])
                    issues=[]
                    if rejected: issues.append(f'{plur(rejected, "linha rejeitada", "linhas rejeitadas")} pelo extrator')
                    if unmapped: issues.append(f'{plur(unmapped, "conta", "contas")} fora do Plano de Contas ativo')
                    if not issues: issues.append('inconsistência de completude do documento')
                    data['ratios']={'status':'INCOMPLETO',
                        'reason':'Índices suspensos até revisar: '+', '.join(issues)+'. Importar Balancete XLSX íntegro, atualizar Plano de Contas ou revisar classificação; Comparativo de Movimento não substitui fechamento patrimonial.'}
                data['dashboard']=dashboard(data['rows'],complete)
            except ValueError as ex:raise HTTPException(422,str(ex)) from ex
        uid=secrets.token_urlsafe(16);now=datetime.now(timezone.utc).isoformat()
        data.update(company_id=cid,plan_version=version,sha256=digest,filename=Path(f.filename).name,saved_at=now)
        folder=hub_api.STORE/'analysis_files'/cid;folder.mkdir(parents=True,exist_ok=True)
        target=folder/(digest+'.bin')
        with _db() as db:
            tables(db)
            old=db.execute('SELECT id FROM analysis_v1 WHERE company_id=? AND kind=? AND sha256=? AND plan_version=?',
                           (cid,'balancete',digest,version)).fetchone()
            if old:return {'saved':True,'duplicate':True,'id':old[0],'metadata':data['metadata'],'rows':data['rows']}
            if not target.exists():
                import os
                temp=folder/('.'+secrets.token_hex(8)+'.tmp')
                with temp.open('xb') as stream:stream.write(raw)
                os.replace(temp,target)
            db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)',
                       (uid,cid,'balancete',digest,version,Path(f.filename).name,json.dumps(data,ensure_ascii=False,default=str),now))
        return {'saved':True,**data}
    finally:await form.close()

@router.get('/company/{company_id}/audit/latest')
def latest(company_id:str,req:Request):
    _local(req,False);cid=only(company_id);version=ensure_plan(cid)['version_id']
    with _db() as db:
        tables(db)
        row=db.execute('SELECT result_json FROM analysis_v1 WHERE company_id=? AND plan_version=? AND kind="balancete" ORDER BY created_at DESC LIMIT 1',(cid,version)).fetchone()
    return {'has_result':bool(row),**(json.loads(row[0]) if row else {})}

@router.get('/company/{company_id}/documents')
def documents(company_id:str,req:Request):
    _local(req,False);cid=only(company_id)
    with _db() as db:
        company_record(db,cid);tables(db);source_tables(db);make_tables(db)
        out=[]
        for vid,sha,name,at in db.execute('SELECT id,hash,filename,created_at FROM plan_versions WHERE company_id=?',(cid,)):
            out.append(dict(origem='plano',id=vid,kind='plano',sha256=sha,filename=name,created_at=at,url=f'/api/v3/company/{cid}/plan/download/{vid}'))
        for id,kind,sha,name,at in db.execute('SELECT id,kind,sha256,filename,imported_at FROM uploads WHERE company_id=?',(cid,)):
            out.append(dict(origem='upload',id=id,kind=kind,sha256=sha,filename=name,created_at=at,url=f'/api/v2/download/{id}?company_id={cid}'))
        for id,kind,sha,name,at in db.execute('SELECT id,kind,sha256,filename,imported_at FROM v08_sources WHERE company_id=?',(cid,)):
            out.append(dict(origem='source',id=id,kind=kind,sha256=sha,filename=name,created_at=at,url=f'/api/v5/company/{cid}/source/{id}'))
        for id,kind,sha,name,at in db.execute('SELECT id,kind,sha256,filename,created_at FROM analysis_v1 WHERE company_id=?',(cid,)):
            out.append(dict(origem='analysis',id=id,kind=kind,sha256=sha,filename=name,created_at=at,url=(f'/api/v4/company/{cid}/fiscal/evidence/{sha}' if kind=='fiscal' else f'/api/v5/company/{cid}/analysis/{id}')))
        from hub_v08 import _movement_table
        _movement_table(db)
        for sha,name,at in db.execute('SELECT sha256,filename,created_at FROM v082_movement_results WHERE company_id=?',(cid,)):
            out.append(dict(origem='movimento',id=sha,kind='movimento',sha256=sha,filename=name,created_at=at,url=f'/api/v5/company/{cid}/movement-file/{sha}'))
    return {'documents':sorted(out,key=lambda x:x['created_at'],reverse=True)}

@router.get('/company/{company_id}/{kind}/{record_id}')
def original(company_id:str,kind:str,record_id:str,req:Request):
    _local(req,False);cid=only(company_id)
    if kind=='movement-file':
        if not re.fullmatch('[a-f0-9]{64}',record_id):raise HTTPException(404)
        path=hub_api.STORE/'movement_files'/cid/(record_id+'.pdf')
        with _db() as db:company_record(db,cid)
        if not path.is_file():raise HTTPException(404)
        return FileResponse(path,filename='comparativo.pdf',media_type='application/pdf')
    if kind not in ('source','analysis'):raise HTTPException(404)
    table,folder=('v08_sources','sources') if kind=='source' else ('analysis_v1','analysis_files')
    with _db() as db:
        company_record(db,cid);tables(db);source_tables(db)
        row=db.execute(f'SELECT sha256,filename FROM {table} WHERE company_id=? AND id=?',(cid,record_id)).fetchone()
    if not row:raise HTTPException(404,'Documento ausente nesta empresa')
    path=hub_api.STORE/folder/cid/(row[0].split('#')[0]+'.bin')      # v3.0.20: parte de relatório com várias contas
    if not path.is_file():raise HTTPException(404,'Original indisponível')
    return FileResponse(path,filename=row[1],media_type='application/octet-stream')

def recon_data(cid,db):
    from reconciliation_v08 import suggest
    source_tables(db);make_tables(db);tables(db)
    bank=[];finance=[]
    for uid,rows,meta in db.execute("SELECT u.id,e.rows_json,u.metadata_json FROM uploads u JOIN extractions e ON e.upload_id=u.id AND e.company_id=u.company_id WHERE u.company_id=? AND u.kind='bank'",(cid,)):
        m=json.loads(meta)
        for r in json.loads(rows):bank.append({'company_id':cid,'id':uid+':'+r['referencia'],'account_id':m.get('bank_id'),'date':r['data'],'amount':str(dec(r['valor'])),'description':r.get('descricao',''),'document_ref':r.get('documento','')})
    for uid,rows in db.execute("SELECT id,rows_json FROM v08_sources WHERE company_id=? AND kind='finance'",(cid,)):
        for i,r in enumerate(json.loads(rows)):finance.append({'company_id':cid,'id':uid+':'+str(i),'payment_date':r['data'],'amount':str(dec(r['valor'])),'document_ref':r.get('documento',''),'description':r.get('descricao','')})
    allocated={r[0] for r in db.execute('SELECT reference FROM allocations_v1 WHERE company_id=?',(cid,))}
    pending_bank=[b for b in bank if b['id'] not in allocated];pending_fin=[f for f in finance if f['id'] not in allocated]
    suggestions=suggest(pending_bank,pending_fin)
    from reconciliation_v1 import enrich
    many,transfers=enrich(suggestions,pending_bank,pending_fin)
    bmap={b['id']:b for b in bank};fmap={f['id']:f for f in finance}
    for s in suggestions:
        s['bank']=bmap[s['bank_id']]
        for c in s['candidates']:c['finance']=fmap[c['financial_id']]
        s['reason']='Mesmo valor com sinal e data próxima; referência é evidência adicional, nunca aprovação automática.'
    approvals=[dict(zip(('id','bank_ids','finance_ids','evidence_id','reason','created_at'),r)) for r in db.execute('SELECT id,bank_ids,finance_ids,evidence_id,reason,created_at FROM matches_v1 WHERE company_id=?',(cid,))]
    return bank,finance,{'suggestions':suggestions,'many_to_one':many,'transfers':transfers,'approvals':approvals,'unmatched_finance':pending_fin,
       'bank_rows':len(bank),'financial_rows':len(finance),'supports':[{'id':a,'filename':b} for a,b in db.execute("SELECT id,filename FROM v08_sources WHERE company_id=? AND kind IN ('support','payroll')",(cid,))]}

@router.get('/company/{company_id}/reconciliation')
def reconciliation(company_id:str,req:Request):
    _local(req,False);cid=only(company_id);ensure_plan(cid)
    with _db() as db:return recon_data(cid,db)[2]

@router.post('/company/{company_id}/approve')
async def approve(company_id:str,req:Request):
    _local(req);cid=only(company_id);ensure_plan(cid);obj=await req.json()
    bids=obj.get('bank_ids',[]);fids=obj.get('finance_ids',[]);reason=str(obj.get('reason','')).strip();evidence=str(obj.get('evidence_id',''))
    if not bids or not fids or len(bids)>20 or len(fids)>20 or len(set(bids))!=len(bids) or len(set(fids))!=len(fids) or len(reason)<10 or obj.get('confirmed') is not True:raise HTTPException(422,'Selecione fontes e justifique a aprovação (mínimo 10 caracteres)')
    with _db() as db:
        bank,finance,data=recon_data(cid,db);bm={r['id']:r for r in bank};fm={r['id']:r for r in finance}
        if any(x not in bm for x in bids) or any(x not in fm for x in fids):raise HTTPException(409,'Fonte ausente nesta empresa')
        if len({bm[x]['account_id'] for x in bids})!=1:raise HTTPException(409,'Selecione movimentos da mesma conta')
        if sum((dec(bm[x]['amount']) for x in bids))!=sum((dec(fm[x]['amount']) for x in fids)):raise HTTPException(409,'Totais diferentes: pagamento parcial/diferença exige revisão; aprovação bloqueada')
        if not any(x['id']==evidence for x in data['supports']):raise HTTPException(409,'Selecione documento comprobatório da empresa')
        match=secrets.token_urlsafe(16)
        import sqlite3
        try:
            for kind,ids in [('bank',bids),('finance',fids)]:
                for ref in ids:db.execute('INSERT INTO allocations_v1 VALUES (?,?,?,?)',(cid,kind,ref,match))
            db.execute('INSERT INTO matches_v1 VALUES (?,?,?,?,?,?,?)',(match,cid,json.dumps(bids),json.dumps(fids),evidence,reason,datetime.now(timezone.utc).isoformat()))
        except sqlite3.IntegrityError:raise HTTPException(409,'Uma das fontes já foi aprovada; não será usada novamente')
    return {'approved':True,'id':match}

@router.get('/backup')
def backup(req:Request):
    _local(req,False)
    from backup_v1 import create_backup
    return Response(create_backup(),media_type='application/zip',headers={'Content-Disposition':'attachment; filename="DMF_backup.zip"'})

@router.post('/company/{company_id}/review')
async def queue_review(company_id:str,req:Request):
    _local(req);cid=only(company_id);version=ensure_plan(cid)['version_id'];form=await req.form(max_files=1,max_fields=3)
    try:
        f=form.get('file');reason=str(form.get('reason','')).strip()
        if not f or len(reason)<8:raise HTTPException(422,'Selecione documento e descreva a pendência')
        raw=await f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise HTTPException(413,'Máximo 15 MB')
        digest=hashlib.sha256(raw).hexdigest();folder=hub_api.STORE/'analysis_files'/cid;folder.mkdir(parents=True,exist_ok=True)
        dst=folder/(digest+'.bin')
        if not dst.exists():dst.write_bytes(raw)
        with _db() as db:
            tables(db)
            db.execute('INSERT OR IGNORE INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)',(secrets.token_urlsafe(16),cid,'revisao_pendente',digest,version,Path(f.filename).name,json.dumps({'reason':reason,'status':'PENDENTE','rows':[]}),datetime.now(timezone.utc).isoformat()))
        return {'saved':True,'status':'PENDENTE','note':'Original arquivado para revisão. Nenhum movimento extraído.'}
    finally:await form.close()

@router.get('/company/{company_id}/fiscal-latest')
def fiscal_latest(company_id:str,req:Request):
    _local(req,False);cid=only(company_id);version=ensure_plan(cid)['version_id']
    with _db() as db:
        tables(db)
        r=db.execute('SELECT result_json FROM analysis_v1 WHERE company_id=? AND plan_version=? AND kind="fiscal" ORDER BY created_at DESC LIMIT 1',(cid,version)).fetchone()
    return {'has_result':bool(r),**(json.loads(r[0]) if r else {})}
