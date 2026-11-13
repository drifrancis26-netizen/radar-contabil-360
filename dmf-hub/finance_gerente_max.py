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

def conta_da_capa(linha_conta:str, first:str)->dict:
    """Banco, agência, conta e UF da linha da conta na capa (separado em v3.0.91 para testar cada formato)."""
    branch_printed='';bank_printed=''
    pipe=re.search(r'([A-ZÀ-Ú][A-ZÀ-Ú .]*?)\|\s*(\d{3,5})\s*\|\s*([\d.]+-?[\dXx]?)',linha_conta)
    account_match=re.search(r'C\.C\.?\s*(\d[\d.-]*)',first,re.I)
    # v3.0.109: "BANCO DO BRASIL C.C. 457-X" (banco + "C.C." + conta-dígito, sem agência — GRÃOS DA TERRA TRANSPORTES)
    cc_banco=re.match(r'^([A-ZÀ-Ú][A-ZÀ-Ú .]*?)\s+C\.?\s?C\.?\s*([\d.]+-[\dXx])(?:\s+([A-Z]{2}))?\s*$',linha_conta.strip(),re.I)
    # v1.9.5: "BRADESCO 7914 38-8 GO", "ITAU 8885 99587-1 ES", "BANCO BTG 50/02094657-0" (banco agência conta [UF])
    solta=re.match(r'^([A-ZÀ-Ú][A-ZÀ-Ú .]*?)\s+(\d{2,5})\s*[\s/]\s*([\d.]+-[\dXx])(?:\s+([A-Z]{2}))?\s*$',linha_conta.strip())
    # v3.0.100: "ITAU 63231-8 SC TRANSPORTE" / "ITAU 99795-0 SC HOLDING" (banco conta-dígito + apelido da conta)
    apelido=re.match(r'^([A-ZÀ-Ú][A-ZÀ-Ú .]*?)\s+([\d.]{4,}-[\dXx])\s+(?![A-Z]{2}$)(\S.*)$',linha_conta.strip())
    # v3.0.91: "ITAU 99786-9 BA" (banco conta-dígito UF, SEM agência — SC AGRO): a conta completa com dígito basta;
    # a agência fica em branco e o cadastro decide (a conferência da conta exige igualdade exata com o dígito)
    sem_ag=re.match(r'^([A-ZÀ-Ú][A-ZÀ-Ú .]*?)\s+([\d.]{4,}-[\dXx])(?:\s+([A-Z]{2}))?\s*$',linha_conta.strip())
    account_full=None
    uf_printed=''
    if pipe:
        uf=re.search(r'\|\s*[\d.]+-?[\dXx]?\s+([A-Z]{2})\s*$',linha_conta.strip())
        uf_printed=uf.group(1) if uf else ''
    if cc_banco and not pipe:
        bank_printed,account_printed=cc_banco.group(1).strip(),cc_banco.group(2)
        uf_printed=cc_banco.group(3) or ''
        account_full=norm_account(account_printed)
    elif solta and not pipe:
        bank_printed,branch_printed,account_printed=solta.group(1).strip(),solta.group(2),solta.group(3)
        uf_printed=solta.group(4) or ''
        account_full=norm_account(account_printed)
    elif sem_ag and not pipe:
        bank_printed,account_printed=sem_ag.group(1).strip(),sem_ag.group(2)
        uf_printed=sem_ag.group(3) or ''
        account_full=norm_account(account_printed)
    elif apelido and not pipe:
        bank_printed,account_printed=apelido.group(1).strip(),apelido.group(2)
        account_full=norm_account(account_printed)
    elif pipe:
        bank_printed,branch_printed,account_printed=pipe.group(1).strip(),pipe.group(2),pipe.group(3)
        if '-' in account_printed:account_full=norm_account(account_printed)
    elif account_match:
        # '13002426-' in title is a truncated account identifier; not enough to match blindly.
        account_printed=account_match.group(1)
        if norm_account(account_printed).endswith('0') and account_printed[-1].isdigit():
            account_full=norm_account(account_printed)
    else:
        # v3.0.100: capa sem conta reconhecível não recusa mais o arquivo: o operador confirma a conta na importação
        # (o relatório continua tendo de fechar linha a linha e no saldo final).
        return {'bank_printed':'','branch_printed':'','account_printed':'','uf_printed':'','account_full':None,'conta_nao_identificada':True,'linha_conta':linha_conta[:120]}
    if not bank_printed:
        up=linha_conta.upper()
        bank_printed=next((b for b in ('SANTANDER','ITAU','ITAÚ','BRADESCO','BANCO DO BRASIL','SICOOB','SICREDI','INTER','NUBANK','BTG','SAFRA','BANRISUL','CAIXA ECONOMICA','CAIXA ECONÔMICA','NORDESTE') if b in up),'')
    return {'bank_printed':bank_printed,'branch_printed':branch_printed,'account_printed':account_printed,'uf_printed':uf_printed,'account_full':account_full}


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
    _cc=conta_da_capa(linha_conta,first)
    bank_printed,branch_printed,account_printed,uf_printed,account_full=(_cc[k] for k in ('bank_printed','branch_printed','account_printed','uf_printed','account_full'))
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
    mcredit=re.search(r'Total Cr[eé]ditos:\s*(-?[\d.]+,\d{2})',last_page,re.I)
    mdebit=re.search(r'Total D[eé]bitos:\s*(-?[\d.]+,\d{2})',last_page,re.I)
    mbalance=re.search(r'Saldo Atual:\s*(-?[\d.]+,\d{2})',last_page,re.I)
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
        'conta_nao_identificada':bool(_cc.get('conta_nao_identificada')),'linha_conta_capa':_cc.get('linha_conta',''),
        'start':period_start,'end':period_end,'count':len(allrows),'pages':len(pages),
        'page_counts':page_rows,'total_creditos':br(total_credit),'total_debitos':br(total_debit),
        'saldo_atual_impresso':br(printed_b),'liquido_movimento':br(total_credit-total_debit),
        'warnings':warnings,'requires_review':True,'kind_scope':'CAIXA POR CONTA BANCARIA'
    }}


# ------------------------------------------------------------------ v3.0.72.8: relatório com VÁRIAS contas (caixa/banco)

def eh_varias_contas(paginas_texto) -> bool:
    """Gerente MAX com uma seção por conta (cada uma termina em "Sub Total:") — ex.: DA FEIRA GRÃOS, 16 contas."""
    return sum(t.count('Sub Total:') for t in paginas_texto) >= 2


def _linhas(raw):
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for pn, p in enumerate(pdf.pages, 1):
            grupos = []
            for w in sorted(p.extract_words(x_tolerance=2, y_tolerance=3), key=lambda a: (round(a['top'], 1), a['x0'])):
                if grupos and abs(grupos[-1][0]['top'] - w['top']) <= 2.2:
                    grupos[-1].append(w)
                else:
                    grupos.append([w])
            for g in grupos:
                g.sort(key=lambda w: w['x0'])
                yield pn, g


def parse_gerente_max_contas(raw: bytes):
    """Uma seção por conta: SALDO ANTERIOR, lançamentos e "Sub Total: crédito débito saldo acumulado". Cada conta é
    provada (saldo anterior + lançamentos = saldo final; Sub Total = soma das linhas; saldo acumulado do Sub Total =
    acumulado anterior + saldo da conta) e o resumo final (Total Créditos/Débitos, Saldo Atual e saldo de cada conta)
    confere o relatório inteiro. Nada é ajustado: o que não fecha bloqueia a conta."""
    import hashlib
    from collections import OrderedDict
    secoes, sec, cur, nome_pendente = [], None, None, ''
    texto_tudo, resumo_contas, totais = [], {}, {}
    em_resumo = False
    for pn, g in _linhas(raw):
        t = ' '.join(w['text'] for w in g)
        texto_tudo.append(t)
        if re.search(r'GERENTE MAX - O seu|P[áa]gina \d+ de \d+$', t):   # rodapé (não o fornecedor GERENTE MAX SOFTWARES)
            continue
        if re.match(r'(?i)^Caixa/Banco\s+Saldo', t):
            em_resumo = True
        for k, rx in (('anterior', r'Saldo Anterior:\s*(-?[\d.]+,\d{2})'), ('creditos', r'Total Cr[eé]ditos:\s*(-?[\d.]+,\d{2})'),
                      ('debitos', r'Total D[eé]bitos:\s*(-?[\d.]+,\d{2})'), ('atual', r'Saldo Atual:\s*(-?[\d.]+,\d{2})')):
            m = re.search(rx, t, re.I)
            if m and em_resumo:
                totais[k] = money(m.group(1))
        if em_resumo:
            esq = [w for w in g if w['x0'] < 330]
            m = re.match(r'^(.*?)\s+(-?[\d.]+,\d{2})$', ' '.join(w['text'] for w in esq))
            if m and not m.group(1).upper().startswith(('CAIXA/BANCO', 'SALDO')) and m.group(1).strip().upper() != 'TOTAL':
                resumo_contas[m.group(1).strip()] = money(m.group(2))
            continue
        if re.match(r'(?i)^Data\s+Descri', t):
            sec = {'nome': nome_pendente, 'abertura': None, 'itens': [], 'sub': None, 'pagina': pn}
            secoes.append(sec); cur = None
            continue
        if g[0]['x0'] < 40 and not DATE.fullmatch(g[0]['text']):
            nome_pendente = t.strip(); cur = None
            continue
        if not sec:
            continue
        m = re.match(r'(?i)^SALDO ANTERIOR\s+(-?[\d.]+,\d{2})$', t.strip())
        if m:
            sec['abertura'] = money(m.group(1)); continue
        m = re.search(r'Sub Total:\s*(-?[\d.]+,\d{2})\s+(-?[\d.]+,\d{2})\s+(-?[\d.]+,\d{2})', t)
        if m:
            sec['sub'] = tuple(money(x) for x in m.groups()); cur = None; continue
        datas = [w for w in g if w['x0'] < 95 and DATE.fullmatch(w['text'])]
        if datas:
            fin = [w['text'] for w in g if w['x0'] >= 600 and NUM.fullmatch(w['text'])]
            if len(fin) != 3:
                raise ValueError(f'Gerente MAX: linha de {datas[0]["text"]} (página {pn}, conta {sec["nome"]}) com valores fora das '
                                 'colunas; importação bloqueada')
            c, d, b = (money(x) for x in fin)
            if c < 0 or d < 0 or (c and d) or not (c or d):
                raise ValueError(f'Gerente MAX: crédito/débito incompatíveis em {datas[0]["text"]} (página {pn}); importação bloqueada')
            faixa = lambda lo, hi: ' '.join(w['text'] for w in g if lo <= w['x0'] < hi).strip()
            cur = {'data': datetime.strptime(datas[0]['text'], '%d/%m/%Y').date().isoformat(), 'descricao': faixa(93, 366),
                   'pessoa': faixa(365, 512), 'documento': faixa(510, 600), 'c': c, 'd': d, 'saldo': b, 'pagina': pn}
            sec['itens'].append(cur)
            continue
        if cur and not any(w['x0'] < 90 for w in g):
            extra = ' '.join(w['text'] for w in g if 93 <= w['x0'] < 365)
            if extra and len(cur['descricao']) + len(extra) < 600:
                cur['descricao'] += ' ' + extra
    primeira = ' '.join(texto_tudo[:12])
    cnpj = re.search(r'CNPJ:\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})', primeira)
    per = re.search(r'Per[ií]odo de\s*(\d{2}/\d{2}/\d{4})\s*[àa-]+\s*(\d{2}/\d{2}/\d{4})', primeira, re.I)
    if not (cnpj and per and secoes):
        raise ValueError('Gerente MAX (várias contas): CNPJ, período ou contas não identificados')
    ini = datetime.strptime(per.group(1), '%d/%m/%Y').date().isoformat()
    fim = datetime.strptime(per.group(2), '%d/%m/%Y').date().isoformat()
    nome_emp = texto_tudo[0].strip()
    Z0 = Decimal('0')
    acumulado = Z0
    soma_c = soma_d = Z0
    for s in secoes:
        s['avisos'] = []; s['centavos'] = 0
        if s['abertura'] is None:
            s['avisos'].append('Conta sem SALDO ANTERIOR impresso.')
        if s['sub'] is None:
            s['avisos'].append('Conta sem "Sub Total" impresso.')
        saldo = s['abertura'] or Z0
        for it in s['itens']:
            calc = saldo + it['c'] - it['d']
            dif = it['saldo'] - calc
            if dif and abs(dif) <= Decimal('0.01'):
                s['centavos'] += 1
            elif dif:
                s['avisos'].append(f'{it["data"]} {it["descricao"][:40]}: saldo impresso {br(it["saldo"])} difere do calculado {br(calc)}.')
            saldo = it['saldo']
        s['final'] = saldo
        c = sum((it['c'] for it in s['itens']), Z0); d = sum((it['d'] for it in s['itens']), Z0)
        soma_c += c; soma_d += d
        # o Gerente MAX guarda valores com mais de 2 casas: o Sub Total pode diferir alguns centavos da soma das linhas
        # impressas (1 centavo a cada 100 linhas, teto 10 centavos) — fica como aviso; acima disso a conta não fecha
        tol = max(min(Decimal('0.10'), Decimal(len(s['itens']) // 100 + 1) * Decimal('0.01')), s['centavos'] * Decimal('0.01'))
        s['tol'] = tol
        s['ressalvas'] = []
        if s['sub']:
            for nome, imp, calc in (('créditos', s['sub'][0], c), ('débitos', s['sub'][1], d)):
                if imp != calc:
                    (s['ressalvas'] if abs(imp - calc) <= tol else s['avisos']).append(
                        f'Sub Total de {nome} impresso {br(imp)} e soma das linhas {br(calc)} (diferença {br(imp - calc)}).')
            acumulado += saldo
            if s['sub'][2] != acumulado:
                (s['ressalvas'] if abs(s['sub'][2] - acumulado) <= tol else s['avisos']).append(
                    f'Saldo acumulado do Sub Total {br(s["sub"][2])} e calculado {br(acumulado)}.')
                acumulado = s['sub'][2]
        impresso = next((v for k, v in resumo_contas.items() if k.upper().startswith(s['nome'].upper()[:30]) or s['nome'].upper().startswith(k.upper()[:30])), None)
        if impresso is not None and impresso != saldo:
            s['avisos'].append(f'Saldo da conta no resumo final {br(impresso)} difere do saldo da última linha {br(saldo)}.')
        s['c'], s['d'] = c, d
    avisos_gerais = []
    tol_total = sum((s.get('tol') or Z0 for s in secoes), Z0)
    if totais.get('creditos') is not None and (totais['creditos'], totais.get('debitos')) != (soma_c, soma_d) and \
            max(abs(totais['creditos'] - soma_c), abs((totais.get('debitos') or Z0) - soma_d)) <= tol_total:
        avisos_gerais.append(f'Resumo do relatório: créditos/débitos {br(totais["creditos"])}/{br(totais.get("debitos") or Z0)} e soma das '
                             f'contas {br(soma_c)}/{br(soma_d)}: diferença de centavos do arredondamento do próprio relatório.')
    elif totais.get('creditos') is not None and (totais['creditos'], totais.get('debitos')) != (soma_c, soma_d):
        avisos_gerais.append(f'Resumo do relatório: créditos/débitos {br(totais["creditos"])}/{br(totais.get("debitos") or Z0)}, mas as contas '
                             f'impressas somam {br(soma_c)}/{br(soma_d)} (diferença de {br(totais["creditos"] - soma_c)}/'
                             f'{br((totais.get("debitos") or Z0) - soma_d)}): há movimento de conta que não saiu impresso. As contas abaixo '
                             'fecham sozinhas; confira a conta que falta no Gerente MAX.')
    if totais.get('atual') is not None and resumo_contas and sum(resumo_contas.values(), Z0) != totais['atual']:
        avisos_gerais.append('A soma dos saldos por conta no resumo final difere do Saldo Atual impresso.')
    # Divergência só no resumo geral (ex.: conta que entra no total mas não foi impressa) não bloqueia as contas que se
    # provaram sozinhas; vai como aviso em todas as partes.
    _gerais = avisos_gerais
    sem_mov = [k for k in resumo_contas if not any(k.upper().startswith(s['nome'].upper()[:30]) or s['nome'].upper().startswith(k.upper()[:30]) for s in secoes)]
    h = hashlib.sha256(raw).hexdigest()
    partes, resumo = OrderedDict(), []
    for i, s in enumerate(secoes, 1):
        meses = OrderedDict()
        for it in s['itens']:
            meses.setdefault(it['data'][:7], []).append(it)
        abertura = s['abertura'] or Z0
        for mes, itens in (meses.items() or [(fim[:7], [])]):
            fecha = itens[-1]['saldo'] if itens else abertura
            p_ini = max(ini, mes + '-01'); p_fim = min(fim, _ultimo_dia_mes(mes))
            chave = f's{i}|{mes}'
            rows = []
            for k, it in enumerate(itens, 1):
                v = it['c'] - it['d']
                ref = f'GMX-S{i:02d}-P{it["pagina"]:02d}-L{k:04d}'
                desc = re.sub(r'\s+', ' ', it['descricao']).strip()
                nf = re.search(r'\bRef Documento n[ºo]\.?\s*(\d+)\b', desc, re.I) or re.search(r'\bNF\s*/?\s*(\d{3,9})(?!\d)', desc, re.I)
                rows.append({'data': it['data'], 'descricao': desc, 'pessoa': it['pessoa'], 'documento': it['documento'] or (nf.group(1) if nf else ''),
                             'credito': br(it['c']), 'debito': br(it['d']), 'saldo_informado': br(it['saldo']), 'valor': br(v),
                             'referencia': ref, 'localizador_origem': ref, 'natureza': 'C' if v > 0 else 'D', 'pagina': it['pagina'],
                             'estorno': 'SIM' if 'ESTORNO' in desc.upper() else 'NAO',
                             'categoria_operacional': 'TRANSFERENCIA' if re.search(r'TRANSF\.?\s*ENTRE\s*CONTAS', desc.upper()) else 'OUTRA'})
            cc = sum((it['c'] for it in itens), Z0); dd = sum((it['d'] for it in itens), Z0)
            caixa = s['nome'].upper().startswith('CAIXA ') and not re.search(r'BANCO|C\.C', s['nome'].upper())
            trans = sum(1 for r in rows if r['categoria_operacional'] == 'TRANSFERENCIA')
            av = list(s['avisos']) + _gerais + [x + ' Arredondamento do próprio relatório; valores mantidos como impressos.' for x in s['ressalvas']]
            if s['centavos']:
                av.append(f'O próprio relatório arredondou o saldo acumulado em 1 centavo em {plur(s["centavos"], "linha", "linhas")}; '
                          'valores mantidos como impressos.')
            if trans:
                av.append(f'{plur(trans, "transferência", "transferências")} entre contas da própria empresa: importe também as outras '
                          'contas deste relatório para o motor casar as duas pontas.')
            partes[chave] = {'kind': 'finance', 'rows': rows, 'metadata': {
                'source': 'GERENTE_MAX_CONTAS', 'format': 'PDF - Gerente MAX Extrato de Movimentação Financeira (várias contas)',
                'parte': chave, 'secao': s['nome'], 'chave_secao': _chave_secao(s['nome']), 'conta_relatorio': s['nome'],
                'account_printed': _conta_do_nome(s['nome']), 'bank_printed': s['nome'], 'cnpj': cnpj.group(1), 'company_detected': nome_emp,
                'start': p_ini, 'end': p_fim, 'count': len(rows), 'saldo_anterior': br(abertura), 'saldo_anterior_impresso': br(abertura),
                'saldo_final_impresso': br(fecha), 'total_creditos': br(cc), 'total_debitos': br(dd), 'liquido_movimento': br(cc - dd),
                'netMovement': br(cc - dd), 'arredondamento_linhas': s['centavos'], 'hash': h, 'warnings': av, 'requires_review': True,
                'kind_scope': 'CAIXA POR CONTA BANCARIA'}}
            resumo.append({'parte': chave, 'secao': s['nome'], 'chave_secao': _chave_secao(s['nome']), 'conta': s['nome'], 'banco': s['nome'],
                           'numero': _conta_do_nome(s['nome']), 'mes': mes, 'inicio': p_ini, 'fim': p_fim, 'caixa': caixa,
                           'sem_movimento': not itens, 'saldo_inicial': br(abertura), 'saldo_final': br(fecha), 'linhas': len(rows),
                           'avisos': av[:5], 'centavos': s['centavos'], 'conferido': not s['avisos'],
                           'entradas': br(cc), 'saidas': br(dd), 'transferencias': trans})
            abertura = fecha
    av_rel = [f'Relatório com {len(secoes)} contas com movimento, cada uma conferida pelo próprio saldo e pelo Sub Total: importe por '
              'Conciliação › "Importar arquivos do mês" (ou solte o arquivo na tela) e escolha a conta de cada uma.']
    if sem_mov:
        av_rel.append(f'Contas sem movimento no período (só no resumo): {", ".join(sem_mov)}.')
    return {'kind': 'finance', 'rows': [], 'partes': partes, 'metadata': {
        'source': 'GERENTE_MAX_CONTAS', 'format': 'PDF - Gerente MAX (várias contas)', 'multi_contas': True, 'partes': resumo,
        'start': ini, 'end': fim, 'cnpj': cnpj.group(1), 'company_detected': nome_emp, 'count': sum(p['linhas'] for p in resumo),
        'hash': h, 'total_creditos': br(soma_c), 'total_debitos': br(soma_d), 'warnings': av_rel + avisos_gerais}}


def _ultimo_dia_mes(mes):
    import calendar
    a, m = int(mes[:4]), int(mes[5:7])
    return f'{mes}-{calendar.monthrange(a, m)[1]:02d}'


def _chave_secao(nome):
    import sistema_controle_v320 as SC
    return SC.chave_secao(nome)


def _conta_do_nome(nome):
    m = re.search(r'C\.?\s*C\.?\s*([\d.]+-?[\dXx]?)', nome or '', re.I)
    return m.group(1) if m else ''
