"""Approved native Gerente MAX PDF cash movement reader.

Values, legal entity and dates come exclusively from the source. PDF row locators are
system identifiers, NOT fiscal-document or payment confirmation numbers.
"""
from __future__ import annotations
from texto_pt import plur
import io
import re
from datetime import datetime
from decimal import Decimal
import pdfplumber

DATE = re.compile(r'^\d{2}/\d{2}/\d{4}$')
NUM = re.compile(r'^-?[\d.]+,\d{2}$')

def money(text):
    raw=str(text).strip().replace(' ', '')
    if not NUM.fullmatch(raw): raise ValueError('Moeda ambígua no relatório financeiro: '+raw[:30])
    d=Decimal(raw.replace('.','').replace(',','.'))
    return d.quantize(Decimal('0.01'))

def br(d): return f'{d:.2f}'.replace('.',',')

def norm_account(s): return re.sub(r'\D','',s or '').lstrip('0') or '0'

def parse_gerente_max(raw:bytes):
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        pages=[]
        for p in pdf.pages:
            # Position is authoritative: the text stream interleaves several columns.
            words=p.extract_words(x_tolerance=2, y_tolerance=3)
            grouped=[]
            for w in sorted(words,key=lambda a:(round(a['top'],1),a['x0'])):
                if grouped and abs(grouped[-1][0]['top']-w['top'])<=2.2:
                    grouped[-1].append(w)
                else:grouped.append([w])
            pages.append(grouped)
    if not pages:raise ValueError('PDF Gerente MAX sem páginas')
    first=' '.join(' '.join(w['text'] for w in group) for group in pages[0])
    if 'Extrato de Movimentação Financeira' not in first or 'GERENTE MAX' not in ' '.join(
        ' '.join(w['text'] for w in group) for group in pages[-1]).upper():
        raise ValueError('Documento não reconhecido como Extrato de Movimentação Financeira Gerente MAX')
    cnpj=re.search(r'CNPJ:\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})',first,re.I)
    if not cnpj:raise ValueError('CNPJ da empresa não identificado no relatório Gerente MAX')
    company=re.search(r'(.*?)\s+RUA\b', first, re.I)
    name=(company.group(1) if company else '').strip()
    if not name or len(name)>90:
        # v1.9.3: o endereço nem sempre começa com RUA (ROD, AV, FAZENDA...): a razão social é a 1ª linha
        name=' '.join(w['text'] for w in pages[0][0]).strip() if pages[0] else ''
    if not name or 'Extrato de Movimenta' in name:raise ValueError('Razão social não identificada no relatório')
    per=re.search(r'Per[ií]odo de\s*(\d{2}/\d{2}/\d{4})\s*[àa-]+\s*(\d{2}/\d{2}/\d{4})',first,re.I)
    if not per:raise ValueError('Período não identificado no Gerente MAX')
    period_start=datetime.strptime(per.group(1),'%d/%m/%Y').date().isoformat()
    period_end=datetime.strptime(per.group(2),'%d/%m/%Y').date().isoformat()
    # Linha da conta (logo acima do cabeçalho Data/Descrição). Dois formatos conhecidos:
    #   "CAIXA BANCO SANTANDER GRAOS DA TERRA C.C13002426-"   (conta truncada, sem dígito)
    #   "ITAU|8885|99786-9 BA"                                  (banco|agência|conta completa)
    linha_conta=''
    for group in pages[0]:
        t=' '.join(w['text'] for w in sorted(group,key=lambda w:w['x0']))
        if re.match(r'(?i)^Data\s+Descri',t):break
        linha_conta=t
    branch_printed='';bank_printed=''
    pipe=re.search(r'([A-ZÀ-Ú][A-ZÀ-Ú .]*?)\|\s*(\d{3,5})\s*\|\s*([\d.]+-?[\dXx]?)',linha_conta)
    account_match=re.search(r'C\.C\s*([\d.-]+)',first,re.I)
    # v1.9.5: "BRADESCO 7914 38-8 GO", "ITAU 8885 99587-1 ES", "BANCO BTG 50/02094657-0" (banco agência conta [UF])
    solta=re.match(r'^([A-ZÀ-Ú][A-ZÀ-Ú .]*?)\s+(\d{2,5})\s*[\s/]\s*([\d.]+-[\dXx])(?:\s+([A-Z]{2}))?\s*$',linha_conta.strip())
    account_full=None
    uf_printed=''
    if pipe:
        uf=re.search(r'\|\s*[\d.]+-?[\dXx]?\s+([A-Z]{2})\s*$',linha_conta.strip())
        uf_printed=uf.group(1) if uf else ''
    if solta and not pipe:
        bank_printed,branch_printed,account_printed=solta.group(1).strip(),solta.group(2),solta.group(3)
        uf_printed=solta.group(4) or ''
        account_full=norm_account(account_printed)
    elif pipe:
        bank_printed,branch_printed,account_printed=pipe.group(1).strip(),pipe.group(2),pipe.group(3)
        if '-' in account_printed:account_full=norm_account(account_printed)
    elif account_match:
        # '13002426-' in title is a truncated account identifier; not enough to match blindly.
        account_printed=account_match.group(1)
        if norm_account(account_printed).endswith('0') and account_printed[-1].isdigit():
            account_full=norm_account(account_printed)
    else:raise ValueError('Conta bancária não identificada na capa do relatório')
    if not bank_printed:
        up=linha_conta.upper()
        bank_printed=next((b for b in ('SANTANDER','ITAU','ITAÚ','BRADESCO','BANCO DO BRASIL','SICOOB','SICREDI','INTER','NUBANK','BTG','SAFRA','BANRISUL','CAIXA ECONOMICA','CAIXA ECONÔMICA','NORDESTE') if b in up),'')
    # saldo anterior impresso (abertura do período)
    saldo_anterior=None
    for group in pages[0]:
        t=' '.join(w['text'] for w in sorted(group,key=lambda w:w['x0']))
        m=re.match(r'(?i)^SALDO ANTERIOR\s+(-?[\d.]+,\d{2})$',t.strip())
        if m:saldo_anterior=money(m.group(1));break
    allrows=[];leftovers=[];page_rows=[]
    for page_no,grouped in enumerate(pages,1):
        positions=[];current=None;start_rows=len(allrows)
        for group in grouped:
            group.sort(key=lambda w:w['x0'])
            date_words=[w for w in group if w['x0']<95 and DATE.fullmatch(w['text'])]
            if date_words and date_words[0]['top']<555:
                dt=date_words[0]['text']
                # Only values in the *three* financial columns are monetary values.
                def text_range(lo,hi):
                    return ' '.join(w['text'] for w in group if lo<=w['x0']<hi)
                financial_words=[w['text'] for w in group if w['x0']>=600 and NUM.fullmatch(w['text'])]
                credit,debit,balance=(financial_words if len(financial_words)==3 else ('','',''))
                if not NUM.fullmatch(credit) or not NUM.fullmatch(debit) or not NUM.fullmatch(balance):
                    leftovers.append({'page':page_no,'date':dt,'reason':'Valores fora das colunas financeiras'})
                    current=None
                    continue
                c,d,b=money(credit),money(debit),money(balance)
                if c<0 or d<0 or (c>0 and d>0) or (c==0 and d==0):
                    leftovers.append({'page':page_no,'date':dt,'reason':'Crédito/débito incompatíveis'})
                    current=None
                    continue
                date=datetime.strptime(dt,'%d/%m/%Y').date().isoformat()
                if not period_start<=date<=period_end:
                    leftovers.append({'page':page_no,'date':dt,'reason':'Data fora do período declarado'})
                    current=None
                    continue
                reference=f'GMX-P{page_no:02d}-L{len(allrows)-start_rows+1:04d}'
                desc=text_range(93,366).strip()
                party=text_range(365,512).strip()
                pay_type=text_range(510,605).strip()
                amount=c-d
                current={'data':date,'descricao':desc,'pessoa':party,'forma_pagamento':pay_type,
                    'credito':br(c),'debito':br(d),'saldo_informado':br(b),
                    'valor':br(amount),'referencia':reference,'localizador_origem':reference,
                    'documento':'','natureza':'C' if amount>0 else 'D',
                    'pagina':page_no,'estorno':'SIM' if 'ESTORNO' in desc.upper() else 'NAO',
                    'categoria_operacional':'TRANSFERENCIA' if 'TRANSF.' in desc.upper() or 'TRANS. ENTRE CONTA' in desc.upper() else 'OUTRA'}
                # Only source-printed document references are reported as document numbers.
                ref=re.search(r'\bRef Documento n[ºo]\.?\s*(\d+)\b',desc,re.I)
                nf=re.search(r'\bNF\s*/?\s*(\d{3,9})(?!\d)',desc,re.I)
                current['documento']=ref.group(1) if ref else (nf.group(1) if nf else '')
                allrows.append(current)
                positions.append(current)
                continue
            # Continuation of the description, only if it is a properly located body line
            # following a transaction. Do not attach report headers/footers/totals.
            if current and not any(w['x0']<90 for w in group):
                data=' '.join(w['text'] for w in group if 93<=w['x0']<365)
                if data and not re.search(r'(?i)^(?:saldo anterior|total |sub total|página|período|gerente max|caixa banco|observa)',data):
                    if len(current['descricao'])+len(data)<600:
                        current['descricao']+=' '+data
        page_rows.append(len(allrows)-start_rows)
    if leftovers:raise ValueError(f'Gerente MAX: {len(leftovers)} linhas de movimentação com colunas ambíguas; importação bloqueada. Exemplo: {leftovers[0]}')
    if not allrows:raise ValueError('Gerente MAX: nenhuma movimentação reconhecida')
    candidates=sorted({m.group(1) for r in allrows for m in re.finditer(r'(?:RECEBIMENTO|RECIBIMENTO)\s+NA\s+CONTA\s+C+C?\s*(\d{8,14})',r['descricao'],re.I)})
    detected_candidate=candidates[0] if len(candidates)==1 and candidates[0].startswith(norm_account(account_printed)) else ''
    total_credit=sum((money(r['credito']) for r in allrows),Decimal('0'))
    total_debit=sum((money(r['debito']) for r in allrows),Decimal('0'))
    # Read printed totals as independent sources. A running balance may contain 1-cent
    # differences originating in ERP rounding; keep those as review points.
    last_page=' '.join(' '.join(w['text'] for w in row) for row in pages[-1])
    mcredit=re.search(r'Total Cr[eé]ditos:\s*([\d.]+,\d{2})',last_page,re.I)
    mdebit=re.search(r'Total D[eé]bitos:\s*([\d.]+,\d{2})',last_page,re.I)
    mbalance=re.search(r'Saldo Atual:\s*([\d.]+,\d{2})',last_page,re.I)
    if not(mcredit and mdebit and mbalance):raise ValueError('Gerente MAX: totais impressos não encontrados; importação bloqueada')
    printed_c=money(mcredit.group(1));printed_d=money(mdebit.group(1));printed_b=money(mbalance.group(1))
    printed_difference=(printed_c-total_credit,printed_d-total_debit)
    # Tolerância de arredondamento proporcional ao volume: relatórios grandes acumulam
    # centavos de arredondamento no ERP. 1 centavo a cada 100 lançamentos, teto 10 centavos.
    # Dentro da tolerância, a divergência NÃO bloqueia, mas é registrada como aviso de
    # revisão obrigatória abaixo (nada é escondido). Acima dela, bloqueia por segurança.
    rounding_tol=min(Decimal('0.10'),Decimal((len(allrows)//100)+1)*Decimal('0.01'))
    if any(abs(value)>rounding_tol for value in printed_difference):
        raise ValueError(f'Gerente MAX: somatório de lançamentos não fecha com o relatório além da tolerância de {br(rounding_tol)} para {len(allrows)} lançamentos: crédito {br(total_credit)}/{br(printed_c)} débito {br(total_debit)}/{br(printed_d)}')
    abertura=saldo_anterior if saldo_anterior is not None else Decimal('0')
    if abertura+total_credit-total_debit!=printed_b:
        # Some bank-system reports include cent rounding or invisible control movements.
        # Do not misreport a perfect closing balance.
        close_warning=(f'Saldo final impresso {br(printed_b)} difere de saldo anterior {br(abertura)} + movimento {br(total_credit-total_debit)} = '
                       f'{br(abertura+total_credit-total_debit)}; diferença de {br(printed_b-abertura-total_credit+total_debit)} no próprio relatório.')
    else:close_warning=None
    # v1.9.3: o saldo impresso linha a linha é uma prova independente do valor de cada lançamento.
    # O Gerente MAX guarda alguns valores (ex.: frete) com mais de 2 casas: o valor impresso difere
    # 1 centavo do quanto o saldo andou. Nada é alterado; as linhas ficam marcadas e somadas.
    arred=[];prev=saldo_anterior
    if prev is not None:
        for r in allrows:
            andou=money(r['saldo_informado'])-prev
            dif=andou-money(r['valor'])
            if dif:
                r['diferenca_saldo']=br(dif);arred.append((r['localizador_origem'],dif))
            prev=money(r['saldo_informado'])
    warnings=['Gerente MAX: movimentações do sistema financeiro, não comprovantes de baixa bancária. Conciliação requer extrato independente.',
       'Identificador GMX-Página-Linha é localizador técnico, não número de título/documento.',
       'Transferências entre contas exigem confirmação da contrapartida e não devem ser somadas como receita/despesa.']
    if any(value!=0 for value in printed_difference):
        warnings.append(f'DIVERGÊNCIA DE IMPRESSÃO: créditos nas linhas {br(total_credit)} versus total impresso {br(printed_c)}; débitos nas linhas {br(total_debit)} versus total impresso {br(printed_d)}. Diferença não ajustada, revisão humana obrigatória.')
    if close_warning:warnings.append(close_warning)
    if arred:
        warnings.append(f'{plur(len(arred), "lançamento", "lançamentos")} com valor impresso diferente do quanto o saldo do próprio relatório andou '
                        f'(soma {br(sum((d for _,d in arred),Decimal("0")))}); típico de valor guardado com mais de 2 casas no Gerente MAX. '
                        f'Exemplo: {arred[0][0]}. Valores mantidos como impressos.')
    return {'kind':'finance','rows':allrows,'metadata':{
        'source':'GERENTE_MAX','format':'PDF - Extrato de Movimentação Financeira',
        'cnpj':cnpj.group(1),'company_detected':name,'account_printed':account_printed,
        'bank_printed':bank_printed,'branch_printed':branch_printed,'uf_printed':uf_printed,
        'saldo_anterior_impresso':br(saldo_anterior) if saldo_anterior is not None else '',
        'arredondamento_linhas':len(arred),'arredondamento_total':br(sum((d for _,d in arred),Decimal('0'))),
        'account_incomplete':bool(not account_full), 'account':account_full or '',
        'account_candidate_from_movements':detected_candidate,
        'start':period_start,'end':period_end,'count':len(allrows),'pages':len(pages),
        'page_counts':page_rows,'total_creditos':br(total_credit),'total_debitos':br(total_debit),
        'saldo_atual_impresso':br(printed_b),'liquido_movimento':br(total_credit-total_debit),
        'warnings':warnings,'requires_review':True,'kind_scope':'CAIXA POR CONTA BANCARIA'
    }}
