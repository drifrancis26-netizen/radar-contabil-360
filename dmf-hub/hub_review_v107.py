"""DMF v1.0.7: company-scoped intelligent confrontation + explicit human reviews.

Strong exact-date/amount matches are classified automatically, but never posted,
settled or considered approved until an operator explicitly confirms. This table
is distinct from the v1 approved allocations and does not affect accounting.
"""
from __future__ import annotations
from texto_pt import seguro
import csv, hashlib, io, json, re, secrets, sqlite3
from collections import defaultdict, OrderedDict
from datetime import datetime, timezone
from decimal import Decimal
from threading import Lock
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from hub_api import _db,_local
from hub_setup import only,company_record,make_tables
from hub_v08 import ensure_plan,source_tables
from hub_imports import dec
from hub_crosscheck_v104 import _suggest_groups
router=APIRouter(prefix='/api/v10')

TRANSFER=re.compile(r'\b(?:TRANSF(?:ERENCIA|\.)?|MESMA TITULARIDADE|ENTRE CONTAS|RESGATE|APLICACAO)\b',re.I)

def _iso(s):
    try:return datetime.fromisoformat(s).date().isoformat()
    except (ValueError,TypeError):return str(s or '')

def _cent(value):
    v=dec(value)*100
    if v!=v.to_integral_value():raise ValueError('Movimento sem valor exato em centavos')
    return int(v)

def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS review_decisions_v107 (
       company_id TEXT NOT NULL, bank_upload_id TEXT NOT NULL,finance_source_id TEXT NOT NULL,
       bank_row INTEGER NOT NULL,finance_row INTEGER NOT NULL,status TEXT NOT NULL,
       rationale TEXT NOT NULL, reviewed_at TEXT NOT NULL, reviewer TEXT NOT NULL,
       PRIMARY KEY(company_id,bank_upload_id,finance_source_id,bank_row,finance_row))''')
    db.execute('''CREATE UNIQUE INDEX IF NOT EXISTS idx_review_bank_confirm_v107 ON review_decisions_v107
       (company_id,bank_upload_id,bank_row) WHERE status='CONFIRMADO' ''')
    db.execute('''CREATE UNIQUE INDEX IF NOT EXISTS idx_review_fin_confirm_v107 ON review_decisions_v107
       (company_id,finance_source_id,finance_row) WHERE status='CONFIRMADO' ''')
    db.execute('''CREATE TABLE IF NOT EXISTS review_audit_v107 (
       id TEXT PRIMARY KEY, company_id TEXT NOT NULL,bank_upload_id TEXT NOT NULL,
       finance_source_id TEXT NOT NULL,bank_row INTEGER NOT NULL,finance_row INTEGER NOT NULL,
       action TEXT NOT NULL,rationale TEXT NOT NULL, reviewed_at TEXT NOT NULL,
       reviewer TEXT NOT NULL, source_fingerprint TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS idx_review_audit_company_v107 ON review_audit_v107(company_id,reviewed_at)')

def _load(db,cid,bank_id,fin_id):
    make_tables(db);source_tables(db);company_record(db,cid)
    banks=list(db.execute('''SELECT u.id,u.filename,u.sha256,u.metadata_json,e.upload_id FROM uploads u
        JOIN extractions e ON e.upload_id=u.id AND e.company_id=u.company_id
        WHERE u.company_id=? AND u.kind='bank' ORDER BY u.imported_at DESC''',(cid,)))
    finances=list(db.execute("SELECT id,filename,sha256,metadata_json FROM v08_sources WHERE company_id=? AND kind='finance' ORDER BY imported_at DESC",(cid,)))
    sources={'banks':[{'id':x[0],'filename':x[1],'metadata':json.loads(x[3])} for x in banks],
             'financial':[{'id':x[0],'filename':x[1],'metadata':json.loads(x[3])} for x in finances]}
    if not bank_id and len(banks)==1:bank_id=banks[0][0]
    if not fin_id and len(finances)==1:fin_id=finances[0][0]
    if not bank_id or not fin_id:return None,None,None,sources
    b=next((x for x in banks if x[0]==bank_id),None)
    f=next((x for x in finances if x[0]==fin_id),None)
    if not b or not f:raise HTTPException(404,'Fonte não pertence à empresa ativa')
    bm=json.loads(b[3]);fm=json.loads(f[3]);
    import financeiro_compartilhado_v368 as _FC   # v3.0.68: o financeiro pode estar ligado a várias contas
    if not bm.get('bank_id') or not _FC.aceita_conta(fm,bm['bank_id']):
        raise HTTPException(409,'Extrato e financeiro devem pertencer à mesma conta bancária confirmada')
    from extrato_unico_v1910 import eh_do_extrato
    derivado = eh_do_extrato(fm)
    if derivado and fm.get('bank_upload_id') != b[0]:
        raise HTTPException(409, 'O modo só extrato pertence a outro extrato. Selecione o arquivo que o originou.')
    # v3.0.45: e ao mesmo mês. Dias em comum precisam cobrir ao menos metade do período mais curto; assim o financeiro
    #   de janeiro (que vai até 02/02) nunca é conciliado com o extrato de fevereiro. O modo só financeiro é o próprio par.
    if not derivado and bm.get('finance_source_id')!=f[0] and bm.get('start') and fm.get('start'):
        from datetime import date
        def _d(v):
            try:return date.fromisoformat(str(v)[:10])
            except ValueError:return None
        a0,a1,b0,b1=_d(bm.get('start')),_d(bm.get('end') or bm.get('start')),_d(fm.get('start')),_d(fm.get('end') or fm.get('start'))
        if all((a0,a1,b0,b1)):
            comum=(min(a1,b1)-max(a0,b0)).days+1
            curto=min((a1-a0).days,(b1-b0).days)+1
            if comum<=0 or comum*2<curto:
                raise HTTPException(409,f'Extrato ({a0:%d/%m/%Y} a {a1:%d/%m/%Y}) e financeiro ({b0:%d/%m/%Y} a {b1:%d/%m/%Y}) '
                                        'são de meses diferentes: importe o extrato do mesmo mês ou use o modo só financeiro.')
    raw=json.dumps([cid,b[0],b[2],f[0],f[2]],separators=(',',':'))
    fingerprint=hashlib.sha256(raw.encode('utf-8')).hexdigest()
    b_row = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid,b[0])).fetchone()
    f_row = db.execute('SELECT rows_json FROM v08_sources WHERE company_id=? AND id=?', (cid,f[0])).fetchone()
    if not b_row or not f_row:
        raise HTTPException(404,'A fonte foi removida. Selecione os arquivos novamente.')
    bjson, fjson = b_row[0], f_row[0]
    return (b[:4]+(bjson,),json.loads(bjson)),(f+(fjson,),json.loads(fjson)),fingerprint,sources

def _normalize_description(x):
    return re.sub(r'[^A-Z0-9 ]','',str(x or '').upper())

def _build(braw,fraw):
    bx=defaultdict(list);fx=defaultdict(list)
    for i,r in enumerate(braw):bx[(_iso(r['data']),_cent(r['valor']))].append((i,r))
    for i,r in enumerate(fraw):fx[(_iso(r['data']),_cent(r['valor']))].append((i,r))
    strong=[];review=[];ambiguous=[];only_bank=[];only_fin=[]
    for key,entries in bx.items():
        opposite=fx.get(key,[])
        if len(entries)==1 and len(opposite)==1:
            bi,b=entries[0];fi,f=opposite[0];amount=key[1]
            descb=b.get('descricao','');descf=f.get('descricao','')
            transfer=bool(TRANSFER.search(descb+' '+descf))
            same_doc=bool(f.get('documento') and b.get('documento') and str(f['documento']).strip()==str(b['documento']).strip())
            score=98 if same_doc else 94
            if transfer:score=72
            item={'bank_row':bi,'finance_row':fi,'date':key[0],
                  'amount':str(Decimal(amount)/100),'bank_description':descb,
                  'financial_description':descf,'financial_party':f.get('pessoa',''),
                  'financial_document':f.get('documento',''),'financial_origin':f.get('localizador_origem') or f.get('referencia',''),
                  'score':score,'confidence':'ELEVADA' if not transfer else 'TRANSFERENCIA_A_REVISAR',
                  'reasons':['Mesma empresa e conta bancária','Data de movimento idêntica','Valor em centavos e sinal idênticos','Correspondência 1:1 sem duplicidade']+
                    (['Número de documento idêntico'] if same_doc else [])+
                    (['Possível transferência intercontas: confirmar outra conta e não duplicar'] if transfer else []),
                  'status':'REGRA_FORTE' if not transfer else 'REVISAO_OBRIGATORIA'}
            (review if transfer else strong).append(item)
        elif opposite:
            ambiguous.append({'date':key[0],'amount':str(Decimal(key[1])/100),
               'bank_rows':[i for i,_ in entries],'finance_rows':[i for i,_ in opposite],
               'reason':'Mesmo valor e data em movimentos repetidos; não selecionar correspondência arbitrária.'})
        else:
            only_bank.extend({'row':i,'date':key[0],'amount':str(Decimal(key[1])/100),
             'description':b.get('descricao',''),'document':b.get('documento','')} for i,b in entries)
    for key,entries in fx.items():
        if key not in bx:
            only_fin.extend({'row':i,'date':key[0],'amount':str(Decimal(key[1])/100),
             'description':f.get('descricao',''),'document':f.get('documento',''),
             'origin':f.get('localizador_origem','')} for i,f in entries)
    groups=_suggest_groups(only_bank,only_fin)
    # v1.0.8 — sugestões residuais (centavos / soma no mesmo dia) só sobre o que
    # continua sem par após 1:1 e N:1. Leitura apenas; não altera as listas acima.
    from reconciliation_residual_v108 import sugerir_residuais
    g_bank={g['bank_row'] for g in groups};g_fin={i for g in groups for i in g.get('finance_rows',[])}
    residual=sugerir_residuais([x for x in only_bank if x['row'] not in g_bank],[x for x in only_fin if x['row'] not in g_fin],ambiguos=ambiguous)
    # v3.0.32 — data próxima, nome no histórico, tarifa, sinal invertido, digitação (só sugestão, candidato único)
    from reconciliation_proximos_v332 import sugerir as _proximos
    r_b={b for x in residual for b in x['bank_rows']};r_f={f for x in residual for f in x['finance_rows']}
    novos=_proximos(only_bank,only_fin,braw,fraw,ambiguos=ambiguous,usados_b=g_bank|r_b,usados_f=g_fin|r_f)
    # par resolvido pelo nome sai do "lote do dia" (os dois lados perdem o mesmo valor: o lote continua fechando)
    nb={b for x in novos if x['tipo']=='NOME_NO_HISTORICO' for b in x['bank_rows']};nf={f for x in novos if x['tipo']=='NOME_NO_HISTORICO' for f in x['finance_rows']}
    if nb:
        ajust=[]
        for x in residual:
            if x.get('tipo')=='LOTE_DO_DIA' and (nb&set(x['bank_rows']) or nf&set(x['finance_rows'])):
                x=dict(x,bank_rows=[b for b in x['bank_rows'] if b not in nb],finance_rows=[f for f in x['finance_rows'] if f not in nf])
                tb=sum(_cent(braw[b]['valor']) for b in x['bank_rows']);tf=sum(_cent(fraw[f]['valor']) for f in x['finance_rows'])
                if not x['bank_rows'] or not x['finance_rows']:continue
                x.update(bank_total=str(Decimal(tb)/100),finance_total=str(Decimal(tf)/100),diferenca=str(Decimal(tb-tf)/100))
            ajust.append(x)
        residual=ajust
    residual=residual+novos
    for x in (strong,review):x.sort(key=lambda v:(v['date'],v['bank_row']),reverse=True)
    return {'strong':strong,'review':review,'ambiguous':ambiguous,'only_bank':only_bank,
            'only_finance':only_fin,'groups':groups,'residual':residual,'count_bank':len(braw),'count_finance':len(fraw)}

# v3.0.44: o confronto (_build) só depende das linhas do extrato e do financeiro, que não mudam ao aprovar.
#   Com 3279 linhas (Safra) levava ~2 s por vez e cada aprovação refazia 2-3 vezes. Guarda os 8 últimos pelo
#   hash das próprias linhas (qualquer mudança nelas gera outra chave) e devolve sempre uma cópia.
_BUILD_CACHE=OrderedDict()
_BUILD_CACHE_LOCK=Lock()
def _build_memo(braw_json,fraw_json,braw,fraw):
    import copy
    k=hashlib.sha256((braw_json or '').encode('utf-8')+b'|'+(fraw_json or '').encode('utf-8')).hexdigest()
    with _BUILD_CACHE_LOCK:
        cached = _BUILD_CACHE.get(k)
        if cached is not None:
            _BUILD_CACHE.move_to_end(k)
    if cached is not None:
        return copy.deepcopy(cached)
    r = _build(braw,fraw)
    snapshot = copy.deepcopy(r)
    with _BUILD_CACHE_LOCK:
        _BUILD_CACHE[k] = snapshot
        while len(_BUILD_CACHE) > 8:
            _BUILD_CACHE.popitem(last=False)
    return r

def _result(db,cid,bid,fid,*,detalhar=True):
    _schema(db)
    b,f,fingerprint,sources=_load(db,cid,bid,fid)
    if not b:return {'ready':False,'sources':sources,'reason':'Selecione o extrato e o financeiro da mesma conta.'}
    import financeiro_compartilhado_v368 as _FC
    _fraw,_fjson,_info=_FC.aplicar(db,cid,json.loads(b[0][3]),f[0][0],json.loads(f[0][3]),f[1],f[0][4],b[1])
    r=_build_memo(b[0][4],_fjson,b[1],_fraw)
    _FC.finalizar(r,_info,{x['row'] for x in (_info or {}).get('outra_conta',[])});r['ready']=True;r['sources']=sources;r['bank_upload_id']=b[0][0];r['finance_source_id']=f[0][0];r['source_fingerprint']=fingerprint
    if not detalhar:
        return r
    decisions=list(db.execute('''SELECT bank_row,finance_row,status,rationale,reviewed_at FROM review_decisions_v107
      WHERE company_id=? AND bank_upload_id=? AND finance_source_id=?''',(cid,b[0][0],f[0][0])))
    saved={(x[0],x[1]):{'status':x[2],'rationale':x[3],'reviewed_at':x[4]} for x in decisions}
    # Available auxiliary sources are evidence counts, not inferred payments.
    support=list(db.execute("SELECT kind,COUNT(*) FROM v08_sources WHERE company_id=? AND kind IN ('support','payroll') GROUP BY kind",(cid,)))
    r['auxiliary_sources']={'support':0,'payroll':0,'dominio_fiscal':0}
    r['auxiliary_sources'].update(dict(support))
    # Fiscal number + exact monetary value + direction are an optional
    # DOCUMENTARY HINT only. Fiscal date is never equated to settlement date.
    from hub_fiscal_docs_v107 import _schema as _fiscal_schema
    _fiscal_schema(db)
    fiscal=db.execute('SELECT id,kind,rows_json FROM dominio_fiscal_docs_v107 WHERE company_id=?',(cid,)).fetchall()
    r['auxiliary_sources']['dominio_fiscal']=len(fiscal)
    fiscal_index=defaultdict(list)
    for docid,kind,blob in fiscal:
        for doc in json.loads(blob):
            note=str(doc.get('nota') or '').strip()
            if note and note.isdigit():
                fiscal_index[(note,_cent(doc['valor_contabil']))].append((docid,kind,doc))
    for item in r['strong']+r['review']:
        item['decision']=saved.get((item['bank_row'],item['finance_row']),{'status':'PENDENTE'})
        doc_ref=str(item['financial_document'] or '').strip()
        ref_digits=re.fullmatch(r'(?:NF\s*)?(\d+)',doc_ref,re.I)
        item['fiscal_evidence']=[]
        if ref_digits:
            amount=abs(_cent(item['amount']))
            for document_id,kind,doc in fiscal_index.get((ref_digits.group(1),amount),[]):
                # Entrada fiscal = vendor purchase, only evidence for a bank debit;
                # Saída fiscal = sale, only evidence for a bank credit.
                if (kind=='fiscal_entradas')!=(_cent(item['amount'])<0):continue
                if doc['data_emissao']>item['date']:continue
                item['fiscal_evidence'].append({'report_id':document_id,'direction':kind,
                    'note':doc['nota'],'issue_date':doc['data_emissao'],
                    'value':doc['valor_contabil'],'origin':doc['origem'],
                    'warning':'Nota fiscal localizada: NÃO comprova baixa bancária.'})
                if len(item['fiscal_evidence'])>=10:break
    r['confirmed_count']=sum(x[2]=='CONFIRMADO' for x in decisions)
    r['rejected_count']=sum(x[2]=='REJEITADO' for x in decisions)
    r['strong_pending_count']=sum(x['decision']['status']=='PENDENTE' for x in r['strong'])
    r['scope_warning']='Correspondência forte é classificação técnica, não prova de pagamento; aprovação humana não gera baixa nem lançamento.'
    return r

@router.get('/company/{company_id}/review')
def review(company_id:str,req:Request,bank_upload_id:str='',finance_source_id:str=''):
    _local(req,False);cid=only(company_id);ensure_plan(cid)
    with _db() as db:return _result(db,cid,bank_upload_id,finance_source_id)

@router.post('/company/{company_id}/review/decision')
async def decide(company_id:str,req:Request):
    _local(req);cid=only(company_id);ensure_plan(cid)
    obj=await req.json()
    action=obj.get('action');pairs=obj.get('pairs');rationale=str(obj.get('rationale') or '').strip()
    if action not in ('CONFIRMAR','REJEITAR','REABRIR') or obj.get('confirmed') is not True:
        raise HTTPException(422,'Confirme explicitamente a decisão do operador')
    if not isinstance(pairs,list) or not 1<=len(pairs)<=200:
        raise HTTPException(422,'Selecione entre 1 e 200 correspondências')
    if len(rationale)<12 or len(rationale)>2000:raise HTTPException(422,'Justificativa de 12 a 2000 caracteres obrigatória')
    bid=str(obj.get('bank_upload_id') or '');fid=str(obj.get('finance_source_id') or '')
    with _db() as db:
        r=_result(db,cid,bid,fid)
        if not r['ready']:raise HTTPException(409,'Fontes ausentes')
        if r['source_fingerprint']!=obj.get('source_fingerprint'):
            raise HTTPException(409,'Fontes alteradas; execute novamente o confronto antes da decisão')
        eligible={(x['bank_row'],x['finance_row']):x for x in r['strong']+r['review']}
        selected=[]
        for pair in pairs:
            if not isinstance(pair,dict):raise HTTPException(422,'Seleção inválida')
            bidx=pair.get('bank_row');fidx=pair.get('finance_row')
            if type(bidx) is not int or type(fidx) is not int or (bidx,fidx) not in eligible:
                raise HTTPException(409,'Correspondência não é única e exata nesta seleção')
            selected.append((bidx,fidx))
        if len(set(selected))!=len(selected):raise HTTPException(409,'Linha duplicada na seleção')
        if action=='CONFIRMAR' and len(selected)>1 and any(eligible[p]['status']!='REGRA_FORTE' for p in selected):
            raise HTTPException(409,'Transferências ou casos de revisão não podem ser confirmados em lote')
        # Savepoint: _db() commits on exit even on exceptions; ensure batch is atomic.
        db.execute("SAVEPOINT review_batch_v107")
        try:
            now=datetime.now(timezone.utc).isoformat()
            for bi,fi in selected:
                prior=db.execute('''SELECT status FROM review_decisions_v107 WHERE company_id=?
                 AND bank_upload_id=? AND finance_source_id=? AND bank_row=? AND finance_row=?''',(cid,bid,fid,bi,fi)).fetchone()
                if action=='REABRIR' and (not prior or prior[0]=='REABERTO'):
                    raise HTTPException(409,'Não há decisão a reabrir')
                new_status={'CONFIRMAR':'CONFIRMADO','REJEITAR':'REJEITADO','REABRIR':'REABERTO'}[action]
                db.execute('''INSERT INTO review_decisions_v107 VALUES(?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(company_id,bank_upload_id,finance_source_id,bank_row,finance_row)
                    DO UPDATE SET status=excluded.status,rationale=excluded.rationale,reviewed_at=excluded.reviewed_at,reviewer=excluded.reviewer''',
                    (cid,bid,fid,bi,fi,new_status,rationale,now,'OPERADOR_LOCAL'))
                db.execute('INSERT INTO review_audit_v107 VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                    (secrets.token_urlsafe(16),cid,bid,fid,bi,fi,action,rationale,now,'OPERADOR_LOCAL',r['source_fingerprint']))
            db.execute("RELEASE SAVEPOINT review_batch_v107")
        except sqlite3.IntegrityError:
            db.execute("ROLLBACK TO SAVEPOINT review_batch_v107")
            db.execute("RELEASE SAVEPOINT review_batch_v107")
            raise HTTPException(409,'Movimento já confirmado com outro título; reabra a decisão anterior antes de alterar')
        except Exception:
            db.execute("ROLLBACK TO SAVEPOINT review_batch_v107")
            db.execute("RELEASE SAVEPOINT review_batch_v107")
            raise
    return {'saved':True,'decision':action,'count':len(selected),'scope':'REVISÃO DO CONFRONTO, SEM BAIXA OU LANÇAMENTO'}

@router.get('/company/{company_id}/review/export')
def export(company_id:str,req:Request,bank_upload_id:str='',finance_source_id:str=''):
    _local(req,False);cid=only(company_id);ensure_plan(cid)
    with _db() as db:r=_result(db,cid,bank_upload_id,finance_source_id)
    if not r['ready']:raise HTTPException(409,'Selecione fontes')
    out=io.StringIO();w=csv.writer(out,delimiter=';')
    w.writerow(['Aviso','Exportação preliminar de revisão; não implica baixa, lançamento ou quitação'])
    w.writerow(['data','valor','linha_banco','linha_financeiro','historico_banco','historico_financeiro','classificacao','score_indicativo','decisao','justificativa'])
    for item in r['strong']+r['review']:
        decision=item['decision']
        w.writerow([item['date'],item['amount'],item['bank_row'],item['finance_row'],seguro(item['bank_description']),seguro(item['financial_description']),item['status'],item['score'],decision['status'],decision.get('rationale','')])
    return Response('\ufeff'+out.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="DMF_Confronto_Revisao.csv"'})
