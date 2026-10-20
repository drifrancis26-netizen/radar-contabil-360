"""Explained candidate enrichment: no confirmation from amount or fuzzy text."""
from collections import Counter,defaultdict
from datetime import date
from itertools import combinations
from decimal import Decimal
import re,unicodedata

def norm(s):return re.sub(r'[^A-Z0-9 ]','',unicodedata.normalize('NFKD',s.upper()).encode('ascii','ignore').decode())
def enrich(suggestions,bank,finance):
    bmap={b['id']:b for b in bank};fmap={f['id']:f for f in finance}
    counts=Counter((b['account_id'],b['date'],b['amount'],b.get('description','')) for b in bank)
    transfers=[]
    for b in bank:
        for other in bank:
            if b['id']<other['id'] and b['account_id']!=other['account_id'] and b['date']==other['date'] and Decimal(b['amount'])==-Decimal(other['amount']):
                if re.search('TRANSFER|MESMA TITULARIDADE',b.get('description','')+' '+other.get('description',''),re.I):transfers.append({'bank_ids':[b['id'],other['id']],'reason':'Contas diferentes, mesma data e valores opostos; conferir titularidade.'})
    for s in suggestions:
        b=bmap[s['bank_id']];s['possible_duplicate']=counts[(b['account_id'],b['date'],b['amount'],b.get('description',''))]>1
        s['partial_candidates']=[]
        for f in finance:
            bv,fv=Decimal(b['amount']),Decimal(f['amount'])
            if bv*fv<=0 or abs(bv)>=abs(fv):continue
            if abs((date.fromisoformat(b['date'])-date.fromisoformat(f['payment_date'])).days)>3:continue
            ref=str(f.get('document_ref','')).strip()
            # Correspondência por token inteiro: a referência do título não pode casar
            # como substring dentro de outro número (ex.: '123' dentro de '9912345').
            match=bool(ref and (ref==str(b.get('document_ref','')).strip() or norm(ref) in norm(b.get('description','')).split()))
            if match:s['partial_candidates'].append({'financial_id':f['id'],'difference':str(fv-bv),'reason':'Referência e data compatíveis, valor inferior ao título. Revisão de pagamento parcial; não aprovado.'})
        for c in s['candidates']:
            f=fmap[c['financial_id']];bn=set(norm(b.get('description','')).split());fn=set(norm(f.get('description','')).split())
            common=sorted(x for x in bn&fn if len(x)>3)
            c['reasons']=['Valor exato com mesmo sinal','Data dentro de 3 dias']+(['Referência idêntica'] if c['match_reference'] else [])+(['Palavras em comum: '+', '.join(common)] if common else [])
    many=[]
    for f in finance:
        by_account=defaultdict(list);target=Decimal(f['amount'])
        for b in bank:
            v=Decimal(b['amount'])
            if v*target>0 and abs(v)<abs(target) and abs((date.fromisoformat(b['date'])-date.fromisoformat(f['payment_date'])).days)<=3:by_account[b['account_id']].append(b)
        for account,items in by_account.items():
            if len(items)>14:continue
            for n in range(2,min(4,len(items))+1):
                for group in combinations(items,n):
                    if sum(Decimal(b['amount']) for b in group)==target:
                        many.append({'bank_ids':[b['id'] for b in group],'finance_ids':[f['id']],'financial':f,'bank':group,'type':f'{n}:1','reason':'Soma exata de movimentos na mesma conta e datas próximas. Conferir todas as evidências.'})
                        if len(many)>=100:return many,transfers
    return many,transfers
