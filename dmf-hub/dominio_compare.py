"""Comparação por TOTAL DO PERÍODO dos PDFs nativos do sistema contábil.

Fiscal Resumo por Acumulador NÃO contém meses. Nunca gera totais mensais inventados.
Comparação só via confirmação explícita de regras, CNPJ e equivalência de escopo.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from html import escape
import hashlib
import io
import json
import zipfile

from engine import ValidationError, GRAOS_PRESET, periods_between, validate_rules, csv_bytes
from dominio_pdf import ParsedPDF

# Perfil previamente documentado da empresa 743. A natureza abaixo deve ser
# confirmada pelo responsável; sufixo C/D é fato extraído, não sinal adivinhado.
GRAOS_CNPJ='96.701.123/0001-29'
FISCAL_SECTION={'5000':'SAÍDAS','5001':'SAÍDAS','5002':'SAÍDAS','6000':'SAÍDAS','6001':'SAÍDAS','6002':'SAÍDAS',
                '5651':'SAÍDAS','1402':'ENTRADAS','6902':'SAÍDAS'}
ACCOUNT_NATURE={'408':'C','411':'C','417':'D','2334':'C'}


def perfil_da_empresa(regras):
    """v1.9.9 — regras aprovadas de outra empresa ([{grupo, acumuladores, secao, contas, natureza, operacional}])
    no mesmo formato do perfil 743: lista de regras, seção de cada acumulador e natureza de cada conta."""
    rules,section,nature=[],{},{}
    for r in regras or []:
        acs=[str(x).strip() for x in r.get('acumuladores') or [] if str(x).strip()]
        cts=[str(x).strip() for x in r.get('contas') or [] if str(x).strip()]
        sec='ENTRADAS' if str(r.get('secao','')).upper().startswith('ENT') else 'SAÍDAS'
        nat='D' if str(r.get('natureza','C')).upper().startswith('D') else 'C'
        rules.append({'grupo':str(r.get('grupo') or '').strip().upper(),'codigos_fiscais':';'.join(acs),'contas_contabeis':';'.join(cts),
                      'sinal_fiscal':1,'sinal_contabil':1,'operacional':bool(r.get('operacional',True))})
        for a in acs:section[a]=sec
        for c in cts:nature[c]=nat
    validate_rules(rules)
    return {'rules':rules,'section':section,'nature':nature}


def reconcile_total_period(fiscal:ParsedPDF,contabil:ParsedPDF,*, confirmed_rules:bool,
                           confirmed_scope:bool, scope_start:str,scope_end:str,perfil=None)->tuple[dict,bytes]:
    """perfil=None: regras homologadas da empresa 743. perfil=perfil_da_empresa(...): regras aprovadas de outra empresa."""
    PRESET=perfil['rules'] if perfil else GRAOS_PRESET
    SECTION=perfil['section'] if perfil else FISCAL_SECTION
    NATURE=perfil['nature'] if perfil else ACCOUNT_NATURE
    if not confirmed_rules:
        raise ValidationError('Confirme explicitamente os códigos e a natureza D/C das regras')
    if not confirmed_scope:
        raise ValidationError('Confirme que o fiscal corresponde ao alcance consolidado do contábil. Sem confirmação, não é seguro comparar.')
    if fiscal.kind!='fiscal' or contabil.kind!='contabil':
        raise ValidationError('Origem fiscal e contábil trocadas')
    if fiscal.cnpj!=contabil.cnpj:
        raise ValidationError('CNPJs divergentes entre os relatórios')
    if perfil is None and fiscal.cnpj!=GRAOS_CNPJ:
        raise ValidationError('Este perfil de contas está homologado somente para a empresa 743. Para outras empresas, configure novas regras antes de executar.')
    if (scope_start,scope_end)!=(fiscal.start,fiscal.end):
        raise ValidationError('Escopo escolhido difere do período total do Resumo por Acumulador')
    periods=periods_between(fiscal.start,fiscal.end)
    accounting_periods=periods_between(contabil.start,contabil.end)
    if not set(periods).issubset(accounting_periods):
        raise ValidationError('Comparativo contábil não contém todos os meses da origem fiscal')
    if len(periods)<2:
        raise ValidationError('Este leitor é para total do período, não comparação mensal')
    validate_rules(PRESET)
    rows=[]
    details=[]
    for rule in PRESET:
        fiscal_codes=[x.strip() for x in rule['codigos_fiscais'].split(';')]
        accounting_codes=[x.strip() for x in rule['contas_contabeis'].split(';')]
        fiscal_items=[e for e in fiscal.entries if e['codigo'] in fiscal_codes and e['secao']==SECTION[e['codigo']]]
        accounting_items=[e for e in contabil.entries if e['codigo'] in accounting_codes and e['competencia'] in periods]
        f=sum((e['valor'] for e in fiscal_items),Decimal(0))*Decimal(rule['sinal_fiscal'])
        c=Decimal('0')
        for e in accounting_items:
            required=NATURE[e['codigo']]
            if e['valor'] and not e['natureza']:
                raise ValidationError(f"Conta {e['codigo']}, {e['competencia']}: sem identificação D/C")
            natural=e['valor'] if not e['natureza'] or e['natureza']==required else -e['valor']
            c+=natural*Decimal(rule['sinal_contabil'])
        status=('ausente' if not fiscal_items or not accounting_items else ('conciliado' if f==c else 'divergente'))
        rows.append({'id':f"{scope_end}:{rule['grupo']}", 'period':fiscal.start+' a '+fiscal.end,'category':rule['grupo'],
                     'fiscalCode':'; '.join(fiscal_codes),'accountCode':'; '.join(accounting_codes),
                     'fiscal':format(f,'f'),'accounting':format(c,'f'),'difference':format(f-c,'f'),
                     'status':status,'fiscalRows':len(fiscal_items),'accountingRows':len(accounting_items),
                     'documents':'PDF por período, sem documento analítico','operational':rule['operacional']})
        for e in fiscal_items:
            details.append({'fonte':'fiscal','grupo':rule['grupo'],'codigo':e['codigo'],'competencia':fiscal.start+' a '+fiscal.end,
                            'valor':format(e['valor'],'f'),'natureza':'','pagina':e['pagina'],'linha_y':e['linha_pdf_y']})
        for e in accounting_items:
            details.append({'fonte':'contabil','grupo':rule['grupo'],'codigo':e['codigo'],'competencia':e['competencia'],
                            'valor':format(e['valor'],'f'),'natureza':e['natureza'],'pagina':e['pagina'],'linha_y':e['linha_pdf_y']})
    used_fiscal_codes=set(SECTION)
    excluded_fiscal=[{'fonte':'fiscal','codigo':e['codigo'],'secao':e['secao'],
                       'valor':format(e['valor'],'f'),'pagina':e['pagina'],
                       'motivo':'Acumulador não incluído nas regras da empresa'}
                     for e in fiscal.entries if e['codigo'] not in used_fiscal_codes]
    mapped_accounts={c for r in PRESET for c in r['contas_contabeis'].split(';')}
    total_account_codes=len({e['codigo'] for e in contabil.entries})
    created=datetime.now(timezone.utc).isoformat()
    manifest={'tipo':'CONFERENCIA_TOTAL_PERIODO_PDF_DOMINIO','versao':'0.5.0',
              'periodo_fiscal':{'inicio':fiscal.start,'fim':fiscal.end,'sem_quebra_mensal':True},
              'periodo_contabil_relatorio':{'inicio':contabil.start,'fim':contabil.end,'escopo':contabil.scope},
              'competencias_contabeis_incluidas':periods,'cnpj':fiscal.cnpj,
              'controle_escopo':'Autodeclaração do operador; equivalência matriz/consolidado não validada por software',
              'confirmacao_regras':confirmed_rules,'confirmacao_equivalencia_escopo':confirmed_scope,
              'limite':'Conferência total do período. Não constitui conciliação mensal, documental, tributária ou prova de equivalência de estabelecimento.',
              'fontes':[{'tipo':'fiscal','arquivo':fiscal.file,'sha256':fiscal.hash,'paginas':fiscal.pages,
                         'total_entradas':format(fiscal.totals['ENTRADAS'],'f'),'total_saidas':format(fiscal.totals['SAÍDAS'],'f')},
                        {'tipo':'contabil','arquivo':contabil.file,'sha256':contabil.hash,'paginas':contabil.pages}],
              'regras_aplicadas':[{**r,'natureza_por_conta':{k:NATURE[k] for k in r['contas_contabeis'].split(';')}} for r in PRESET],
              'gerado_em_utc':created,'resultado':rows,
              'acumuladores_fiscais_fora_regras':len(excluded_fiscal),
              'contas_contabeis_utilizadas':sorted(mapped_accounts),
              'contas_contabeis_presentes_no_pdf':total_account_codes}
    summary=[]
    for r in rows:
        summary.append({'periodo':fiscal.start+' a '+fiscal.end,'grupo':r['category'],'fiscal':r['fiscal'],
                        'contabil':r['accounting'],'diferenca':r['difference'],'status':r['status']})
    warnings=[{'tipo':'ESCOPO_CONSOLIDADO', 'origem':'contabil','linha':0,'severidade':'ATENÇÃO',
               'detalhe':'Contábil CONSOLIDADO; correspondência com fiscal não comprovada tecnicamente. Operador atestou equivalência.'},
              {'tipo':'FISCAL_SEM_MENSAL','origem':'fiscal','linha':0,'severidade':'INFORMATIVO',
               'detalhe':'Fiscal contém apenas TOTAL DO PERÍODO. Nenhuma diferença mensal foi calculada.'},
              {'tipo':'FORA_ESCOPO','origem':'fiscal','linha':0,'severidade':'ATENÇÃO',
               'detalhe':f'{len(excluded_fiscal)} acumuladores fiscais fora das {len(PRESET)} regras mapeadas; confira 05_fora_regras_fiscal.csv.'}]
    pack=io.BytesIO()
    with zipfile.ZipFile(pack,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('01_comparacao_total_periodo.csv',csv_bytes(summary,['periodo','grupo','fiscal','contabil','diferenca','status']))
        z.writestr('02_rastreabilidade_pdf.csv',csv_bytes(details,['fonte','grupo','codigo','competencia','valor','natureza','pagina','linha_y']))
        z.writestr('05_fora_regras_fiscal.csv',csv_bytes(excluded_fiscal,['fonte','codigo','secao','valor','pagina','motivo']))
        z.writestr('03_manifesto_pdf_dominio.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
        trs=''.join('<tr>'+''.join('<td>'+escape(str(r[x]))+'</td>' for x in ['category','fiscal','accounting','difference','status'])+'</tr>' for r in rows)
        html=f'<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>DMF Hub · Total do período</title><style>body{{font:14px Arial;max-width:990px;margin:40px auto;color:#1e293b}}td,th{{padding:9px;border-bottom:1px solid #ddd;text-align:right}}td:first-child,th:first-child{{text-align:left}}table{{width:100%;border-collapse:collapse}}</style><h1>Conferência total do período — PDFs do sistema contábil</h1><p>CNPJ {escape(fiscal.cnpj)} · {fiscal.start} a {fiscal.end}</p><strong>ATENÇÃO: sem conciliação mensal; escopo consolidado confirmado pelo operador, não verificado automaticamente.</strong><table><tr><th>Grupo</th><th>Fiscal</th><th>Contábil</th><th>Diferença</th><th>Status</th></tr>{trs}</table><p>Sem lançamento automático. Veja hashes e rastreabilidade no ZIP.</p></html>'
        z.writestr('04_relatorio_total_periodo.html',html.encode())
    resp={'rows':rows,'warnings':warnings,'ignored_count':len(excluded_fiscal),'manifest':manifest,'documentCount':0,
          'records':len(fiscal.entries)+len(contabil.entries),'sourceNames':{'fiscal':fiscal.file,'contabil':contabil.file},
          'when':created,'mode':'dominio_pdf_total','period_label':fiscal.start+' a '+fiscal.end,
          'note':f'Conferência parcial do total do período: somente {len(PRESET)} regras. PDF fiscal não tem detalhamento mensal; contábil está consolidado.'}
    return resp,pack.getvalue()
