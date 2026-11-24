"""DMF v0.8: readers and audits, company-scoped persistent API. No ledger postings."""
from __future__ import annotations
from starlette.concurrency import run_in_threadpool as _rtp
import hashlib, io, json, re, sqlite3, secrets, urllib.request, urllib.error
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Request, HTTPException
from hub_api import _db,_local
from hub_setup import make_tables, company_record, only, parse_plan, validate_cnpj
from hub_imports import _pdf_text, dec, parse_balancete_pdf
router=APIRouter(prefix='/api/v4')
CNPJ=re.compile(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}')
DATE=re.compile(r'\d{2}/\d{2}/\d{4}')
AMOUNT=r'-?[\d. ]+,\d{2}'

def parse_pdf_plan(raw):
    pages=_pdf_text(raw)
    from plano_mv_v301 import e_plano_mv, ler_plano_mv     # v3.0.1: plano do MV (SOULMV)
    if pages and e_plano_mv(pages):return ler_plano_mv(pages,raw)
    if not pages or 'PLANO DE CONTAS' not in '\n'.join(pages).upper():raise ValueError('Não é um Plano de Contas Domínio reconhecido')
    items=[]
    pattern=re.compile(r'^\s*(?:1\s+)?(?P<code>\d{1,7})\s+(?:(?P<synthetic>S)\s+)?(?P<class>\d+(?:\.\d+){0,7})\s+(?P<description>.+?)\s+(?P<degree>[1-9])\s*$')
    # v3.0.98: nome longo que quebra linha na Domínio: o grau sai grudado no meio do nome ("…HOME6COOP", "ESTOFADOS 6LTDA")
    longa=re.compile(r'^\s*(?P<code>\d{1,7})\s+(?:(?P<synthetic>S)\s+)?(?P<class>\d+(?:\.\d+){1,7})\s+(?P<description>\D.+)$')
    for pn,page in enumerate(pages,1):
        for line in page.splitlines():
            m=pattern.match(line)
            if m:
                d=m.groupdict()
                if int(d['degree'])!=len(d['class'].split('.')):continue
                items.append((d['code'],d['class'],d['description'].strip(), 'S' if d['synthetic'] else 'A',pn))
                continue
            m=longa.match(line)
            if m:
                d=m.groupdict();g=str(len(d['class'].split('.')))
                soltos=[x for x in re.finditer(r'(?<!\d)'+g+r'(?!\d)',d['description']) if not re.search(r'[\d.,/-]',d['description'][max(0,x.start()-1):x.start()]+d['description'][x.end():x.end()+1])]
                if len(soltos)==1:
                    x=soltos[0];desc=re.sub(r'\s+',' ',d['description'][:x.start()]+' '+d['description'][x.end():]).strip()
                    a,b=d['description'][:x.start()],d['description'][x.end():]
                    if a and b and not a.endswith(' ') and not b.startswith(' '):desc=re.sub(r'\s+',' ',a+b).strip()   # HOME6COOP → HOMECOOP
                    items.append((d['code'],d['class'],desc,'S' if d['synthetic'] else 'A',pn))
    # do not silently import malformed/ambiguous rows
    if len(items)<50:raise ValueError('Layout PDF incompleto ou não reconhecido; não foi possível confirmar o plano')
    from collections import Counter
    rep=[c for c,n in Counter(r[0] for r in items).items() if n>1]
    if rep:
        raise ValueError('Código reduzido repetido no plano: '+'; '.join(
            f"{c} (página {', '.join(str(r[4]) for r in items if r[0]==c)})" for c in rep[:5])+'. Corrija no sistema contábil e exporte o plano de novo.')
    from hub_setup import normalize_plan
    out=normalize_plan([(a,b,c,'SINTETICA' if t=='S' else 'ANALITICA') for a,b,c,t,p in items],'PDF Domínio validado')
    from imports_correcao_v3016 import plan_cnpj
    cnpj=plan_cnpj(pages)
    aviso='Verifique completude, contas analíticas e versão antes de aprovar.'
    dup=[c for c,n in Counter(r[1] for r in items).items() if n>1]
    if dup:
        aviso+=' Classificação repetida no sistema contábil (mantidas as contas, o Saldovera usa o código reduzido): '+'; '.join(
            f"{c} em " + ' e '.join(f'{r[0]} {r[2]}' for r in items if r[1]==c) for c in dup[:5])+'. Vale corrigir no sistema contábil.'
    return {'rows':out,'metadata':{'count':len(out),'cnpj':cnpj, 'scope':'PLANO DE CONTAS · PDF DOMÍNIO','warning':aviso,
            'classificacoes_repetidas':dup,'hash':hashlib.sha256(raw).hexdigest(),'analytics':sum(x['analytical'] for x in out)}}

def payroll_pdf(raw):
    pages=_pdf_text(raw)
    res=[];totals=[]
    # v3.0.1: milhar com espaço (3 180,40) ou com ponto (3.180,40); o estilo vem do documento inteiro
    from valores_br import padrao, estilo_milhar
    # v3.0.1: código do empregado com 1 dígito (antes exigia 2 e o funcionário sumia da soma)
    pattern=re.compile(r'^\s*(\d{1,9})\s+(.+?)\s+(?:\d{5,14}\s+)?('+padrao(estilo_milhar('\n'.join(pages)))+r')\s*$')
    for pn,p in enumerate(pages,1):
        if 'RELAÇÃO GERAL DOS LÍQUIDOS' not in p.upper():raise ValueError('Relatório de Líquidos não reconhecido')
        c=re.search(r'Competência:\s*(\d{2}/\d{4})',p,re.I)
        if not c:raise ValueError('Competência ausente na folha')
        comp=c.group(1)[3:]+'-'+c.group(1)[:2]
        total=re.search(r'Total da Empresa:\s*('+AMOUNT+r')',p)
        if not total:raise ValueError('Total da empresa não localizado')
        group='empregado';partial=Decimal('0');count=0
        for line in p.splitlines():
            if line.strip()=='Contribuintes':group='contribuinte'
            if line.strip()=='Empregados':group='empregado'
            m=pattern.match(line)
            if not m or line.strip().startswith('Empregados:'):continue
            code,name,value=m.groups()
            if not re.search('[A-Za-zÀ-ÿ]',name):continue
            # Identity number is not part of employee name; value is ALWAYS last token
            name=re.sub(r'\s+\d{5,14}\s*$','',name)
            v=dec(value);partial+=v;count+=1
            res.append({'competence':comp,'code':code,'name':name.strip(),'amount':str(v),'type':group,'page':pn})
        expected=dec(total.group(1))
        if count<1 or partial!=expected:raise ValueError(f'Folha {comp}: soma dos líquidos ({partial}) difere do total impresso ({expected}); arquivo bloqueado')
        totals.append({'competence':comp,'amount':str(expected),'count':count})
    cnpj=CNPJ.search('\n'.join(pages))
    return {'kind':'payroll','metadata':{'cnpj':cnpj.group() if cnpj else '', 'periods':[x['competence'] for x in totals], 'totals':totals,'count':len(res)},'rows':res}

def audit_accounts(rows, prior=None):
    alerts=[]; prior=prior or {}
    for x in rows:
        cls=str(x.get('class_code') or x.get('classification') or x.get('classificacao') or '')
        code=str(x.get('code') or x.get('codigo') or '')
        name=str(x.get('description') or x.get('descricao') or '')
        raw=str(x.get('current') or x.get('balance') or x.get('saldo_atual') or '')
        if not code or not cls or not raw:continue
        if str(x.get('analitica') or '').upper()=='NAO':continue
        signed=re.search(r'('+AMOUNT+r')\s*([DC])',raw,re.I)
        if signed:
            val=dec(signed.group(1))*(1 if signed.group(2).upper()=='D' else -1)
        else:
            try: val=dec(raw)
            except ValueError: continue
        top=cls.split('.')[0]
        contra=str(x.get('redutora') or '').upper()=='SIM' or bool(re.search(r'\(-\)|deprecia|preju[ií]zo|devolu[cç]|dedu[cç]',name,re.I))
        if ((top in ('1','4') and val<0) or (top in ('2','3') and val>0)) and not contra:
            alerts.append({'code':code,'description':name,'severity':'REVISAR','rule':'NATUREZA_INVERTIDA','details':f'Saldo {raw}; analisar natureza e exceções antes de qualquer ajuste'})
        if code in prior:
            previous=Decimal(str(prior[code]));
            if previous!=0 and abs(val-previous)/abs(previous)>Decimal('0.30'):
                alerts.append({'code':code,'description':name,'severity':'ATENÇÃO','rule':'VARIACAO_30','details':'Mudança superior a 30% entre saldos de períodos distintos'})
    return alerts

def ensure_plan(company_id):
    with _db() as db:
        make_tables(db);company_record(db,company_id)
        v=db.execute('SELECT id,count FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1',(company_id,)).fetchone()
        if not v:raise HTTPException(409,'Importe e aprove um Plano de Contas antes de utilizar este módulo')
        return {'version_id':v[0],'count':v[1]}

@router.get('/cnpj/{digits}')
def cnpj_lookup(digits:str,req:Request):
    _local(req,False)
    try:clean=validate_cnpj(digits)
    except ValueError as ex:raise HTTPException(422,str(ex))
    url=f'https://brasilapi.com.br/api/cnpj/v1/{clean}'
    request=urllib.request.Request(url,headers={'User-Agent':'DMF-Hub/0.8','Accept':'application/json'})
    try:
        with urllib.request.urlopen(request,timeout=6) as response:obj=json.load(response)
    except (urllib.error.URLError,TimeoutError,OSError,ValueError) as ex:
        raise HTTPException(503,'Consulta pública indisponível; preencha os dados manualmente') from ex
    return {'cnpj':clean,'razao_social':obj.get('razao_social',''),'nome_fantasia':obj.get('nome_fantasia',''),'municipio':obj.get('municipio',''),'uf':obj.get('uf',''),'situacao_cadastral':obj.get('descricao_situacao_cadastral',''),'source':'BrasilAPI'}

@router.get('/company/{company_id}/access')
def access(company_id:str,req:Request):
    _local(req,False);return {'company_id':company_id,'ready':True,'plan':ensure_plan(only(company_id))}

@router.post('/company/{company_id}/payroll/inspect')
async def payroll_inspect(company_id:str,req:Request):
    _local(req);id=only(company_id);ensure_plan(id)
    form=await req.form(max_files=1,max_fields=3)
    try:
        up=form.get('file')
        if not up or not up.filename.lower().endswith('.pdf'):raise HTTPException(422,'Selecione Relatório de Líquidos em PDF')
        raw=await up.read(15*1024*1024+1)
        if len(raw)>15*1024*1024:raise HTTPException(413,'Arquivo acima de 15 MB')
        try:res=payroll_pdf(raw)
        except ValueError as ex:raise HTTPException(422,str(ex))
        with _db() as db:
            company_cnpj=company_record(db,id)[0]
        if re.sub(r'\D','',res['metadata']['cnpj'])!=company_cnpj:raise HTTPException(409,'CNPJ da folha diferente da empresa ativa')
        return res
    finally:await form.close()

@router.post('/company/{company_id}/audit/inspect')
async def audit_inspect(company_id:str,req:Request):
    _local(req);id=only(company_id);ensure_plan(id)
    from hub_imports import process,MAX_BYTES
    form=await req.form(max_files=1,max_fields=3)
    try:
        f=form.get('file')
        if not f:raise HTTPException(422,'Arquivo não enviado')
        raw=await f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise HTTPException(413,'Arquivo muito grande')
        try:r=process(raw,f.filename,'balancete')
        except ValueError as ex:raise HTTPException(422,str(ex))
        with _db() as db:cnpj=company_record(db,id)[0]
        if re.sub(r'\D','',str(r['metadata'].get('cnpj') or ''))!=cnpj:raise HTTPException(409,'CNPJ do balancete difere da empresa')
        return {'metadata':r['metadata'],'rows':r['rows'][:400],'alerts':audit_accounts(r['rows']), 'ratios':ratios_from_complete_balancete(r['rows'])}
    finally:await form.close()

def balancete_dominio_pdf(raw, plan_rows):
    from radar_v1 import balance_pdf
    return balance_pdf(raw,plan_rows)

@router.post('/company/{company_id}/audit/pdf')
async def audit_pdf(company_id:str,req:Request):
    _local(req);id=only(company_id);plan=ensure_plan(id)
    form=await req.form(max_files=1,max_fields=2)
    try:
        up=form.get('file')
        if not up or not up.filename.lower().endswith('.pdf'):raise HTTPException(422,'Envie o balancete PDF')
        raw=await up.read(15*1024*1024+1)
        if len(raw)>15*1024*1024:raise HTTPException(413,'Arquivo acima de 15 MB')
        with _db() as db:
            cnpj=company_record(db,id)[0]
            accounts=db.execute('SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?',(id,plan['version_id'])).fetchall()
        data=balancete_dominio_pdf(raw,[dict(zip(('code','class_code','description','analytical'),r)) for r in accounts])
        if re.sub(r'\D','',str(data['metadata']['cnpj']))!=cnpj:raise HTTPException(409,'CNPJ diferente do cadastro')
        data['alerts']=audit_accounts(data['rows'])
        data['ratios']=ratios_from_complete_balancete(data['rows'],data['metadata']['complete'])
        return data
    finally:await form.close()

@router.get('/companies')
def list_companies(req:Request):
    _local(req,False)
    with _db() as db:
        rows=db.execute('SELECT company_id,cnpj,name,created_at FROM companies ORDER BY name').fetchall()
    from acesso_v301 import permitidas      # v3.0.1: membro vê só as empresas liberadas
    p=permitidas(req);rows=[r for r in rows if p is None or r[0] in p]
    return {'companies':[dict(zip(('id','cnpj','name','created_at'),x)) for x in rows]}

def source_tables(db):
    db.execute('''CREATE TABLE IF NOT EXISTS v08_sources (
       id TEXT PRIMARY KEY, company_id TEXT NOT NULL, kind TEXT NOT NULL,
       sha256 TEXT NOT NULL, filename TEXT NOT NULL, metadata_json TEXT NOT NULL,
       rows_json TEXT NOT NULL, imported_at TEXT NOT NULL,
       UNIQUE(company_id,kind,sha256))''')
    db.execute('''CREATE TABLE IF NOT EXISTS v08_approvals (
       id TEXT PRIMARY KEY, company_id TEXT NOT NULL, bank_upload_id TEXT NOT NULL,
       bank_reference TEXT NOT NULL, finance_source_id TEXT NOT NULL,
       finance_line INTEGER NOT NULL, approved_at TEXT NOT NULL,
       evidence TEXT NOT NULL, UNIQUE(company_id,bank_upload_id,bank_reference))''')
    db.commit()

@router.post('/company/{company_id}/sources/{kind}')
async def sources_save(company_id:str,kind:str,req:Request):
    _local(req);id=only(company_id);ensure_plan(id)
    if kind not in ('payroll','finance','support'):raise HTTPException(422,'Tipo de fonte não habilitado')
    form=await req.form(max_files=1,max_fields=10)   # v3.0.90: + aceitar_cnpj_grupo; v3.0.100: + confirmar_divergencia
    try:
        file=form.get('file')
        if not file:raise HTTPException(422,'Arquivo não enviado')
        raw=await file.read(15*1024*1024+1)
        if len(raw)>15*1024*1024:raise HTTPException(413,'Arquivo ultrapassa 15 MB')
        if kind=='payroll':
            try:result=payroll_pdf(raw)
            except ValueError as e:raise HTTPException(422,str(e))
        else:
            from hub_imports import process
            try:result=await _rtp(process,raw,file.filename,kind)
            except ValueError as e:raise HTTPException(422,str(e))
        # v3.0.20: relatório com várias contas → grava UMA parte (conta e mês), já provada pelo leitor
        parte=str(form.get('parte') or '')
        if kind=='finance' and result.get('metadata',{}).get('multi_contas'):
            if not parte:raise HTTPException(409,'Este relatório traz várias contas: importe por Conciliação › "Importar arquivos do mês" (ou solte o arquivo na tela) e escolha a conta de cada uma')
            escolhida=(result.get('partes') or {}).get(parte)
            if not escolhida:raise HTTPException(404,'Conta/mês não encontrado neste relatório')
            resumo_p=next((p for p in result['metadata'].get('partes') or [] if p['parte']==parte),{})
            if not resumo_p.get('conferido'):
                raise HTTPException(422,{'mensagem':'O saldo desta conta não fecha no relatório; nada foi gravado.','avisos':resumo_p.get('avisos',[])[:5]})
            if not str(form.get('bank_id') or ''):raise HTTPException(409,'Escolha a conta bancária desta parte do relatório')
            result=escolhida
        elif parte:raise HTTPException(422,'Este arquivo não é dividido em partes')
        # Gerente MAX: vincule explicitamente o relatório à conta antes de salvar.
        # O cabeçalho do PDF pode trazer apenas o prefixo, nunca suponha o dígito.
        selected_bank_id=str(form.get('bank_id') or '')
        preencher_conta=''
        if kind=='finance' and result.get('metadata',{}).get('source')=='GERENTE_MAX':
            if not selected_bank_id or str(form.get('confirm_bank_link') or '')!='true':
                raise HTTPException(409,'Escolha uma conta bancária e confirme o vínculo do relatório Gerente MAX após revisar o cabeçalho')
            from bank_adapters import digits
            with _db() as db:
                make_tables(db)
                current_bank=db.execute('SELECT name,compe,branch,account_number FROM bank_accounts WHERE company_id=? AND id=?',(id,selected_bank_id)).fetchone()
            if not current_bank:raise HTTPException(404,'Conta bancária não cadastrada nesta empresa')
            from bank_adapters import name_key
            meta_g=result['metadata']
            # v3.0.100: conta/banco/agência que não conferem (ou capa sem conta) viram confirmação do operador, não recusa.
            # O que continua bloqueando: o relatório não fechar linha a linha e no saldo final (leitor).
            confirma=str(form.get('confirmar_divergencia') or '')=='true'
            divergencias=[]
            def diverge(msg):
                if not confirma:raise HTTPException(409,'CONFIRMAR: '+msg+' Se você conferiu que o relatório é desta conta, confirme para importar mesmo assim.')
                divergencias.append(msg)
            # zeros à esquerda não contam (Itaú imprime 0099786-9 no extrato e 99786-9 no Gerente MAX)
            reported=digits(meta_g.get('account_printed')).lstrip('0')
            # v1.9.5: conta curta com dígito impresso (Bradesco "45-0") também é identificação completa
            completo=bool(re.search(r'-\s*[\dXx]\s*$',str(meta_g.get('account_printed') or ''))) and len(reported)>=2
            if not current_bank[3]:
                # v3.0.111: conta cadastrada SEM número (ex.: "Banco do Brasil · sem número" da Grãos da Terra Transportes) e
                # relatório com a conta completa impressa ("C.C. 457-X"): o operador confirma e a conta passa a ter esse número.
                rel=str(meta_g.get('account_printed') or '').strip()
                if not completo or meta_g.get('conta_nao_identificada'):
                    # v3.0.113: sem conta completa no relatório também não trava: o operador confirma (o cadastro fica sem número)
                    diverge(f'A conta "{current_bank[0]}" está cadastrada sem número e o relatório não traz a conta completa ({rel or "sem conta"}).')
                    rel=''
                else:
                  diverge(f'A conta "{current_bank[0]}" está cadastrada sem número e o relatório é da conta {rel}. '
                          f'Ao confirmar, o relatório é importado e {rel} passa a ser o número desta conta no cadastro.')
                preencher_conta=rel
            saved=digits(current_bank[3] or preencher_conta).lstrip('0')
            if meta_g.get('conta_nao_identificada'):
                diverge(f'A capa do relatório não traz a conta bancária de forma reconhecível ("{meta_g.get("linha_conta_capa") or "sem linha da conta"}").')
            elif saved and ((len(reported)<5 and not completo) or not saved.startswith(reported) or (completo and saved!=reported)):
                diverge(f'A conta impressa no relatório ({meta_g.get("account_printed")}) não corresponde à conta selecionada ({current_bank[3]}).')
            candidate=str(meta_g.get('account_candidate_from_movements') or '')
            if candidate and saved!=digits(candidate).lstrip('0'):
                diverge('Número completo citado nas movimentações não corresponde à conta selecionada.')
            # "BANCO BTG" x "BTG PACTUAL": compara sem a palavra BANCO
            banco_rel=name_key(re.sub(r'(?i)\bBANCO\b','',str(meta_g.get('bank_printed') or '')))
            if banco_rel and banco_rel not in name_key(current_bank[0]):
                diverge(f'O relatório é do banco {meta_g.get("bank_printed")} e a conta selecionada é {current_bank[0]}.')
            ag_rel=digits(meta_g.get('branch_printed')).lstrip('0');ag_cad=digits(current_bank[2] or '').lstrip('0')
            if ag_rel and ag_cad and ag_rel!=ag_cad:
                # v1.9.5: o Gerente MAX às vezes imprime a agência sem um dígito ("ITAU 885 51147-0" para 8885);
                # com a conta completa conferida, isso vira aviso em vez de bloqueio.
                if not (len(ag_rel)>=3 and (ag_cad.endswith(ag_rel) or ag_cad.startswith(ag_rel)) and len(reported)>=5 and '-' in str(meta_g.get('account_printed') or '')):
                    diverge(f'Agência do relatório ({meta_g.get("branch_printed")}) diferente da conta selecionada ({current_bank[2]}).')
                result['metadata'].setdefault('warnings',[]).append(f'Agência impressa no relatório ({meta_g.get("branch_printed")}) difere da cadastrada ({current_bank[2]}); a conta confere, provavelmente erro de digitação no cadastro do ERP.')
            result['metadata']['bank_id']=selected_bank_id
            if divergencias:
                try:
                    import usuarios_v210 as _SV;_u=_SV.usuario_da_sessao(req) or {}
                except Exception:_u={}
                result['metadata']['divergencias_confirmadas']=divergencias
                result['metadata']['warnings'].append('Vínculo confirmado pelo operador ('+(_u.get('email') or _u.get('nome') or 'operador')+') apesar de: '+' '.join(divergencias))
            if preencher_conta:     # gravado no cadastro só depois de todas as conferências (abaixo, junto com o relatório)
                result['metadata']['warnings'].append(f'Número da conta {preencher_conta} gravado no cadastro de {current_bank[0]} a partir do relatório, com confirmação do operador.')
            result['metadata']['bank_account_confirmed']=saved
            result['metadata']['warnings'].append('Vínculo bancário confirmado pelo operador a partir do prefixo impresso; conferir dígito no documento bancário original.')
        elif kind=='finance' and selected_bank_id:
            # v1.2.1: CSV/XLSX/PDF genérico não traz a conta impressa; o vínculo vem da conta
            # escolhida e confirmada pelo operador (sem isso o relatório some do confronto).
            if str(form.get('confirm_bank_link') or '')!='true':
                raise HTTPException(409,'Confirme o vínculo do relatório financeiro com a conta bancária selecionada')
            with _db() as db:
                make_tables(db)
                if not db.execute('SELECT 1 FROM bank_accounts WHERE company_id=? AND id=?',(id,selected_bank_id)).fetchone():
                    raise HTTPException(404,'Conta bancária não cadastrada nesta empresa')
            result.setdefault('metadata',{})['bank_id']=selected_bank_id
            result['metadata'].setdefault('warnings',[]).append('Vínculo com a conta bancária informado e confirmado pelo operador (o arquivo não traz a conta).')
            # v3.0.68: relatório sem banco que paga por várias contas (ex.: contas a pagar): o operador escolhe quais
            outras=[x for x in str(form.get('bank_ids') or '').split(',') if x and x!=selected_bank_id]
            if outras:
                if result['metadata'].get('source')=='GERENTE_MAX':raise HTTPException(409,'O Gerente MAX vale só para a conta impressa nele')
                with _db() as db:
                    validas={i for (i,) in db.execute('SELECT id FROM bank_accounts WHERE company_id=?',(id,))}
                if not set(outras)<=validas:raise HTTPException(404,'Conta bancária não cadastrada nesta empresa')
                result['metadata']['bank_ids']=[selected_bank_id]+list(dict.fromkeys(outras))
                result['metadata']['warnings'].append(f'Relatório usado em {len(result["metadata"]["bank_ids"])} contas (escolhido pelo operador): cada lançamento fica na conta cujo extrato o tiver.')
        with _db() as db:
            source_tables(db);cnpj=company_record(db,id)[0]
            found=re.sub(r'\D','',str(result['metadata'].get('cnpj') or ''))
            if found and found!=cnpj:
                # v1.9.5: o Gerente MAX de uma empresa com filiais imprime o CNPJ da matriz em todos os relatórios;
                # mesma raiz (8 primeiros dígitos) + conta da filial conferida acima = relatório da filial.
                filial=kind=='finance' and found[:8]==cnpj[:8] and result['metadata'].get('bank_account_confirmed')
                # v3.0.90: empresa do mesmo grupo com OUTRA raiz (ex.: financeiro da Feira Grãos com cabeçalho da Grãos da
                # Terra): vale se o CNPJ já foi aceito nesta empresa ou se o operador confirma agora, na prévia. Só para o
                # financeiro ligado a uma conta bancária desta empresa.
                import grupo_cnpj_v3090 as _GC
                import titular_v3095 as _TIT
                outra=_TIT.outra_empresa(db,id,result['metadata'])
                if outra and not (kind=='finance' and result['metadata'].get('bank_id') and str(form.get('confirmar_divergencia') or '')=='true'):
                    # v3.0.95: CNPJ de outra empresa cadastrada: quase certo que é a empresa errada na tela.
                    # v3.0.100: com a conta bancária desta empresa escolhida, o operador pode confirmar (ex.: Gerente MAX que imprime o CNPJ do grupo)
                    raise HTTPException(409,f'CONFIRMAR: Este relatório foi emitido com o CNPJ de {outra} ({_GC.fmt(found)}), outra empresa cadastrada no Saldovera. '
                                        'Se ele é mesmo desta conta (o sistema financeiro imprime o CNPJ do grupo), confirme para importar mesmo assim; senão, abra essa empresa e importe lá.')
                if outra:
                    result['metadata'].setdefault('warnings',[]).append(f'CNPJ impresso é de {outra} ({_GC.fmt(found)}); importado nesta empresa por confirmação do operador.')
                grupo=None
                if not filial and kind=='finance' and result['metadata'].get('bank_id'):
                    grupo=_GC.aceitos(db,id).get(found)
                    if not grupo and re.sub(r'\D','',str(form.get('aceitar_cnpj_grupo') or ''))==found:
                        try:
                            import usuarios_v210 as _SV;u=_SV.usuario_da_sessao(req) or {}
                        except Exception:u={}
                        grupo=_GC.aceitar(db,id,found,result['metadata'].get('company_detected') or '',u.get('email') or u.get('nome') or 'operador')
                if outra and not grupo:grupo={'nome':outra,'aceito_por':'operador (confirmação na importação)','aceito_em':datetime.now(timezone.utc).isoformat()}
                if not (filial or grupo):
                    raise HTTPException(409,f'CNPJ do arquivo ({_GC.fmt(found)}) difere do cadastro. Se for empresa do mesmo grupo, importe pelo botão '
                                        '"Importar financeiro" da conta e confirme na prévia.' if kind=='finance' else 'CNPJ do arquivo difere do cadastro')
                result['metadata'].setdefault('warnings',[]).append(
                    f'Relatório emitido com o CNPJ {result["metadata"].get("cnpj")} (mesmo grupo); aceito porque a conta bancária é desta empresa.' if filial else
                    f'Relatório emitido com o CNPJ {_GC.fmt(found)} {grupo.get("nome") or ""} (empresa do mesmo grupo, aceita por {grupo.get("aceito_por") or "operador"}'
                    f' em {str(grupo.get("aceito_em"))[:10]}).')
                result['metadata']['cnpj_impresso']=result['metadata'].get('cnpj');result['metadata']['cnpj']=cnpj
            if not found and str(form.get('confirm_company'))!='true':raise HTTPException(409,'Confirme que o documento sem CNPJ pertence à empresa selecionada')
            digest=hashlib.sha256(raw).hexdigest();uid=secrets.token_urlsafe(15)
            # v3.0.20: cada parte (conta e mês) de um relatório de várias contas é uma fonte: chave "<sha>#<parte>";
            # o original continua guardado uma vez só, em <sha>.bin
            chave=digest+'#'+parte if parte else digest
            known=db.execute('SELECT id FROM v08_sources WHERE company_id=? AND kind=? AND sha256=?',(id,kind,chave)).fetchone()
            if parte:
                import sistema_controle_v320 as _SC
                _SC.guardar(db,id,result['metadata']['chave_secao'],str(form.get('bank_id')))
            if known and kind=='finance' and len(result['metadata'].get('bank_ids') or [])>1:
                # v3.0.68: o mesmo relatório importado de novo para várias contas: atualiza as contas do já salvo
                km=json.loads(db.execute('SELECT metadata_json FROM v08_sources WHERE id=?',(known[0],)).fetchone()[0] or '{}')
                km['bank_ids']=list(dict.fromkeys((km.get('bank_ids') or [km.get('bank_id')])+result['metadata']['bank_ids']))
                km['bank_ids']=[x for x in km['bank_ids'] if x]
                km['warnings']=[w for w in km.get('warnings') or [] if not w.startswith('Relatório usado em ')]+[w for w in result['metadata']['warnings'] if w.startswith('Relatório usado em ')]
                db.execute('UPDATE v08_sources SET metadata_json=? WHERE id=?',(json.dumps(km,ensure_ascii=False),known[0]))
            if preencher_conta:
                db.execute("UPDATE bank_accounts SET account_number=? WHERE company_id=? AND id=? AND COALESCE(account_number,'')=''",(preencher_conta,id,selected_bank_id))
            if known:return {'saved':True,'duplicate':True,'source_id':known[0],'metadata':result['metadata']}
            from hub_api import STORE
            import os
            folder=STORE/'sources'/id;folder.mkdir(parents=True,exist_ok=True)
            dst=folder/(digest+'.bin')
            if not dst.exists():
                tmp=folder/('.'+secrets.token_hex(8)+'.tmp')
                with tmp.open('xb') as f:f.write(raw)
                os.replace(tmp,dst)
            db.execute('INSERT INTO v08_sources VALUES (?,?,?,?,?,?,?,?)',
                       (uid,id,kind,chave,file.filename[:170],json.dumps(result['metadata'],ensure_ascii=False),
                        json.dumps(result['rows'],ensure_ascii=False,default=str),datetime.now(timezone.utc).isoformat()))
        return {'saved':True,'source_id':uid,'metadata':result['metadata'],'rows':result['rows'][:80]}
    finally:await form.close()

@router.get('/company/{company_id}/reconciliation/preview')
def recon_preview(company_id:str,req:Request):
    _local(req,False);id=only(company_id);ensure_plan(id)
    from hub_imports import dec
    from reconciliation_v08 import suggest
    with _db() as db:
        source_tables(db)
        fsrc=db.execute('SELECT id,rows_json FROM v08_sources WHERE company_id=? AND kind="finance"',(id,)).fetchall()
        bsrc=db.execute('''SELECT u.id,e.rows_json,u.metadata_json FROM uploads u
            JOIN extractions e ON e.upload_id=u.id AND e.company_id=u.company_id
            WHERE u.company_id=? AND u.kind='bank' ORDER BY u.imported_at DESC''',(id,)).fetchall()
    finance=[]
    for srcid,j in fsrc:
        for row in json.loads(j):
            finance.append({'company_id':id,'id':f'{srcid}:{row.get("linha",0)}',
             'payment_date':row['data'],'amount':str(dec(row['valor'])),'document_ref':str(row.get('documento',''))})
    bank=[];estornos=[]
    for upload_id,j,m in bsrc:
        meta=json.loads(m);bank_id=meta.get('bank_id')
        if not bank_id:continue
        for row in json.loads(j):
            item={'company_id':id,'id':upload_id+':'+row.get('referencia',''),'upload_id':upload_id,
                  'account_id':bank_id,'date':row['data'],'amount':str(dec(row['valor'])),
                  'description':row.get('descricao',''),'document_ref':row.get('documento','')}
            if row.get('estorno')=='SIM':estornos.append(item)
            else:bank.append(item)
    suggestions=suggest(bank,finance)
    return {'company_id':id,'bank_rows':len(bank),'reversal_rows':len(estornos),'financial_rows':len(finance),
            'suggestions':suggestions[:700],
            'warning':'Nenhum candidato é baixa confirmada. Pagamentos parciais, estornos, valores agrupados e identificações ausentes exigem revisão. Dados acima do limite de 700 resultados devem ser filtrados por competência em uma versão futura.'}

@router.post('/company/{company_id}/fiscal/reconcile')
async def fiscal_compare(company_id:str,req:Request):
    _local(req);id=only(company_id);ensure_plan(id)
    from dominio_pdf import parse_dominio_pdf
    from dominio_compare import reconcile_total_period
    form=await req.form(max_files=21,max_fields=26)
    try:
        # v1.9.9: a Domínio não consolida o Resumo por Acumulador — aceita um por filial e soma
        fs=[x for x in form.getlist('fiscal') if getattr(x,'filename','')]
        c=form.get('contabil')
        f=fs[0] if fs else None
        if not fs or not c or not all(x.filename.lower().endswith('.pdf') for x in fs) or not c.filename.lower().endswith('.pdf'):
            raise HTTPException(422,'Selecione Resumo por Acumulador e Comparativo de Movimento em PDF')
        if len(fs)>20:raise HTTPException(422,'No máximo 20 Resumos por Acumulador por conferência')
        if str(form.get('confirmed_scope')).lower()!='true' or str(form.get('confirmed_rules')).lower()!='true':
            raise HTTPException(409,'Confirme regras e equivalência entre escopo fiscal e contábil')
        from engine import ValidationError
        brutos=[await x.read(15*1024*1024+1) for x in fs];raw_c=await c.read(15*1024*1024+1)
        raw_f=brutos[0]
        if max([len(raw_c)]+[len(b) for b in brutos])>15*1024*1024:raise HTTPException(413,'Arquivo acima de 15MB')
        try:
            from dominio_pdf import somar_fiscais
            fp,avisos_soma=somar_fiscais(await _rtp(lambda:[parse_dominio_pdf(b,x.filename,'fiscal') for b,x in zip(brutos,fs)]))
            cp=await _rtp(parse_dominio_pdf,raw_c,c.filename,'contabil')
            with _db() as db:cnpj=company_record(db,id)[0]
            if re.sub(r'\D','',fp.cnpj)[:8]!=cnpj[:8] or re.sub(r'\D','',cp.cnpj)!=cnpj:
                raise HTTPException(409,'CNPJ diferente da empresa selecionada')
            # v1.9.9: empresa 743 usa as regras homologadas; as demais, as regras aprovadas na tela
            from dominio_compare import GRAOS_CNPJ, perfil_da_empresa
            perfil=None
            if re.sub(r'\D','',GRAOS_CNPJ)!=cnpj:
                from fiscal_regras_v199 import regras_vigentes
                with _db() as db:vig=regras_vigentes(db,id)
                if not vig:raise HTTPException(409,'Esta empresa ainda não tem regras aprovadas de acumulador × conta. Monte e aprove as regras na própria tela.')
                perfil=perfil_da_empresa(vig['regras'])
            result,package=reconcile_total_period(fp,cp,confirmed_rules=True,confirmed_scope=True,
                                                   scope_start=str(form.get('start') or fp.start),
                                                   scope_end=str(form.get('end') or fp.end),perfil=perfil)
            result['warnings']=list(result.get('warnings') or [])+avisos_soma
        except (ValueError,ValidationError) as exc:raise HTTPException(422,str(exc)) from exc
        # persistent report evidence by company (no automatic posting)
        from hub_api import STORE
        import os
        digest=hashlib.sha256(b''.join(brutos)+raw_c).hexdigest()
        folder=STORE/'fiscal_evidences'/id;folder.mkdir(parents=True,exist_ok=True)
        output=folder/(digest+'.zip')
        if not output.exists():
            tmp=folder/('.'+secrets.token_hex(8)+'.tmp')
            with tmp.open('xb') as o:o.write(package)
            os.replace(tmp,output)
        from hub_v1 import tables
        record={'company_id':id,'results':result['rows'],'ignored_count':result['ignored_count'],
                'warnings':result['warnings'],'period':result['period_label'],'evidence_id':digest,'limitations':result['note']}
        with _db() as db:
            tables(db)
            version=ensure_plan(id)['version_id']
            db.execute('INSERT OR IGNORE INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)',
                       (secrets.token_urlsafe(16),id,'fiscal',digest,version,'Conferência Fiscal × Contábil',json.dumps(record,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
        return {'company_id':id,'results':result['rows'],'ignored_count':result['ignored_count'],
                'warnings':result['warnings'],'period':result['period_label'],'evidence_id':digest,
                'limitations':result['note']}
    finally:await form.close()

@router.get('/company/{company_id}/fiscal/evidence/{digest}')
def fiscal_evidence(company_id:str,digest:str,req:Request):
    _local(req,False);id=only(company_id);ensure_plan(id)
    if not re.fullmatch(r'[0-9a-f]{64}',digest):raise HTTPException(422,'ID de evidência inválido')
    from hub_api import STORE
    from fastapi.responses import FileResponse
    file=STORE/'fiscal_evidences'/id/(digest+'.zip')
    if not file.is_file():raise HTTPException(404,'Evidência indisponível')
    return FileResponse(file,media_type='application/zip',filename='dmf_evidencias_fiscal.zip')

def company_meta_table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS v08_company_meta (
      company_id TEXT PRIMARY KEY, tax_regime TEXT NOT NULL DEFAULT '',
      dominio_company_code TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL)''')
    db.commit()

@router.post('/company/upsert')
async def company_upsert(req:Request):
    _local(req)
    obj=await req.json();id=only(obj.get('company_id',''))
    try:cnpj=validate_cnpj(obj.get('cnpj',''))
    except ValueError as exc:raise HTTPException(422,str(exc))
    name=str(obj.get('name','')).strip()
    if not 3<=len(name)<=250:raise HTTPException(422,'Razão social obrigatória')
    tax=str(obj.get('tax_regime') or '')
    if tax not in ('Lucro Real','Lucro Presumido','Simples Nacional','Outro / confirmar'):
        raise HTTPException(422,'Regime tributário desconhecido')
    domain=str(obj.get('dominio_company_code') or '').strip()
    if domain and not re.fullmatch(r'\d{1,8}',domain):raise HTTPException(422,'Código contábil inválido')
    from hub_api import _require_company
    with _db() as db:
        _require_company(db,id,cnpj,name)
        company_meta_table(db)
        db.execute('UPDATE companies SET name=? WHERE company_id=?',(name,id))
        db.execute('''INSERT INTO v08_company_meta VALUES (?,?,?,?) ON CONFLICT(company_id)
                 DO UPDATE SET tax_regime=excluded.tax_regime,dominio_company_code=excluded.dominio_company_code,
                 updated_at=excluded.updated_at''',(id,tax,domain,datetime.now(timezone.utc).isoformat()))
    return {'company_id':id,'cnpj':cnpj,'name':name,'tax_regime':tax,
            'dominio_company_code':domain,'saved':True}

def _balance_value(row):
    """Interprets backend signed balance strings. No rounding through float."""
    from hub_imports import dec
    return dec(row.get('saldo_atual') or row.get('current') or '0')


def ratios_from_complete_balancete(rows, complete=True):
    """Only when all three group lines are available from a complete Balancete."""
    if not complete:return {'status':'INCOMPLETO','reason':'PDF parcialmente extraído: índices desabilitados'}
    by_cls={str(r.get('classificacao') or ''):r for r in rows}
    needed=['1.1','1.1.5','2.1','1']
    if not all(k in by_cls for k in needed):
        return {'status':'INCOMPLETO','reason':'Contas sintéticas 1.1, 1.1.5, 2.1 ou 1 ausentes; índices desabilitados'}
    ac,st,pc,at=[_balance_value(by_cls[k]) for k in needed]
    if ac<0 or st<0 or pc>=0 or at<=0:
        return {'status':'INCOMPLETO','reason':'Natureza ou base de balanço irregular; revisão necessária antes dos indicadores'}
    # Patrimonial sign: Passivo é normalmente saldo credor (negativo na representação técnica)
    exigivel=-pc
    if exigivel==0:return {'status':'INCOMPLETO','reason':'Passivo circulante zerado: índice não calculável'}
    return {'status':'CALCULADO','liquidez_corrente':str((ac/exigivel).quantize(Decimal('0.0001'))),
            'liquidez_seca':str(((ac-st)/exigivel).quantize(Decimal('0.0001'))),
            'capital_de_giro':str((ac-exigivel).quantize(Decimal('0.01'))),
            'cobertura':'Consolidado no período; índices não constituem atestado de saúde financeira'}


def mom_alerts(current,previous):
    if current.get('metadata',{}).get('complete') is False or previous.get('metadata',{}).get('complete') is False:
        raise ValueError('MoM requer dois balancetes completos, não extração parcial')
    date_pattern='%d/%m/%Y'
    from datetime import datetime
    try:
        cur_end=datetime.strptime(current['metadata']['end'],date_pattern)
        old_end=datetime.strptime(previous['metadata']['end'],date_pattern)
    except (ValueError,KeyError) as ex:raise ValueError('Faltam datas de encerramento para MoM') from ex
    if (cur_end.year*12+cur_end.month)-(old_end.year*12+old_end.month)!=1:
        raise ValueError('Períodos não consecutivos: MoM não pode comparar intervalos diferentes')
    prv={r.get('codigo'):r for r in previous['rows']}
    out=[]
    for row in current['rows']:
        code=row.get('codigo');prior=prv.get(code)
        if not code or prior is None or row.get('analitica')!='SIM' or prior.get('analitica')!='SIM':continue
        if str(row.get('classificacao'))!=str(prior.get('classificacao')):continue
        curr=_balance_value(row);before=_balance_value(prior)
        if before==0:
            if curr:out.append({'code':code,'description':row.get('descricao'), 'rule':'SALDO_NOVO',
                                 'severity':'ATENÇÃO','details':'Saldo anterior zero; surgiu saldo novo. Variação percentual indefinida.'})
            continue
        percentage=abs(curr-before)/abs(before)*100
        if percentage>Decimal('30'):
            out.append({'code':code,'description':row.get('descricao'),'severity':'ATENÇÃO','rule':'VARIACAO_MOM',
                        'details':'Variação '+str(percentage.quantize(Decimal('0.01')))+'% de '+str(before)+' para '+str(curr)+'. Analisar Razão.'})
    return out

@router.post('/company/{company_id}/audit/mom')
async def audit_compare_mom(company_id:str,req:Request):
    _local(req);id=only(company_id);ensure_plan(id)
    from hub_imports import process,MAX_BYTES
    form=await req.form(max_files=2,max_fields=3)
    try:
        a,b=form.get('current'),form.get('previous')
        if not a or not b:raise HTTPException(422,'Envie os dois balancetes mensais')
        reports=[]
        for f in (a,b):
            raw=await f.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise HTTPException(413,'Arquivo acima de 15 MB')
            if not f.filename.lower().endswith('.xlsx'):
                raise HTTPException(422,'MoM exige dois balancetes completos em XLSX')
            try:reports.append(process(raw,f.filename,'balancete'))
            except ValueError as ex:raise HTTPException(422,str(ex))
        with _db() as db:cnpj=company_record(db,id)[0]
        for report in reports:
            if re.sub(r'\D','',str(report['metadata'].get('cnpj') or ''))!=cnpj:
                raise HTTPException(409,'CNPJ do balancete diferente da empresa ativa')
        try:alerts=mom_alerts(*reports)
        except ValueError as ex:raise HTTPException(422,str(ex))
        return {'company_id':id,'period':reports[0]['metadata']['end'],
                'previous_period':reports[1]['metadata']['end'],'alerts':alerts,'count':len(alerts),
                'note':'MoM usa saldos finais de dois encerramentos mensais consecutivos, nunca saldo anterior do exercício'}
    finally:await form.close()


@router.post('/company/{company_id}/source-identify')
async def identify_source(company_id:str,req:Request):
    """Non-persistent PDF header sniff to prevent bank/finance mismatches."""
    _local(req);id=only(company_id);ensure_plan(id)
    from hub_imports import identify_document, MAX_BYTES
    form=await req.form(max_files=1,max_fields=2)
    try:
        up=form.get('file')
        if not up:raise HTTPException(422,'Selecione um arquivo')
        raw=await up.read(150*1024*1024+1)          # só as 2 primeiras páginas são lidas; notas do ano chegam a 55 MB
        if len(raw)>150*1024*1024:raise HTTPException(413,'Arquivo acima de 150 MB')
        try:
            from starlette.concurrency import run_in_threadpool
            r=await run_in_threadpool(identify_document,raw,up.filename)
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        return r
    finally:await form.close()


def comparative_movement(parsed,plan_accounts):
    """Analisa todos os meses disponíveis. É *movimento mensal*, nunca saldo de encerramento."""
    from engine import periods_between
    from decimal import Decimal
    from collections import defaultdict
    periods=periods_between(parsed.start,parsed.end)
    plans={str(x['code']):x for x in plan_accounts}
    values=defaultdict(dict)
    for row in parsed.entries:
        code=str(row['codigo']);period=row['competencia']
        if code not in plans:continue
        info=plans[code]
        if not info['analytical']:continue  # no double-count synthetic
        value=Decimal(str(row['valor']))*(Decimal('-1') if row.get('natureza')=='C' else Decimal('1'))
        values[code][period]=value
    if not values:raise ValueError('Nenhuma conta analítica do comparativo corresponde ao plano cadastrado')
    months=[]
    for per in periods:
        available={code:m[per] for code,m in values.items() if per in m}
        # groups are arithmetic movement by accounting class, not ledger balance
        debits=sum((v for code,v in available.items() if plans[code]['class_code'].startswith('4.')),Decimal(0))
        credits=sum((-v for code,v in available.items() if plans[code]['class_code'].startswith('3.')),Decimal(0))
        months.append({'month':per,'result_account_movements_debit':str(debits),
                       'result_account_movements_credit':str(credits),
                       'account_count':len(available)})
    alerts=[]
    for code,byperiod in values.items():
        for before,after in zip(periods,periods[1:]):
            if before not in byperiod or after not in byperiod:continue
            prev,curr=byperiod[before],byperiod[after]
            if prev*curr<0:
                alerts.append({'code':code,'description':plans[code]['description'],'month':after,'previous':before,'rule':'MUDANCA_SINAL','severity':'REVISAR','change_pct':None,'details':'Movimento mudou de devedor para credor ou vice-versa.'})
            if prev==0:
                if curr!=0:alerts.append({'code':code,'description':plans[code]['description'],'month':after,'previous':before,
                     'rule':'MOVIMENTO_SURGIU','severity':'REVISAR','change_pct':None,
                     'details':'Sem movimentação no mês anterior; movimento identificado no mês atual.'})
                continue
            chg=(abs(curr-prev)/abs(prev)*Decimal(100)).quantize(Decimal('.01'))
            if chg>30:
                alerts.append({'code':code,'description':plans[code]['description'],'month':after,'previous':before,
                  'rule':'VARIACAO_MOVIMENTO_30','severity':'ATENÇÃO','change_pct':str(chg),
                  'details':'Movimento mensal alterou mais de 30%; verificar lançamentos no Razão.'})
    return {'start':parsed.start,'end':parsed.end,'periods':periods,'account_count':len(values),
         'months':months,'accounts':[{'code':code,'description':plans[code]['description'],'classification':plans[code]['class_code'],'values':{k:str(v) for k,v in series.items()}} for code,series in values.items()], 'alerts':alerts,'alert_total':len(alerts),
         'warning':'Comparação de MOVIMENTAÇÃO mensal, não de saldos mensais. Apenas contas analíticas presentes no Comparativo e no plano aprovado; totais da escrituração não são certificados.'}

def gravar_comparativo(id,raw,filename):
    """Lê, confere (CNPJ, plano) e guarda o Comparativo de Movimento do sistema contábil. Usado pela tela e pela pasta de entrada
    (v3.0.157). Só leitura de relatório: nenhum lançamento. ValueError com mensagem clara quando não dá."""
    from dominio_pdf import parse_dominio_pdf
    ensure_plan(id)
    try:parsed=parse_dominio_pdf(raw,filename,'contabil')
    except Exception as ex:raise ValueError('Não consegui ler este Comparativo de Movimento. '+str(ex).rstrip('.')+'.') from ex
    with _db() as db:
        cnpj=company_record(db,id)[0]
        if re.sub(r'\D','',parsed.cnpj)!=cnpj:raise ValueError('CNPJ do Comparativo diferente da empresa selecionada')
        plan=db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1',(id,)).fetchone()
        accounts=[{'code':code,'class_code':cls,'description':desc,'analytical':bool(analytical)}
           for code,cls,desc,analytical in db.execute('SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?',(id,plan[0]))]
    r=comparative_movement(parsed,accounts)
    record={'company_id':id,'scope':parsed.scope,'cnpj':parsed.cnpj,
            'sha256':parsed.hash,'filename':str(filename)[:160],**r}
    # Durable company-scoped analysis; no ledger postings.
    with _db() as db:
        _movement_table(db)
        version=db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1',(id,)).fetchone()[0]
        db.execute('''INSERT INTO v082_movement_results
           (company_id,sha256,plan_version,filename,result_json,created_at)
           VALUES (?,?,?,?,?,?)
           ON CONFLICT(company_id,sha256,plan_version) DO UPDATE SET
           result_json=excluded.result_json,created_at=excluded.created_at''',
           (id,parsed.hash,version,str(filename)[:160],json.dumps(record,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
    from hub_api import STORE
    import os
    folder=STORE/'movement_files'/id
    folder.mkdir(parents=True,exist_ok=True)
    saved=folder/(parsed.hash+'.pdf')
    if not saved.exists():
        tmp=folder/('.'+secrets.token_hex(8)+'.tmp')
        with tmp.open('xb') as h:h.write(raw)
        os.replace(tmp,saved)
    try:   # v3.0.1: a leitura já feita fica guardada: o Radar não relê o PDF (63 páginas = 10–20 s)
        from radar_v2 import guardar_leitura
        guardar_leitura(saved,parsed)
    except Exception:pass
    return record


@router.post('/company/{company_id}/audit/movement')
async def audit_movement(company_id:str,req:Request):
    _local(req);id=only(company_id);ensure_plan(id)
    from hub_imports import MAX_BYTES
    form=await req.form(max_files=1,max_fields=3)
    try:
        f=form.get('file')
        if not f or not f.filename.lower().endswith('.pdf'):
            raise HTTPException(422,'Envie Comparativo de Movimento nativo do sistema contábil em PDF')
        raw=await f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise HTTPException(413,'Arquivo acima de 15 MB')
        from starlette.concurrency import run_in_threadpool      # 60+ páginas levam ~20 s: não trava as outras telas
        try:return await run_in_threadpool(gravar_comparativo,id,raw,f.filename)
        except ValueError as ex:
            raise HTTPException(409 if 'CNPJ' in str(ex) else 422,str(ex)) from ex
    finally:await form.close()


def _movement_table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS v082_movement_results (
        company_id TEXT NOT NULL, sha256 TEXT NOT NULL, plan_version TEXT NOT NULL,
        filename TEXT NOT NULL, result_json TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(company_id,sha256,plan_version))''')
    db.commit()

@router.get('/company/{company_id}/audit/movement/latest')
def latest_movement(company_id:str,req:Request):
    _local(req,False);id=only(company_id);ensure_plan(id)
    with _db() as db:
        company_record(db,id);_movement_table(db)
        plan=db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1',(id,)).fetchone()[0]
        row=db.execute('SELECT result_json,created_at FROM v082_movement_results WHERE company_id=? AND plan_version=? ORDER BY created_at DESC LIMIT 1',(id,plan)).fetchone()
    if not row:return {'has_result':False}
    return {'has_result':True,'saved_at':row[1],**json.loads(row[0])}
