"""DMF v1.0.3: secure, non-mutating operational coverage and finance preview.
No AI calls, no client secrets and no accounting postings.
"""
from starlette.concurrency import run_in_threadpool as _rtp
import json
from fastapi import APIRouter, HTTPException, Request
from hub_api import _db, _local
from hub_setup import only, company_record
from hub_v08 import ensure_plan, source_tables
from hub_v1 import tables, recon_data
from hub_imports import MAX_BYTES, process, xlsx_rows, csv_rows, _pdf_text
router = APIRouter(prefix='/api/v7')

@router.get('/company/{company_id}/readiness')
def readiness(company_id: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    ensure_plan(cid)
    with _db() as db:
        company_record(db, cid)
        source_tables(db); tables(db)
        bank = list(db.execute("SELECT filename,metadata_json,imported_at FROM uploads WHERE company_id=? AND kind='bank' ORDER BY imported_at DESC",(cid,)))
        sources = list(db.execute('SELECT kind,filename,metadata_json,imported_at FROM v08_sources WHERE company_id=? ORDER BY imported_at DESC',(cid,)))
        matches = db.execute('SELECT COUNT(*) FROM matches_v1 WHERE company_id=?',(cid,)).fetchone()[0]
        bank_rows, finance_rows, rec = recon_data(cid, db)
    categories = {'bank':len(bank),'finance':0,'payroll':0,'support':0}
    latest = {}
    cover = {}
    for filename, meta, at in bank:
        m = json.loads(meta)
        cover.setdefault('bank',[]).append({'file':filename,'start':m.get('start'),'end':m.get('end'),'count':m.get('count'),'bank':m.get('bank'),'account':m.get('account')})
        latest['bank'] = max(latest.get('bank',''),at)
    for kind,filename,meta,at in sources:
        categories[kind] = categories.get(kind,0)+1
        m = json.loads(meta)
        latest[kind] = max(latest.get(kind,''),at)
        cover.setdefault(kind,[]).append({'file':filename,'start':m.get('start'),'end':m.get('end'),'count':m.get('count'),'periods':m.get('periods')})
    missing=[]
    if not bank: missing.append('Importar extratos bancários das contas e competências a conciliar')
    if not categories['finance']: missing.append('Importar relatório financeiro com títulos e baixas, incluindo identificadores')
    if not categories['support']: missing.append('Vincular comprovantes/notas/guias a cada liquidação examinada')
    if not categories['payroll']: missing.append('Importar Relação de Líquidos se houver pagamentos de folha no escopo')
    missing += ['Validar cobertura do período, pagamentos parciais, estornos e taxas antes de concluir',
                'SIEG não autenticado: notas fiscais não estão automaticamente disponíveis',
                'O mecanismo atual não verifica integralmente vínculo título × banco × comprovante; aprovação é revisão humana']
    return {'company_id':cid,'sources':categories,'coverage':cover,'last_import':latest,
       'bank_movements':len(bank_rows),'finance_rows':len(finance_rows),'suggestions':len(rec.get('suggestions',[])),
       'approvals':matches,'sieg_live':False,'full_reconciliation_verified':False,
       'readiness':'SEM FONTES' if not bank and not categories['finance'] else 'PARCIAL / REVISÃO OBRIGATÓRIA',
       'missing':missing,'method':'Cobertura por documentos arquivados; totais não demonstram conciliação comprovada.'}

@router.post('/company/{company_id}/finance/inspect')
async def inspect_finance(company_id: str, req: Request):
    _local(req)
    cid = only(company_id)
    ensure_plan(cid)
    with _db() as db: company_record(db,cid)
    form=await req.form(max_files=1,max_fields=4)
    try:
        f=form.get('file')
        if not f: raise HTTPException(422,'Selecione um relatório financeiro PDF, CSV ou XLSX')
        raw=await f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise HTTPException(413,'Arquivo excede 15 MB')
        try: result=await _rtp(process,raw,f.filename,'finance')
        except Exception as exc:
            from ensinar_v202 import classificar
            info=classificar(exc)
            if info['codigo']=='interno':
                import logging;logging.getLogger('saldovera').exception('Erro interno na leitura do financeiro (ref %s)',info.get('referencia'))
            extra=[]
            if info['codigo']=='tipo_errado':raw=b''      # não precisa de amostra: o tipo já foi reconhecido
            try:
                if f.filename.lower().endswith('.xlsx'): extra=xlsx_rows(raw)[:10]
                elif f.filename.lower().endswith('.csv'): extra=csv_rows(raw)[:10]
                elif f.filename.lower().endswith('.pdf'): extra=[{'page':i+1,'text':(t or '')[:350]} for i,t in enumerate(_pdf_text(raw,3)[:3])]
            except Exception:pass
            return {'valid':False,'reason':info['mensagem'],'codigo':info['codigo'],'detectado':info.get('detectado',''),'pode_ensinar':info['pode_ensinar'],'titulo':info['titulo'],'sample':[[str(v)[:90] for v in row[:12]] if isinstance(row,list) else row for row in extra],
              'instructions':'Confira data de pagamento/baixa, identificador do título, valor e escopo. Se a leitura não for homologada, nenhum registro será salvo.'}
        r=result.get('rows') or []
        # v3.0.90: CNPJ de outra empresa (raiz diferente) — a prévia pergunta se é do mesmo grupo
        try:
            import grupo_cnpj_v3090 as _GC
            with _db() as db:
                outro=_GC.situacao(db,cid,company_record(db,cid)[0],result.get('metadata') or {})
            if outro:(result.setdefault('metadata',{}))['cnpj_outro']=outro
        except Exception:pass
        return {'valid':True,'metadata':result.get('metadata') or {},'sample':r[:15],
           'rows_count':len(r),'warnings':result.get('metadata',{}).get('warnings',[]),
           'instructions':'Prévia não salva. Revise valores, datas, referência e empresa; só então confirme a importação.'}
    finally:await form.close()
