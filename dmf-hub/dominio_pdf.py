"""Extrator auditável de PDF Domínio, sem PyMuPDF/_extra.

Usa pdfplumber/pdfminer para extração vetorial. O layout é homologado somente
para os modelos enviados, e a leitura falha fechada ante formatos inesperados.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import hashlib
import io
import re
from bisect import bisect_left, bisect_right
from functools import lru_cache

import pdfplumber
from engine import ValidationError, parse_money, periods_between

MAX_PDF_PAGES=400   # v1.9.4: Comparativo consolidado da SC AGRO tem 63 páginas
CNPJ_PATTERN=re.compile(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}')
CODE_FISCAL=re.compile(r'\d{4}')
FISCAL_AMOUNT=re.compile(r'\d+,\d{2}')
ACCOUNT_AMOUNT=re.compile(r'(\d+,\d{2})([CD]?)')
MONTH_HEADER=re.compile(r'\d{2}/\d{4}')

@dataclass(frozen=True)
class ParsedPDF:
    kind: str
    file: str
    hash: str
    cnpj: str
    company: str
    start: str
    end: str
    scope: str
    entries: tuple[dict,...]
    totals: dict
    pages: int


def _currency(val: str)->Decimal:
    return parse_money(val,'BR')


def _words(page):
    # Versioned tolerances: these are native Domínio PDFs, not OCR.
    return page.extract_words(x_tolerance=1,y_tolerance=1,keep_blank_chars=False)


@lru_cache(maxsize=8)
def _char_index(page):
    ordered=sorted(page.chars,key=lambda c:c['top'])
    return [c['top'] for c in ordered],ordered


def _near_chars(page,y,tolerance):
    tops,ordered=_char_index(page)
    return ordered[bisect_left(tops,y-tolerance):bisect_right(tops,y+tolerance)]


def _digits_at(page, y, start, end, baseline_tolerance=0.15, allow_nature=False):
    """Glyphs from an exact geometric value region; skips overlapping labels.

    The fiscal Sum-by-section check prevents acceptance of a shifted amount.
    """
    allowed='0123456789,CD' if allow_nature else '0123456789,'
    chars=(c for c in _near_chars(page,y,baseline_tolerance)
           if start<=c['x0']<end and c['text'] in allowed)
    return ''.join(c['text'] for c in sorted(chars,key=lambda c:c['x0']))


def _meta(page,kind):
    text=page.extract_text(x_tolerance=1,y_tolerance=1) or ''
    mt=CNPJ_PATTERN.search(text)
    if not mt:
        raise ValidationError('CNPJ não identificado no cabeçalho do PDF')
    cnpj=mt.group(0)
    company_match=re.search(r'GRAOS DA TERRA LTDA|GRÃOS DA TERRA LTDA',text,re.I)
    company=company_match.group(0) if company_match else ''
    if kind=='fiscal':
        m=re.search(r'(\d{2}/\d{2}/\d{4})\s+até\s+(\d{2}/\d{2}/\d{4})',text,re.I)
    else:
        m=re.search(r'(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})',text)
    if not m:raise ValidationError('Período não identificado no cabeçalho')
    try:
        start,end=(datetime.strptime(m.group(i),'%d/%m/%Y').strftime('%Y-%m') for i in (1,2))
    except ValueError as exc:
        raise ValidationError('Período inválido no PDF') from exc
    periods_between(start,end)
    scope='CONSOLIDADO' if kind=='contabil' and re.search(r'\bCONSOLIDADO\b',text) else 'NÃO IDENTIFICADO'
    return cnpj,company,start,end,scope


def _fiscal(doc,name,digest):
    if len(doc.pages)!=1:
        raise ValidationError('Resumo por Acumulador esperado em uma página para este layout. Exportação diferente exige adaptação.')
    p=doc.pages[0]
    if not 580<=p.width<=620 or not 825<=p.height<=855:
        raise ValidationError('Layout do Resumo por Acumulador diferente do homologado')
    text=p.extract_text(x_tolerance=1,y_tolerance=1) or ''
    if not all(k in text for k in ('RESUMO POR ACUMULADOR','ENTRADAS','SAÍDAS')):
        raise ValidationError('O documento não é o Resumo por Acumulador do sistema contábil')
    cnpj,company,start,end,scope=_meta(p,'fiscal')
    words=_words(p); lines=[]
    for w in words:
        if not (12<=w['x0']<=22 and CODE_FISCAL.fullmatch(w['text']) and 100<w['top']<780):
            continue
        y=w['top']
        if not (102<y<385 or 437<y<790):continue
        amount=_digits_at(p,y,130,180)
        if not FISCAL_AMOUNT.fullmatch(amount):
            raise ValidationError(f'Valor fiscal não validado no acumulador {w["text"]} — página 1')
        section='ENTRADAS' if y<392 else 'SAÍDAS'
        lines.append({'codigo':w['text'],'valor':_currency(amount),'secao':section,
                      'pagina':1,'linha_pdf_y':round(y,1)})
    if not lines:raise ValidationError('Nenhum acumulador fiscal detectado; não usar OCR automático')
    if len(lines)!=len({(e['codigo'],e['secao']) for e in lines}):
        raise ValidationError('Acumulador duplicado na mesma seção; revisar layout fiscal')
    totals={}
    for w in words:
        if w['text']=='Total:' and w['x0']<10:
            y=w['top'];amount=_digits_at(p,y,127,181)
            if not FISCAL_AMOUNT.fullmatch(amount):raise ValidationError('Total fiscal não interpretável')
            section='ENTRADAS' if y<400 else 'SAÍDAS'
            if section in totals:raise ValidationError('Totais fiscais duplicados')
            totals[section]=_currency(amount)
    for section in ('ENTRADAS','SAÍDAS'):
        if section not in totals:raise ValidationError(f'Total de {section} ausente no PDF fiscal')
        subtotal=sum((e['valor'] for e in lines if e['secao']==section),Decimal(0))
        if subtotal != totals[section]:
            raise ValidationError(f'Integridade fiscal: {section} soma {subtotal} diferente do total impresso {totals[section]}')
    return ParsedPDF('fiscal',name,digest,cnpj,company,start,end,scope,tuple(lines),totals,1)


def _first_accounting_value_start(page, baseline, right, code_end):
    """Localiza o primeiro valor pela borda direita, sem cortar dígitos."""
    chars = sorted(_near_chars(page, baseline, 0.055), key=lambda c: c['x0'])
    ends = [(abs(c['x1'] - right), i) for i, c in enumerate(chars)
            if c['text'] in '0123456789CD' and abs(c['x1'] - right) <= 3 and c['x0'] > code_end]
    if not ends:
        return None
    _, end = min(ends)
    start = end
    while start > 0:
        left, nxt = chars[start - 1], chars[start]
        if left['x0'] <= code_end + 2 or left['text'] not in '0123456789., \u00a0':
            break
        if nxt['x0'] - left['x1'] > max(4, float(left.get('size') or 7) * 0.8):
            break
        start -= 1
    text = ''.join(c['text'] for c in chars[start:end + 1]).strip()
    if not re.fullmatch(r'\d[\d. \u00a0]*,\d{2}[CD]?', text):
        return None
    if start and chars[start - 1]['text'] in '-+(' and chars[start]['x0'] - chars[start - 1]['x1'] < 4:
        return None
    return chars[start]['x0'] - 0.05


def _accounting(doc,name,digest):
    cnpj,company,start,end,scope=_meta(doc.pages[0],'contabil')
    entries=[];first_header=None
    for index,p in enumerate(doc.pages):
        if not 820<=p.width<=860 or not 580<=p.height<=610:
            raise ValidationError('Layout do Comparativo diferente do homologado (paisagem)')
        text=p.extract_text(x_tolerance=1,y_tolerance=1) or ''
        # v3.0.144: o PDF real do Domínio (Grãos da Terra, jan–out/26) não traz a expressão "Saldo acumulado";
        # o título do relatório e a coluna "Descrição" bastam para reconhecer o layout.
        if 'COMPARATIVO DE MOVIMENTO' not in text:
            raise ValidationError(f'Página {index+1}: cabeçalho do Comparativo não reconhecido')
        m=CNPJ_PATTERN.search(text)
        if not m or m.group(0)!=cnpj:
            raise ValidationError(f'Página {index+1}: CNPJ divergente/ausente no Comparativo')
        if (re.search(r'\bCONSOLIDADO\b',text) is not None)!=(scope=='CONSOLIDADO'):
            raise ValidationError(f'Página {index+1}: escopo inconsistente no Comparativo')
        words=_words(p)
        header=sorted((w for w in words if 45<w['top']<69 and MONTH_HEADER.fullmatch(w['text'])),key=lambda w:w['x0'])
        periods=[w['text'][3:]+'-'+w['text'][:2] for w in header]
        # v1.9.4: o Comparativo traz uma coluna por mês do período pedido (SC AGRO: jan–set = 9 colunas);
        # antes só 8 ou 12 eram aceitas. Exige meses sem repetição e em sequência.
        if not 1<=len(periods)<=12 or len(set(periods))!=len(periods):
            raise ValidationError(f'Página {index+1}: colunas mensais não reconhecidas no cabeçalho')
        seq=[int(x[:4])*12+int(x[5:])-1 for x in periods]
        if any(b-a!=1 for a,b in zip(seq,seq[1:])):
            raise ValidationError(f'Página {index+1}: meses fora de sequência no cabeçalho ({", ".join(periods)})')
        if first_header is None:first_header=periods
        if first_header!=periods:
            raise ValidationError(f'Página {index+1}: competências inconsistentes no cabeçalho')
        rights=[w['x1'] for w in header]
        # v3.0.154: com poucos meses a Domínio acrescenta a coluna "Saldo acumulado" depois do último mês (Rede Longevus,
        # ago–out/26: 3 meses + acumulado). Ela não é movimento de mês: é lida só para conferir a linha (soma dos meses).
        acum=next((w for w in words if abs(w['top']-header[-1]['top'])<4 and w['x0']>header[-1]['x1']
                   and w['text'].lower().startswith('acumulado')),None)
        codes=[w for w in words if 12<=w['x0']<=27 and w['text'].isdigit() and header[0]['top']+8<=w['top']<=582]
        for word in codes:
            code=word['text'];y=word['top']
            # O movimento contábil possui baseline própria (difere até ~0.3 pt
            # da descrição). Coluna Agosto serve como âncora, não como valor.
            baseline_candidates=[c for c in _near_chars(p,y,1.0) if header[-1]['x0']-12<c['x0']<header[-1]['x1']+12
                                 and c['text'] in '0123456789,CD']
            if not baseline_candidates:
                raise ValidationError(f'Página {index+1}, conta {code}: linha contábil ilegível')
            from collections import Counter
            baseline=Counter(round(c['top'],2) for c in baseline_candidates).most_common(1)[0][0]
            # v1.9.4: valores de 100 milhões ou mais passam da largura da coluna e encostam no valor anterior
            # ("48 954 909,32C127 494 782,10C"). Cortar pela borda da coluna perdia o "1" da frente (a SC AGRO
            # ficou com R$ 700 mi a menos de receita). Agora a linha inteira é lida de uma vez e separada pelo
            # formato do valor (",dd" + C/D); cada valor tem de terminar na borda direita da sua coluna.
            inicio=_first_accounting_value_start(p,baseline,rights[0],word['x1'])
            if inicio is None:
                raise ValidationError(f'Página {index+1}, conta {code}: primeiro valor mensal não isolado com segurança')
            # Validar a linha inteira: cortar na última borda pode esconder uma
            # natureza ou dígitos deslocados e aceitar um valor incompleto.
            glifos=sorted((c for c in _near_chars(p,baseline,0.055)
                           if inicio<=c['x0'] and c['text'] in '0123456789,CD'),key=lambda c:c['x0'])
            texto=''.join(c['text'] for c in glifos)
            achados=list(re.finditer(r'(\d+,\d{2})([CD]?)',texto))
            extra=None
            if acum is not None and len(achados)==len(periods)+1:
                extra=achados[-1]
                if abs(glifos[extra.end()-1]['x1']-acum['x1'])>3:
                    raise ValidationError(f'Página {index+1}, conta {code}: saldo acumulado fora da coluna')
            if len(achados)!=len(periods)+(1 if extra else 0) or achados and (achados[0].start()!=0 or any(a.end()!=b.start() for a,b in zip(achados,achados[1:])) or achados[-1].end()!=len(texto)):
                raise ValidationError(f'Página {index+1}, conta {code}: {len(achados)} valores lidos para {len(periods)} meses')
            if extra:
                achados=achados[:-1]
                sinal=lambda m:_currency(m.group(1))*(-1 if m.group(2)=='C' else 1)
                if sum(sinal(m) for m in achados)!=sinal(extra):
                    raise ValidationError(f'Página {index+1}, conta {code}: a soma dos meses não bate com o saldo acumulado da linha')
            row=[]
            for j,(period,m) in enumerate(zip(periods,achados)):
                fim=glifos[m.end()-1]['x1']
                if abs(fim-rights[j])>3:
                    raise ValidationError(f'Página {index+1}, conta {code}, mês {period}: valor fora da coluna')
                row.append({'codigo':code,'competencia':period,'valor':_currency(m.group(1)),
                            'natureza':m.group(2),'pagina':index+1,'linha_pdf_y':round(y,1)})
            entries.extend(row)
    if not entries:
        # v3.0.178: Comparativo emitido sem as colunas Código e Classificação não tem como ser ligado ao plano
        try:
            t0=(doc.pages[0].extract_text() or '').upper()
        except Exception:
            t0=''
        if 'COMPARATIVO DE MOVIMENTO' in t0 and 'DESCRI' in t0 and 'CLASSIFICA' not in t0:
            raise ValidationError('este Comparativo foi emitido sem as colunas Código e Classificação, e sem elas não dá para ligar '
                                  'cada linha à conta do plano. No sistema contábil, emita de novo marcando a opção que imprime o código e a '
                                  'classificação das contas')
        raise ValidationError('Nenhuma conta contábil reconhecida')
    if len(entries)!=len({(e['codigo'],e['competencia']) for e in entries}):
        raise ValidationError('Contas repetidas em páginas do Comparativo; revisar layout')
    return ParsedPDF('contabil',name,digest,cnpj,company,start,end,scope,tuple(entries),{},len(doc.pages))


def parse_dominio_pdf(data:bytes,filename:str,expected_kind:str)->ParsedPDF:
    if expected_kind not in ('fiscal','contabil'):raise ValidationError('Origem desconhecida')
    safe_name=Path(filename.replace('\\','/')).name[:120]
    if not safe_name.lower().endswith('.pdf'):raise ValidationError('Formato de PDF exigido')
    if not data or len(data)>15*1024*1024:
        raise ValidationError('PDF vazio ou acima do limite de 15 MB')
    if not data.startswith(b'%PDF-'):
        raise ValidationError('O arquivo não possui assinatura PDF válida')
    try:
        with pdfplumber.open(io.BytesIO(data)) as doc:
            if doc.doc.encryption is not None:
                raise ValidationError('PDF protegido por senha não suportado')
            if not 1<=len(doc.pages)<=MAX_PDF_PAGES:
                raise ValidationError(f'PDF fora do limite de 1 a {MAX_PDF_PAGES} páginas')
            if not any(p.chars for p in doc.pages):
                raise ValidationError('PDF digitalizado sem camada de texto: exporte PDF nativo do sistema contábil')
            digest=hashlib.sha256(data).hexdigest()
            return _fiscal(doc,safe_name,digest) if expected_kind=='fiscal' else _accounting(doc,safe_name,digest)
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError('O arquivo PDF está corrompido, ilegível ou fora do layout homologado') from exc


def present(pdf:ParsedPDF)->dict:
    return {'kind':pdf.kind,'name':pdf.file,'sha256':pdf.hash,'cnpj':pdf.cnpj,'company':pdf.company,
            'start':pdf.start,'end':pdf.end,'scope':pdf.scope,'pages':pdf.pages,'row_count':len(pdf.entries),
            'total_by_section':{k:format(v,'f') for k,v in pdf.totals.items()},
            'preview':[{k:(format(v,'f') if isinstance(v,Decimal) else v) for k,v in e.items()}
                       for e in pdf.entries[:6]],
            'monthly_available':pdf.kind=='contabil',
            'warnings':(['O relatório fiscal é total do período, sem quebra mensal.'] if pdf.kind=='fiscal' else
                        ['Relatório marcado CONSOLIDADO. Verifique correspondência com a origem fiscal.'] if pdf.scope=='CONSOLIDADO' else [])}


def somar_fiscais(docs):
    """v1.9.9 — um Resumo por Acumulador por filial (o sistema contábil não consolida esse relatório).
    Soma os acumuladores de vários PDFs da mesma empresa (mesma raiz de CNPJ) e do mesmo período.
    O documento somado fica com o CNPJ da matriz (o menor sufixo), para conferir com o Comparativo consolidado."""
    docs=[d for d in docs if d]
    if not docs:raise ValidationError('Nenhum Resumo por Acumulador enviado')
    if len(docs)==1:return docs[0],[]
    raizes={re.sub(r'\D','',d.cnpj)[:8] for d in docs}
    if len(raizes)!=1:
        raise ValidationError('Os Resumos por Acumulador são de empresas diferentes (raiz do CNPJ não confere)')
    periodos={(d.start,d.end) for d in docs}
    if len(periodos)!=1:
        raise ValidationError('Os Resumos por Acumulador são de períodos diferentes: '+'; '.join(f'{a} a {b}' for a,b in sorted(periodos)))
    hashes={d.hash for d in docs}
    if len(hashes)!=len(docs):
        raise ValidationError('O mesmo Resumo por Acumulador foi enviado duas vezes')
    cnpjs=sorted({d.cnpj for d in docs},key=lambda c:re.sub(r'\D','',c)[8:12])
    if len(cnpjs)!=len(docs):
        raise ValidationError('Dois Resumos por Acumulador do mesmo estabelecimento (CNPJ repetido)')
    soma={}
    for d in docs:
        for e in d.entries:
            k=(e['codigo'],e['secao'])
            if k in soma:
                soma[k]={**soma[k],'valor':soma[k]['valor']+e['valor'],'origens':soma[k]['origens']+[d.cnpj]}
            else:
                soma[k]={**e,'origens':[d.cnpj]}
    totais={}
    for d in docs:
        for sec,val in (d.totals or {}).items():
            totais[sec]=totais.get(sec,Decimal('0'))+val
    entries=tuple(sorted(soma.values(),key=lambda e:(e['secao'],e['codigo'])))
    for sec in ('ENTRADAS','SAÍDAS'):
        if sec in totais:
            s=sum((e['valor'] for e in entries if e['secao']==sec),Decimal('0'))
            if s!=totais[sec]:
                raise ValidationError(f'A soma dos acumuladores de {sec} ({s}) não bate com a soma dos totais impressos ({totais[sec]})')
    base=docs[0]
    somado=ParsedPDF(kind='fiscal',file=' + '.join(d.file for d in docs)[:240],
                     hash=hashlib.sha256(''.join(sorted(hashes)).encode()).hexdigest(),
                     cnpj=cnpjs[0],company=base.company,start=base.start,end=base.end,scope='SOMA DE ESTABELECIMENTOS',
                     entries=entries,totals=totais,pages=sum(d.pages for d in docs))
    aviso=(f'Resumo por Acumulador somado de {len(docs)} estabelecimento(s): '+', '.join(cnpjs)+
           '. O sistema contábil não consolida este relatório; a soma foi feita pelo Saldovera, acumulador por acumulador, '
           'e confere com os totais impressos de cada arquivo.')
    return somado,[aviso]
