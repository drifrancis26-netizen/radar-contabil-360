"""Importador determinístico de balancete SOULMV PL_001, leitura não destrutiva.

Suporta somente PDF textual com as colunas Conta, Descrição, Saldo Anterior,
Valor Débito, Valor Crédito, Saldo Atual; nunca deduz CNPJ nem contas reduzidas.
Resultado em estrutura compatível com hub_imports / Demonstrativos v1.
"""
from __future__ import annotations
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

import pdfplumber

_MONEY=r'-?(?:\d{1,3}(?:\.\d{3})*|\d+),\d{2}'
_ROW=re.compile(r'^\s*(?P<cls>\d+(?:\.\d+){0,9})\s+(?P<desc>.+?)\s+'
                rf'(?P<prev>{_MONEY})\s+(?P<deb>{_MONEY})\s+'
                rf'(?P<cred>{_MONEY})\s+(?P<end>{_MONEY})\s*$')
_PERIOD=re.compile(r'Compet[eê]ncia\s*:\s*(\d{2}/\d{2}/\d{4})\s*(?:[àa]|ate|até|-)\s*(\d{2}/\d{2}/\d{4})',re.I)
_CNPJ=re.compile(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}')
_TOTAL=re.compile(r'^\s*Total\s*:\s*(\d+)\s+Contas',re.I)
_RESULT=re.compile(r'^\s*Resultado\s*:\s*('+_MONEY+r')\s*$',re.I)

def _money(value):
    try:
        d=Decimal(value.replace('.','').replace(',','.'))
    except (ValueError, InvalidOperation) as exc:
        raise ValueError('Valor monetário ilegível no SoulMV: '+repr(value)) from exc
    if not d.is_finite():raise ValueError('Valor não finito no balancete SoulMV')
    return d.quantize(Decimal('.01'))

def _br(value):return f'{value:.2f}'.replace('.',',')

def eh_balancete_soulmv(pages):
    txt='\n'.join(pages[:2]).upper()
    return 'SOULMV' in txt and 'SISTEMA DE CONTABILIDADE' in txt and 'BALANCETE' in txt

def parse_balancete_soulmv(raw:bytes):
    if len(raw)>15*1024*1024 or not raw.startswith(b'%PDF-'):
        raise ValueError('Arquivo SoulMV deve ser PDF nativo até 15 MB')
    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            if not 1<=len(pdf.pages)<=400:raise ValueError('Número de páginas acima do limite')
            pages=[p.extract_text(layout=False) or '' for p in pdf.pages]
    except ValueError:raise
    except Exception as exc:raise ValueError('PDF SoulMV ilegível: '+type(exc).__name__) from exc
    if not eh_balancete_soulmv(pages):raise ValueError('O documento não é Balancete do SOULMV')
    first=next((p for p in pages if p.strip()),'')
    hdr=first.splitlines()[:12]
    period=_PERIOD.search(' '.join(hdr))
    if not period:raise ValueError('Competência inicial/final não identificada no SoulMV')
    start,end=period.groups()
    if datetime.strptime(start,'%d/%m/%Y')>datetime.strptime(end,'%d/%m/%Y'):
        raise ValueError('Período invertido no Balancete SoulMV')
    company=hdr[0].split('Página:')[0].strip() if hdr else ''
    if not company:raise ValueError('Nome da empresa ausente no Balancete SoulMV')
    flat='\n'.join(pages)
    if not all(re.search(s,' '.join(hdr),re.I) for s in ('Conta','Descri','Saldo Anterior','Valor D[eé]bito','Valor Cr[eé]dito','Saldo Atual')):
        raise ValueError('Cabeçalho de colunas SoulMV não reconhecido')
    origin=re.search(r'Origem\s*:\s*\n?\s*(Consolidado|Individual)',flat,re.I)
    if origin:scope=origin.group(1).upper()
    else:
        scope='CONSOLIDADO' if re.search(r'\bConsolidado\b',' '.join(hdr),re.I) else 'NAO DECLARADO'
    plan=re.search(r'\bPlano:\s*([A-Za-z0-9_\-]+)', ' '.join(hdr), re.I)
    rows=[];seen=set();skipped=[];total_declared=None;result_declared=None
    for pn,page in enumerate(pages,1):
        for lineno,line in enumerate(page.splitlines(),1):
            m=_ROW.fullmatch(line)
            if m:
                cls=m['cls'];desc=m['desc'].strip()
                if cls in seen:raise ValueError(f'Classificação duplicada no SoulMV: {cls}')
                seen.add(cls)
                vals={k:_money(m[k]) for k in ('prev','deb','cred','end')}
                if cls.split('.')[0] not in ('1','2','3','4'):
                    raise ValueError(f'Grupo de conta não reconhecido no SoulMV: {cls}')
                natureza=Decimal(1 if cls.startswith(('1','4')) else -1)
                expected=vals['prev'] + natureza * (vals['deb']-vals['cred'])
                if expected!=vals['end']:
                    raise ValueError(f'Conta {cls}, página {pn}: saldo atual {vals["end"]} não confere com anterior e movimentação ({expected})')
                rows.append({'classificacao':cls,'descricao':desc,'prev':vals['prev'],'deb':vals['deb'],
                             'cred':vals['cred'],'end':vals['end'],'page':pn,'line':lineno})
            elif line.strip() and re.match(r'^\s*\d+(?:\.\d+){0,9}\s+\S',line):
                skipped.append((pn,lineno,line[:100]))
            if m2:=_TOTAL.match(line):total_declared=int(m2[1])
            if m3:=_RESULT.match(line):result_declared=_money(m3[1])
    if skipped:raise ValueError(f'{len(skipped)} linha(s) de conta SoulMV não reconhecida(s). Primeira: pág. {skipped[0][0]}: {skipped[0][2]}')
    if not rows:raise ValueError('Nenhuma conta lida no Balancete SoulMV')
    if total_declared is not None and total_declared!=len(rows):
        raise ValueError(f'Total de contas declarado {total_declared} diverge das {len(rows)} contas identificadas')
    index={r['classificacao']:r for r in rows}
    classifs=set(index)
    from collections import defaultdict
    roots=defaultdict(lambda: {'deb':Decimal(0),'cred':Decimal(0)})
    for r in rows:
        if '.' not in r['classificacao']:
            roots['total']['deb']+=r['deb'];roots['total']['cred']+=r['cred']
    total_from_groups=roots['total']['deb']-roots['total']['cred']
    expected_result=None
    if '3' in index and '4' in index:
        expected_result = index['3']['cred']-index['3']['deb'] - (index['4']['deb']-index['4']['cred'])
    if result_declared is not None and expected_result is not None and result_declared!=expected_result:
        raise ValueError(f'Resultado impresso ({_br(result_declared)}) não confere com os grupos 3 e 4 ({_br(expected_result)})')
    if '3' not in index or '4' not in index:
        raise ValueError('Os grupos de resultado 3 e 4 são indispensáveis para a DRE')
    codes=[r['classificacao'] for r in rows]
    out=[];warnings=[]
    for r in rows:
        cls=r['classificacao'];analytic=not any(c.startswith(cls+'.') for c in classifs)
        if analytic and '.' in cls and cls.rsplit('.',1)[0] not in classifs:
            warnings.append(f'Conta {cls} sem grupo-pai imediato no relatório (revisar plano SoulMV).')
        # Saldo SoulMV: saldos credores aparecem positivos nas classes 2/3;
        # o Saldovera usa débito positivo/crédito negativo para BP e indicadores.
        # Débitos/créditos não são alterados: a DRE usa movimento do período.
        fator = -1 if cls.split('.')[0] in ('2', '3') else 1
        out.append({'codigo':cls,'classificacao':cls,'descricao':r['descricao'],
          'grupo':{'1':'ATIVO','2':'PASSIVO','3':'RECEITA','4':'DESPESA'}[cls.split('.')[0]],
          'analitica':'SIM' if analytic else 'NAO',
          'saldo_atual':_br(r['end'] * fator),'saldo_atual_impresso':_br(r['end']),'saldo_anterior':'',
          'movimento':_br(r['deb']+r['cred']),'redutora':'NAO',
          'competencia':datetime.strptime(end,'%d/%m/%Y').strftime('%Y-%m'),
          'debito':_br(r['deb']),'credito':_br(r['cred']),
          'saldo_anterior_relatorio':_br(r['prev'] * fator),'saldo_anterior_impresso':_br(r['prev']),'escopo':scope,
          'periodo_completo':start+' - '+end})
    warnings.insert(0,'CNPJ não impresso neste layout do SOULMV: confirme manualmente a empresa selecionada antes de aprovar a importação. Não vincular a outra empresa apenas pelo nome do PDF.')
    warnings.append('Código da conta corresponde à CLASSIFICAÇÃO do SoulMV, não ao código reduzido Domínio. Conferir mapeamento da DRE e plano da empresa.')
    warnings.append('Saldos credores das classes 2 e 3 foram normalizados para sinal negativo no cálculo interno; valores impressos foram preservados separadamente.')
    if total_from_groups!=0:
        warnings.append('Balancete com total de débitos e créditos divergente por R$ '+_br(total_from_groups)+'. A DRE pode ser analisada, mas não presumir Balanço Patrimonial fechado.')
    if warnings:
        warnings=list(dict.fromkeys(warnings))
    if result_declared is None:warnings.append('Resultado não impresso: conferir antes de emitir DRE definitiva.')
    return {'kind':'balancete','rows':out,'metadata':{
       'source_system':'SOULMV','source_plan':plan.group(1) if plan else None,
       'company_detected':company,'cnpj':_CNPJ.search(flat).group(0) if _CNPJ.search(flat) else '',
       'requires_company_confirmation':not bool(_CNPJ.search(flat)),
       'scope':scope,'start':start,'end':end,'count':len(out),
       'analytic':sum(r['analitica']=='SIM' for r in out),
       'result_report':_br(result_declared) if result_declared is not None else None,
       'result_groups':_br(expected_result) if expected_result is not None else None,
       'groups_debit':_br(roots['total']['deb']),'groups_credit':_br(roots['total']['cred']),
       'warnings':warnings}}
