"""DMF 0.6: leitores determinísticos de layouts identificados, sem OCR e sem ajustes contábeis.
CSV/XLSX de outros layouts são aceitos somente quando têm cabeçalhos reconhecíveis.
"""
import csv
import io
import re
from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import datetime
from pathlib import PurePath
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree as ET
from typing import Any
import pdfplumber
# v2.0.1: o importador universal decide entre "revisão" (pode ser válido, precisa de pessoa) e "bloqueio" (inconsistente)
from texto_pt import plur
from importador_universal import RevisaoNecessaria, Bloqueado, ArquivoIlegivel, abrir_erro

MAX_BYTES=15*1024*1024
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
MONEY=re.compile(r'^-?(?:\d{1,3}(?:\.\d{3})*|\d+),\d{2}$')
DATE=re.compile(r'\d{2}/\d{2}/\d{4}')

def dec(v):
    s=str(v).replace('R$','').replace('\xa0',' ').strip().replace(' ','')
    if not s:raise ValueError('Valor vazio')
    if ',' in s: s=s.replace('.','').replace(',','.')
    try: out=Decimal(s)
    except InvalidOperation: raise ValueError('Número inválido: '+s[:40])
    if not out.is_finite(): raise ValueError('Número não finito')
    return out.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

def br(d):
    x=dec(d);return f'{x:.2f}'.replace('.',',')

def _xlscol(s):
    col=0
    for c in s:
        col=col*26+ord(c.upper())-64
    return col-1

def xlsx_rows(data:bytes):
    try:
        with ZipFile(io.BytesIO(data)) as z:
            names=z.namelist()
            if sum(i.file_size for i in z.infolist())>200*1024*1024 or len(names)>5000:raise ValueError('XLSX excede limite de expansão seguro')
            if any(n.startswith('xl/externalLinks') or n.endswith('vbaProject.bin') for n in names):
                raise ValueError('XLSX com vínculo externo ou macro não aceito neste leitor')
            s=[]
            if 'xl/sharedStrings.xml' in names:
                root=ET.fromstring(z.read('xl/sharedStrings.xml'))
                for si in root.findall('m:si',NS):s.append(''.join((n.text or '') for n in si.findall('.//m:t',NS)))
            worksheets=sorted(x for x in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',x))
            if not worksheets:raise ValueError('Nenhuma planilha reconhecida')
            root=ET.fromstring(z.read(worksheets[0]));rows=[]
            for rr in root.findall('.//m:sheetData/m:row',NS):
                cells={}
                for c in rr.findall('m:c',NS):
                    addr=c.get('r') or '';letters=re.match(r'[A-Z]+',addr)
                    if not letters:continue
                    idx=_xlscol(letters.group())
                    v=c.find('m:v',NS)
                    if c.get('t')=='inlineStr': val=''.join(x.text or '' for x in c.findall('.//m:t',NS))
                    elif v is None:val=''
                    elif c.get('t')=='s':val=s[int(v.text or 0)]
                    else:val=v.text or ''
                    cells[idx]=val
                if cells: rows.append([cells.get(i,'') for i in range(min(max(cells)+1,35))])
            return rows
    except BadZipFile as e:
        if data[:8]==b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
            raise ArquivoIlegivel('Planilha protegida por senha ou no formato antigo .xls: abra no Excel e salve uma cópia .xlsx sem senha.','senha') from e
        raise ArquivoIlegivel('Arquivo XLSX corrompido ou incompleto: exporte a planilha de novo.','corrompido') from e

def csv_rows(data:bytes):
    from texto_v3180 import decodificar as _dec;txt=_dec(data)   # v3.0.180
    first=next((ln for ln in txt.splitlines() if ln.strip()),'')
    sep=max([';',',','\t'], key=lambda s:first.count(s))
    return list(csv.reader(io.StringIO(txt),delimiter=sep))

def _at(row,i):return str(row[i]).strip() if i<len(row) and row[i] is not None else ''

def parse_balancete_xlsx(raw:bytes):
    rows=xlsx_rows(raw)
    header=next((i for i,row in enumerate(rows) if _at(row,0).lower()=='código' and 'classifica' in _at(row,1).lower() and 'descri' in _at(row,3).lower()),None)
    if header is None:raise ValueError('Layout Balancete Domínio não identificado: cabeçalho Código / Classificação / Descrição não encontrado')
    top=rows[:header]
    line=' '.join(' '.join(map(str,r)) for r in top)
    period=re.search(r'(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})',line)
    if not period:raise ValueError('Período do balancete ausente')
    cnpj=re.search(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}',line)
    groups=re.search(r'CONSOLIDADO\s*\(\s*Empresas:\s*([^)]*)\)',line,re.I)
    scope='CONSOLIDADO ('+groups.group(1)+')' if groups else ('CONSOLIDADO' if 'CONSOLIDADO' in line else 'INDIVIDUAL/NAO DECLARADO')
    data=[];classes=[]
    for pos,r in enumerate(rows[header+1:],header+2):
        code=_at(r,0);cls=_at(r,1);description=_at(r,3)
        if not code.isdigit() or not re.match(r'^\d+(?:\.\d+)*$',cls) or not description:continue
        try:
            prev=dec(_at(r,7));debit=dec(_at(r,9));credit=dec(_at(r,11));curr=dec(_at(r,13))
        except ValueError as e:raise ValueError(f'Linha {pos}: saldo inválido: {e}')
        expected=(prev+debit-credit).quantize(Decimal('0.01'))
        if curr!=expected:raise ValueError(f'Linha {pos}, conta {code}: saldo atual não fecha: {curr} ≠ {expected}')
        classes.append(cls)
        data.append({'codigo':code,'classificacao':cls,'descricao':description.strip(),'saldo_anterior':prev,'debito':debit,'credito':credit,'saldo_atual':curr,'linha':pos})
    if not data:raise ValueError('Nenhuma conta contábil com saldos válidos')
    classes=set(classes)
    from hierarquia import com_filhas
    pais=com_filhas(classes)
    out=[]
    for r in data:
        group={'1':'ATIVO','2':'PASSIVO','3':'RECEITA','4':'DESPESA'}.get(r['classificacao'].split('.')[0],'OUTRO')
        analytical=r['classificacao'] not in pais
        desc=r['descricao']
        contra=bool(re.search(r'^\s*\(\-\)|REDUTORA|\(-\)',desc,re.I))
        # Análise em 01-08 não é MoM: saldo anterior entregue como vazio para regra mensal.
        out.append({'codigo':r['codigo'],'descricao':desc,'grupo':group,'analitica':'SIM' if analytical else 'NAO',
         'saldo_atual':br(r['saldo_atual']),'saldo_anterior':'',
         'movimento':br(r['debito']+r['credito']),'redutora':'SIM' if contra else 'NAO',
         'competencia':datetime.strptime(period.group(2),'%d/%m/%Y').strftime('%Y-%m'),
         'classificacao':r['classificacao'],'debito':br(r['debito']),'credito':br(r['credito']),
         'saldo_anterior_relatorio':br(r['saldo_anterior']),'escopo':scope,'periodo_completo':period.group(0)})
    return {'kind':'balancete','rows':out,'metadata':{'cnpj':cnpj.group() if cnpj else '', 'scope':scope,
            'start':period.group(1),'end':period.group(2),'count':len(out),'analytic':sum(x['analitica']=='SIM' for x in out),
            'warnings':['Este Balancete cobre o período inteiro: saldo anterior não é mês anterior. A regra MoM somente será aplicada quando houver dois fechamentos mensais.',
                        'Balancete consolidado: se os lançamentos contábeis forem centralizados na matriz, esta é a base esperada da empresa; não rateie por filial e valide o escopo fiscal separadamente.'] if 'CONSOLIDADO' in scope else []}}

_TEXTO_PDF=None
def _pdf_text(raw,primeiras=None):
    # v3.0.20: o mesmo PDF é lido por mais de um passo (identificar, despachar, ler); guarda o texto dos últimos 4.
    # primeiras=N lê só as N primeiras páginas (checagens de cabeçalho): em PDF de 26 páginas, de ~19 s para ~1 s.
    import hashlib as _hl
    from collections import OrderedDict as _OD
    global _TEXTO_PDF
    if _TEXTO_PDF is None:_TEXTO_PDF=_OD()
    chave=_hl.sha256(raw).hexdigest()
    with _CACHE_LOCK:
        hit=list(_TEXTO_PDF[chave]) if chave in _TEXTO_PDF else None
        if hit is not None:_TEXTO_PDF.move_to_end(chave)
    if hit is not None:
        if primeiras:return hit[:primeiras]
        # v3.0.134: a checagem de PDF-imagem vale também quando o texto vem do cache (antes só na 1ª leitura)
        if len('\n'.join(hit).strip())<70:raise RevisaoNecessaria('PDF sem texto (imagem digitalizada ou foto): o Saldovera não lê imagem. Baixe o extrato de novo pelo internet banking em PDF (não escaneado) ou use o OFX. Nada foi importado.','ocr')
        return hit
    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            pages=[p.extract_text(layout=False) or '' for p in (pdf.pages[:primeiras] if primeiras else pdf.pages)]
    except Exception as e:raise abrir_erro(e,'PDF') from e
    if primeiras:return pages                      # leitura parcial: não vai para o cache nem passa pela checagem de OCR
    with _CACHE_LOCK:
        _TEXTO_PDF[chave]=list(pages)
        while len(_TEXTO_PDF)>4:_TEXTO_PDF.popitem(last=False)
    txt='\n'.join(pages)
    if len(txt.strip())<70:raise RevisaoNecessaria('PDF sem texto (imagem digitalizada ou foto): o Saldovera não lê imagem. Baixe o extrato de novo pelo internet banking em PDF (não escaneado) ou use o OFX. Nada foi importado.','ocr')
    return pages

def parse_bank_pdf(raw):
    # v3.0.31 (outra conversa): CAIXA (Extrato por período) e SAFRA (Extrato de Movimentação) têm leitor próprio, com texto
    # pelo pypdfium2 (o Safra de 120 páginas levava ~15 s só no pdfplumber e caía no leitor universal).
    import bancos_coop_v3119 as _COOP                # v3.0.119: SICOOB (SISBR) e SICREDI
    _lido=_COOP.ler(raw)
    if _lido is not None:return _lido
    import bnb_consolidado_v3155 as _BNBC             # v3.0.155: Banco do Nordeste, Extrato Consolidado do mês (várias contas)
    _lido=_BNBC.ler(raw)
    if _lido is not None:return _lido
    import bancos_v3031 as _B31
    _lido=_B31.ler(raw)
    if _lido is not None:return _lido
    import extratos_v369 as _E369                     # v3.0.69: BB (Consultas), Banco do Nordeste, Santander IBPJ com Documento/Saldo
    _lido=_E369.ler(raw)
    if _lido is not None:return _lido
    import banco_xp_v3092 as _XP                      # v3.0.92: Conta Digital XP (nome longo em 2 linhas, sinal no R$)
    _lido=_XP.ler(raw)
    if _lido is not None:return _lido
    from imports_correcao_v3016 import is_bradesco_unificado, bradesco_unificado
    pages=_pdf_text(raw);txt='\n'.join(pages)
    if is_bradesco_unificado(pages[0]):return bradesco_unificado(raw)
    from bank_adapters import is_itau_lancamentos
    if is_itau_lancamentos(txt):
        from bank_adapters import itau_lancamentos
        return itau_lancamentos(raw)
    from bank_adapters import is_bradesco_extrato
    if is_bradesco_extrato(txt):
        from bank_adapters import bradesco_extrato
        return bradesco_extrato(raw)
    from bank_adapters import is_santander_empresas
    if is_santander_empresas('\n'.join(pages[:2])):
        from bank_adapters import santander_empresas
        return santander_empresas(raw)
    sant='Internet Banking Empresarial' in txt and ('Santander' in txt or ('IBPJ' in txt and 'Conta:' in txt))
    bb='Banco do Brasil' in txt and 'Extrato de conta corrente' in txt
    if not sant and not bb:
        # v1.9.7: layouts da biblioteca (embutidos ou ensinados ao Saldovera)
        from layouts_v197 import achar, aplicar
        rec=achar('\n'.join(pages[:2]))
        if rec and rec.get('tipo')=='bank':return aplicar(rec,raw)
    if not sant and not bb:
        # v2.0.1: layout desconhecido → leitor universal (colunas pela posição, conferência por saldo e totais);
        # se nem ele reconhecer, vai para revisão/mapeamento em vez de erro genérico
        from importador_universal import ler_pdf_bytes, RevisaoNecessaria, Bloqueado
        try:
            return ler_pdf_bytes(raw,'bank')
        except (RevisaoNecessaria,Bloqueado):
            # v3.0.134: última tentativa — leitor genérico que só aceita quando TODOS os saldos impressos conferem
            import extrato_generico_v371 as _GEN
            _g=_GEN.ler(pages)
            if _g is not None:return _g
            raise
    if not sant and not bb:raise ValueError('Extrato PDF não reconhecido. Atualmente: Santander IBPJ, Santander Empresas, Itaú Empresas (Lançamentos do período), Bradesco Net Empresa e Banco do Brasil conta corrente. Para outros bancos, use o OFX.')
    if sant:
        from bank_adapters import santander_ibpj
        return santander_ibpj(pages)
    bank='BANCO DO BRASIL'
    name=re.search(r'(?im)\b(GRAOS DA TERRA LTDA)\b',txt)
    account=(re.search(r'Conta:\s*([\d-]+)',txt) if sant else re.search(r'Conta corrente\s*([\d-]+)',txt))
    rows=[];headers=[]
    for pi,pg in enumerate(pages,1):
        for ln in pg.splitlines():
            m=re.match(r'^\s*(\d{2}/\d{2}/\d{4})\s+(.+?)\s+(-?\s*R\$\s*[\d.]+,\d{2})\s*$',ln) if sant else None
            if m:
                dt,desc,val=m.groups()
                if 'Saldo do dia' in desc:continue
                amount=dec(val)
                rows.append({'data':datetime.strptime(dt,'%d/%m/%Y').strftime('%Y-%m-%d'),'descricao':desc.strip(),
                  'valor':br(amount),'referencia':f'{bank}|{dt}|{len(rows)+1:04d}',
                  'natureza':'C' if amount>0 else 'D','banco':bank,'conta_bancaria':account.group(1) if account else '',
                  'estorno':'SIM' if 'ESTORNO' in desc.upper() else 'NAO','pagina':pi})
                continue
            if bb:
                m=re.match(r'^\s*(\d{2}/\d{2}/\d{4})\s+\d{4}\s+\d{5}\s+\d{3}\s+(.+?)\s+([\d.]+)\s+([\d.]+,\d{2})\s+([DC])(?:\s+[\d.]+,\d{2}\s+[DC])?\s*$',ln)
                if not m:continue
                dt,desc,doc,val,nature=m.groups()
                if re.search('SALDO ANTERIOR|S A L D O',desc,re.I):continue
                v=dec(val)*(1 if nature=='C' else -1)
                rows.append({'data':datetime.strptime(dt,'%d/%m/%Y').strftime('%Y-%m-%d'),'descricao':desc.strip(),
                  'valor':br(v),'referencia':f'{bank}|{dt}|{doc}|{len(rows)+1:04d}',
                  'documento':doc,'natureza':nature,'banco':bank,
                  'conta_bancaria':account.group(1) if account else '',
                  'estorno':'SIM' if 'ESTORNO' in desc.upper() else 'NAO','pagina':pi})
    if not rows:raise ValueError('Nenhuma movimentação bancária foi lida com segurança')
    dates=[x['data'] for x in rows]
    total=sum((dec(r['valor']) for r in rows),Decimal('0.00'))
    return {'kind':'bank','rows':rows,'metadata':{'bank':bank,'company_detected':name.group(1) if name else '',
         'compe':'001','branch':(re.search(r'Ag[eê]ncia\s*:?\s*([\d-]+)',txt,re.I).group(1) if re.search(r'Ag[eê]ncia\s*:?\s*([\d-]+)',txt,re.I) else ''), 'account':account.group(1) if account else '', 'start':min(dates),'end':max(dates),
         'count':len(rows),'netMovement':br(total),'reversals':sum(x['estorno']=='SIM' for x in rows),
         'warnings':['As movimentações estornadas foram mantidas em linhas separadas; não são automaticamente tratadas como pagamento.',
                     'Este extrato é da Grãos da Terra conforme cabeçalho: nunca associe à SCAGRO sem verificar a entidade.']}}

def parse_balancete_pdf(raw):
    pages=_pdf_text(raw); txt='\n'.join(pages)
    from balancete_soulmv_v302 import eh_balancete_soulmv, parse_balancete_soulmv
    if eh_balancete_soulmv(pages):return parse_balancete_soulmv(raw)
    if 'BALANCETE' not in txt.upper():raise ValueError('PDF não contém cabeçalho de Balancete')
    import balancete_dominio_pdf_v3099 as _BP       # v3.0.99: Balancete da Domínio em PDF, conferido linha a linha e por grupo
    if _BP.eh_balancete_dominio(pages[0] if pages else ''):return _BP.parse(raw)
    # O layout do Balancete PDF pode variar muito; não inferir colunas pela ordem de texto.
    raise ValueError('Balancete PDF identificado, mas layout ainda não homologado: exporte este Balancete em Excel ou envie PDF para validação do leitor.')

def parse_finance_pdf(data, filename):
    # Layout homologado: Gerente MAX - Caixa / Extrato de Movimentação Financeira.
    # Nunca roteie este relatório financeiro como extrato bancário de origem.
    from finance_gerente_max import parse_gerente_max
    import financeiro_v326 as _F
    try:
        from bancos_v3031 import texto_paginas as _tp
        _p1='\n'.join(_tp(data,1))
    except Exception:_p1=''
    if _F.eh_contas_pagar(_p1):               # v3.0.71: 1ª página rápida basta para reconhecer; a leitura é conferida pelos totais
        return _F.resultado_contas_pagar(_F.ler_contas_pagar_rapido(data,_pdf_text))
    import sistema_controle_v320 as _SC       # v3.0.20: Extrato Bancário · Analítico (várias contas num PDF)
    _rap=_SC.paginas_rapidas(data)
    _pags=_rap if _rap else _pdf_text(data);first=_pags[:1]
    from imports_correcao_v3016 import is_raffinato, raffinato
    if first and is_raffinato(first[0]):return raffinato(data)
    from diario_titulos_v339 import eh_diario      # v3.0.45: Diário de Títulos não é financeiro
    if first and eh_diario(first[0]):
        raise ValueError('Este PDF é o Diário de Títulos: ele não é importado como financeiro. Solte-o na tela da Conciliação '
                         '(fora dos quadros) para guardar e completar os históricos.')
    import financeiro_v326 as _F               # v3.0.26: Contas a pagar por plano de contas (analítico), pagos
    if first and _F.eh_contas_pagar(first[0]):
        return _F.resultado_contas_pagar(_F.ler_contas_pagar_rapido(data,_pdf_text))   # v3.0.67: texto rápido, conferido
    if first and _SC.eh_relatorio(first[0]):
        lido=_SC.ler(data,_pags)
        ps=_SC.partes(lido)
        return {'kind':'finance','rows':[],'partes':{p['parte']:_SC.resultado_da_parte(lido,p) for p in ps},'metadata':{
            'source':'SISTEMA_CONTROLE_EXTRATO_ANALITICO','format':'PDF - Extrato Bancário · Analítico (várias contas)',
            'multi_contas':True,'partes':_SC.resumo_partes(lido),'start':lido['periodo'][0],'end':lido['periodo'][1],'cnpj':'',
            'count':sum(len(p['itens']) for p in ps),'hash':lido['hash'],
            'warnings':[f'Relatório com {len(lido["secoes"])} contas: importe por Conciliação › "Importar arquivos do mês" (ou solte o arquivo na tela).']}}
    if first and 'Extrato de Movimentação Financeira' in first[0] and 'GERENTE MAX' in first[0].upper():
        from finance_gerente_max import eh_varias_contas, parse_gerente_max_contas     # v3.0.72.8: várias contas num PDF
        if eh_varias_contas(_pags):return parse_gerente_max_contas(data)
        return parse_gerente_max(data)
    from mv_extrato_v301 import e_extrato_mv, ler_extrato_mv      # v3.0.1: financeiro do MV (SOULMV Controle Bancário)
    if first and e_extrato_mv(first[0]):
        return ler_extrato_mv(_pdf_text(data), data)
    """Leitor cauteloso para PDFs textuais com cabeçalho financeiro e linhas Data/Documento/Valor.

    Não extrai valor de nota ou comprovante como baixa; não importa qualquer PDF arbitrário.
    v2.0.1: o leitor universal vem antes (confere totais impressos e recusa relatório 'previsto/sem baixa');
    o leitor antigo só é tentado quando o universal pede revisão.
    """
    from importador_universal import ler_pdf_bytes
    try:return ler_pdf_bytes(data,'finance')
    except RevisaoNecessaria as rev:
        if getattr(rev,'codigo','')!='layout':raise      # estrutura achada mas ambígua: o leitor antigo não resolve
        revisao=rev
    try:return _parse_finance_pdf_antigo(data)
    except Bloqueado:raise
    except ValueError as antigo:
        # os dois leitores falharam: a mensagem do leitor antigo é a mais específica; continua sendo "layout"
        raise RevisaoNecessaria(str(antigo),'layout') from revisao

def _parse_finance_pdf_antigo(data):
    pages=_pdf_text(data)
    content='\n'.join(pages)
    normalized=re.sub(r'\s+',' ',content.upper())
    if not any(key in normalized for key in ('CONTAS A PAGAR','CONTAS A RECEBER','RELATÓRIO FINANCEIRO',
            'RELATORIO FINANCEIRO','PAGAMENTOS EFETUADOS','TÍTULOS PAGOS','TITULOS PAGOS',
            'RECEBIMENTOS EFETUADOS','MOVIMENTAÇÃO FINANCEIRA','MOVIMENTACAO FINANCEIRA')):
        raise ValueError('PDF não identificado como relatório financeiro de títulos/baixas. Se for extrato bancário, selecione Extrato. Relatórios com layouts novos precisam de validação.')
    rx=re.compile(r'^\s*(?P<date>\d{2}/\d{2}/\d{4})\s+(?P<body>.+?)\s+(?P<amount>-?(?:R\$\s*)?(?:\d{1,3}(?:[. ]\d{3})*|\d+),\d{2})\s*$')
    rows=[];missed=[];headings=0
    for pn,page in enumerate(pages,1):
        for lineno,line in enumerate(page.splitlines(),1):
            if re.search(r'(?i)\b(?:DATA|VENCIMENTO|LIQUIDA[CÇ][AÃ]O)\b',line) and re.search(r'(?i)\b(?:DOCUMENTO|T[IÍ]TULO|VALOR|BAIXA)\b',line):headings+=1
            m=rx.match(line)
            if not m:
                if re.match(r'^\s*\d{2}/\d{2}/\d{4}\s',line) and re.search(r'\d,\d{2}',line):missed.append({'page':pn,'line':lineno,'reason':'Linha financeira com colunas ambíguas'})
                continue
            if re.search(r'(?i)\b(?:total|subtotal|saldo anterior|saldo final)\b',m['body']):continue
            body=m['body'].strip()
            parts=body.split()
            # Uma referência explícita é requisito para correspondência segura.
            reference=next((x for x in parts if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-/]{2,40}',x)
                            and any(ch.isdigit() for ch in x)),None)
            if not reference:
                missed.append({'page':pn,'line':lineno,'reason':'Documento/referência ausente'});continue
            try:date=datetime.strptime(m['date'],'%d/%m/%Y').strftime('%Y-%m-%d');val=dec(m['amount'])
            except ValueError:missed.append({'page':pn,'line':lineno,'reason':'Data/valor inválidos'});continue
            rows.append({'data':date,'valor':br(val),'documento':reference,'descricao':body,'pagina':pn,'linha':lineno})
    if not rows or not headings:
        raise ValueError('PDF financeiro reconhecido, mas a tabela Data/Documento/Valor não está homologada. Exporte CSV/XLSX ou encaminhe este layout para adaptação.')
    if missed:
        raise ValueError(f'PDF financeiro possui {len(missed)} linhas monetárias sem referência segura. Importação bloqueada para revisão.')
    cnpj=re.search(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}',content)
    return {'kind':'finance','rows':rows,'metadata':{'count':len(rows),'format':'PDF textual - leitura revisável',
            'cnpj':cnpj.group() if cnpj else '', 'start':min(x['data'] for x in rows),
            'end':max(x['data'] for x in rows),
            'warnings':['PDF financeiro com Data/Documento/Valor: validar a prévia. O valor de um título não comprova pagamento.',
                        'Layouts desconhecidos e PDFs digitalizados não são interpretados automaticamente.']}}


def parse_finance(data,filename):
    """Read audited financial settlements, never invent a payment from due dates.
    Field names from different ERPs are normalized; ambiguous layouts are rejected.
    """
    if filename.lower().endswith('.pdf'):
        return parse_finance_pdf(data,filename)
    # v2.0.1: leitor universal primeiro (colunas pelo conteúdo, cancelados fora, totais conferidos);
    # o leitor antigo continua para os layouts que só ele conhece
    import financeiro_v326 as _F               # v3.0.26: Movimentações XLSX com Conta de Pagamento (várias contas)
    if _F.eh_movimentacoes(data):return _F.processar_mov(data)
    from importador_universal import ler_arquivo_tabular
    try:return ler_arquivo_tabular(data,filename,'finance')
    except RevisaoNecessaria as rev:
        if getattr(rev,'codigo','')!='layout':raise
        revisao=rev
    try:return _parse_finance_antigo(data,filename)
    except Bloqueado:raise
    except ValueError as antigo:
        # os dois leitores falharam: a mensagem do leitor antigo é a mais específica; continua sendo "layout"
        raise RevisaoNecessaria(str(antigo),'layout') from revisao

def _parse_finance_antigo(data,filename):
    from datetime import timedelta
    import unicodedata
    rows=xlsx_rows(data) if filename.lower().endswith('.xlsx') else csv_rows(data)
    def label(v):
        v=unicodedata.normalize('NFKD',str(v).strip().lower())
        return re.sub(r'\s+',' ',''.join(x for x in v if not unicodedata.combining(x))).strip()
    date_headers=['data pagamento','data de pagamento','data do pagamento','data efetiva pagamento','data da baixa','data baixa','dt baixa','dt pagamento','dt pagto','dt. pagto','data liquidacao','data da liquidacao','data recebimento','data de recebimento','data do recebimento','data movimento','data do movimento','data']
    amount_headers=['valor pago','valor total pago','valor efetivamente pago','valor recebido','valor baixado','valor liquido','valor da baixa','valor pagamento','valor da operacao','valor recebimento','valor da liquidacao','valor liquidacao','valor','valor r$']
    references=['numero do titulo','n titulo','id lancamento','identificador','nr documento','doc','n documento','numero documento','numero','documento','referencia','titulo','id titulo','id do titulo','nosso numero']
    def choose(h,names):
        for term in names:
            for i,name in enumerate(h):
                if name==term or name.startswith(term+' '):return i
        return -1
    head=None
    for i,row in enumerate(rows[:65]):
        h=[label(x) for x in row]
        dt=choose(h,date_headers);money=choose(h,amount_headers)
        if dt>=0 and money>=0 and dt!=money:
            head=(i,h,dt,money,choose(h,references));break
    if head is None:
        raise ValueError('Financeiro: não foi possível identificar colunas de Data de pagamento/baixa e Valor. Verifique o cabeçalho do arquivo; vencimento não comprova baixa.')
    idx,h,di,ai,ri=head
    if h[di] in ('data vencimento','vencimento','dt vencimento'):
        raise ValueError('Relatório só informa vencimento: envie data efetiva de baixa/pagamento para conciliação bancária')
    if ri<0:
        raise ValueError('Relatório não possui identificação de título/documento. Importação bloqueada para evitar vinculações apenas por valor.')
    desc_i=choose(h,['historico','descricao','favorecido','fornecedor','cliente','sacado','beneficiario','nome'])
    def at(row,i):return str(row[i]).strip() if 0<=i<len(row) and row[i] is not None else ''
    out=[];skipped=0
    for n,row in enumerate(rows[idx+1:],idx+2):
        if not any(at(row,j) for j in range(len(row))):continue
        amount=at(row,ai);date=at(row,di);reference=at(row,ri)
        if not amount or not date:
            # Ignore summary rows and blank separator lines; do not guess missing financial data.
            skipped+=1;continue
        if re.search(r'(?i)\b(?:total|subtotal|resumo|saldo anterior|saldo final)\b', ' '.join(at(row,j) for j in range(min(len(row),5)))):
            skipped+=1;continue
        if not reference:
            raise ValueError(f'Financeiro linha {n}: referência do título vazia; impossível garantir rastreabilidade')
        try:
            val=dec(amount)
        except Exception as e:raise ValueError(f'Financeiro linha {n}: valor inválido ({e})') from e
        d=date[:10]
        if re.fullmatch(r'\d{4,5}(?:\.0)?',date):
            v=int(float(date))
            if v<30000 or v>80000:raise ValueError(f'Financeiro linha {n}: data Excel fora do intervalo')
            d=(datetime(1899,12,30)+timedelta(days=v)).date().isoformat()
        else:
            ok=False
            for fmt in ('%Y-%m-%d','%d/%m/%Y','%d-%m-%Y','%d.%m.%Y'):
                try:d=datetime.strptime(date[:10],fmt).date().isoformat();ok=True;break
                except ValueError:pass
            if not ok:raise ValueError(f'Financeiro linha {n}: Data inválida: {date[:20]}')
        out.append({'data':d,'valor':br(val),'documento':reference,'descricao':at(row,desc_i),'linha':n})
    if not out:raise ValueError('Nenhuma liquidação reconhecida: a planilha não possui linhas válidas para as colunas identificadas')
    return {'kind':'finance','rows':out,'metadata':{'count':len(out),'start':min(x['data'] for x in out),
        'end':max(x['data'] for x in out),'columns':{'date':h[di],'amount':h[ai],'reference':h[ri]},
        'ignored_rows':skipped,'warnings':['Datas de vencimento, totalizadores e saldos não são usados como liquidações.',
        'A confirmação de uma baixa exige extrato e documento de suporte; importação não gera aprovação automática.']}}


def identify_document(raw,filename):
    """Identificação de formato PDF por cabeçalho, não decide automaticamente escopo/empresa."""
    ext=PurePath(filename).suffix.lower()
    import financeiro_v326 as _F
    if _F.eh_zip_relatorios(raw):      # v3.0.65: zip com os relatórios de contas a pagar de vários meses
        if _F.zip_e_contas_pagar(raw):
            return {'kind':'finance','name':'Contas a pagar (zip com vários meses)','confidence':'CABEÇALHO','multi_contas':True}
        return {'kind':'bank','name':'Extrato em partes (zip da mesma conta)','confidence':'CABEÇALHO'}   # v3.0.69
    if raw.lstrip(b'\xef\xbb\xbf \r\n').startswith(b'|0000|'):     # v3.0.132: SPED EFD ICMS/IPI (vai para Provisões)
        return {'kind':'sped','name':'SPED EFD ICMS/IPI','confidence':'CABEÇALHO'}
    if raw.lstrip().startswith(b'%PDF-'):ext='.pdf'
    elif b'<OFX' in raw[:4096].upper():ext='.ofx'
    elif raw.startswith(b'PK\x03\x04'):ext='.xlsx'
    if ext in ('.ofx','.qfx'):return {'kind':'bank','name':'Extrato bancário OFX','confidence':'ESTRUTURADO'}
    if ext=='.xlsx':                                   # v3.0.121: Contas a Pagar/Receber do Omie (títulos em aberto) vai para Notas
        import omie_titulos_v3119 as _OMIE
        if _OMIE.eh_omie(raw):
            return {'kind':'notas','name':'Contas a Pagar/Receber do Omie (títulos em aberto)','confidence':'CABEÇALHO','omie_titulos':True}
    if ext=='.xlsx' and _F.eh_movimentacoes(raw):
        return {'kind':'finance','name':'Movimentações (várias contas de pagamento)','confidence':'CABEÇALHO','multi_contas':True}
    if ext!='.pdf':return {'kind':None,'name':'CSV/XLSX - escolha a fonte','confidence':'INDEFINIDO'}
    try:                                              # v3.0.122: relação de Lançamentos da Domínio (período a refazer)
        import lanc_anteriores_v3122 as _LA
        from bancos_v3031 import texto_paginas as _tp
        if _LA.eh_lancamentos('\n'.join(_tp(raw,1))):
            return {'kind':'lanc_anteriores','name':'Lançamentos do sistema contábil (período anterior)','confidence':'CABEÇALHO'}
    except Exception:pass
    import bancos_coop_v3119 as _COOP                 # v3.0.119: SICOOB e SICREDI
    try:_id=_COOP.identificar(raw)
    except Exception:_id=None
    if _id:return _id
    import bnb_consolidado_v3155 as _BNBC             # v3.0.155: BNB Extrato Consolidado (pode trazer várias contas)
    try:_id=_BNBC.identificar(raw)
    except Exception:_id=None
    if _id:return _id
    import bancos_v3031 as _B31                       # v3.0.31: CAIXA e SAFRA
    try:_id=_B31.identificar(raw)
    except Exception:_id=None
    if _id:return _id
    import extratos_v369 as _E369
    try:_id=_E369.identificar(raw)
    except Exception:_id=None
    if _id:return _id
    # v1.9.4: só as 2 primeiras páginas (antes lia o PDF inteiro só para olhar o cabeçalho)
    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            text=' '.join((p.extract_text(layout=False) or '') for p in pdf.pages[:2]).upper()
    except Exception as e:raise abrir_erro(e,'PDF') from e
    from imports_correcao_v3016 import is_bradesco_unificado, is_raffinato
    from diario_titulos_v339 import eh_diario      # v3.0.39: complementa históricos; não é movimento financeiro
    if eh_diario(text):return {'kind':'diario_titulos','name':'Diário de Títulos (complementa os históricos)','confidence':'CABEÇALHO'}
    if is_bradesco_unificado(text):return {'kind':'bank','name':'Extrato Unificado Bradesco PJ','confidence':'CABEÇALHO'}
    import sistema_controle_v320 as _SC
    if is_raffinato(text):
        # v3.0.36: várias seções "<Banco> Saldo Anterior (R$)" = várias contas → importação em lote
        try:
            _pg=_SC.paginas_rapidas(raw,(is_raffinato,)) or []
            _n=sum(len(re.findall(r'Saldo Anterior \(R\$\)',t)) for t in _pg)
        except Exception:_n=1
        if _n>1:return {'kind':'finance','name':f'Raffinato Conta Financeira Analítico ({_n} contas)','confidence':'CABEÇALHO','multi_contas':True}
        return {'kind':'finance','name':'Raffinato Conta Financeira Analítico','confidence':'CABEÇALHO'}
    import sistema_controle_v320 as _SC
    if _F.eh_contas_pagar(text):return {'kind':'finance','name':'Contas a pagar por plano de contas (pagos)','confidence':'CABEÇALHO'}
    if _SC.eh_relatorio(text):return {'kind':'finance','name':'Extrato Bancário · Analítico (várias contas)','confidence':'CABEÇALHO','multi_contas':True}
    from bank_adapters import is_itau_lancamentos
    if is_itau_lancamentos(text):return {'kind':'bank','name':'Extrato Itaú PDF','confidence':'CABEÇALHO'}
    from bank_adapters import is_bradesco_extrato
    if is_bradesco_extrato(text):return {'kind':'bank','name':'Extrato Bradesco PDF','confidence':'CABEÇALHO'}
    from bank_adapters import is_santander_empresas
    if is_santander_empresas(text):return {'kind':'bank','name':'Extrato Santander Empresas PDF','confidence':'CABEÇALHO'}
    if ('INTERNET BANKING EMPRESARIAL' in text and ('SANTANDER' in text or ('IBPJ' in text and 'CONTA:' in text))) or ('BANCO DO BRASIL' in text and 'EXTRATO DE CONTA CORRENTE' in text):
        return {'kind':'bank','name':'Extrato bancário PDF','confidence':'CABEÇALHO'}
    if re.search(r'\bRAZÃO\b',text) and 'CTA.C.PART' in text.replace(' ',''):
        return {'kind':'razao','name':'Razão do sistema contábil','confidence':'CABEÇALHO'}
    if 'ACOMPANHAMENTO DE ENTRADAS' in text or 'ACOMPANHAMENTO DE SAÍDAS' in text or 'ACOMPANHAMENTO DE SAIDAS' in text:
        return {'kind':'notas','name':'Notas do sistema contábil (Acompanhamento de Entradas/Saídas)','confidence':'CABEÇALHO'}
    if 'EXTRATO DE MOVIMENTAÇÃO FINANCEIRA' in text and 'GERENTE MAX' in text:
        return {'kind':'finance','name':'Gerente MAX - Extrato de Movimentação Financeira','confidence':'LAYOUT HOMOLOGADO'}
    if 'RELAÇÃO GERAL DOS LÍQUIDOS' in text or 'RELACAO GERAL DOS LIQUIDOS' in text:return {'kind':'payroll','name':'Líquidos da folha PDF','confidence':'CABEÇALHO'}
    from mv_extrato_v301 import e_extrato_mv as _emv
    if _emv(text):return {'kind':'finance','name':'Financeiro do MV (Extrato Bancário Conciliado)','confidence':'CABEÇALHO'}   # v3.0.71
    import folha_cc_v370 as _FCC
    if _FCC.eh_folha_cc(text):return {'kind':'folha_cc','name':'Folha por centro de custo — importe em Controladoria › Fontes','confidence':'CABEÇALHO'}
    if 'COMPARATIVO DE MOVIMENTO' in text:return {'kind':'movement','name':'Comparativo de Movimento Domínio','confidence':'CABEÇALHO'}
    if 'RESUMO POR ACUMULADOR' in text:return {'kind':'fiscal','name':'Resumo por Acumulador Domínio','confidence':'CABEÇALHO'}
    if 'BALANCETE' in text:
        return {'kind':'balancete','name':'Balancete SOULMV' if 'SOULMV' in text and 'SISTEMA DE CONTABILIDADE' in text else 'Balancete (formato não confirmado)','confidence':'CABEÇALHO'}
    if 'PLANO DE CONTAS' in text:return {'kind':'plan','name':'Plano de Contas Domínio','confidence':'CABEÇALHO'}
    if any(x in text for x in ('CONTAS A PAGAR','CONTAS A RECEBER','RELATÓRIO FINANCEIRO','RELATORIO FINANCEIRO','PAGAMENTOS EFETUADOS','TÍTULOS PAGOS','TITULOS PAGOS','RECEBIMENTOS EFETUADOS','MOVIMENTAÇÃO FINANCEIRA','MOVIMENTACAO FINANCEIRA')):
        return {'kind':'finance','name':'Relatório financeiro PDF','confidence':'CABEÇALHO'}
    # v1.9.7: layouts da biblioteca (embutidos ou ensinados ao Saldovera pelo agente leitor)
    from layouts_v197 import achar
    rec=achar(text)
    if rec:return {'kind':rec.get('tipo','bank'),'name':'Layout: '+str(rec.get('nome')),'confidence':'LAYOUT '+('EMBUTIDO' if rec.get('origem')=='embutida' else 'APROVADO')}
    # v1.9.5: extratos que ainda não têm leitor, com a saída indicada
    if 'EXTRATO MENSAL' in text and 'MINHA CONTA' in text:
        return {'kind':'support','name':'Extrato mensal Itaú (resumo do mês, mistura conta e aplicação automática): use o PDF "Lançamentos do período" ou o OFX dessa conta','confidence':'INDEFINIDO'}
    if 'CONTA CORRENTE - PJ' in text and 'SALDO DE ABERTURA' in text and '208' in text:
        return {'kind':'support','name':'Extrato BTG Pactual PDF em layout diferente do conhecido: use o OFX ou ensine o layout (Agentes)','confidence':'INDEFINIDO'}
    try:                                              # v3.0.134: extrato sem leitor próprio, provado pelos saldos impressos
        import extrato_generico_v371 as _GEN
        if _GEN.ler(_pdf_text(raw)) is not None:
            return {'kind':'bank','name':'Extrato bancário PDF (leitor genérico, conferido pelos saldos impressos)','confidence':'SALDO CONFERIDO'}
    except Exception:
        pass
    return {'kind':'support','name':'PDF não reconhecido. Se for extrato ou financeiro, o agente Leitor pode aprender este layout (com IA ligada)','confidence':'INDEFINIDO','pode_ensinar':True}


def _aviso_meses(rows):
    """v3.0.72.2: OFX que passa do mês (ex.: Santander "JAN26" com 01 e 02/02) — avisa quantos movimentos são de cada mês."""
    from collections import Counter
    c=Counter(r['data'][:7] for r in rows)
    if len(c)<2:return []
    principal=c.most_common(1)[0][0]
    resto=', '.join(f'{v} de {k[5:]}/{k[:4]}' for k,v in sorted(c.items()) if k!=principal)
    return [f'O arquivo passa do mês: além de {principal[5:]}/{principal[:4]}, traz {resto}. Ao importar o extrato do mês seguinte, confira se esses movimentos não entram duas vezes.']

def parse_bank_ofx(raw:bytes):
    """Leitor OFX 1.x/2.x de extrato bancário. Não cria lançamentos contábeis."""
    from texto_v3180 import decodificar as _dec;txt=_dec(raw)   # v3.0.180
    if '<OFX' not in txt.upper():
        raise ValueError('OFX não reconhecido como extrato com transações')
    up=txt.upper()
    # v2.0.1: arquivo cortado no meio (download interrompido) não pode virar extrato "completo"
    if '</OFX>' not in up or ('<BANKTRANLIST>' in up and '</BANKTRANLIST>' not in up):
        raise Bloqueado('OFX truncado ou incompleto (falta o fechamento do arquivo): baixe o extrato de novo. Nada foi importado.','arquivo')
    if '<STMTTRN>' not in txt.upper():
        raise ValueError('Este OFX não tem nenhuma movimentação no período (o banco gerou o arquivo vazio). Se a conta não teve movimento, não é preciso importar.')
    # v1.9.5: Bradesco grava TRNAMT/BALAMT com vírgula decimal ("22000,00", "-21418,54")
    def _amt(a):
        a=a.strip()
        if re.fullmatch(r'[+-]?\d{1,3}(?:\.\d{3})+,\d{1,2}',a):a=a.replace('.','')      # v3.0.71: "-1.234,56"
        return a.replace(',','.') if re.fullmatch(r'[+-]?\d+,\d{1,2}',a) else a
    def tag(block,key):
        m=re.search(r'<'+key+r'>\s*([^<\r\n]+)',block,re.I)
        return m.group(1).strip() if m else ''
    account=tag(txt,'ACCTID');bankid=tag(txt,'BANKID')
    if not account:raise ValueError('OFX sem ACCTID: não é possível vincular a uma conta')
    rows=[]; seen={}; seen_ident=set(); fitid_rep={}; identicas=[]; fitid_dif=False
    for chunk in re.findall(r'<STMTTRN>\s*(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|(?=</BANKTRANLIST>))',txt,re.I|re.S):
        dt,amount,fitid=tag(chunk,'DTPOSTED'),_amt(tag(chunk,'TRNAMT')),tag(chunk,'FITID')
        if not re.fullmatch(r'\d{8}(?:\d{6})?.*',dt):raise Bloqueado('Data OFX inválida')
        if not re.fullmatch(r'[+-]?\d+(?:\.\d{1,2})?',amount):raise Bloqueado(f'OFX com valor fora do padrão ("{tag(chunk,"TRNAMT")}" no movimento de {dt[:8]}): baixe o OFX de novo; nada foi importado.','dados')
        if not fitid:raise ValueError('Movimento sem FITID: não é possível garantir unicidade')
        # v3.0.72.2: o Santander repete o FITID em transações diferentes (ex.: "00027987" em todos os cartões GETNET do
        #   mês). Só bloqueia se a transação for IDÊNTICA (mesma data, valor, histórico e documento) — aí é arquivo
        #   duplicado de verdade. Transações diferentes com o mesmo FITID e o mesmo CHECKNUM recebem referência própria
        #   (FITID#2, #3…); FITID igual com CHECKNUM diferente continua bloqueado (identificação conflitante).
        # v3.0.79: o FITID entra na comparação — duas tarifas iguais no mesmo dia com FITIDs diferentes são transações
        #   distintas (banco com identificador único), não arquivo duplicado.
        ident=(dt[:8],amount,tag(chunk,'MEMO') or tag(chunk,'NAME'),tag(chunk,'CHECKNUM'),tag(chunk,'TRNTYPE'),fitid)
        repetida=ident in seen_ident
        if repetida:identicas.append((fitid,dt[:8],tag(chunk,'TRNAMT'),ident[2]))
        elif fitid in seen:fitid_dif=True        # o banco usa o FITID como código do tipo, não como identificador único
        seen_ident.add(ident)
        ref=fitid; chk=tag(chunk,'CHECKNUM')
        if fitid in seen:
            # só aceita quando o banco repete também o mesmo CHECKNUM (código do tipo de lançamento, padrão Santander);
            # FITID igual com documento diferente é identificação conflitante: bloqueia
            if not chk or chk!=seen[fitid]:
                raise Bloqueado(f'FITID duplicado com valores distintos ({fitid}): duas transações com o mesmo identificador e documentos diferentes. Baixe o extrato de novo ou confira com o banco.','arquivo')
            fitid_rep[fitid]=fitid_rep.get(fitid,1)+1; ref=f'{fitid}#{fitid_rep[fitid]}'
        else:seen[fitid]=chk
        try:d=datetime.strptime(dt[:8],'%Y%m%d').strftime('%Y-%m-%d')
        except ValueError as e:raise ValueError('Data OFX inválida') from e
        val=dec(amount)
        rows.append({'data':d,'descricao':tag(chunk,'MEMO') or tag(chunk,'NAME') or tag(chunk,'TRNTYPE'),
          'valor':br(val),'referencia':ref,'fitid':fitid,'natureza':'C' if val>=0 else 'D','conta_bancaria':account,
          'bank_id_ofx':bankid,'estorno':'NAO','pagina':0,**({'conferir':'Transação igual a outra do mesmo dia no OFX (o Santander não diz o favorecido): confira no extrato'} if repetida else {})})
    if not rows:raise ValueError('Nenhum movimento OFX reconhecido')
    # v3.0.72.2: transação idêntica (mesma data, valor, histórico e FITID) só é aceita quando o banco comprovadamente usa
    #   o FITID como código do tipo (Santander: "PAGAMENTO A FORNECEDORES 3670..." de 585,00 para dois fornecedores no
    #   mesmo dia). Em banco com FITID único, continua bloqueada: o arquivo parece duplicado.
    if identicas and not fitid_dif:
        f0=identicas[0]
        raise Bloqueado(f'Transação repetida dentro do OFX (FITID {f0[0]}, {f0[1]}, {f0[2]}): o arquivo parece duplicado. Baixe o extrato de novo ou confira com o banco.','arquivo')
    # v1.9: saldo final informado pelo banco (LEDGERBAL), para conferir com o Balancete
    saldo_final=None
    lb=re.search(r'<LEDGERBAL>(.*?)(?:</LEDGERBAL>|(?=<AVAILBAL>)|(?=</STMTRS>))',txt,re.I|re.S)
    if lb:
        amt,asof=_amt(tag(lb.group(1),'BALAMT')),tag(lb.group(1),'DTASOF')
        if re.fullmatch(r'[+-]?\d+(?:\.\d{1,2})?',amt):
            # Bradesco grava DTASOF=00000000: usa a data do último movimento
            # Bradesco grava DTASOF=00000000 e o saldo é o do momento da emissão (inclui rendimento
            # posterior): sem data válida não serve para conferir o fechamento do período.
            try:saldo_final={'data':datetime.strptime(asof[:8],'%Y%m%d').strftime('%Y-%m-%d'),'valor':br(dec(amt))}
            except ValueError:saldo_final=None
    return {'kind':'bank','rows':rows,'metadata':{'saldo_final':saldo_final,'bank':'OFX','account':account,'bank_id_ofx':bankid,'compe':bankid,'cnpj':tag(txt,'TAXID'),'company_detected':tag(txt,'ORGNAME'),'branch':tag(txt,'BRANCHID'),'count':len(rows),
            'start':min(r['data'] for r in rows),'end':max(r['data'] for r in rows),'warnings':['OFX: conferir a conta e natureza das transações; sinais seguem TRNAMT.']+_aviso_meses(rows)+([f'{plur(len(identicas),"transação igual","transações iguais")} a outra do mesmo dia (mesmo valor e histórico, ex.: {identicas[0][1][6:]}/{identicas[0][1][4:6]} {identicas[0][2]} {identicas[0][3][:40]}). O Santander não informa o favorecido: confira no extrato se foram mesmo pagamentos separados.'] if identicas else [])+([f'O banco repetiu o FITID em {sum(v-1 for v in fitid_rep.values())} transações diferentes (comum no Santander): cada uma foi importada com referência própria.'] if fitid_rep else [])}}

def _process_sem_cache(raw,filename,kind):
    if len(raw)>MAX_BYTES:raise ValueError('Arquivo ultrapassa 15 MB')
    ext=PurePath(filename).suffix.lower()
    # v3.0.33: .xls (Excel 97-2003) e "xls" que é HTML viram planilha .xlsx só por dentro (mesmas células)
    import planilha_conversao_v333 as _PC
    if _PC.eh_ole(raw,filename) or (not raw.lstrip().startswith(b'%PDF-') and b'<OFX' not in raw[:4096].upper() and _PC.eh_html(raw)):
        try:conv=_PC.para_xlsx(raw,filename)
        except ValueError as e:raise ValueError(f'Planilha .xls não pôde ser lida: {e}') from e
        if conv:raw,ext,filename=conv,'.xlsx',str(PurePath(str(filename or 'arquivo')).with_suffix('.xlsx'))
    import financeiro_v326 as _F
    if _F.eh_zip_relatorios(raw):      # v3.0.65: zip de relatórios de contas a pagar (um mês por parte)
        if kind=='bank':                 # v3.0.69: partes do extrato de uma conta, emendadas pelo saldo
            if _F.zip_e_contas_pagar(raw):raise ValueError('Este zip é de contas a pagar: importe como financeiro (ou pelo "Importar arquivos do mês")')
            import extratos_v369 as _E369
            return _E369.juntar(_F.pdfs_do_zip(raw))
        if kind!='finance':raise ValueError('Zip só é aceito como financeiro (contas a pagar) ou extrato em partes')
        if not _F.zip_e_contas_pagar(raw):
            raise ValueError('Este zip não é de contas a pagar (parece ter extratos ou outros relatórios). Solte-o em '
                             'Conciliação › "Importar arquivos do mês": cada arquivo é separado e vai para o lugar certo.')
        return _F.resultado_pacote(_F.ler_pacote(raw))
    if raw.startswith(b'PK\x03\x04') or raw.startswith(b'PK\x05\x06'):
        import zipfile as _zf                 # v3.0.71: zip que não é planilha nem traz PDF: diz o que fazer
        try:
            with _zf.ZipFile(io.BytesIO(raw)) as _z:_ns=_z.namelist()
        except Exception:_ns=None
        if _ns is not None and '[Content_Types].xml' not in _ns:
            raise ValueError('Este zip não traz PDF de extrato ou de relatório. Solte-o em Conciliação › "Importar arquivos do mês" '
                             '(ele abre zips, inclusive zip dentro de zip) ou envie os arquivos soltos.')
    if raw.lstrip().startswith(b'%PDF-'):ext='.pdf'
    elif b'<OFX' in raw[:4096].upper():ext='.ofx'
    elif raw.startswith(b'PK\x03\x04'):ext='.xlsx'
    if ext in ('.ofx','.qfx') and kind=='bank':return parse_bank_ofx(raw)
    if ext in ('.ofx','.qfx'):raise TipoErrado('bank',kind,'OFX')        # v3.0.71: OFX é sempre extrato
    if ext not in ('.pdf','.csv','.xlsx','.txt'):
        raise ValueError('Formato aceito: PDF nativo, OFX, CSV, TXT, XLSX ou XLS')
    if ext=='.txt' and kind not in ('bank','finance'):
        raise ValueError('TXT só é aceito como extrato bancário ou relatório financeiro')
    if ext=='.pdf':
        _idn=identify_document(raw,filename);detected=_idn['kind']
        if detected in ('bank','finance','payroll','fiscal','movement','balancete','plan','folha_cc','diario_titulos','razao','notas') and detected!=kind:
            raise TipoErrado(detected,kind,_idn.get('name') or '')
        if kind=='bank':return parse_bank_pdf(raw)
        if kind=='balancete':return parse_balancete_pdf(raw)
        if kind=='finance':
            from layouts_v197 import achar, aplicar
            try:rec=achar('\n'.join(_pdf_text(raw,2)))
            except ValueError:rec=None
            if rec and rec.get('tipo')=='finance':return aplicar(rec,raw)
            return parse_finance(raw,'source'+ext)
        if kind=='support':
            pages=_pdf_text(raw)
            return {'kind':'support','rows':[],'metadata':{'pages':len(pages),'status':'Documento de suporte preservado; vínculo exige seleção manual do título.', 'warnings':['Arquivo PDF não foi convertido automaticamente em comprovação de liquidação.']}}
        raise ValueError('PDF deste tipo ainda não homologado. Utilize o módulo Fiscal × Contábil ou envie layout para adequação.')
    if kind=='balancete':
        if ext=='.xlsx':return parse_balancete_xlsx(raw)
        rows=csv_rows(raw)
        if not rows:raise ValueError('CSV vazio')
    if kind=='finance':return parse_finance(raw,'source'+ext)
    if kind=='bank':
        if ext=='.txt':
            from importador_universal import ler_arquivo_tabular
            return ler_arquivo_tabular(raw,filename,'bank')
        rows=xlsx_rows(raw) if ext=='.xlsx' else csv_rows(raw)
        ix=next((i for i,r in enumerate(rows) if any('valor' in str(v).lower() for v in r) and any('data' in str(v).lower() for v in r)),None)
        if ix is None:
            from importador_universal import ler_arquivo_tabular
            return ler_arquivo_tabular(raw,filename,'bank')
        hdr=[str(v).strip().lower() for v in rows[ix]]
        required={'data','valor','descricao','conta','banco','agencia','cnpj'}
        if not required.issubset(hdr):
            # v2.0.1: outros layouts (separadores, D/C, débito/crédito, saldo, datas do Excel) pelo leitor universal
            from importador_universal import ler_arquivo_tabular
            return ler_arquivo_tabular(raw,filename,'bank')
        out=[];identity=None
        for n,r in enumerate(rows[ix+1:],ix+2):
            if not any(str(v).strip() for v in r):continue
            obj=dict(zip(hdr,r));ident=tuple(str(obj.get(k,'')).strip() for k in ('conta','banco','agencia','cnpj'))
            if identity and identity!=ident:raise ValueError('Arquivo mistura contas ou titulares')
            identity=ident;date=str(obj['data']).strip()
            try:dt=datetime.strptime(date,'%d/%m/%Y') if '/' in date else datetime.strptime(date,'%Y-%m-%d')
            except ValueError:raise ValueError(f'Data bancária inválida na linha {n}')
            amount=dec(obj['valor']);out.append({'data':dt.date().isoformat(),'descricao':obj['descricao'],'valor':br(amount),'referencia':str(obj.get('referencia') or n),'natureza':'C' if amount>0 else 'D','estorno':'SIM' if 'ESTORNO' in obj['descricao'].upper() else 'NAO','conta_bancaria':ident[0]})
        if not out:raise ValueError('Arquivo bancário vazio')
        if len({x['referencia'] for x in out})!=len(out):raise ValueError('Referências bancárias repetidas')
        return {'kind':'bank','rows':out,'metadata':{'account':identity[0],'compe':identity[1].zfill(3),'branch':identity[2],'cnpj':identity[3],'bank':identity[1],'count':len(out),'start':min(x['data'] for x in out),'end':max(x['data'] for x in out),'warnings':['Confira a identidade do titular e os sinais no original.']}}
    raise ValueError('Este formato ainda não possui leitor especializado')


# v1.0.9 — a prévia e o salvamento leem o MESMO arquivo: guarda a última leitura por
# (conteúdo, extensão, tipo) por alguns minutos para não processar o PDF duas vezes.
# Leitura é determinística; cada chamada recebe uma CÓPIA (quem chama pode alterar avisos).
import copy as _copy, hashlib as _hashlib, threading as _threading, time as _time
from collections import OrderedDict as _OrderedDict
_CACHE=_OrderedDict();_CACHE_LOCK=_threading.Lock();_CACHE_MAX=32;_CACHE_TTL=20*60

_NOMES_TIPO={'bank':('um extrato bancário','extrato bancário'),'finance':('um relatório financeiro','relatório financeiro'),
            'payroll':('a folha (líquidos)','folha'),'fiscal':('um relatório fiscal','relatório fiscal'),
            'movement':('o Comparativo de Movimento','Comparativo de Movimento'),'balancete':('um balancete','balancete'),
            'plan':('um plano de contas','plano de contas'),'folha_cc':('a folha por centro de custo','folha'),
            'diario_titulos':('o Diário de Títulos','Diário de Títulos'),'razao':('o Razão','Razão'),'notas':('notas do sistema contábil','notas')}
_ONDE_TIPO={'bank':'no quadro "Extrato"','finance':'no quadro "Financeiro"','folha_cc':'em Controladoria › Fontes',
            'diario_titulos':'solto na tela da Conciliação (fora dos quadros)','balancete':'no Radar 360','plan':'em Cadastro › Plano de contas'}
class TipoErrado(ValueError):
    """v3.0.71: o arquivo é de outro tipo. A mensagem diz o que ele é e onde vai; a tela usa .detectado para oferecer
    "Importar como …" sem o operador ter de adivinhar."""
    def __init__(self,detectado,pedido,nome=''):
        self.detectado,self.pedido=detectado,pedido
        o=_NOMES_TIPO.get(detectado,(detectado,detectado))[0];p=_NOMES_TIPO.get(pedido,(pedido,pedido))[1]
        nome=re.sub(r'\s+[—-]\s+importe.*$','',nome or '',flags=re.I)
        super().__init__(f'Este arquivo é {o}{f" ({nome})" if nome and nome.lower() not in o.lower() else ""}, não {p}. '
                         f'Importe-o {_ONDE_TIPO.get(detectado,"no lugar desse tipo")}.')


def process(raw,filename,kind):
    key=(_hashlib.sha256(raw).hexdigest(),PurePath(str(filename or '')).suffix.lower(),kind)
    now=_time.monotonic()
    with _CACHE_LOCK:
        hit=_CACHE.get(key)
        if hit and now-hit[0]<_CACHE_TTL:
            _CACHE.move_to_end(key);return _copy.deepcopy(hit[1])
    import ensinar_v202 as _E
    result=_E.com_modelos(raw,filename,kind,lambda:_process_sem_cache(raw,filename,kind))
    with _CACHE_LOCK:
        _CACHE[key]=(now,_copy.deepcopy(result))
        while len(_CACHE)>_CACHE_MAX:_CACHE.popitem(last=False)
    return result
