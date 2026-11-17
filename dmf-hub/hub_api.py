"""Leitura local e arquivo por empresa (não é autenticação multiusuário)."""
from __future__ import annotations
import hashlib, json, os, re, secrets, sqlite3, time
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from starlette.datastructures import UploadFile
from hub_imports import process, MAX_BYTES

router=APIRouter(prefix='/api/v2')
STORE=Path(os.environ['DMF_DATA_DIR']) if os.environ.get('DMF_DATA_DIR') else Path(os.environ.get('LOCALAPPDATA') or (Path.home()/'.local'/'share'))/'DMF_Contabil_Hub' # Persiste entre atualizações
DB=STORE/'arquivos.db'
SAFE_ID=re.compile(r'^[a-zA-Z0-9_-]{1,100}$')

_WAL=False

_BASE_PRONTA=set()

@contextmanager
def _db():
 STORE.mkdir(parents=True,exist_ok=True)
 db=sqlite3.connect(str(DB),timeout=30)  # v1.9.10: espera o outro gravador em vez de 'database is locked'
 global _WAL
 if not _WAL:
  # v3.0.72.6: WAL — quem lê não trava quem grava (equipe no modo online). Fica gravado no arquivo; as cópias usam a API de
  #   backup do SQLite e o backup .zip já ignora -wal/-shm. Falhou (disco de rede)? segue no modo antigo.
  try:db.execute('PRAGMA journal_mode=WAL')
  except sqlite3.Error:pass
  _WAL=True
 try:db.execute('PRAGMA synchronous=NORMAL')
 except sqlite3.Error:pass
 try:
  db.execute('CREATE TABLE IF NOT EXISTS companies (company_id TEXT PRIMARY KEY, cnpj TEXT NOT NULL, name TEXT NOT NULL, created_at TEXT NOT NULL)')
  db.execute('''CREATE TABLE IF NOT EXISTS uploads (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, kind TEXT NOT NULL,
 sha256 TEXT NOT NULL, filename TEXT NOT NULL, bytes INTEGER NOT NULL, imported_at TEXT NOT NULL,
 metadata_json TEXT NOT NULL, UNIQUE(company_id,kind,sha256))''')
  if str(DB) not in _BASE_PRONTA:
   # v3.0.158: as tabelas do plano de contas existem desde o início (25 consultas leem plan_versions; numa base nova, sem
   # plano importado, a tela de Provisões dava erro 500). Mesma definição de hub_setup.make_tables.
   db.execute('''CREATE TABLE IF NOT EXISTS plan_versions (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL, hash TEXT NOT NULL,
      filename TEXT NOT NULL, created_at TEXT NOT NULL, count INTEGER NOT NULL,
      scope TEXT NOT NULL, UNIQUE(company_id,hash))''')
   db.execute('''CREATE TABLE IF NOT EXISTS plan_accounts (
      version_id TEXT NOT NULL, company_id TEXT NOT NULL, code TEXT NOT NULL,
      class_code TEXT NOT NULL, description TEXT NOT NULL, analytical INTEGER NOT NULL,
      PRIMARY KEY(version_id,code))''')
   _BASE_PRONTA.add(str(DB))
  db.commit()
  yield db
  db.commit()
 finally:
  db.close()

def _local(request:Request,mutating=True):
 # integração com sessão CSRF original
 from server import _session
 return _session(request,mutating)

def _require_company(db,company_id,cnpj,name):
 if not SAFE_ID.fullmatch(company_id):raise HTTPException(422,'Identificador de empresa inválido')
 digits=re.sub(r'\D','',cnpj or '')
 if len(digits)!=14:raise HTTPException(422,'Cadastre CNPJ real válido para arquivar documentos')
 existing=db.execute('SELECT cnpj FROM companies WHERE company_id=?',(company_id,)).fetchone()
 if existing and existing[0]!=digits:
  raise HTTPException(409,'Empresa já cadastrada com outro CNPJ. Não é permitido misturar arquivos.')
 if not existing:
  db.execute('INSERT INTO companies VALUES (?,?,?,?)',(company_id,digits,name[:250],datetime.now(timezone.utc).isoformat()))
  db.commit()
 return digits

def _meta_agrees(metadata,cnpj,name,kind):
 file_cnpj=re.sub(r'\D','',str(metadata.get('cnpj') or ''))
 # v1.9.5: contabilidade centralizada na matriz: o extrato da conta de uma filial traz o CNPJ da filial
 # (mesma raiz). Aqui passa; validate_identity exige que a conta seja uma conta já cadastrada na empresa.
 if file_cnpj and cnpj!=file_cnpj and kind=='bank' and len(file_cnpj)==14 and file_cnpj[:8]==cnpj[:8]:return
 if file_cnpj and cnpj!=file_cnpj:
  raise HTTPException(409,'CNPJ do arquivo não corresponde à empresa selecionada.')
 detected=str(metadata.get('company_detected') or '').strip()
 # v1.9.3: com o CNPJ completo conferido, o titular está provado; bancos imprimem nome curto
 # ("SC AGRO" no Itaú) e o nome sozinho bloquearia um extrato correto.
 if len(file_cnpj)==14 and file_cnpj==cnpj:return
 if detected and kind in ('bank','finance'):
  from bank_adapters import titular_confere, titular_abreviado
  # v3.0.38: CAIXA abrevia o nome do titular; aqui passa só se as palavras casarem na ordem — a conta e a agência
  # são conferidas logo depois em validate_identity (que só aceita o nome abreviado com a conta conferida)
  if metadata.get('nome_abreviado_pelo_banco') and kind=='bank' and titular_abreviado(detected,name):return
  if not titular_confere(detected,name):
   raise HTTPException(409,'Razão social detectada no documento difere da empresa cadastrada. Importação bloqueada.')

async def _get_file(request,max_files=1):
 form=await request.form(max_files=max_files,max_fields=10)
 file=form.get('file')
 if not isinstance(file,UploadFile):
  await form.close();raise HTTPException(422,'Arquivo ausente')
 raw=await file.read(MAX_BYTES+1)
 if len(raw)>MAX_BYTES:
  await form.close();raise HTTPException(413,'Máximo de 15 MB por arquivo')
 return form,file,raw

@router.post('/parse')
async def parse_file(req:Request):
 _local(req)
 form=None
 try:
  form,f,raw=await _get_file(req)
  kind=str(form.get('kind') or '')
  if kind not in ('balancete','bank','finance','support'):raise HTTPException(422,'Tipo de arquivo inválido')
  result=process(raw,f.filename or '',kind)
  return result
 except ValueError as e:raise HTTPException(422,str(e)) from e
 finally:
  if form is not None:await form.close()

@router.post('/archive')
async def archive_file(req:Request):
 _local(req)
 form=None
 try:
  form,f,raw=await _get_file(req)
  kind=str(form.get('kind') or '')
  if kind not in ('balancete','bank','finance','support'):raise HTTPException(422,'Tipo não reconhecido')
  company_id=str(form.get('company_id') or '');name=str(form.get('company_name') or '')
  cnpj=str(form.get('company_cnpj') or '')
  confirmed=str(form.get('confirm_scope') or '')=='true'
  meta=process(raw,f.filename or '',kind)['metadata']
  with _db() as db:
   cnpj=_require_company(db,company_id,cnpj,name)
   _meta_agrees(meta,cnpj,name,kind)
   if 'CONSOLIDADO' in str(meta.get('scope','')) and not confirmed:
    raise HTTPException(409,'Balancete consolidado: confirme ciência da abrangência antes de arquivar.')
   sha=hashlib.sha256(raw).hexdigest()
   storepath=STORE/'uploads'/company_id
   storepath.mkdir(parents=True,exist_ok=True)
   dest=storepath/(sha+'.bin')
   if not dest.exists():
    tmp=storepath/('.'+secrets.token_hex(8)+'.tmp')
    with tmp.open('xb') as o:o.write(raw)
    os.replace(tmp,dest)
   stamp=datetime.now(timezone.utc).isoformat();uid=secrets.token_urlsafe(15)
   db.execute('INSERT OR IGNORE INTO uploads VALUES (?,?,?,?,?,?,?,?)',
    (uid,company_id,kind,sha,Path(f.filename or 'documento').name[:200],len(raw),stamp,json.dumps(meta,ensure_ascii=False)))
   db.commit()
   rec=db.execute('SELECT id FROM uploads WHERE company_id=? AND kind=? AND sha256=?',(company_id,kind,sha)).fetchone()
  return {'saved':True,'id':rec[0],'sha256':sha,'metadata':meta,'duplicate':rec[0]!=uid}
 except ValueError as e:raise HTTPException(422,str(e)) from e
 finally:
  if form is not None:await form.close()

@router.get('/library/{company_id}')
async def library(company_id:str,req:Request):
 _local(req,False)
 if not SAFE_ID.fullmatch(company_id):raise HTTPException(422,'ID inválido')
 with _db() as db:
  rows=db.execute('SELECT id,kind,sha256,filename,bytes,imported_at,metadata_json FROM uploads WHERE company_id=? ORDER BY imported_at DESC LIMIT 250',(company_id,)).fetchall()
 return {'companyId':company_id,'documents':[{'id':r[0],'kind':r[1],'hash':r[2],'filename':r[3],'size':r[4],
         'createdAt':r[5],'metadata':json.loads(r[6])} for r in rows]}

@router.get('/sieg/status')
async def sieg_status(req:Request):
 _local(req,False)
 return {'configured':bool(os.environ.get('DMF_SIEG_API_KEY','').strip()),'mode':'backend_only',
  'integration':'Não ativada. Exige autorização, URLs e parâmetros oficiais validados.',
  'api_key_exposed':False}

@router.get('/download/{upload_id}')
async def download_archive(upload_id:str, company_id:str, req:Request):
 from fastapi.responses import FileResponse
 _local(req,False)
 if not SAFE_ID.fullmatch(company_id):raise HTTPException(422,'Empresa inválida')
 with _db() as db:
  rec=db.execute('SELECT sha256,filename FROM uploads WHERE company_id=? AND id=?',(company_id,upload_id)).fetchone()
 if not rec:raise HTTPException(404,'Arquivo não existe nesta empresa')
 path=STORE/'uploads'/company_id/(rec[0]+'.bin')
 if not path.exists():raise HTTPException(404,'Original arquivado não encontrado')
 return FileResponse(path,media_type='application/octet-stream',filename=rec[1],headers={'Cache-Control':'no-store'})
