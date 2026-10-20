"""Offline, read-only NF/document candidate proposals adapted from Claude's branch.
Never infers settlement; requires known company isolation at caller.
"""
import re,unicodedata
from decimal import Decimal,InvalidOperation
from datetime import date

def _cents(raw):
    raw=str(raw or '').strip()
    if not raw:return None
    if ',' in raw:raw=raw.replace('.','').replace(',','.')
    try:
        x=Decimal(raw)*100
        if not x.is_finite() or x!=x.to_integral_value():return None
        return int(x)
    except InvalidOperation:return None

def _norm(text):return re.sub('[^A-Z0-9]','',unicodedata.normalize('NFKD',str(text or '').upper()).encode('ascii','ignore').decode())
def _iso(text):
    s=str(text or '')[:10]
    try:return date.fromisoformat(s)
    except ValueError:return None

def sugerir_vinculos(notas,lancamentos,janela_dias=120):
    by_abs={}
    for lan in lancamentos:
        cents=_cents(lan.get('valor'))
        if cents:by_abs.setdefault(abs(cents),[]).append((cents,lan))
    used=set();suggestions=[]
    for index,nf in enumerate(notas):
        sentido=nf.get('sentido')
        if sentido not in ('emitida','recebida'):continue
        cents=_cents(nf.get('valor'))
        if not cents:continue
        emitted=_iso(nf.get('data_emissao'))
        num=_norm(nf.get('numero'));chave=_norm(nf.get('chave'))
        candidates=[]
        for amount,lan in by_abs.get(abs(cents),[]):
            if (sentido=='emitida' and amount<=0) or (sentido=='recebida' and amount>=0):continue
            lid=lan.get('id',lan.get('linha'))
            if lid is None or lid in used:continue
            pay=_iso(lan.get('data'))
            if not emitted or not pay:continue  # Unknown timing is not evidence
            span=(pay-emitted).days
            if not (0<=span<=janela_dias):continue
            ref=_norm(lan.get('documento'))
            # whole-token equivalence, not arbitrary number substrings
            parts=re.findall(r'[A-Z]+|\d+',ref)
            strong=bool(ref and ((num and (num==ref or num in parts)) or (chave and chave==ref)))
            candidates.append((not strong,span,str(lid),lid,lan,pay))
        if not candidates:continue
        candidates.sort(key=lambda x:x[:3]);_,_,_,lid,lan,pay=candidates[0];used.add(lid)
        suggestions.append({'nota_chave':nf.get('chave'),'nota_numero':nf.get('numero'),
          'nota_modelo':nf.get('modelo'),'nota_valor':nf.get('valor'),'nota_emissao':emitted.isoformat(),
          'sentido':sentido,'lancamento_id':lid,'lancamento_data':pay.isoformat(),
          'lancamento_doc':lan.get('documento',''),
          'vinculo':'DOCUMENTO_E_VALOR' if not candidates[0][0] else 'VALOR_E_SENTIDO',
          'status':'VINCULO_SUGERIDO',
          'nota':'Sugestão documental: exige revisão de título, conta bancária e comprovante. Não representa baixa.'})
    return suggestions
