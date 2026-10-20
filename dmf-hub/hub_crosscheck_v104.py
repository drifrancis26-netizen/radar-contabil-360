"""Company/account scoped, deterministic bank x financial crosscheck.

Strictly PRELIMINARY candidates, never accounting postings or approved settlements.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import date, timedelta
from itertools import combinations
from decimal import Decimal
import json
from fastapi import APIRouter, HTTPException, Request
from hub_api import _db,_local
from hub_setup import only, company_record, make_tables
from hub_v08 import ensure_plan, source_tables
from hub_imports import dec,br
router=APIRouter(prefix='/api/v8')

def _suggest_groups(unmatched_bank, unmatched_fin, fraw, window_days=1, max_per_group=4, max_results=100):
    """Agrupamentos N:1 (soma exata) como SUGESTÃO, nunca aprovação.

    Para cada movimento bancário pendente, procura combinações de 2..max_per_group
    títulos financeiros pendentes, de mesmo sinal, dentro de +/-window_days, cuja
    soma em centavos seja exatamente igual ao movimento. Limites evitam explosão
    combinatória; o resultado é só para conferência humana.
    """
    def cents(v):
        return int((dec(v)*100).to_integral_value())
    # índice dos títulos financeiros pendentes por data, preservando ordem
    fin_by_date=defaultdict(list)
    for f in unmatched_fin:
        try: fin_by_date[date.fromisoformat(f['date'])].append(f)
        except (ValueError, KeyError): continue
    out=[]
    for b in unmatched_bank:
        try: bd=date.fromisoformat(b['date']); target=cents(b['amount'])
        except (ValueError, KeyError): continue
        if not target: continue
        # candidatos: mesma janela de data, mesmo sinal do movimento
        cand=[]
        for off in range(-window_days, window_days+1):
            for f in fin_by_date.get(bd+timedelta(days=off), ()):
                fc=cents(f['amount'])
                if fc and (fc>0)==(target>0): cand.append((fc,f))
        # busca limitada de subconjuntos; buckets grandes demais são ignorados
        if not (2 <= len(cand) <= 18): continue
        for n in range(2, min(max_per_group, len(cand))+1):
            achou=False
            for sub in combinations(cand, n):
                if sum(c for c,_ in sub)==target:
                    out.append({'bank_row':b['row'],'date':b['date'],'amount':b['amount'],
                                'bank_description':b.get('description',''),
                                'finance_rows':[f['row'] for _,f in sub],
                                'finance_origins':[f.get('origin','') for _,f in sub],
                                'group_size':n,'status':'AGRUPAMENTO_SUGERIDO',
                                'note':'Soma exata de vários títulos na mesma data; conferir cada título e o comprovante antes de aprovar.'})
                    achou=True
                    break  # um agrupamento por movimento bancário já basta como sugestão
            if achou: break
        if len(out)>=max_results: break
    return out

@router.get('/company/{company_id}/crosscheck')
def crosscheck(company_id: str, req: Request, bank_upload_id: str='', finance_source_id: str=''):
    _local(req,False)
    cid=only(company_id)
    ensure_plan(cid)
    with _db() as db:
        company_record(db,cid);make_tables(db);source_tables(db)
        banks=list(db.execute('''SELECT u.id,u.filename,u.metadata_json,e.rows_json FROM uploads u
            JOIN extractions e ON e.upload_id=u.id AND e.company_id=u.company_id
            WHERE u.company_id=? AND u.kind='bank' ORDER BY u.imported_at DESC''',(cid,)))
        funds=list(db.execute("SELECT id,filename,metadata_json,rows_json FROM v08_sources WHERE company_id=? AND kind='finance' ORDER BY imported_at DESC",(cid,)))
    bm={row[0]:row for row in banks};fm={row[0]:row for row in funds}
    sources={'banks':[{'id':v[0],'filename':v[1],'metadata':json.loads(v[2])} for v in banks],
             'financial':[{'id':v[0],'filename':v[1],'metadata':json.loads(v[2])} for v in funds]}
    if not bank_upload_id and len(banks)==1:bank_upload_id=banks[0][0]
    if not finance_source_id and len(funds)==1:finance_source_id=funds[0][0]
    if not bank_upload_id or not finance_source_id:
        return {'ready':False,'sources':sources,'reason':'Selecione um extrato bancário e um relatório financeiro da mesma conta e período.','confirmed':False}
    if bank_upload_id not in bm or finance_source_id not in fm:raise HTTPException(404,'Fonte não pertence à empresa ativa')
    bb,ff=bm[bank_upload_id],fm[finance_source_id]
    bmeta=json.loads(bb[2]);fmeta=json.loads(ff[2])
    if not bmeta.get('bank_id') or not fmeta.get('bank_id'):
        return {'ready':False,'sources':sources,'reason':'Vínculo da conta não confirmado em uma das fontes. Revise a importação e a conta selecionada.','confirmed':False}
    if bmeta['bank_id']!=fmeta['bank_id']:
        raise HTTPException(409,'Banco e relatório financeiro estão vinculados a contas distintas')
    braw=json.loads(bb[3]);fraw=json.loads(ff[3])
    if not braw or not fraw:
        return {'ready':False,'sources':sources,'reason':'Uma das fontes está sem movimentos.','confirmed':False}
    bx=defaultdict(list);fx=defaultdict(list)
    for i,r in enumerate(braw):bx[(r['data'],dec(r['valor']))].append((i,r))
    for i,r in enumerate(fraw):fx[(r['data'],dec(r['valor']))].append((i,r))
    matched=[];ambiguous=[];unmatched_bank=[];unmatched_fin=[]
    for key,entries in bx.items():
        opposite=fx.get(key,[])
        if len(entries)==1 and len(opposite)==1:
            i,b=entries[0];j,f=opposite[0]
            matched.append({'bank_row':i,'finance_row':j,'date':key[0],'amount':br(key[1]),
                            'bank_description':b.get('descricao',''), 'financial_description':f.get('descricao',''),
                            'financial_party':f.get('pessoa',''), 'financial_origin':f.get('localizador_origem') or f.get('referencia'),
                            'financial_document':f.get('documento') or '', 'status':'CANDIDATO_EXATO_DATA_VALOR'})
        elif opposite:
            ambiguous.append({'date':key[0],'amount':br(key[1]),'bank_rows':[i for i,_ in entries],
                              'finance_rows':[i for i,_ in opposite], 'status':'AMBIGUO'})
        else:
            unmatched_bank += [{'row':i,'date':b['data'],'amount':b['valor'],'description':b.get('descricao','')} for i,b in entries]
    for key,entries in fx.items():
        if key not in bx:
            unmatched_fin += [{'row':i,'date':f['data'],'amount':f['valor'],'description':f.get('descricao',''),
                               'origin':f.get('localizador_origem','')} for i,f in entries]
    # Agrupamento N:1 SUGERIDO sobre os que sobraram: um movimento bancário pode
    # corresponder à soma exata de vários títulos do financeiro na mesma data
    # (ex.: um Pix quita vários títulos). Apenas SUGESTÃO para revisão humana —
    # nada é aprovado, baixado ou removido dos pendentes aqui.
    grouped_suggestions=_suggest_groups(unmatched_bank, unmatched_fin, fraw)
    matched.sort(key=lambda r:(r['date'],r['amount'],r['bank_row']),reverse=True)
    # Sources are not the same kind of cash ledger: report includes pending/transfers.
    b_bal=next((r for r in bmeta.get('daily_balances',[]) if r.get('data')==fmeta.get('end')),None)
    finance_end=fmeta.get('saldo_atual_impresso')
    bal_delta=(dec(finance_end)-dec(b_bal['valor'])) if b_bal and finance_end is not None else None
    return {'ready':True,'confirmed':False,'sources':sources,'bank_account_id':bmeta['bank_id'],
      'bank_count':len(braw),'finance_count':len(fraw),'unique_same_date_amount':len(matched),
      'ambiguous_bank_count':sum(len(x['bank_rows']) for x in ambiguous),
      'ambiguous_groups':len(ambiguous),'unmatched_bank_count':len(unmatched_bank),
      'unmatched_finance_count':len(unmatched_fin),
      'coverage_provisional_percent':round(len(matched)/len(braw)*100,1) if braw else 0,
      'bank_balance_end':b_bal['valor'] if b_bal else None,
      'finance_balance_end':finance_end,
      'balance_difference':br(bal_delta) if bal_delta is not None else None,
      'grouped_suggestion_count':len(grouped_suggestions),
      'grouped_suggestions':grouped_suggestions[:100],
      'matched':matched[:250],'unmatched_bank':unmatched_bank[:250],
      'unmatched_finance':unmatched_fin[:250],'ambiguous':ambiguous[:100],
      'warnings':['Sugestões por data, valor e sinal idênticos; descrição, titular, título e comprovante ainda exigem revisão.',
       'Nenhuma correspondência foi aprovada ou baixada automaticamente.',
       'A cobertura potencial não é porcentagem de conciliação auditada.',
       'Transferências entre contas e pagamentos agrupados/parciais requerem investigação separada.',
       *fmeta.get('warnings',[])]}
