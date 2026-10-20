"""Explained candidate enrichment: no confirmation from amount or fuzzy text."""
from collections import Counter,defaultdict
from datetime import date
from itertools import combinations
from decimal import Decimal
import re,unicodedata

def norm(s):return re.sub(r'[^A-Z0-9 ]','',unicodedata.normalize('NFKD',s.upper()).encode('ascii','ignore').decode())

from datetime import timedelta

def _around(by_date,d,span=3):
    """Linhas cujas datas estão dentro de +/-span dias de d, preservando a ordem
    de inserção original (as listas em by_date já vêm na ordem de 'finance'/'bank').
    Varre apenas as 2*span+1 datas vizinhas, não o dicionário inteiro."""
    out=[]
    for off in range(-span,span+1):
        items=by_date.get(d+timedelta(days=off))
        if items:out.extend(items)
    out.sort(key=lambda t:t[0])
    return [x for _,x in out]

def enrich(suggestions,bank,finance):
    bmap={b['id']:b for b in bank};fmap={f['id']:f for f in finance}
    counts=Counter((b['account_id'],b['date'],b['amount'],b.get('description','')) for b in bank)
    # Pré-converte datas/valores uma única vez (antes eram recalculados dentro dos loops).
    fdate={};famt={}
    fin_by_date=defaultdict(list)   # date -> [(pos,f)]
    for pos,f in enumerate(finance):
        d=date.fromisoformat(f['payment_date']);fdate[f['id']]=d;famt[f['id']]=Decimal(f['amount'])
        fin_by_date[d].append((pos,f))
    bdate={};bamt={}
    bank_by_date=defaultdict(list)  # date -> [(pos,b)]
    for pos,b in enumerate(bank):
        d=date.fromisoformat(b['date']);bdate[b['id']]=d;bamt[b['id']]=Decimal(b['amount'])
        bank_by_date[d].append((pos,b))

    # --- transfers: pares de contas diferentes, mesma data, valores opostos ---
    # Indexa por (data, valor) para não comparar banco x banco inteiro.
    by_date_amount=defaultdict(list)
    for pos,b in enumerate(bank):by_date_amount[(bdate[b['id']],bamt[b['id']])].append((pos,b))
    transfers=[]
    seen_pairs=set()
    for pos,b in enumerate(bank):
        opp=by_date_amount.get((bdate[b['id']],-bamt[b['id']]))
        if not opp:continue
        for opos,other in opp:
            if b['id']>=other['id'] or b['account_id']==other['account_id']:continue
            key=(b['id'],other['id'])
            if key in seen_pairs:continue
            seen_pairs.add(key)
            if re.search('TRANSFER|MESMA TITULARIDADE',b.get('description','')+' '+other.get('description',''),re.I):
                transfers.append({'bank_ids':[b['id'],other['id']],'reason':'Contas diferentes, mesma data e valores opostos; conferir titularidade.'})
    # Mantém a ordem original (iteração b, depois other por id crescente).
    bpos={b['id']:i for i,b in enumerate(bank)}
    transfers.sort(key=lambda t:(bpos[t['bank_ids'][0]],bpos[t['bank_ids'][1]]))

    # --- partial_candidates e reasons por sugestão ---
    for s in suggestions:
        b=bmap[s['bank_id']];bv=bamt[b['id']];bd=bdate[b['id']]
        s['possible_duplicate']=counts[(b['account_id'],b['date'],b['amount'],b.get('description',''))]>1
        s['partial_candidates']=[]
        for f in _around(fin_by_date,bd,3):
            fv=famt[f['id']]
            if bv*fv<=0 or abs(bv)>=abs(fv):continue
            ref=str(f.get('document_ref','')).strip()
            # Proteção mantida do PR #2: correspondência por token inteiro.
            match=bool(ref and (ref==str(b.get('document_ref','')).strip() or norm(ref) in norm(b.get('description','')).split()))
            if match:s['partial_candidates'].append({'financial_id':f['id'],'difference':str(fv-bv),'reason':'Referência e data compatíveis, valor inferior ao título. Revisão de pagamento parcial; não aprovado.'})
        for c in s['candidates']:
            f=fmap[c['financial_id']];bn=set(norm(b.get('description','')).split());fn=set(norm(f.get('description','')).split())
            common=sorted(x for x in bn&fn if len(x)>3)
            c['reasons']=['Valor exato com mesmo sinal','Data dentro de 3 dias']+(['Referência idêntica'] if c['match_reference'] else [])+(['Palavras em comum: '+', '.join(common)] if common else [])

    # --- many_to_one: soma exata de movimentos da mesma conta próximos à data ---
    # A soma das combinações é feita em centavos inteiros (equivalente à igualdade
    # de Decimal, porém muito mais rápida que somar Decimals a cada subconjunto).
    def cents(x):return int(x*100)
    bcents={b['id']:cents(bamt[b['id']]) for b in bank}
    many=[]
    for f in finance:
        target=famt[f['id']];tcent=cents(target);fd=fdate[f['id']]
        by_account=defaultdict(list)
        for b in _around(bank_by_date,fd,3):
            v=bamt[b['id']]
            if v*target>0 and abs(v)<abs(target):by_account[b['account_id']].append(b)
        for account,items in by_account.items():
            if len(items)>14:continue
            # Pré-resolve os centavos uma vez por item (evita lookup de dict por subconjunto).
            enriched=[(bcents[b['id']],b) for b in items]
            for n in range(2,min(4,len(items))+1):
                for group in combinations(enriched,n):
                    if sum(c for c,_ in group)==tcent:
                        gb=[b for _,b in group]
                        many.append({'bank_ids':[b['id'] for b in gb],'finance_ids':[f['id']],'financial':f,'bank':tuple(gb),'type':f'{n}:1','reason':'Soma exata de movimentos na mesma conta e datas próximas. Conferir todas as evidências.'})
                        if len(many)>=100:return many,transfers
    return many,transfers
