"""Company-isolated Domínio Acompanhamento de Entradas/Saídas upload.

Fiscal evidence is never converted into a bank cash transaction or settlement.
Preview is read-only and save requires the same source SHA and operator attestation.
"""
from __future__ import annotations
import hashlib,json,secrets,os
from functools import lru_cache
from datetime import datetime,timezone
from pathlib import Path
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import FileResponse
from hub_api import _db,_local,STORE
from hub_setup import only,company_record
from hub_v08 import ensure_plan
from dominio_entradas_saidas_v107 import parse_dominio_ledger_pdf
router=APIRouter(prefix='/api/v10')
MAX=15*1024*1024

@lru_cache(maxsize=2)
def _parse_cached(raw,kind):
    """Short-lived in-process preview reuse for byte-identical files; no disk cache."""
    return parse_dominio_ledger_pdf(raw,expected_kind=kind)

def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS dominio_fiscal_docs_v107 (
       id TEXT PRIMARY KEY, company_id TEXT NOT NULL,kind TEXT NOT NULL,
       sha256 TEXT NOT NULL,filename TEXT NOT NULL,metadata_json TEXT NOT NULL,
       rows_json TEXT NOT NULL, saved_at TEXT NOT NULL,
       UNIQUE(company_id,kind,sha256))''')
    db.execute('CREATE INDEX IF NOT EXISTS idx_dominio_fiscal_company_v107 ON dominio_fiscal_docs_v107(company_id,kind,saved_at)')

async def _parse_file(cid,req):
    form=await req.form(max_files=1,max_fields=5)
    try:
        up=form.get('file');kind=str(form.get('kind') or '')
        if not up or not str(up.filename).lower().endswith('.pdf'):raise HTTPException(422,'Selecione o PDF de Acompanhamento de Entradas ou Saídas do sistema contábil')
        if kind not in ('entradas','saidas'):raise HTTPException(422,'Selecione Entradas ou Saídas')
        raw=await up.read(MAX+1)
        if len(raw)>MAX:raise HTTPException(413,'Arquivo excede 15 MB')
        try:data=_parse_cached(raw,kind)
        except ValueError as e:raise HTTPException(422,str(e)) from e
        with _db() as db:real_cnpj=company_record(db,cid)[0]
        if data['metadata']['cnpj']!=real_cnpj:raise HTTPException(409,'CNPJ fiscal diferente da empresa ativa')
        return raw,data,Path(up.filename).name[:200],str(form.get('confirmed_hash') or ''),str(form.get('confirm_review') or '')
    finally:await form.close()

@router.post('/company/{company_id}/dominio/inspect')
async def inspect(company_id:str,req:Request):
    _local(req);cid=only(company_id);ensure_plan(cid)
    raw,data,name,_,_=await _parse_file(cid,req)
    return {'preview_only':True,'saved':False,'sha256':hashlib.sha256(raw).hexdigest(),
     'filename':name,'kind':data['kind'],'metadata':data['metadata'],
     'sample':data['rows'][:18], 'requires_review':True,
     'instruction':'Revise documento, fornecedor, notas e linhas com colunas sobrepostas. Nota fiscal não prova pagamento.'}

@router.post('/company/{company_id}/dominio/save')
async def save(company_id:str,req:Request):
    _local(req);cid=only(company_id);ensure_plan(cid)
    raw,data,name,sha,confirm=await _parse_file(cid,req)
    digest=hashlib.sha256(raw).hexdigest()
    if sha!=digest or confirm!='true':raise HTTPException(409,'Prévia desatualizada ou revisão não confirmada. Pré-visualize e confirme o arquivo antes de salvar.')
    if not data['metadata']['layout_homologated']:
        raise HTTPException(409,'Saídas: layout ainda não homologado com amostra real; prévia disponível, salvamento bloqueado.')
    dirname=STORE/'dominio_fiscal_docs'/cid
    dirname.mkdir(parents=True,exist_ok=True)
    dest=dirname/(digest+'.pdf')
    if not dest.exists():
        tmp=dirname/('.'+secrets.token_hex(10)+'.tmp')
        with tmp.open('xb') as o:o.write(raw)
        os.replace(tmp,dest)
    new_id=secrets.token_urlsafe(16)
    with _db() as db:
        _schema(db);db.execute('INSERT OR IGNORE INTO dominio_fiscal_docs_v107 VALUES (?,?,?,?,?,?,?,?)',(
         new_id,cid,data['kind'],digest,name,json.dumps(data['metadata'],ensure_ascii=False),
         json.dumps(data['rows'],ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
        r=db.execute('''SELECT id FROM dominio_fiscal_docs_v107 WHERE company_id=? AND kind=? AND sha256=?''',(cid,data['kind'],digest)).fetchone()
    _parse_cached.cache_clear()  # discard raw fiscal bytes after successful storage
    return {'saved':True,'id':r[0],'duplicate':r[0]!=new_id,'metadata':data['metadata'],
            'warning':'ARQUIVADO COMO DOCUMENTO FISCAL, não pagamento nem recebimento bancário.'}

@router.get('/company/{company_id}/dominio/reports')
def reports(company_id:str,req:Request):
    _local(req,False);cid=only(company_id);ensure_plan(cid)
    with _db() as db:
        company_record(db,cid);_schema(db)
        rs=list(db.execute('''SELECT id,kind,filename,metadata_json,saved_at FROM dominio_fiscal_docs_v107
          WHERE company_id=? ORDER BY saved_at DESC''',(cid,)))
    return {'reports':[{'id':x[0],'kind':x[1],'filename':x[2], 'metadata':json.loads(x[3]),'saved_at':x[4]} for x in rs],
            'cash_movements_created':0,'accounting_entries_created':0}

@router.get('/company/{company_id}/dominio/document/{doc_id}')
def original(company_id:str,doc_id:str,req:Request):
    _local(req,False);cid=only(company_id);ensure_plan(cid)
    with _db() as db:
        _schema(db);company_record(db,cid)
        row=db.execute('SELECT filename,sha256 FROM dominio_fiscal_docs_v107 WHERE company_id=? AND id=?',(cid,doc_id)).fetchone()
    if not row:raise HTTPException(404,'Relatório não pertence à empresa ativa')
    original=STORE/'dominio_fiscal_docs'/cid/(row[1]+'.pdf')
    if not original.exists():raise HTTPException(404,'Original fiscal indisponível')
    return FileResponse(original,filename=row[0],media_type='application/pdf')
