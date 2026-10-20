"""Garante que a otimização de desempenho de suggest()/enrich() não muda o
resultado: a saída precisa ser idêntica, campo a campo, à lógica de referência.

A lógica de referência abaixo é a implementação original (varredura linear,
sem índices). O teste gera um conjunto determinístico, roda as duas versões e
compara a saída serializada. Se divergir, a otimização quebrou a semântica.
"""
import json
import random
from decimal import Decimal
from datetime import date
from itertools import combinations
from collections import Counter, defaultdict

from reconciliation_v08 import suggest
from reconciliation_v1 import enrich, norm


# ---- implementação de referência (original, O(n^2)/O(n^3)) ----
def _cent(v):
    d = Decimal(str(v)); n = d * 100
    if n != n.to_integral_value(): raise ValueError('not cents')
    return int(n)


def suggest_ref(bank, financial, supporting=(), window_days=3):
    out = []; financial = list(financial); supporting = list(supporting)
    for b in bank:
        candidates = []; b_date = date.fromisoformat(b['date']); amount = _cent(b['amount'])
        for f in financial:
            if f.get('company_id') != b['company_id'] or not f.get('payment_date'): continue
            try: fd = date.fromisoformat(f['payment_date'])
            except ValueError: continue
            if abs((fd - b_date).days) > window_days: continue
            if _cent(f['amount']) != amount: continue
            doc_ref = str(f.get('document_ref') or '').strip()
            b_ref = str(b.get('document_ref') or '').strip()
            candidates.append({'financial_id': f.get('id'),
                               'match_reference': bool(doc_ref and b_ref and doc_ref == b_ref),
                               'document_ref': doc_ref})
        grouped = []
        if not candidates:
            nearby = []
            for f in financial:
                if f.get('company_id') != b['company_id'] or not f.get('payment_date'): continue
                try: fd = date.fromisoformat(f['payment_date'])
                except ValueError: continue
                if abs((fd - b_date).days) > window_days: continue
                cents = _cent(f['amount'])
                if (cents > 0) != (amount > 0) or not cents: continue
                nearby.append((f, cents))
            if 2 <= len(nearby) <= 18:
                for n in range(2, min(4, len(nearby)) + 1):
                    for sub in combinations(nearby, n):
                        if sum(x[1] for x in sub) == amount:
                            grouped.append([x[0].get('id') for x in sub])
                            if len(grouped) > 8: break
                    if len(grouped) > 8: break
        if len(candidates) == 1 and candidates[0]['match_reference']:
            status = 'SUGESTAO_COM_REFERENCIA'
        elif candidates: status = 'REVISAO_MANUAL'
        elif len(grouped) == 1: status = 'AGRUPAMENTO_SUGERIDO'
        elif grouped: status = 'AGRUPAMENTO_AMBIGUO'
        else: status = 'SEM_CORRESPONDENCIA'
        out.append({'company_id': b['company_id'], 'account_id': b['account_id'], 'bank_id': b.get('id'),
                    'status': status, 'candidates': candidates, 'grouped_candidates': grouped,
                    'has_support': bool(any(s.get('company_id') == b['company_id'] and s.get('document_ref') and any(s['document_ref'] == x['document_ref'] for x in candidates) for s in supporting)),
                    'approved': False})
    return out


def enrich_ref(suggestions, bank, finance):
    bmap = {b['id']: b for b in bank}; fmap = {f['id']: f for f in finance}
    counts = Counter((b['account_id'], b['date'], b['amount'], b.get('description', '')) for b in bank)
    transfers = []
    for b in bank:
        for other in bank:
            if b['id'] < other['id'] and b['account_id'] != other['account_id'] and b['date'] == other['date'] and Decimal(b['amount']) == -Decimal(other['amount']):
                import re
                if re.search('TRANSFER|MESMA TITULARIDADE', b.get('description', '') + ' ' + other.get('description', ''), re.I):
                    transfers.append({'bank_ids': [b['id'], other['id']], 'reason': 'Contas diferentes, mesma data e valores opostos; conferir titularidade.'})
    for s in suggestions:
        b = bmap[s['bank_id']]; s['possible_duplicate'] = counts[(b['account_id'], b['date'], b['amount'], b.get('description', ''))] > 1
        s['partial_candidates'] = []
        for f in finance:
            bv, fv = Decimal(b['amount']), Decimal(f['amount'])
            if bv * fv <= 0 or abs(bv) >= abs(fv): continue
            if abs((date.fromisoformat(b['date']) - date.fromisoformat(f['payment_date'])).days) > 3: continue
            ref = str(f.get('document_ref', '')); match = bool(ref and (ref == b.get('document_ref') or ref in b.get('description', '')))
            if match: s['partial_candidates'].append({'financial_id': f['id'], 'difference': str(fv - bv), 'reason': 'Referência e data compatíveis, valor inferior ao título. Revisão de pagamento parcial; não aprovado.'})
        for c in s['candidates']:
            f = fmap[c['financial_id']]; bn = set(norm(b.get('description', '')).split()); fn = set(norm(f.get('description', '')).split())
            common = sorted(x for x in bn & fn if len(x) > 3)
            c['reasons'] = ['Valor exato com mesmo sinal', 'Data dentro de 3 dias'] + (['Referência idêntica'] if c['match_reference'] else []) + (['Palavras em comum: ' + ', '.join(common)] if common else [])
    many = []
    for f in finance:
        by_account = defaultdict(list); target = Decimal(f['amount'])
        for b in bank:
            v = Decimal(b['amount'])
            if v * target > 0 and abs(v) < abs(target) and abs((date.fromisoformat(b['date']) - date.fromisoformat(f['payment_date'])).days) <= 3:
                by_account[b['account_id']].append(b)
        for account, items in by_account.items():
            if len(items) > 14: continue
            for n in range(2, min(4, len(items)) + 1):
                for group in combinations(items, n):
                    if sum(Decimal(b['amount']) for b in group) == target:
                        many.append({'bank_ids': [b['id'] for b in group], 'finance_ids': [f['id']], 'financial': f, 'bank': group, 'type': f'{n}:1', 'reason': 'Soma exata de movimentos na mesma conta e datas próximas. Conferir todas as evidências.'})
                        if len(many) >= 100: return many, transfers
    return many, transfers


def _dataset(n, seed=42):
    random.seed(seed); bank = []; fin = []
    for i in range(n):
        d = f'2026-{random.randint(1,12):02d}-{random.randint(1,28):02d}'
        cents = random.randint(1000, 900000)
        bank.append({'company_id': 'c', 'id': f'b{i}', 'account_id': 'a' + str(i % 4), 'date': d,
                     'amount': f'-{cents/100:.2f}', 'description': f'PIX {random.randint(1,99999)} FORN{i%50}',
                     'document_ref': '' if i % 3 else f'D{i}'})
        famt = f'-{(cents + random.choice([0,0,0,5000,20000]))/100:.2f}'
        fin.append({'company_id': 'c', 'id': f'f{i}', 'payment_date': d, 'amount': famt,
                    'document_ref': f'D{i}', 'description': f'TITULO FORN{i%50}'})
    return bank, fin


def _serialize(bank, fin):
    s = suggest(bank, fin); many, transfers = enrich(s, bank, fin)
    return json.dumps({'suggestions': s, 'many': many, 'transfers': transfers}, sort_keys=True, default=str)


def _serialize_ref(bank, fin):
    s = suggest_ref(bank, fin); many, transfers = enrich_ref(s, bank, fin)
    return json.dumps({'suggestions': s, 'many': many, 'transfers': transfers}, sort_keys=True, default=str)


def test_saida_identica_a_implementacao_de_referencia():
    for n in (200, 500, 1000):
        bank, fin = _dataset(n)
        assert _serialize(bank, fin) == _serialize_ref(bank, fin), (
            f'Saída otimizada divergiu da referência para n={n}')


def test_casos_de_borda():
    assert enrich([], [], []) == ([], [])
    bank = [{'company_id': 'c', 'id': 'b1', 'account_id': 'a', 'date': '2026-01-01', 'amount': '-10.00', 'description': 'X', 'document_ref': ''}]
    assert enrich(suggest(bank, []), bank, []) == ([], [])
    fin = [{'company_id': 'c', 'id': 'f1', 'payment_date': '2026-01-01', 'amount': '-10.00', 'document_ref': '1', 'description': 'Y'}]
    assert enrich(suggest([], fin), [], fin) == ([], [])
