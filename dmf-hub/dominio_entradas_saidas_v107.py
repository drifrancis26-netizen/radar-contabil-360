"""Reader for Domínio Acompanhamento de Entradas / Saídas (fiscal ledger).

Fiscal event dates are NOT bank payment/settlement dates. Source document and
per-row PDF coordinates are preserved, with no accounting posting.

Validated against the supplied ACOMPANHAMENTO DE ENTRADAS PDF (Aug/Sep 2026).
Saídas uses matching fixed-column schema, and must be validated with real sample.
"""
from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from io import BytesIO
import re
import pdfplumber

DATE=re.compile(r'^\d{2}/\d{2}/\d{4}$')
BR_VALUE=re.compile(r'^\d+(?:[ .]\d{3})*,\d{2}$')

def _money(raw):
    v=re.sub(r'\s+','',str(raw)).replace('.','')
    if not re.fullmatch(r'\d+,\d{2}',v):raise ValueError('Valor contábil ilegível: '+str(raw))
    return Decimal(v.replace(',','.'))

def _group(words):
    lines=[]
    for w in sorted(words,key=lambda o:(round(o['top'],1),o['x0'])):
        if lines and abs(lines[-1][0]['top']-w['top'])<2.4:lines[-1].append(w)
        else:lines.append([w])
    return lines

def _column(g,x1,x2):
    return ' '.join(w['text'] for w in sorted(g,key=lambda x:x['x0']) if x1<=w['x0']<x2).strip()

def parse_dominio_ledger_pdf(raw:bytes, expected_kind:str|None=None):
    if not raw.startswith(b'%PDF-'):raise ValueError('Acompanhamento Domínio: PDF nativo obrigatório')
    rows=[];names=[];cnpjs=set();page_counts=[];unread=[];totals=[];periods=[];directions=set();substitute_rows=[]
    with pdfplumber.open(BytesIO(raw)) as doc:
        if not doc.pages:raise ValueError('Documento vazio')
        for page_num,page in enumerate(doc.pages,1):
            lines=_group(page.extract_words(x_tolerance=2,y_tolerance=3))
            head=' '.join(_column(g,0,590) for g in lines[:14])
            direction='entradas' if re.search('ACOMPANHAMENTO DE ENTRADAS',head,re.I) else ('saidas' if re.search('ACOMPANHAMENTO DE SA[IÍ]DAS',head,re.I) else '')
            if not direction:raise ValueError(f'Página {page_num}: cabeçalho ACOMPANHAMENTO DE ENTRADAS/SAÍDAS não reconhecido')
            directions.add(direction)
            cnpj=re.search(r'CNPJ:\s*([\d./-]{14,20})',head,re.I)
            if not cnpj:raise ValueError(f'Página {page_num}: CNPJ não identificado')
            cnpjs.add(re.sub(r'\D','',cnpj.group(1)))
            period=re.search(r'Per[ií]odo:\s*(\d{2}/\d{2}/\d{4})\s+at[eé]\s+(\d{2}/\d{2}/\d{4})',head,re.I)
            if not period:raise ValueError(f'Página {page_num}: período fiscal não localizado')
            periods.append(tuple(datetime.strptime(v,'%d/%m/%Y').date().isoformat() for v in period.groups()))
            name=_column(lines[0],0,495)
            names.append(name)
            start=len(rows)
            for group in lines:
                dt=next((w['text'] for w in group if 21<=w['x0']<=46 and DATE.fullmatch(w['text'])),None)
                if not dt:continue
                code=_column(group,5,24)
                if not re.fullmatch(r'\d{1,9}',code):continue  # page header date is not a transaction
                note=_column(group,94,117)
                series=_column(group,117,140)
                supplier=_column(group,189,267)
                cfop=_column(group,267,288)
                value_cells=_column(group,330,387)
                # example: `59 546,00ICMS` in the printed Valor Contábil / Tipo columns
                m=re.search(r'(\d[\d .]*,\d{2})(?:\s*[A-Z]+)?$',value_cells)
                recovered=False
                if not m and re.search(r'ICMS$',value_cells):
                    # Overprinted long supplier name may obscure Valor Contábil; the independent
                    # printed 'Outras' column is admissible ONLY when tax/base fields are all zero.
                    # Record the recovered source column and verify against Total Geral.
                    tax_cols=[_column(group,*col) for col in ((410,430),(430,455),(468,500),(516,543))]
                    right=_column(group,545,575)
                    if all(re.fullmatch(r'0,00',v) for v in tax_cols) and BR_VALUE.fullmatch(right):
                        m=re.fullmatch(r'(\d[\d .]*,\d{2})',right)
                        recovered=True
                if not (re.fullmatch(r'\d{1,9}',code) and note and m and supplier):
                    unread.append({'page':page_num,'date':dt,'code':code,'value_text':value_cells})
                    continue
                value=_money(m.group(1))
                right=_column(group,545,575)
                tax_cols=[_column(group,*col) for col in ((410,430),(430,455),(468,500),(516,543))]
                if (not recovered and BR_VALUE.fullmatch(right) and
                    all(v=='0,00' for v in tax_cols)):
                    other=_money(right)
                    # Only treat a truncated printed value as overprinted when the
                    # independently printed Outras has the same decimal suffix.
                    if other!=value and str(other).endswith(str(value)):
                        value=other;recovered=True
                if recovered:substitute_rows.append(f'P{page_num} código {code}: valor conferido pela coluna Outras (Valor Contábil sobreposto); revisar PDF')
                date=datetime.strptime(dt,'%d/%m/%Y').date().isoformat()
                if not periods[-1][0]<=date<=periods[-1][1]:
                    unread.append({'page':page_num,'date':dt,'reason':'fora do período'})
                    continue
                rows.append({'data_emissao':date,'nota':note,'serie':series,'codigo':code,
                  'fornecedor_cliente':supplier,'cfop_impresso':cfop,'valor_contabil':str(value),
                  'pagina':page_num,'valor_coluna':('OUTRAS_CONDICIONAL' if recovered else 'VALOR_CONTABIL'), 'origem':f'DOM-{direction.upper()}-P{page_num:02d}-C{code}',
                  'natureza_fonte':'DOCUMENTO_FISCAL_NAO_COMPROVANTE_DE_PAGAMENTO'})
            page_counts.append(len(rows)-start)
            for line in lines:
                if 'Total Geral' in _column(line,0,180):
                    # Printed grand total usually begins on the next line at x334.
                    idx=lines.index(line)
                    for candidate in lines[idx+1:idx+3]:
                        s=_column(candidate,325,385)
                        m=re.search(r'(\d[\d .]*,\d{2})',s)
                        if m:totals.append(_money(m.group(1)));break
    if len(cnpjs)!=1 or len(directions)!=1 or len(set(periods))!=1:raise ValueError('Páginas com CNPJ, período ou direção incompatíveis')
    direction=next(iter(directions))
    if expected_kind and direction!=expected_kind:raise ValueError('Tipo do documento não corresponde à direção selecionada')
    if unread:raise ValueError(f'{len(unread)} lançamento(s) do acompanhamento fiscal não puderam ser lidos; importação bloqueada. Exemplo: {unread[0]}')
    if not rows:raise ValueError('Nenhuma nota fiscal reconhecida no relatório')
    total=sum((Decimal(r['valor_contabil']) for r in rows),Decimal('0.00'))
    if totals and any(abs(t-total)>Decimal('0.01') for t in totals):
        raise ValueError(f'Total das notas {total} diferente do total geral impresso {totals}; importação fiscal bloqueada')
    warnings=['ACOMPANHAMENTO DE ENTRADAS/SAÍDAS é livro de documentos fiscais: a data da nota NÃO é a data da baixa bancária.',
              'Nota fiscal não comprova pagamento/recebimento; revisar documentos e títulos do financeiro.',
              'Nomes de fornecedores, CFOP e colunas podem se sobrepor na impressão; revisar documento original.',
              'Dados fiscais são fonte auxiliar para confronto, nunca lançamentos ou baixas automáticas.']
    if substitute_rows:warnings.append('VALORES A CONFERIR: '+ '; '.join(substitute_rows))
    if direction=='saidas':warnings.append('Layout de SAÍDAS ainda requer homologação com amostra real da empresa.')
    return {'kind':'fiscal_'+direction,'rows':rows,'metadata':{
        'cnpj':next(iter(cnpjs)),'company_detected':names[0],
        'start':periods[0][0],'end':periods[0][1], 'count':len(rows),
        'pages':len(page_counts),'page_counts':page_counts,'total_valor_contabil':str(total),
        'total_impresso':str(totals[-1]) if totals else None,
        'warnings':warnings,'requires_review':True,
        'layout_homologated':direction=='entradas',
        'tipo':direction,'source':'DOMINIO_ACOMPANHAMENTO_FISCAL'}}
