"""Candidate-only finance/bank/document match. Exact centavos; no journal postings."""
from decimal import Decimal
from datetime import date
from collections import defaultdict
from itertools import combinations

def _cent(v):
    d=Decimal(str(v));n=d*100
    if n!=n.to_integral_value():raise ValueError('Monetary value is not exact cents')
    return int(n)

def suggest(bank, financial, supporting=(), window_days=3):
    """Uses companyId, signed bank amount, known payment date and document references.
    Missing payment date does not qualify as exact match. Ambiguous amounts require review.
    """
    out=[];financial=list(financial);supporting=list(supporting)
    for b in bank:
        if not b.get('company_id') or not b.get('account_id'):raise ValueError('Extrato sem empresa/conta')
        if not b.get('date'):raise ValueError('Extrato sem data')
        candidates=[];b_date=date.fromisoformat(b['date']);amount=_cent(b['amount'])
        for f in financial:
            if f.get('company_id')!=b['company_id'] or not f.get('payment_date'):continue
            try:fd=date.fromisoformat(f['payment_date'])
            except ValueError:continue
            if abs((fd-b_date).days)>window_days:continue
            if _cent(f['amount'])!=amount:continue
            doc_ref=str(f.get('document_ref') or '').strip()
            b_ref=str(b.get('document_ref') or '').strip()
            identical_ref=bool(doc_ref and b_ref and doc_ref==b_ref)
            candidates.append({'financial_id':f.get('id'),'match_reference':identical_ref,'document_ref':doc_ref})
        grouped=[]
        if not candidates:
            nearby=[]
            for f in financial:
                if f.get('company_id')!=b['company_id'] or not f.get('payment_date'):continue
                try:fd=date.fromisoformat(f['payment_date'])
                except ValueError:continue
                if abs((fd-b_date).days)>window_days:continue
                cents=_cent(f['amount'])
                if (cents>0)!=(amount>0) or not cents:continue
                nearby.append((f,cents))
            # bounded subset search; no fabricated grouping from huge/ambiguous buckets
            if 2<=len(nearby)<=18:
                for n in range(2,min(4,len(nearby))+1):
                    for sub in combinations(nearby,n):
                        if sum(x[1] for x in sub)==amount:
                            grouped.append([x[0].get('id') for x in sub])
                            if len(grouped)>8:break
                    if len(grouped)>8:break
        if len(candidates)==1 and candidates[0]['match_reference']:
            status='SUGESTAO_COM_REFERENCIA'
        elif candidates:status='REVISAO_MANUAL'
        elif len(grouped)==1:status='AGRUPAMENTO_SUGERIDO'
        elif grouped:status='AGRUPAMENTO_AMBIGUO'
        else:status='SEM_CORRESPONDENCIA'
        out.append({'company_id':b['company_id'],'account_id':b['account_id'],'bank_id':b.get('id'),
                    'status':status,'candidates':candidates,'grouped_candidates':grouped,
                    'has_support':bool(any(s.get('company_id')==b['company_id'] and s.get('document_ref') and any(s['document_ref']==x['document_ref'] for x in candidates) for s in supporting)),
                    'approved':False})
    return out
