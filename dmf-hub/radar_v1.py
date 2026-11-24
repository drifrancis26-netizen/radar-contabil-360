"""Read-only ledger analytics: exact Decimal amounts and explicit coverage."""
import io,re
from decimal import Decimal
import pdfplumber
from hub_imports import dec,_pdf_text

MONEY=r'(?:\d{1,3}(?:[ .]\d{3})*|\d+),\d{2}[DC]?'

def _linhas_em_ordem(chars):
    """{texto da linha sem espaços (ordem visual): texto refeito por blocos}. O sistema contábil escreve cada campo de uma
    vez (o nome inteiro, cada valor); um novo bloco começa quando o caractere seguinte volta para a esquerda ou
    salta mais de 1,5 pt, e os blocos são postos na ordem da coluna (borda esquerda)."""
    grupos=[]
    for c in chars:
        g=next((g for g in grupos if abs(g['top']-c['top'])<=2),None)
        if g is None:g={'top':c['top'],'cs':[]};grupos.append(g)
        g['cs'].append(c)
    out={}
    for g in grupos:
        visual=''.join(c['text'] for c in sorted(g['cs'],key=lambda c:c['x0']) if c['text'].strip())
        blocos,prev=[],None
        for c in g['cs']:
            if prev is None or c['x0']<prev['x1']-0.5 or c['x0']-prev['x1']>1.5:blocos.append([])
            blocos[-1].append(c);prev=c
        blocos.sort(key=lambda b:b[0]['x0'])
        out[visual]=re.sub(r'\s+',' ',' '.join(''.join(c['text'] for c in b) for b in blocos)).strip()
    return out

def balance_pdf(raw,plan):
    full='\n'.join(_pdf_text(raw))
    if 'BALANCETE' not in full:raise ValueError('Balancete Domínio não identificado')
    period=re.search(r'Período:\s*(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})',full)
    cnpj=re.search(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}',full)
    if not period or not cnpj:raise ValueError('Período/CNPJ ausente')
    accounts={x['code']:x for x in plan};rows=[];rejected=[];seen=set()
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for pn,page in enumerate(pdf.pages,1):
            # Native Domínio prints an invisible large-font duplicate description over alternating lines.
            # Derive table font from its Código heading, retain only that font size below heading.
            words=page.extract_words(extra_attrs=['size'])
            headings=[w for w in words if w['text']=='Código']
            if not headings:raise ValueError(f'Cabeçalho de colunas ausente na página {pn}')
            h=headings[0];top=h['top']
            from collections import Counter
            sizes=Counter(round(c['size'],2) for c in page.chars if c['top']>top+8 and c['x0']<30 and c['text'].isdigit())
            if not sizes:raise ValueError('Coluna de códigos ausente')
            size=sizes.most_common(1)[0][0]
            table=page.filter(lambda o:o.get('object_type')=='char' and o.get('top',0)>top+size and abs(o.get('size',0)-size)<.06)
            sobrepostas=None
            for line in (table.extract_text(x_tolerance=2) or '').splitlines():
                m=re.match(r'^\s*(\d+)\s+(\d+(?:\.\d+)*)\s+(.+?)\s+('+MONEY+r')\s+('+MONEY+r')\s+('+MONEY+r')\s+('+MONEY+r')\s*$',line)
                def _fecha(mm):
                    if not mm:return False
                    sg=lambda t:dec(t.rstrip('DC'))*(-1 if t.endswith('C') else 1)
                    a_,d_,c_,z_=mm.groups()[3:]
                    return sg(a_)+sg(d_)-sg(c_)==sg(z_)
                if (not m or not _fecha(m)) and re.match(r'^\d+\s+\d+(?:\.|\s)',line):
                    # nome longo invadindo a coluna de valores ("...LT0D,A00"): refaz a linha na ordem em que a Domínio
                    # escreveu os caracteres (o nome inteiro, depois cada número)
                    if sobrepostas is None:sobrepostas=_linhas_em_ordem(table.chars)
                    alt=sobrepostas.get(re.sub(r'\s','',line))
                    m2=re.match(r'^\s*(\d+)\s+(\d+(?:\.\d+)*)\s+(.+?)\s+('+MONEY+r')\s+('+MONEY+r')\s+('+MONEY+r')\s+('+MONEY+r')\s*$',alt) if alt else None
                    if m2 and _fecha(m2):m=m2
                if not m:
                    if re.match(r'^\d+\s+\d+(?:\.|\s)',line) and re.search(r'\d,\d{2}',line):rejected.append({'page':pn,'line':line,'reason':'Colunas ambíguas'})
                    continue
                code,cls,name,a,d,c,z=m.groups()
                def signed(s):return dec(s.rstrip('DC'))*(-1 if s.endswith('C') else 1)
                prev,debit,credit,curr=map(signed,(a,d,c,z))
                if code in seen or prev+debit-credit!=curr:
                    rejected.append({'page':pn,'line':line,'reason':'Código duplicado ou equação de saldos inválida'});continue
                seen.add(code);p=accounts.get(code);matched=bool(p and p['class_code']==cls)
                rows.append({'codigo':code,'classificacao':cls,'descricao':name,'saldo_anterior_relatorio':str(prev),
                 'debito':str(debit),'credito':str(credit),'saldo_atual':str(curr),'page':pn,
                 'analitica':('SIM' if p['analytical'] else 'NAO') if matched else 'PENDENTE','plan_match':matched})
    if not rows:raise ValueError('Nenhuma conta lida com segurança')
    complete=not rejected
    return {'kind':'balancete','rows':rows,'rejected':rejected,'metadata':{'cnpj':cnpj.group(),'start':period[1],
       'end':period[2],'scope':'CONSOLIDADO' if 'CONSOLIDADO' in full else 'INDIVIDUAL','count':len(rows),
       'complete':complete,'rejected_count':len(rejected),'unmapped_count':sum(not r['plan_match'] for r in rows),
       'warning':'Saldo anterior é o início do intervalo informado, não o mês anterior. Contas ausentes do plano permanecem visíveis e pendentes.'}}

# v3.0.25: "Lucros ou prejuízos acumulados" é título MISTO do Patrimônio Líquido: a natureza é credora (lucros). Só
# "(-) Prejuízos acumulados" (ou prejuízo isolado) é redutora do PL. Antes, qualquer nível acima com "PREJUÍZOS
# ACUMULADOS" no nome invertia a natureza e a conta Lucros Acumulados, credora, aparecia como "conta virada".
_REDUTORA_EXPLICITA=re.compile(r'\(-\)|REDUTORA|DEPRECIA[ÇC].*ACUMUL|AMORTIZA[ÇC].*ACUMUL',re.I)
_PREJUIZO_ACUM=re.compile(r'PREJU[IÍ]ZOS? ACUMUL',re.I)
def eh_redutora(descricao):
    d=descricao or ''
    return bool(_REDUTORA_EXPLICITA.search(d) or (_PREJUIZO_ACUM.search(d) and not re.search(r'LUCRO',d,re.I)))
def eh_prejuizo_misto(descricao):
    d=descricao or ''
    return bool(_PREJUIZO_ACUM.search(d) and re.search(r'LUCRO',d,re.I))

def analyze(rows,plan):
    accounts={p['code']:p for p in plan};alerts=[]
    def alert(r,rule,detail,severity='ATENÇÃO'):
        alerts.append({'code':r['codigo'],'description':r['descricao'],'rule':rule,'details':detail,'severity':severity})
    classes={p['class_code']:p for p in plan}
    for r in rows:
        code=str(r['codigo']);cls=r['classificacao'];p=accounts.get(code)
        if not p or p['class_code']!=cls:
            alert(r,'CONTA_FORA_PLANO','Código/classificação não corresponde à versão aprovada. Atualize o plano; valores preservados.','REVISAR');continue
        r['analitica']='SIM' if p['analytical'] else 'NAO'
        # Contra nature inherited from approved parent descriptions, not only leaf name.
        parents=[v['description'] for k,v in classes.items() if cls==k or cls.startswith(k+'.')]
        contra=any(eh_redutora(s) for s in parents)
        misto=any(eh_prejuizo_misto(s) for s in parents)
        normal='D' if cls.split('.')[0] in ('1','4','5') else 'C' if cls.split('.')[0] in ('2','3') else None
        if contra and normal:normal='C' if normal=='D' else 'D'
        r['natureza_esperada']=normal or 'Não mapeada';r['redutora']='SIM' if contra else 'NAO'
        val=dec(r['saldo_atual'])
        if p['analytical']:
            if val and normal and ((val>0)!=(normal=='D')):
                if misto and not contra and normal=='C':
                    alert(r,'PREJUIZO_ACUMULADO','Saldo devedor em conta de lucros ou prejuízos acumulados: indica prejuízo acumulado, situação possível no Patrimônio Líquido; confirmar com o Razão e a apuração do resultado.','INFORMATIVO')
                else:alert(r,'NATUREZA_INVERTIDA',f'Saldo incompatível com natureza {normal}; verificar Razão e exceções.','REVISAR')
            if dec(r.get('debito','0'))==0 and dec(r.get('credito','0'))==0 and val:alert(r,'SEM_MOVIMENTO','Saldo mantido sem débitos/créditos no intervalo; verificar composição.','INFORMATIVO')
        else:
            children=[x for x in rows if x['classificacao'].rsplit('.',1)[0]==cls and x['classificacao']!=cls]
            if children:
                total=sum((dec(x['saldo_atual']) for x in children),Decimal(0))
                if total!=val:alert(r,'COMPOSICAO_SINTETICA',f'Filhos presentes somam {total}; sintética {val}. Verificar cobertura e composição.','REVISAR')
    for group in ('1','2','3','4'):
        leaves=[r for r in rows if r.get('analitica')=='SIM' and r['classificacao'].split('.')[0]==group]
        total=sum((abs(dec(r['saldo_atual'])) for r in leaves),Decimal(0))
        if len(leaves)>=3 and total:
            for r in leaves:
                share=abs(dec(r['saldo_atual']))/total
                if share>=Decimal('0.40'):alert(r,'CONCENTRACAO_GRUPO',f'Conta representa {str((share*100).quantize(Decimal(".1"))).replace(".", ",")}% da soma dos módulos dos saldos analíticos presentes no grupo {group}. Critério: 40%; não indica erro por si só.','INFORMATIVO')
    return alerts

def dashboard(rows,complete=True):
    by={r['classificacao']:r for r in rows}
    # Only explicit synthetic identity + description; no inferred account codes.
    definitions=[('Ativo circulante','1.1','CIRCULANTE'),('Ativo não circulante','1.2','CIRCULANTE'),
      ('Passivo circulante','2.1','CIRCULANTE'),('Passivo não circulante','2.2','CIRCULANTE'),
      ('Patrimônio líquido','2.3','PATRIM'),('Disponibilidades','1.1.1','DISPON'),('Clientes','1.1.2','CLIENT'),
      ('Estoques','1.1.5','ESTO'),('Receitas líquidas','3','RECEIT'),('Custos e despesas','4','RESULTADO')]
    # v3.0.100: plano com o não circulante em outro número (ex.: 1.3 ATIVO NÃO CIRCULANTE) — procura pelo nome no 2º nível
    for i,(label,cls,keyword) in enumerate(definitions):
        if cls in ('1.2','2.2') and not (by.get(cls) and 'NÃO CIRCULANTE' in by[cls]['descricao'].upper().replace('NAO','NÃO')):
            alt=next((c for c,r in sorted(by.items()) if c.startswith(cls[0]+'.') and c.count('.')==1 and re.search(r'N[ÃA]O[\s-]+CIRCULANTE',r['descricao'],re.I)),None)
            if alt: definitions[i]=(label,alt,'CIRCULANTE')
    out=[]
    for label,cls,keyword in definitions:
        r=by.get(cls);v=dec(r['saldo_atual']) if r and keyword in r['descricao'].upper() else None
        if v is not None and cls[0] in '23':v=-v
        out.append({'label':label,'classificacao':cls,'value':str(v) if v is not None else None})
    suppliers=sorted([r for r in rows if r['classificacao'].startswith('2.') and r['descricao'].strip().upper()=='FORNECEDORES'],key=lambda r:len(r['classificacao']))
    out.append({'label':'Fornecedores','classificacao':suppliers[0]['classificacao'] if suppliers else '—','value':str(-dec(suppliers[0]['saldo_atual'])) if suppliers else None})
    result=-(dec(by['3']['saldo_atual'])+dec(by['4']['saldo_atual'])) if '3' in by and '4' in by and complete else None
    out.append({'label':'Resultado contábil (classes 3 e 4)','classificacao':'3 / 4','value':str(result) if result is not None else None})
    return {'metrics':out,'complete':complete,'method':'Contas sintéticas identificadas por classificação e descrição; sem somar níveis hierárquicos. Valores ausentes não são zero.'}
