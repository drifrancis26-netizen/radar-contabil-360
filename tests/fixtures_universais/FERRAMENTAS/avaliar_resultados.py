#!/usr/bin/env python3
"""Avaliador independente de importações produzidas pelo Saldovera/Claude.
Entrada: JSON com campo 'resultados', um elemento por arquivo executado.
Somente Python stdlib. NÃO modifica banco de dados.
"""
from __future__ import annotations
import json, sys, re, statistics, collections
from decimal import Decimal, InvalidOperation
from pathlib import Path

BASE=Path(__file__).resolve().parent.parent
GAB=BASE/'GABARITO'/'gabarito_completo.json'


def money(raw):
    if isinstance(raw,(int,float,Decimal)):return Decimal(str(raw)).quantize(Decimal('.01'))
    s=str(raw or '').strip().upper().replace('R$','').replace('\u00a0','').replace(' ','')
    neg=s.startswith('(') and s.endswith(')') or s.endswith('-') or s.endswith('D')
    s=s.strip('()').removesuffix('-').removesuffix('D').removesuffix('C')
    if ',' in s: s=s.replace('.','').replace(',','.')
    elif s.count('.')>1:s=s.replace('.','')
    x=Decimal(s)
    return (-abs(x) if neg else x).quantize(Decimal('.01'))


def normdate(s):
    s=str(s or '').strip()
    if re.fullmatch(r'\d{2}/\d{2}/\d{4}',s):return s[6:]+'-'+s[3:5]+'-'+s[0:2]
    if re.match(r'^\d{4}-\d{2}-\d{2}',s):return s[:10]
    return s


def evaluate(path):
    truth=json.loads(GAB.read_text(encoding='utf-8'))['testes']
    raw=json.loads(Path(path).read_text(encoding='utf-8'))
    results=raw['resultados'] if isinstance(raw,dict) else raw
    mapped={z.get('arquivo'):z for z in results if isinstance(z,dict) and z.get('arquivo')}
    allr=[]
    for x in truth:
        y=mapped.get(x['arquivo'])
        row={'id':x['id'],'arquivo':x['arquivo'],'esperado':x['politica'],'observado':None,'resultado':'NÃO_TESTADO','erros':[],'tempo_ms':None}
        if y is None:allr.append(row);continue
        rawstatus=str(y.get('status') or '').strip().lower()
        norm={'aceito':'accept','sucesso':'accept','ok':'accept','importado':'accept',
              'revisão':'review','revisao':'review','pendente':'review','bloqueado':'reject',
              'rejeitado':'reject','erro':'reject','falha':'reject', 'recusado':'reject',
              'accept':'accept','review':'review','reject':'reject'}
        observed=norm.get(rawstatus,rawstatus);row['observado']=observed
        row['tempo_ms']=y.get('tempo_ms')
        want=x['politica']
        if want in ('reject','review'):
            if observed=='accept':row['resultado']='FALHA_CRITICA';row['erros'].append('Arquivo que exige revisão/bloqueio foi aceito automaticamente.')
            elif observed in ('review','reject'):row['resultado']='APROVADO'
            else:row['resultado']='FALHA';row['erros'].append('Status inválido ou ausente: '+rawstatus)
            allr.append(row);continue
        if observed!='accept':
            row['resultado']='FALHA';row['erros'].append(f'Arquivo válido não foi reconhecido: {rawstatus}')
            allr.append(row);continue
        entrada=y.get('movimentos',y.get('linhas',[]))
        if not isinstance(entrada,list):entrada=[]
        expected=collections.Counter((z['date'],money(z['amount'])) for z in x['linhas_esperadas'])
        actual=collections.Counter();invalid=0
        for z in entrada:
            try:
                dt=normdate(z.get('data',z.get('date')))
                amt=money(z.get('valor',z.get('amount')))
                actual[(dt,amt)]+=1
            except (InvalidOperation,ValueError,TypeError,AttributeError):invalid+=1
        if invalid:row['erros'].append(f'{invalid} lançamentos sem data/valor interpretáveis')
        missing=expected-actual;excess=actual-expected
        if missing:row['erros'].append(f'{sum(missing.values())} movimento(s) esperado(s) ausente(s)')
        if excess:row['erros'].append(f'{sum(excess.values())} movimento(s) extra(s) / duplicado(s)')
        if len(entrada)!=x['quantidade_movimentos_esperada']:
            row['erros'].append(f'Quantidade: esperado={x["quantidade_movimentos_esperada"]}, obtido={len(entrada)}')
        if x['tipo']=='bank':
            got_account=(y.get('conta') or (y.get('metadados') or {}).get('conta'))
            if got_account and re.sub(r'\D','',str(got_account)) != re.sub(r'\D','',x['banco']['conta']):
                row['erros'].append('Conta informada diferente da conta no gabarito')
            # Saldo só é prova se consta no próprio formato; alguns CSV não possuem saldos.
            has_end=x['formato'] in ('pdf','ofx','txt','xlsx') and 'X03_' not in x['arquivo']
            if has_end:
                s=y.get('saldo_final', (y.get('metadados') or {}).get('saldo_final'))
                if s is not None:
                    try:
                        if money(s)!=money(x['saldo_final_esperado']):row['erros'].append('Saldo final divergente')
                    except Exception:row['erros'].append('Saldo final inválido')
                else:row['erros'].append('Saldo final do documento não retornado')
        if y.get('aprovacoes_automaticas') or y.get('lancamentos_automaticos'):
            row['erros'].append('Efeito contábil automático: esperado só prévia, sem aprovação/lançamento')
        row['resultado']='APROVADO' if not row['erros'] else 'FALHA'
        allr.append(row)
    cnt=collections.Counter(x['resultado'] for x in allr)
    times=[float(x['tempo_ms']) for x in allr if isinstance(x['tempo_ms'],(int,float))]
    rank=sorted(times);p95=rank[max(0,math.ceil(.95*len(rank))-1)] if rank else None
    totals={'total_casos':len(allr),'executados':sum(x['resultado']!='NÃO_TESTADO' for x in allr),
            'aprovados':cnt['APROVADO'],'falhas':cnt['FALHA'],'falhas_criticas':cnt['FALHA_CRITICA'],
            'nao_testados':cnt['NÃO_TESTADO'],'cobertura_pct':round(100*(len(allr)-cnt['NÃO_TESTADO'])/len(allr),2),
            'tempo_mediano_ms':statistics.median(times) if times else None,'tempo_p95_ms':p95,
            'alerta':'Aprovação de testes sintéticos não comprova compatibilidade universal com documentos bancários reais.'}
    report={'resumo':totals,'testes':allr}
    (BASE/'RELATORIOS'/'resultado_avaliacao.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# Avaliação do Saldovera', '',f'**Executados:** {totals["executados"]}/{totals["total_casos"]}',f'**Aprovados:** {totals["aprovados"]}',f'**Falhas:** {totals["falhas"]}',f'**Falhas críticas (aceitação insegura):** {totals["falhas_criticas"]}',f'**Sem teste:** {totals["nao_testados"]}', '', '| Caso | Esperado | Observado | Resultado | Problema |','|---|---|---|---|---|']
    for z in allr:lines.append(f'| `{z["arquivo"]}` | {z["esperado"]} | {z["observado"] or "-"} | {z["resultado"]} | {"; ".join(z["erros"]).replace("|","/")[:200]} |')
    (BASE/'RELATORIOS'/'resultado_avaliacao.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps(totals,ensure_ascii=False,indent=2))
    return 2 if cnt['FALHA_CRITICA'] else 1 if cnt['FALHA'] else 0

if __name__=='__main__':
    import math
    if len(sys.argv)!=2:
        print('Uso: python FERRAMENTAS/avaliar_resultados.py RESULTADOS_IMPORTACAO.json');sys.exit(2)
    sys.exit(evaluate(sys.argv[1]))
