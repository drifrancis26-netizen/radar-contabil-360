"""Candidate-only finance/bank/document match. Exact centavos; no journal postings."""
from decimal import Decimal
from datetime import date,timedelta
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
    # Índice de 'financial' por (empresa, data) + conversões feitas uma única vez,
    # em vez de reconverter data/centavos de cada título para cada movimento bancário.
    fin_idx=defaultdict(list)   # (company_id, date) -> [(pos, f, cents)]
    for pos,f in enumerate(financial):
        if not f.get('payment_date'):continue
        try:fd=date.fromisoformat(f['payment_date'])
        except ValueError:continue
        fin_idx[(f.get('company_id'),fd)].append((pos,f,_cent(f['amount'])))
    def _window(company_id,b_date):
        """Títulos da mesma empresa dentro de +/-window_days, na ordem original."""
        acc=[]
        for off in range(-window_days,window_days+1):
            acc.extend(fin_idx.get((company_id,b_date+timedelta(days=off)),()))
        acc.sort(key=lambda t:t[0])
        return acc
    for b in bank:
        if not b.get('company_id') or not b.get('account_id'):raise ValueError('Extrato sem empresa/conta')
        if not b.get('date'):raise ValueError('Extrato sem data')
        candidates=[];b_date=date.fromisoformat(b['date']);amount=_cent(b['amount'])
        window=_window(b['company_id'],b_date)
        for pos,f,fcent in window:
            if fcent!=amount:continue
            doc_ref=str(f.get('document_ref') or '').strip()
            b_ref=str(b.get('document_ref') or '').strip()
            identical_ref=bool(doc_ref and b_ref and doc_ref==b_ref)
            candidates.append({'financial_id':f.get('id'),'match_reference':identical_ref,'document_ref':doc_ref})
        grouped=[]
        if not candidates:
            nearby=[]
            for pos,f,cents in window:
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
