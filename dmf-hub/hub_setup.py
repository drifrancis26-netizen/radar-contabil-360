"""Módulo local v0.7: cadastro de bancos, plano de contas com prévia e uploads auditáveis.
Sem conexão SIEG ou lançamentos no sistema contábil. Não publicar na rede.
"""
from __future__ import annotations
from starlette.concurrency import run_in_threadpool as _rtp
import csv, hashlib, io, json, os, re, secrets, sqlite3, unicodedata
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from starlette.datastructures import UploadFile
from hub_api import _db, _local, _require_company, _meta_agrees, STORE, SAFE_ID
from hub_imports import process, csv_rows, xlsx_rows, _pdf_text, MAX_BYTES

router=APIRouter(prefix='/api/v3')
ALLOWED_TYPES={'bank','balancete'}
DATE=lambda:datetime.now(timezone.utc).isoformat()

def make_tables(db):
    db.execute('''CREATE TABLE IF NOT EXISTS bank_accounts (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL, name TEXT NOT NULL,
      compe TEXT NOT NULL, branch TEXT NOT NULL, account_number TEXT NOT NULL,
      dominio_code TEXT NOT NULL DEFAULT '', account_type TEXT NOT NULL DEFAULT 'corrente',
      created_at TEXT NOT NULL,
      UNIQUE(company_id,compe,branch,account_number))''')
    db.execute('''CREATE TABLE IF NOT EXISTS plan_versions (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL, hash TEXT NOT NULL,
      filename TEXT NOT NULL, created_at TEXT NOT NULL, count INTEGER NOT NULL,
      scope TEXT NOT NULL, UNIQUE(company_id,hash))''')
    db.execute('''CREATE TABLE IF NOT EXISTS plan_accounts (
      version_id TEXT NOT NULL, company_id TEXT NOT NULL, code TEXT NOT NULL,
      class_code TEXT NOT NULL, description TEXT NOT NULL, analytical INTEGER NOT NULL,
      PRIMARY KEY(version_id,code))''')
    db.execute('''CREATE TABLE IF NOT EXISTS extractions (
      upload_id TEXT PRIMARY KEY, company_id TEXT NOT NULL,
      rows_json TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS company_accounting_policies (
      company_id TEXT PRIMARY KEY, accounting_policy TEXT NOT NULL,
      confirmed_at TEXT NOT NULL)''')
    db.commit()

def validate_cnpj(cnpj):
    d=re.sub(r'\D','',str(cnpj))
    if len(d)!=14 or len(set(d))==1:raise ValueError('CNPJ inválido')
    for length,weights in ((12,[5,4,3,2,9,8,7,6,5,4,3,2]),(13,[6,5,4,3,2,9,8,7,6,5,4,3,2])):
        k=sum(int(v)*w for v,w in zip(d[:length],weights))%11
        if int(d[length])!=(0 if k<2 else 11-k):raise ValueError('Dígitos verificadores do CNPJ inválidos')
    return d

def only(id):
    if not SAFE_ID.fullmatch(str(id)): raise HTTPException(422,'Empresa inválida')
    return str(id)

def check_plan_company(metadata, registered):
    # Normalize both sides: company records may contain a formatted CNPJ.
    detected=re.sub(r'\D','',str(metadata.get('cnpj') or ''))
    expected=re.sub(r'\D','',str(registered or ''))
    if detected and detected != expected:
        raise HTTPException(409, f'CNPJ do Plano de Contas não corresponde à empresa. No arquivo: {metadata.get("cnpj")}. No cadastro: {registered}. Nada foi importado.')

def company_record(db,company_id):
    rec=db.execute('SELECT cnpj,name FROM companies WHERE company_id=?',(company_id,)).fetchone()
    if not rec:raise HTTPException(404,'Empresa ainda não registrada no servidor local')
    return rec

def accounting_policy(db, company_id):
    rec=db.execute('SELECT accounting_policy FROM company_accounting_policies WHERE company_id=?',(company_id,)).fetchone()
    return rec[0] if rec else 'not_configured'

@router.post('/company/{company_id}/accounting-policy')
async def save_accounting_policy(company_id:str,req:Request):
    _local(req); id=only(company_id)
    obj=await req.json()
    policy=obj.get('accounting_policy')
    if policy not in ('centralized_in_matrix','separate'):
        raise HTTPException(422,'Escolha um regime de consolidação válido')
    if obj.get('confirmed') is not True:
        raise HTTPException(422,'Confirme a política de consolidação da empresa')
    with _db() as db:
        make_tables(db);company_record(db,id)
        db.execute('''INSERT INTO company_accounting_policies (company_id,accounting_policy,confirmed_at)
            VALUES (?,?,?) ON CONFLICT(company_id) DO UPDATE SET
            accounting_policy=excluded.accounting_policy, confirmed_at=excluded.confirmed_at''',(id,policy,DATE()))
    return {'company_id':id,'accounting_policy':policy,'saved':True,
            'fiscal_scope':'A origem fiscal segue por estabelecimento; somente compare documentos com escopo equivalente.'}

def stripped(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(s).lower()) if not unicodedata.combining(c)).strip()

def cells_header(row):
    names=[stripped(x) for x in row]
    def col(keys): return next((i for i,x in enumerate(names) if x in keys),-1)
    return [col(['codigo','codigo reduzido','reduzido']),col(['classificacao','classificacao contabil','classificacao completa','codigo contabil']),col(['descricao','nome da conta','conta','descricao da conta']),col(['tipo','natureza','analitica/sintetica','categoria','tipo de conta'])]

def normalize_plan(records, src):
    out=[]; codes=set(); classes=set()
    for row in records:
        code=str(row[0]).strip(); classification=str(row[1]).strip(); desc=str(row[2]).strip()
        if not code or not classification or not desc:continue
        if not re.fullmatch(r'\d{1,12}',code) or not re.fullmatch(r'\d+(?:\.\d+)*',classification):
            raise ValueError(f'Código reduzido ou classificação não reconhecidos: {code!r}, {classification!r}')
        if code in codes:raise ValueError(f'Código reduzido duplicado no plano: {code}')
        # v1.9.4: a Domínio aceita duas contas analíticas com a mesma classificação (ex.: SC AGRO 489 e
        # 1657 em 2.1.4.01.021). O Saldovera trabalha pelo código reduzido, então isso só é bloqueado se
        # a classificação repetida tiver subcontas (aí não se sabe de quem são as filhas). Ver abaixo.
        if len(desc)>280:raise ValueError('Descrição fora do limite permitido')
        codes.add(code);classes.add(classification)
        t=stripped(row[3] if len(row)>3 else '')
        declared = None if not t else (False if 'sintet' in t else True if 'analit' in t else None)
        out.append({'code':code,'class_code':classification,'description':desc,'declared_analytic':declared})
    if not out:raise ValueError('Nenhuma linha válida de Plano de Contas encontrada')
    cls=set(x['class_code'] for x in out)
    from collections import Counter
    rep=Counter(x['class_code'] for x in out)
    from hierarquia import com_filhas
    pais=com_filhas(cls)
    for x in out:
        has_children=x['class_code'] in pais
        if rep[x['class_code']]>1 and has_children:
            raise ValueError(f"Classificação {x['class_code']} repetida em contas que têm subcontas: "
                             + ', '.join(f"{y['code']} {y['description']}" for y in out if y['class_code']==x['class_code'])
                             + '. Corrija no sistema contábil e exporte o plano de novo.')
        if x['declared_analytic'] is True and has_children:raise ValueError('Conta declarada analítica contém subcontas: '+x['code'])
        x['analytical']=(not has_children) if x['declared_analytic'] is None else x['declared_analytic']
        x.pop('declared_analytic')
    return out

def parse_plan(raw:bytes,filename:str):
    if len(raw)>MAX_BYTES:raise ValueError('Plano de contas acima de 15 MB')
    ext=Path(filename).suffix.lower()
    if ext=='.pdf':
        from hub_v08 import parse_pdf_plan
        return parse_pdf_plan(raw)
        pages=_pdf_text(raw)
        if len(pages)>200:raise ValueError('PDF do plano acima de 200 páginas')
        text='\n'.join(pages)
        if 'PLANO DE CONTAS' not in stripped(text).upper():
            raise ValueError('PDF não identificado como Plano de Contas: envie o relatório nativo do sistema contábil')
        matched=[]
        # Layout conservador: codigo + classificacao + descricao; evita inferir códigos em páginas não estruturadas.
        rx=re.compile(r'^\s*(\d{1,12})\s+(\d+(?:\.\d+){1,12})\s+(.{3,180}?)(?:\s+(ANAL[IÍ]TICA|SINT[EÉ]TICA))?\s*$',re.I)
        for page in pages:
            for line in page.splitlines():
                m=rx.match(line)
                if m:matched.append((m.group(1),m.group(2),m.group(3).strip(),m.group(4) or ''))
        if len(matched)<3:
            raise ValueError('Layout PDF não homologado para importação automática. Solicite o relatório Plano de Contas em Excel/CSV ou envie o PDF para adequação supervisionada.')
        data=normalize_plan(matched,'PDF')
        cnpj=re.search(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}',text)
        warning='PDF interpretado por padrão textual: confirme a prévia e a classificação de TODAS as contas antes de aprovar.'
        scope='PLANO DE CONTAS · PDF A VALIDAR'
    elif ext in ('.xlsx','.csv'):
        rows=xlsx_rows(raw) if ext=='.xlsx' else csv_rows(raw)
        ix=None; columns=None
        for i,row in enumerate(rows[:60]):
            c=cells_header(row)
            if all(x>=0 for x in c[:3]): ix=i;columns=c;break
        if ix is None:raise ValueError('Cabeçalho do plano não reconhecido: Código, Classificação, Descrição')
        rawrecords=[]
        for row in rows[ix+1:]:
            if not any(str(x).strip() for x in row):continue
            vals=[str(row[pos]).strip() if 0<=pos<len(row) else '' for pos in columns]
            if not vals[0].isdigit():continue
            rawrecords.append(vals)
        data=normalize_plan(rawrecords,'Excel/CSV')
        cnpj=None;warning='Confirme se a exportação está completa. Contas sem filhos são candidatas a analíticas, mas exigem validação.'
        scope='PLANO DE CONTAS · ESTRUTURADO'
    else:raise ValueError('Plano de contas deve ser PDF nativo, CSV ou XLSX')
    return {'rows':data,'metadata':{'count':len(data),'cnpj':cnpj.group(0) if cnpj else '',
                                   'scope':scope,'warning':warning,'hash':hashlib.sha256(raw).hexdigest(),
                                   'analytics':sum(x['analytical'] for x in data)}}

async def multipart(req):
    form=await req.form(max_files=1,max_fields=14)
    up=form.get('file')
    if not isinstance(up,UploadFile) or not up.filename:
        await form.close();raise HTTPException(422,'Escolha um arquivo')
    data=await up.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        await form.close();raise HTTPException(413,'Arquivo acima de 15 MB')
    return form,up,data

@router.post('/company')
async def register(req:Request):
    _local(req)
    obj=await req.json();id=only(obj.get('company_id',''))
    try:digits=validate_cnpj(obj.get('cnpj',''))
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    name=str(obj.get('name','')).strip()
    if len(name)<3 or len(name)>250:raise HTTPException(422,'Razão social obrigatória')
    with _db() as db:
        make_tables(db);_require_company(db,id,digits,name)
    return {'company_id':id,'cnpj':digits,'name':name,'registered':True}

@router.get('/company/{company_id}')
async def info(company_id:str,req:Request):
    _local(req,False);id=only(company_id)
    with _db() as db:
        make_tables(db);cnpj,name=company_record(db,id)
        banks=db.execute('SELECT id,name,compe,branch,account_number,dominio_code,account_type FROM bank_accounts WHERE company_id=? ORDER BY name,account_number',(id,)).fetchall()
        v=db.execute('SELECT id,filename,count,created_at,scope FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1',(id,)).fetchone()
        docs=db.execute('SELECT kind,filename,imported_at,metadata_json FROM uploads WHERE company_id=? ORDER BY imported_at DESC LIMIT 100',(id,)).fetchall()
        policy=accounting_policy(db,id)
    return {'accounting_policy':policy,'company':{'company_id':id,'cnpj':cnpj,'name':name},'banks':[dict(zip(('id','name','compe','branch','account_number','dominio_code','account_type'),r)) for r in banks],
            'plan':None if not v else dict(zip(('id','filename','count','created_at','scope'),v)),
            'documents':[{'kind':a,'filename':b,'imported_at':c,'metadata':json.loads(d)} for a,b,c,d in docs]}

@router.post('/company/{company_id}/banks')
async def bank_create(company_id:str,req:Request):
    _local(req);id=only(company_id);o=await req.json()
    name=str(o.get('name','')).strip();compe=re.sub(r'\D','',str(o.get('compe','')))
    branch=str(o.get('branch','')).strip();number=str(o.get('account_number','')).strip()
    account_type=str(o.get('account_type','corrente')).strip()
    dominio=str(o.get('dominio_code','')).strip()
    if len(name)<3 or len(name)>110 or (compe and not re.fullmatch(r'\d{3}',compe)) or (branch and not re.fullmatch(r'[\dXx.-]{1,20}',branch)) or (number and not re.fullmatch(r'[\dXx.-]{1,35}',number)):
        raise HTTPException(422,'Informe o nome do banco e revise os campos opcionais')
    if not re.fullmatch(r'\d{1,12}',dominio):raise HTTPException(422,'Código reduzido do sistema contábil é obrigatório e deve ser numérico')
    if account_type not in ('corrente','poupanca','aplicacao','outro'):raise HTTPException(422,'Tipo de conta inválido')
    with _db() as db:
        make_tables(db);company_record(db,id)
        if dominio:
            ver=db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1',(id,)).fetchone()
            if not ver:raise HTTPException(409,'Importe o plano de contas antes de vincular código reduzido')
            entry=db.execute('SELECT analytical FROM plan_accounts WHERE company_id=? AND version_id=? AND code=?',(id,ver[0],dominio)).fetchone()
            if not entry or not entry[0]:raise HTTPException(409,'Código reduzido não está cadastrado como conta analítica do plano ativo')
        try:
            db.execute('INSERT INTO bank_accounts VALUES (?,?,?,?,?,?,?,?,?)',(secrets.token_urlsafe(14),id,name,compe,branch,number,dominio,account_type,DATE()))
        except sqlite3.IntegrityError:raise HTTPException(409,'Esta conta bancária já está cadastrada para a empresa')
    return {'saved':True}

@router.post('/company/{company_id}/banks/{bank_id}/link-statement')
async def link_bank_account_from_statement(company_id:str, bank_id:str, req:Request):
    """One-time EXPLICIT linkage of an unnumbered account to a verified PDF/OFX.

    Does not import any financial rows. Refuses replacement of an existing number.
    """
    _local(req);cid=only(company_id);form=None
    try:
        form,up,raw=await multipart(req)
        if str(form.get('confirmed_link') or '')!='true':
            raise HTTPException(409,'Confirme explicitamente o número e a agência do extrato')
        digest=hashlib.sha256(raw).hexdigest()
        if str(form.get('confirmed_hash') or '')!=digest:
            raise HTTPException(409,'Arquivo diferente da prévia. Releia antes de vincular')
        parsed=await _rtp(process,raw,up.filename,'bank');m=parsed['metadata']
        with _db() as db:
            make_tables(db);cnpj,name=company_record(db,cid)
            current=db.execute('SELECT name,compe,branch,account_number FROM bank_accounts WHERE id=? AND company_id=?',(bank_id,cid)).fetchone()
            if not current:raise HTTPException(404,'Conta bancária não encontrada nesta empresa')
            from bank_adapters import digits as _dg
            _op=_dg(m.get('operacao')) if m.get('bank')=='CAIXA' else ''
            _so_op=bool(_op and _dg(current[3]).lstrip('0')==_op.lstrip('0'))   # v3.0.38: CAIXA com só a operação (1292) no número
            if str(current[3] or '').strip() and not _so_op:
                raise HTTPException(409,'Esta conta já tem número. Não é permitido sobrescrevê-la pelo extrato')
            import titular_v3095 as _TIT          # v3.0.95: titular que não confere exige a confirmação feita na prévia
            _v,aviso=_TIT.conferir_extrato(db,req,cid,cnpj,name,m,current,allow_unlinked=True,
                                           confirmado=str(form.get('confirmar_titular') or '')=='true')
            if aviso and str(form.get('confirmar_titular') or '')!='true':
                raise HTTPException(409,f'{aviso}. Confira o extrato e confirme na prévia que ele é desta empresa.')
            account=str(m.get('account') or '').strip()
            branch=str(current[2] or m.get('branch') or '').strip()
            if _op and m.get('branch') and (not str(current[2] or '').strip() or _dg(current[2]).lstrip('0')==_op.lstrip('0')):
                branch=str(m.get('branch')).strip()      # v3.0.38: CAIXA — a agência do extrato substitui a operação digitada no campo agência
            compe=str(current[1] or m.get('compe') or '').strip()
            if _op and m.get('compe') and m.get('branch') and _dg(m['branch']).startswith(_dg(current[1])) and len(_dg(current[1]))==3 \
                    and _dg(current[1])!=_dg(m['compe']):
                compe=str(m['compe'])          # v3.0.38: CAIXA — agência digitada no campo COMPE (3462 → "346") vira 104
            if not account or not _dg(account):   # v3.0.113: qualquer formato com número (ex.: 457-X do BB) — o vínculo já é confirmado
                raise HTTPException(422,'O extrato não traz o número da conta: cadastre o número em Configuração › Contas bancárias')
            try:
                db.execute('UPDATE bank_accounts SET account_number=?,branch=?,compe=? WHERE id=? AND company_id=? AND account_number=?',
                           (account,branch,compe,bank_id,cid,str(current[3] or '') if _so_op else ''))
            except sqlite3.IntegrityError:
                raise HTTPException(409,'Esta conta bancária já existe no cadastro da empresa')
        return {'linked':True,'account_number':account,'branch':branch,'compe':compe,
                'message':'Conta vinculada após confirmação. Agora revise a prévia e importe os movimentos.'}
    except ValueError as e:raise HTTPException(422,str(e)) from e
    finally:
        if form is not None:await form.close()

@router.post('/company/{company_id}/plan/inspect')
async def plan_inspect(company_id:str,req:Request):
    _local(req);id=only(company_id);form=None
    try:
        form,up,data=await multipart(req)
        with _db() as db:make_tables(db);cnpj,name=company_record(db,id)
        parsed=await _rtp(parse_plan,data,up.filename)
        check_plan_company(parsed['metadata'],cnpj)
        return {'metadata':parsed['metadata'],'preview':parsed['rows']}
    except ValueError as e:raise HTTPException(422,str(e)) from e
    finally:
        if form is not None:await form.close()

@router.post('/company/{company_id}/plan/save')
async def plan_save(company_id:str,req:Request):
    _local(req);id=only(company_id);form=None
    try:
        form,up,data=await multipart(req)
        if str(form.get('confirm_all') or '')!='true':raise HTTPException(409,'Confirme a completude e a prévia antes de salvar')
        parsed=await _rtp(parse_plan,data,up.filename)
        with _db() as db:
            make_tables(db);cnpj,name=company_record(db,id)
            check_plan_company(parsed['metadata'],cnpj)
            vhash=parsed['metadata']['hash'];existing=db.execute('SELECT id FROM plan_versions WHERE company_id=? AND hash=?',(id,vhash)).fetchone()
            if existing:return {'saved':True,'duplicate':True,'version_id':existing[0]}
            v=secrets.token_urlsafe(13)
            # Preserva também os bytes originais para revisão e backup; não sobrescreve revisões anteriores.
            folder=STORE/'plans'/id
            folder.mkdir(parents=True,exist_ok=True)
            original=folder/(vhash+'.bin')
            if not original.exists():
                temporary=folder/('.'+secrets.token_hex(8)+'.tmp')
                with temporary.open('xb') as target:target.write(data)
                os.replace(temporary,original)
            db.execute('INSERT INTO plan_versions VALUES (?,?,?,?,?,?,?)',(v,id,vhash,Path(up.filename).name[:180],DATE(),len(parsed['rows']),parsed['metadata']['scope']))
            db.executemany('INSERT INTO plan_accounts VALUES (?,?,?,?,?,?)',[(v,id,r['code'],r['class_code'],r['description'],int(r['analytical'])) for r in parsed['rows']])
        return {'saved':True,'version_id':v,'count':len(parsed['rows']),'duplicate':False}
    except ValueError as e:raise HTTPException(422,str(e)) from e
    finally:
        if form is not None:await form.close()

@router.get('/company/{company_id}/plan/search')
async def plan_search(company_id:str,req:Request,q:str=''):
    _local(req,False);id=only(company_id)
    with _db() as db:
        make_tables(db);company_record(db,id)
        last=db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1',(id,)).fetchone()
        if not last:return {'accounts':[],'count':0}
        rows=db.execute('SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=? AND (code LIKE ? OR description LIKE ? OR class_code LIKE ?) ORDER BY CAST(code AS INTEGER) LIMIT 80',
                        (id,last[0],*(('%'+str(q)[:80]+'%',)*3))).fetchall()
        contas=[dict(zip(('code','class_code','description','analytical'),r)) for r in rows]
        modo='texto'
        if not contas and len(str(q).strip())>=3 and not str(q).strip().isdigit():
            # v3.0.139: nada com o texto inteiro (ex.: nome completo do extrato) -> contas parecidas pelas palavras que
            # distinguem o nome; a tela mostra como "parecidas" e oferece criar conta nova
            todas=db.execute('SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=? AND analytical=1',(id,last[0])).fetchall()
            contas=parecidas(q,todas);modo='parecidas' if contas else 'nenhuma'
        try:
            import uso_contas_v3103 as _UC          # v3.0.103: qual conta já tem lançamento + contas de mesma descrição
            contas=_UC.anotar(db,id,last[0],contas)
        except Exception:
            pass
    return {'accounts':contas,'count':len(contas),'modo':modo}

_GENERICAS={'LTDA','EIRELI','EPP','ME','SA','S/A','CIA','COMERCIO','COMERCIAL','INDUSTRIA','INDUSTRIAL','SERVICOS','SERVICO','DE','DA','DO','DOS','DAS','E',
            'EM','PARA','COM','DISTRIBUIDORA','DISTRIBUICAO','PRODUTOS','LTDA.','MEI','NO','NA','PAG','PAGTO','PGTO','TIT','TITULO','BANCO','SISPAG','DIVERSOS',
            'PIX','TED','DOC','TRANSF','TRANSFERENCIA','ENVIADO','RECEBIDO','BOLETO','FORNECEDOR','FORNECEDORES','CLIENTE','CLIENTES','CONTA'}

def _sem_acento(t):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFD',str(t or '').upper()) if unicodedata.category(c)!='Mn')

def parecidas(q,contas,limite=12):
    """Contas cuja descrição tem as palavras que distinguem o texto procurado (sem LTDA, COMERCIO, SISPAG…).
    Ordena por quantas palavras casam e, no empate, pela que casa a primeira palavra."""
    import re as _re
    pal=[w for w in _re.findall(r'[A-Z0-9]{3,}',_sem_acento(q)) if w not in _GENERICAS and not w.isdigit()]
    if not pal:return []
    out=[]
    for r in contas:
        d=set(_re.findall(r'[A-Z0-9]{3,}',_sem_acento(r[2])))
        casou=[w for w in pal if w in d or any(len(w)>=5 and len(x)>=5 and (x.startswith(w[:5])) for x in d)]
        if casou:out.append((-len(casou),0 if pal[0] in casou else 1,int(r[0]) if str(r[0]).isdigit() else 0,r,casou))
    out.sort(key=lambda t:t[:3])
    return [dict(zip(('code','class_code','description','analytical'),t[3]),parecida=True,casou=t[4]) for t in out[:limite]]

@router.post('/company/{company_id}/upload')
async def scoped_upload(company_id:str,req:Request):
    _local(req);id=only(company_id);form=None
    try:
        form,up,data=await multipart(req)
        kind=str(form.get('kind') or '')
        if kind not in ALLOWED_TYPES:raise HTTPException(422,'Tipo suportado neste fluxo: extrato ou balancete')
        try:parsed=await _rtp(process,data,up.filename,kind)
        except Exception as ex:
            # v2.0.2: erro estruturado (código + se "Ensinar a ler este arquivo" pode ajudar); nada foi gravado
            from ensinar_v202 import http_erro
            raise http_erro(ex) from ex
        meta=parsed['metadata']
        if kind=='balancete' and meta.get('source_system')=='SOULMV':
            raise HTTPException(409, 'Balancete SOULMV: use Demonstrativos > Balancetes para conferir a prévia, confirmar o CNPJ e gerar a DRE. Nada foi gravado.')
        bank_id=str(form.get('bank_id') or '')
        with _db() as db:
            make_tables(db);cnpj,name=company_record(db,id)
            if kind!='bank':_meta_agrees(meta,cnpj,name,kind)
            if kind=='bank':
                b=db.execute('SELECT name,compe,branch,account_number FROM bank_accounts WHERE id=? AND company_id=?',(bank_id,id)).fetchone()
                if not b:raise HTTPException(409,'Selecione uma conta cadastrada na empresa ativa')
                pending_link = not bool(str(b[3] or '').strip())
                if not pending_link and meta.get('bank')=='CAIXA' and meta.get('operacao'):
                    from bank_adapters import digits as _dg   # v3.0.38: só a operação (1292) no número = conta ainda não vinculada
                    pending_link = _dg(b[3]).lstrip('0')==_dg(meta['operacao']).lstrip('0')
                # v3.0.95: titular que não confere vira aviso + confirmação; conta/agência/banco diferentes e CNPJ de outra
                # empresa cadastrada continuam bloqueando
                import titular_v3095 as _TIT
                previa=str(form.get('action'))=='preview'
                confirmou=str(form.get('confirmar_titular') or '')=='true'
                meta['identity_validation'],aviso=_TIT.conferir_extrato(db,req,id,cnpj,name,meta,b,allow_unlinked=(pending_link and previa),confirmado=confirmou)
                digest=hashlib.sha256(data).hexdigest()
                if previa:
                    if aviso:meta['titular_aviso']=aviso
                    return {'preview':True,'sha256':digest,'requires_bank_link':pending_link,'metadata':meta,'rows':parsed['rows']}
                if aviso and not confirmou:
                    raise HTTPException(409,f'{aviso}. Confira o extrato e confirme na prévia que ele é desta empresa.')
                if str(form.get('confirmed_hash') or '')!=digest:
                    raise HTTPException(409,'Leia e aprove a prévia do extrato antes de importar')
            policy=accounting_policy(db,id)
            if kind=='balancete' and 'CONSOLIDADO' in str(meta.get('scope','')) and policy!='centralized_in_matrix' and str(form.get('confirm_scope') or '')!='true':
                raise HTTPException(409,'Balancete consolidado: configure Contabilidade centralizada na matriz ou confirme o escopo deste arquivo')
            if kind=='bank':
                meta=dict(meta);meta['bank_id']=bank_id
            if kind=='balancete':
                meta=dict(meta)
                meta['accounting_policy']=policy
                if policy=='centralized_in_matrix' and 'CONSOLIDADO' in str(meta.get('scope','')):
                    meta.setdefault('warnings',[]).append(
                      'Consolidação contábil esperada para esta empresa, centralizada na matriz. Não dividir automaticamente os saldos por filial. Para comparações fiscais, verificar a abrangência dos estabelecimentos.')
            digest=hashlib.sha256(data).hexdigest();uid=secrets.token_urlsafe(15)
            old=db.execute('SELECT id FROM uploads WHERE company_id=? AND kind=? AND sha256=?',(id,kind,digest)).fetchone()
            if old:return {'saved':True,'duplicate':True,'upload_id':old[0],'metadata':meta,'rows':parsed['rows']}
            dest=STORE/'uploads'/id;dest.mkdir(parents=True,exist_ok=True)
            path=dest/(digest+'.bin')
            if not path.exists():
                temp=dest/('.'+secrets.token_hex(8)+'.tmp')
                with temp.open('xb') as f:f.write(data)
                os.replace(temp,path)
            db.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?)',(uid,id,kind,digest,Path(up.filename).name[:180],len(data),DATE(),json.dumps(meta,ensure_ascii=False)))
            db.execute('INSERT INTO extractions VALUES (?,?,?)',(uid,id,json.dumps(parsed['rows'],ensure_ascii=False)))
            if kind=='bank' and pending_link and str(form.get('confirmar_titular') or '')=='true':
                # v3.0.113: conta cadastrada sem número, importada com confirmação: o número (e a agência) do extrato ficam no cadastro
                from bank_adapters import digits as _dg2
                acc=str(meta.get('account') or '').strip()
                if acc and _dg2(acc):
                    db.execute("UPDATE bank_accounts SET account_number=?,branch=CASE WHEN COALESCE(branch,'')='' THEN ? ELSE branch END WHERE id=? AND company_id=? AND COALESCE(account_number,'')=''",
                               (acc,str(meta.get('branch') or ''),bank_id,id))
        return {'saved':True,'duplicate':False,'upload_id':uid,'metadata':meta,'rows':parsed['rows']}
    except ValueError as e:raise HTTPException(422,str(e)) from e
    finally:
        if form is not None:await form.close()

@router.get('/company/{company_id}/extraction/{upload_id}')
async def extraction(company_id:str,upload_id:str,req:Request):
    _local(req,False);id=only(company_id)
    with _db() as db:
        make_tables(db);company_record(db,id)
        row=db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?',(id,upload_id)).fetchone()
    if not row:raise HTTPException(404,'Dados de origem não encontrados')
    data=json.loads(row[0]);return {'company_id':id,'count':len(data),'rows':data[:2000]}

@router.get('/company/{company_id}/plan/download/{version_id}')
async def download_plan(company_id:str,version_id:str,req:Request):
    from fastapi.responses import FileResponse
    _local(req,False);id=only(company_id)
    with _db() as db:
        make_tables(db);company_record(db,id)
        row=db.execute('SELECT hash,filename FROM plan_versions WHERE company_id=? AND id=?',(id,version_id)).fetchone()
    if not row:raise HTTPException(404,'Plano original não encontrado para esta empresa')
    path=STORE/'plans'/id/(row[0]+'.bin')
    if not path.is_file():raise HTTPException(404,'Arquivo original ausente no armazenamento local')
    return FileResponse(path,media_type='application/octet-stream',filename=row[1],headers={'Cache-Control':'no-store'})
