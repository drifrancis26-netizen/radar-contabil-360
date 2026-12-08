"""DMF Contábil Hub — API web local. Motor de conciliação importado sem alteração.

Modo local (padrão): só localhost, sem login. Modo servidor (SALDOVERA_MODO=servidor): só os domínios configurados,
login obrigatório em todas as telas e APIs (usuarios_v210.py), atrás de um proxy HTTPS (Caddy).
O módulo inicial guarda evidências temporárias em RAM; os módulos empresariais arquivam fontes no banco local por empresa.
"""
from __future__ import annotations

import logging as _logging
_logging.getLogger('pdfminer').setLevel(_logging.ERROR)   # v3.0.1: avisos de fonte do PDF (FontBBox) enchiam a janela; não afetam a leitura
import asyncio
import io
import json
import secrets
import time
import zipfile
from collections import OrderedDict
from decimal import Decimal
from pathlib import Path
from threading import RLock
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import UploadFile

from dominio_pdf import parse_dominio_pdf, present
from dominio_compare import reconcile_total_period

from engine import (MAX_UPLOAD_BYTES, ValidationError, read_table, list_sheets,
                    reconcile, export_zip, GRAOS_PRESET, validate_rules)

ROOT=Path(__file__).resolve().parent
app=FastAPI(title="Saldovera — API local", docs_url=None, redoc_url=None, openapi_url=None)

# v3.0.35: compressão só dos arquivos da aplicação (/assets: JS, CSS, SVG), que não têm dado sigiloso; API fica sem
# compressão. Reduz o que o modo online envia pela internet do escritório.
from starlette.middleware.gzip import GZipMiddleware as _GZip
# v3.0.47: no modo online, cada aprovação baixava a Conciliação inteira sem compressão (~560 KB no Bradesco, MB no Safra)
#   pela internet do escritório. As respostas de DADOS da lista abaixo também vão comprimidas (~12x menores). Nunca
#   entram: login, senha, sessão, token, usuários e convites (só caminhos desta lista, nada fora dela).
import re as _re_gz
_GZ_API = _re_gz.compile(r'^/api/v\d+/(company|companies)(/|$)')     # dados das empresas (lançamentos, confronto, exportações, relatórios)
def _api_de_dados(p):
    return bool(_GZ_API.match(p)) and not _re_gz.search(r'login|senha|sess|token|usuario|convite|auth|entrar|csrf|online|acesso|/ia(/|$)', p)
class _GZipAssets:
    def __init__(self, app):
        self.app = app; self.gz = _GZip(app, minimum_size=1024)
    async def __call__(self, scope, receive, send):
        p = str(scope.get('path', ''))
        if scope.get('type') == 'http' and ((p.startswith('/assets/') and not p.startswith('/assets/fonts/')) or _api_de_dados(p)):
            return await self.gz(scope, receive, send)
        return await self.app(scope, receive, send)
# v3.0.73: importação que dá erro fica registrada (com cópia do envio) e queda nativa deixa rastro, em <dados>/diagnostico
# (fica por DENTRO da compressão: lê o JSON da resposta antes de ele ser comprimido)
import diagnostico_v3073 as _DG
app.add_middleware(_DG.RegistroErros)
_DG.ligar_falhas_graves()
app.add_middleware(_GZipAssets)
app.mount('/assets',StaticFiles(directory=ROOT/'assets'),name='assets')

@app.on_event('startup')
def _copia_diaria():
    # v1.8: uma cópia do banco por dia (últimas 10), sem depender de alguém lembrar do backup
    from backup_v1 import copia_diaria
    copia_diaria()
    # v3.0.1: Comparativos enviados antes desta versão são lidos uma vez, em segundo plano, para o Radar abrir rápido
    import threading as _th, radar_v2 as _RV
    _th.Thread(target=_RV.aquecer, daemon=True).start()
    _SESS.iniciar_atualizacao(_SESSIONS,_LOCK)   # v3.0.126: última atividade das sessões no banco a cada 30 s
    try:
        import entrada_v3143 as _E; _E.iniciar()   # v3.0.143: pasta de entrada
    except Exception:
        pass
    try:
        import sieg_auto_v3180 as _SA; _SA.iniciar()   # v3.0.180: busca diária no SIEG das empresas habilitadas
    except Exception:
        pass
    if _SV.servidor():
        # v2.1.0: no servidor o Saldovera fica aberto dias seguidos: confere a cópia do dia a cada hora
        async def _todo_dia():
            while True:
                await asyncio.sleep(3600)
                try: await asyncio.to_thread(copia_diaria)
                except Exception: pass
        asyncio.get_event_loop().create_task(_todo_dia())
        # v3.0.87: backup completo diário (banco + originais) em C:\\SALDOVERA\\backups, à noite com o sistema parado
        try:
            import backup_completo as _BC
            _BC.agendar(ROOT, lambda: time.monotonic()-_ULTIMO_PEDIDO[0])
        except Exception as _e:
            print('[AVISO] backup diário não foi ligado:', _e, flush=True)
        _SV.avisar_quedas_depois()   # v3.0.185: e-mail aos administradores se o Saldovera ficou fora do ar
import usuarios_v210 as _SV
SESSION_TTL=60*60*(10 if _SV.servidor() else 3)   # servidor: um expediente sem cair; local: como antes
REPORT_TTL=60*30
MAX_REPORTS=4
MAX_REPORT_BYTES=70*1024*1024
# v1.9.4: relatório de notas da Domínio do ano inteiro chega a 55 MB (SC AGRO); cada rota mantém o seu limite
MAX_MULTIPART_BYTES=max(2*MAX_UPLOAD_BYTES+2*1024*1024, 160*1024*1024)
_LOCK=RLock()
import sessoes_v3126 as _SESS
_SESSIONS: dict[str, dict]= _SESS.Sessoes()   # v3.0.126: gravadas no SQLite (só o hash do cookie): sobrevivem à atualização
_REPORTS: OrderedDict[str, dict] = OrderedDict()


def _clean():
    now=time.monotonic()
    with _LOCK:
        for sid,s in list(_SESSIONS.items()):
            if now-s['updated']>SESSION_TTL:
                _SESSIONS.pop(sid,None)
        for rid,r in list(_REPORTS.items()):
            if now-r['created']>REPORT_TTL or r['sid'] not in _SESSIONS:
                _REPORTS.pop(rid,None)
        while len(_REPORTS)>MAX_REPORTS:
            _REPORTS.popitem(last=False)


def _session(req:Request, mutating=False):
    _clean()
    sid=req.cookies.get('dmf_session','')
    with _LOCK:
        s=_SESSIONS.get(sid)
        if not s: raise HTTPException(401,'Sessão expirada. Recarregue a página.')
        # v2.1.0: no modo servidor só vale sessão de quem entrou com usuário e senha
        if _SV.servidor() and not s.get('usuario'): raise HTTPException(401,'Entre com seu usuário.')
        if mutating and not secrets.compare_digest(req.headers.get('x-dmf-csrf',''),s['csrf']):
            raise HTTPException(403,'Validação da sessão rejeitada. Recarregue a página.')
        s['updated']=time.monotonic()
    return sid


@app.exception_handler(json.JSONDecodeError)
async def _json_quebrado(request:Request,exc):
    # v1.9.10: corpo JSON malformado é erro do pedido (400), não falha do servidor (500)
    return JSONResponse({'detail':'Conteúdo enviado não é um JSON válido'},status_code=400)


# v3.0.155: arquivo enviado que não é o que diz ser (PDF corrompido, zip quebrado) é erro do pedido (422), não falha do
# servidor (500). Auditoria: diário de títulos, notas do MV, lançamentos anteriores e normas caíam com 500.
def _arquivo_invalido(request:Request,exc):
    return JSONResponse({'detail':'O arquivo enviado não pôde ser lido: está danificado ou não é do tipo esperado. '
                                   'Gere o arquivo de novo no sistema de origem e tente outra vez.'},status_code=422)
try:
    from importador_universal import ArquivoIlegivel as _Ileg      # já traz a mensagem certa para o usuário
    app.add_exception_handler(_Ileg,lambda request,exc:JSONResponse({'detail':str(exc)},status_code=422))
except Exception: pass
import zipfile as _zipfile
app.add_exception_handler(_zipfile.BadZipFile,_arquivo_invalido)
try:
    from pdfplumber.utils.exceptions import PdfminerException as _PdfErr
    app.add_exception_handler(_PdfErr,_arquivo_invalido)
except Exception: pass
try:
    from pdfminer.psparser import PSException as _PSErr
    app.add_exception_handler(_PSErr,_arquivo_invalido)
except Exception: pass
try:
    from pypdfium2 import PdfiumError as _PdfiumErr
    app.add_exception_handler(_PdfiumErr,_arquivo_invalido)
except Exception: pass


_ULTIMO_PEDIDO=[time.monotonic()]
def _versao():
    # v3.0.220 (M-1): fonte única — versao.txt, escrito pelo vigia depois de confirmar /api/health.
    # Sem ele (instalação pré-220), cai para o maior marcador ATUALIZACAO_* (legado).
    try:
        v = (ROOT / 'versao.txt').read_text(encoding='utf-8').strip()
        if v:
            return v
    except OSError:
        pass
    vs=[p.stem.replace('ATUALIZACAO_v','').replace('_LEIA_PRIMEIRO','').replace('_','.') for p in ROOT.glob('ATUALIZACAO_v*_LEIA_PRIMEIRO.txt')]
    try:return max(vs,key=lambda v:tuple(int(x) for x in v.split('.') if x.isdigit())) if vs else ''
    except Exception:return ''
_VERSAO=_versao()


@app.middleware('http')
async def safety(request:Request,call_next):
    if request.url.path not in ('/api/health','/favicon.ico'):
        _ULTIMO_PEDIDO[0]=time.monotonic()
    host=request.headers.get('host','').split(':',1)[0].lower()
    servidor=_SV.servidor()
    # v2.1.0: modo local = só este computador; modo servidor = só os domínios configurados (SALDOVERA_HOSTS)
    permitidos=_SV.hosts() if servidor else {'localhost','127.0.0.1','[::1]'}
    if host not in permitidos:
        return JSONResponse({'detail':'Acesso externo bloqueado. Use localhost.' if not servidor else 'Endereço não autorizado.'},status_code=403)
    origin=request.headers.get('origin')
    if origin:
        from urllib.parse import urlsplit
        try: p=urlsplit(origin); origin_host=p.hostname
        except ValueError: origin_host=None
        ok_host=(origin_host in _SV.hosts()) if servidor else (origin_host in ('localhost','127.0.0.1','::1'))
        # v3.0.1: atrás do túnel da Cloudflare o navegador fala https e o túnel entrega http neste computador; vale a
        # origem https do próprio endereço (o host já foi conferido acima)
        mesma=(origin==str(request.base_url).rstrip('/')) or (servidor and origin==f'https://{host}')
        if not ok_host or not mesma:
            return JSONResponse({'detail':'Origem não autorizada'},status_code=403)
    # v3.0.76: Saldovera Auditor — portão próprio (auditor_acesso) antes de tudo, inclusive dos arquivos /assets/auditor*
    _aud=_AUD.e_rota_auditor(request.url.path)
    if _aud:
        _recusa=_AUD.portao(request)
        if _recusa is not None:return _recusa
    _u=_SV.usuario_da_sessao(request) if servidor and not _SV.livre(request.url.path) else None
    if _u:   # v3.0.148: cliente do portal só alcança /portal e /api/portal (deny-by-default)
        import portal_v3148 as _PT
        _recusa=_PT.barra_cliente(request,_u)
        if _recusa is not None:return _recusa
    if _u and _u.get('trocar_senha') and request.url.path not in _SV.SO_COM_SENHA_PROVISORIA:
        if request.url.path.startswith('/api/'):
            return JSONResponse({'detail':'Crie sua senha antes de continuar.'},status_code=403)
        from fastapi.responses import RedirectResponse
        return RedirectResponse('/entrar?trocar=1',status_code=303,headers={'Cache-Control':'no-store'})
    if _u and _u.get('configurar_2fa') and request.url.path not in _CT.SO_COM_2FA_PENDENTE:
        # v3.0.20: administrador (ou todos, conforme SALDOVERA_2FA) configura a verificação em duas etapas antes de ver dados
        if request.url.path.startswith('/api/'):
            return JSONResponse({'detail':'Ative a verificação em duas etapas para continuar.'},status_code=403)
        from fastapi.responses import RedirectResponse
        return RedirectResponse('/entrar?duas_etapas=1',status_code=303,headers={'Cache-Control':'no-store'})
    if servidor and not _SV.livre(request.url.path) and not _u:
        # nada de dados contábeis, telas ou APIs sem login: página → tela Entrar; API → 401
        if request.url.path.startswith('/api/'):
            return JSONResponse({'detail':'Entre com seu usuário.'},status_code=401,headers={'X-Saldovera-Login':'1','Cache-Control':'no-store'})
        from urllib.parse import quote
        from fastapi.responses import RedirectResponse
        volta=request.url.path+(('?'+request.url.query) if request.url.query else '')
        return RedirectResponse('/entrar?volta='+quote(volta,safe=''),status_code=303,headers={'Cache-Control':'no-store'})
    liberar_depois=None
    if servidor and _u and not _SV.livre(request.url.path) and not _aud:   # Auditor: o portão acima já decidiu
        # v3.0.1: membro da equipe só enxerga as empresas liberadas pelo administrador e as que ele cadastrou
        import acesso_v301 as _AC
        recusa,liberar_depois=await _AC.checar(request,_u)
        if recusa is not None:return recusa
        # v3.0.1: ferramentas desligadas pelo administrador para este usuário
        import ferramentas_v301 as _FE
        recusa=_FE.checar(request,_u)
        if recusa is not None:return recusa
    if request.method in ('POST','PUT','PATCH'):
        try: content_len=int(request.headers.get('content-length','0'))
        except ValueError: return JSONResponse({'detail':'Tamanho inválido'},status_code=400)
        if content_len>MAX_MULTIPART_BYTES:
            return JSONResponse({'detail':'Limite total de upload excedido'},status_code=413)
        # v3.0.155: toda rota JSON recebe um objeto ({...}); lista ou valor solto quebrava ".get" e virava erro 500
        if request.headers.get('content-type','').split(';')[0].strip().lower()=='application/json' and content_len<=2*1024*1024:
            corpo=await request.body()
            if corpo.strip():
                try: _obj=json.loads(corpo)
                except (ValueError,UnicodeDecodeError): return JSONResponse({'detail':'Conteúdo enviado não é um JSON válido'},status_code=400)
                if not isinstance(_obj,dict):
                    return JSONResponse({'detail':'O conteúdo enviado deve ser um objeto JSON ({...}).'},status_code=422)
    resp=await call_next(request)
    if liberar_depois:
        import acesso_v301 as _AC
        _AC.depois(liberar_depois,_u,resp.status_code)
    # v3.0.35: dados e páginas nunca ficam guardados; código/estilos são conferidos pelo ETag (304, sem baixar de novo);
    # fontes e imagens da marca ficam 7 dias. Atualização muda o ETag: o navegador pega o arquivo novo na hora.
    _p=request.url.path
    cache=('public, max-age=604800' if _p.startswith(('/assets/fonts/','/assets/brand/')) else
           'private, no-cache' if _p.startswith('/assets/') and resp.status_code in (200,304) else 'no-store')
    resp.headers.update({'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
                          'Cache-Control':cache,'X-Frame-Options':'DENY',
                          'Cross-Origin-Resource-Policy':'same-origin'})
    if servidor:
        resp.headers['Strict-Transport-Security']='max-age=31536000'
    return resp


@app.get('/')
async def home():
    return FileResponse(ROOT/'empresas.html',media_type='text/html')   # v1.2: lista de empresas; painel da empresa em /empresa

@app.get('/favicon.ico', include_in_schema=False)
async def favicon():
    return FileResponse(ROOT/'assets'/'brand'/'favicon.ico', media_type='image/x-icon')

@app.get('/fiscal')
async def fiscal_page():
    # v1.9.1: Fiscal × Contábil no mesmo padrão das outras ferramentas (a tela antiga segue em /fiscal-antigo)
    return FileResponse(ROOT/'fiscal.html',media_type='text/html')

@app.get('/fiscal-antigo')
async def old_fiscal():
    return FileResponse(ROOT/'index_fiscal_legacy.html',media_type='text/html')


@app.get('/api/bootstrap')
async def bootstrap(request:Request,response:Response):
    _clean()
    if _SV.servidor():
        # v2.1.0: a sessão nasce no login; as telas só recebem o token CSRF da sessão já autenticada
        sid=request.cookies.get('dmf_session','')
        with _LOCK:
            s=_SESSIONS.get(sid)
            if not s or not s.get('usuario'): raise HTTPException(401,'Entre com seu usuário.')
            s['updated']=time.monotonic()
            u=s['usuario']
            return {'csrf':s['csrf'],'engine':'0.1.0','mode':'servidor','usuario':{'nome':u['nome'],'papel':u['papel']},
                    'features':['csv','xlsx','pdf_dominio','audit_zip']}
    # v3.0.63: cada tela (e cada script da tela) chama o bootstrap; criar sessão nova a cada chamada trocava o cookie e
    # invalidava o token CSRF já guardado pelos outros scripts e pelas outras abas ("Validação da sessão rejeitada" ao
    # salvar). Com uma sessão válida no cookie, devolve a mesma sessão e o mesmo token; só cria outra se não houver.
    sid=request.cookies.get('dmf_session','')
    with _LOCK:
        s=_SESSIONS.get(sid)
        if s and not s.get('usuario'):
            s['updated']=time.monotonic(); csrf=s['csrf']
        else:
            sid=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(32)
            _SESSIONS[sid]={'csrf':csrf,'updated':time.monotonic()}
    response.set_cookie('dmf_session',sid,max_age=SESSION_TTL,httponly=True,samesite='strict',path='/')
    return {'csrf':csrf,'engine':'0.1.0','mode':'local','features':['csv','xlsx','pdf_dominio','audit_zip'],
            'warning':'Sem autenticação multiusuário: não publique na rede ou internet.'}


def _require_form_map(raw:str,name:str)->dict:
    try: x=json.loads(raw)
    except (json.JSONDecodeError,TypeError) as exc:
        raise ValidationError(f'{name}: JSON inválido') from exc
    if not isinstance(x,dict): raise ValidationError(f'{name}: objeto esperado')
    return x


async def _upload(up:UploadFile, label:str)->tuple[bytes,str]:
    if not isinstance(up,UploadFile) or not up.filename:
        raise ValidationError(f'{label}: arquivo ausente')
    name=up.filename.replace('\\','/').split('/')[-1]
    if not name.lower().endswith(('.csv','.xlsx')):
        raise ValidationError(f'{label}: somente CSV e XLSX')
    data=await up.read(MAX_UPLOAD_BYTES+1)
    if len(data)>MAX_UPLOAD_BYTES:
        raise ValidationError(f'{label}: arquivo acima de 15 MB')
    return data,name


def _inspect_bytes(data:bytes,name:str,sheet:str|None,header_line:int,delimiter:str):
    sheets=list_sheets(data,name)
    if sheet is None or sheet not in sheets:
        sheet=sheets[0] if sheets else 'CSV'
    try:
        table=read_table(data,name,sheet=sheet,header_line=header_line,delimiter=delimiter)
    except ValidationError as exc:
        # Permite trocar a aba ou a linha de cabeçalho sem ter que reenviar o Excel.
        if not any(part in str(exc) for part in ('Cabeçalho não encontrado','Sem lançamentos após o cabeçalho')):
            raise
        return {'name':name,'sha256':__import__('hashlib').sha256(data).hexdigest(),
                'sheet':sheet,'sheets':sheets,'header_line':header_line,
                'delimiter':delimiter,'headers':[],'row_count':0,'preview':[],
                'warning':str(exc)}
    return {'name':name,'sha256':table.sha256,'sheet':table.sheet,'sheets':sheets,
            'header_line':header_line,'delimiter':delimiter,'headers':table.columns,
            'row_count':len(table.entries),'preview':[{'line':line,'data':r} for line,r in table.entries[:5]]}


@app.post('/api/inspect')
async def inspect(request:Request):
    _session(request,True)
    try:
        form=await request.form(max_files=1,max_fields=6)
        f=form.get('file')
        if not isinstance(f,UploadFile): raise ValidationError('Arquivo ausente')
        data,name=await _upload(f,'Origem')
        sheet=str(form.get('sheet') or '') or None
        header_line=int(str(form.get('header_line') or '1'))
        delimiter=str(form.get('delimiter') or 'auto')
        if not 1<=header_line<=100: raise ValidationError('Cabeçalho deve estar entre as linhas 1 e 100')
        if delimiter not in ('auto',';',',','\t','|'): raise ValidationError('Separador inválido')
        return _inspect_bytes(data,name,sheet,header_line,delimiter)
    except (ValidationError,ValueError,KeyError,zipfile.BadZipFile,UnicodeError) as e:
        raise HTTPException(422,str(e)) from e
    finally:
        if 'form' in locals():
            await form.close()


# As fontes sintéticas são fornecidas somente para testes, nunca são identificadas como clientes reais.
DEMO_F=('empresa;estabelecimento;competencia;codigo;valor;documento\n'
        'DEMO001;MATRIZ;2026-01;5000;1.250,00;F-001\nDEMO001;MATRIZ;2026-01;1402;100,00;F-002\n'
        'DEMO001;MATRIZ;2026-02;5000;2.000,00;F-003\nDEMO001;MATRIZ;2026-02;1402;50,00;F-004\n').encode()
DEMO_C=('empresa;estabelecimento;competencia;codigo;valor;documento\n'
        'DEMO001;MATRIZ;2026-01;408;1250,00;F-001\nDEMO001;MATRIZ;2026-01;417;100,00;F-002\n'
        'DEMO001;MATRIZ;2026-02;408;2000,00;F-003\nDEMO001;MATRIZ;2026-02;417;45,00;F-004\n').encode()
DEMO_SCOPE={'empresa':'DEMO001','estabelecimento':'MATRIZ','inicio':'2026-01','fim':'2026-02'}
DEMO_RULES=[{'grupo':'Vendas','codigos_fiscais':'5000','contas_contabeis':'408','sinal_fiscal':1,'sinal_contabil':1,'operacional':True},
            {'grupo':'Devoluções','codigos_fiscais':'1402','contas_contabeis':'417','sinal_fiscal':1,'sinal_contabil':1,'operacional':True}]
COLS={k:k for k in ('empresa','estabelecimento','competencia','codigo','valor','documento')}


def _json_number(d:Decimal):
    return format(d,'f')


def _formatted_result(result:dict,rid:str,meta:dict)->dict:
    # Decimal transmitido como STRING: nunca usar número binário de ponto flutuante para reais.
    rows=[]
    rules={r['grupo']:r for r in result['evidencia']['regras']}
    doc_groups={}
    for x in result['documentos']:
        key=(x['competencia'],x['grupo'])
        if x['documento']:
            doc_groups.setdefault(key,[]).append(x['documento'])
    for x in result['resumo']:
        rule=rules[x['grupo']]
        status={'CONCILIADO':'conciliado','DIFERENÇA':'divergente','FALTA FONTE':'ausente',
                'SEM EVIDÊNCIA':'sem_evidencia'}[x['status']]
        docs=doc_groups.get((x['competencia'],x['grupo']),[])
        rows.append({'id':f"{x['competencia']}:{x['grupo']}", 'period':x['competencia'], 'category':x['grupo'],
                     'fiscalCode':'; '.join(rule['codigos_fiscais']),'accountCode':'; '.join(rule['contas_contabeis']),
                     'fiscal':_json_number(x['fiscal']),'accounting':_json_number(x['contabil']),
                     'difference':_json_number(x['diferenca']), 'status':status,
                     'fiscalRows':x['linhas_fiscais'],'accountingRows':x['linhas_contabeis'],
                     'documents':', '.join(dict.fromkeys(docs[:12]))+(' …' if len(docs)>12 else ''),
                     'operational':x['operacional']})
    warnings=result['avisos']
    return {'report_id':rid,'rows':rows,'warnings':warnings,
            'ignored_count':len(result['excluidos']),
            'manifest':result['evidencia'],
            'documentCount':len(result['documentos']),
            'records':sum(x['linhas_lidas'] for x in result['evidencia']['fontes']),
            'sourceNames':{'fiscal':result['evidencia']['fontes'][0]['arquivo'],
                           'contabil':result['evidencia']['fontes'][1]['arquivo']},
            'when':result['evidencia']['gerado_em_utc'], 'mode':meta['mode']}


def _put_report(sid:str,result:dict,meta:dict)->dict:
    package=export_zip(result)
    if len(package)>MAX_REPORT_BYTES:
        raise ValidationError('Relatório excedeu o limite de memória de 70 MB')
    rid=secrets.token_urlsafe(24)
    with _LOCK:
        _REPORTS[rid]={'sid':sid,'created':time.monotonic(),'package':package}
    _clean()
    return _formatted_result(result,rid,meta)


@app.get('/api/demo')
async def demo(request:Request):
    sid=_session(request)
    result=reconcile(read_table(DEMO_F,'fiscal_exemplo.csv'),read_table(DEMO_C,'contabil_exemplo.csv'),
                     COLS,COLS,DEMO_SCOPE,DEMO_RULES)
    return _put_report(sid,result,{'mode':'demo'})


@app.post('/api/reconcile')
async def run(request:Request):
    sid=_session(request,True)
    try:
        form=await request.form(max_files=2,max_fields=8)
        params=_require_form_map(str(form.get('params') or '{}'),'Parâmetros')
        if params.get('confirmed') is not True:
            raise ValidationError('Confirmação explícita de escopo e regras é obrigatória')
        scope=params.get('scope');rules=params.get('rules');column_map=params.get('columns')
        if not isinstance(scope,dict) or not isinstance(rules,list) or not isinstance(column_map,dict):
            raise ValidationError('Escopo, regras e mapeamentos devem ser fornecidos')
        if len(rules)>150:raise ValidationError('Limite de regras excedido')
        validate_rules(rules)
        for part in ('fiscal','contabil'):
            if not isinstance(column_map.get(part),dict):
                raise ValidationError(f'Colunas não mapeadas: {part}')
        f=form.get('fiscal'); c=form.get('contabil')
        if not isinstance(f,UploadFile) or not isinstance(c,UploadFile):
            raise ValidationError('Os arquivos fiscal e contábil são obrigatórios')
        fb,fn=await _upload(f,'Fiscal');cb,cn=await _upload(c,'Contábil')
        options=params.get('source_options',{})
        if not isinstance(options,dict):raise ValidationError('Opções de fontes inválidas')
        def table(b,name,typ):
            cfg=options.get(typ,{})
            if not isinstance(cfg,dict):raise ValidationError(f'Opções inválidas: {typ}')
            sheet=str(cfg.get('sheet','CSV'))
            line=int(cfg.get('header_line',1))
            delim=str(cfg.get('delimiter','auto'))
            if not 1<=line<=100:raise ValidationError('Linha de cabeçalho fora do intervalo')
            if delim not in ('auto',';',',','\t','|'):raise ValidationError('Separador desconhecido')
            return read_table(b,name,sheet=sheet,header_line=line,delimiter=delim)
        fiscal=table(fb,fn,'fiscal');contabil=table(cb,cn,'contabil')
        loc=params.get('locale',{})
        if not isinstance(loc,dict):raise ValidationError('Parâmetros decimais inválidos')
        result=reconcile(fiscal,contabil,column_map['fiscal'],column_map['contabil'],scope,rules,
                         locale_fiscal=str(loc.get('fiscal','BR')),locale_contabil=str(loc.get('contabil','BR')))
        return _put_report(sid,result,{'mode':'user'})
    except (ValidationError,ValueError,KeyError,zipfile.BadZipFile,UnicodeError) as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:
        if 'form' in locals():
            await form.close()


@app.post('/api/dominio/inspect')
async def dominio_inspect(request: Request):
    _session(request, True)
    try:
        form = await request.form(max_files=1, max_fields=3)
        up = form.get('file')
        kind = str(form.get('kind') or '')
        if kind not in ('fiscal','contabil'):
            raise ValidationError('Selecione origem fiscal ou contábil')
        if not isinstance(up, UploadFile):
            raise ValidationError('Arquivo PDF não recebido')
        if not (up.filename or '').lower().endswith('.pdf'):
            raise ValidationError('Envie um PDF nativo do sistema contábil')
        raw = await up.read(MAX_UPLOAD_BYTES+1)
        if len(raw)>MAX_UPLOAD_BYTES:
            raise ValidationError('PDF acima de 15 MB')
        return present(parse_dominio_pdf(raw, up.filename, kind))
    except (ValidationError, ValueError) as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:
        if 'form' in locals():
            await form.close()


@app.post('/api/dominio/reconcile')
async def dominio_run(request: Request):
    sid = _session(request, True)
    try:
        form = await request.form(max_files=2,max_fields=5)
        params = _require_form_map(str(form.get('params') or '{}'),'Parâmetros PDF')
        f, c = form.get('fiscal'), form.get('contabil')
        if not isinstance(f, UploadFile) or not isinstance(c, UploadFile):
            raise ValidationError('Os dois PDFs são obrigatórios')
        if not (f.filename or '').lower().endswith('.pdf') or not (c.filename or '').lower().endswith('.pdf'):
            raise ValidationError('Use dois PDFs nativos do sistema contábil')
        raw_f=await f.read(MAX_UPLOAD_BYTES+1)
        raw_c=await c.read(MAX_UPLOAD_BYTES+1)
        if max(len(raw_f),len(raw_c))>MAX_UPLOAD_BYTES:
            raise ValidationError('Arquivo acima de 15 MB')
        fiscal=parse_dominio_pdf(raw_f,f.filename,'fiscal')
        contabil=parse_dominio_pdf(raw_c,c.filename,'contabil')
        result,package=reconcile_total_period(fiscal,contabil,
          confirmed_rules=params.get('confirmed_rules') is True,
          confirmed_scope=params.get('confirmed_scope') is True,
          scope_start=str(params.get('start') or ''),
          scope_end=str(params.get('end') or ''))
        if len(package)>MAX_REPORT_BYTES:
            raise ValidationError('Evidências acima do limite')
        rid=secrets.token_urlsafe(24)
        with _LOCK:
            _REPORTS[rid]={'sid':sid,'created':time.monotonic(),'package':package}
        _clean()
        result['report_id']=rid
        return result
    except (ValidationError,ValueError) as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:
        if 'form' in locals():
            await form.close()


@app.get('/api/export/{report_id}')
async def export(report_id:str,request:Request):
    sid=_session(request)
    with _LOCK:
        report=_REPORTS.get(report_id)
        if not report or report['sid']!=sid:
            raise HTTPException(404,'Relatório indisponível ou expirado')
        data=report['package']
    return StreamingResponse(io.BytesIO(data),media_type='application/zip',headers={
        'Content-Disposition':'attachment; filename="dmf_conferencia_evidencias.zip"'})


@app.get('/api/health')
async def health():
    # v3.0.72.6: 'ocioso_s' = segundos desde o último pedido de alguém (o vigia só atualiza com o sistema parado)
    # v3.0.221: a versão é lida na hora, a cada pedido — _VERSAO (lida na importação) ficava defasada quando o
    # vigia escrevia versao.txt depois de o servidor já ter subido, e o vigia confiava nesse valor defasado.
    return {'status':'ok','engine':'0.1.0','auth':'login' if _SV.servidor() else 'local-only',
            'ocioso_s':int(time.monotonic()-_ULTIMO_PEDIDO[0]),'versao':_versao()}

if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8501,log_level='warning',access_log=False)

# Leitores e armazenamento local por empresa (v0.6)
from hub_api import router as hub_router
app.include_router(hub_router)

# v0.7 - Cadastros e Plano de Contas por empresa
from hub_setup import router as setup_router
app.include_router(setup_router)

@app.get("/cadastros")
async def cadastros(request: Request):
    # v3.0.184: a tela antiga de cadastros (visual do DMF Hub) foi aposentada; empresa, plano e contas bancárias ficam
    # em Conciliação › Configuração. A tela antiga continua em /cadastros-antigo enquanto houver quem precise.
    from fastapi.responses import RedirectResponse
    q = request.url.query
    return RedirectResponse('/conciliar' + ('?' + q if q else ''), status_code=307)


@app.get("/cadastros-antigo")
async def cadastros_antigo():
    return FileResponse(ROOT/"cadastros.html", media_type="text/html")

from hub_v08 import router as v08_router
app.include_router(v08_router)

@app.get("/workspace")
async def workspace():
    return FileResponse(ROOT/"workspace.html",media_type="text/html")

# v1.0.8 — tela única de conciliação (extrato × financeiro), usa as rotas existentes.
@app.get("/conciliar")
async def conciliar():
    return FileResponse(ROOT/"conciliar.html",media_type="text/html")

from hub_v1 import router as v1_router
app.include_router(v1_router)

# v1.0.2 — séries mensais derivadas exclusivamente de fechamentos importados.
from radar_history import router as radar_history_router
app.include_router(radar_history_router)

# Evolução v1.0.3: diagnóstico sem mutação e prévia financeira
from hub_quality_v103 import router as quality_router
app.include_router(quality_router)

from hub_crosscheck_v104 import router as crosscheck_v104_router
app.include_router(crosscheck_v104_router)

# v1.0.6 — índice somente leitura das importações, isolado por empresa.
from hub_import_flow_v106 import router as import_flow_router
app.include_router(import_flow_router)

# v1.0.7 – confronto com decisões humanas e livros fiscais Domínio.
from hub_review_v107 import router as review_v107_router
from hub_fiscal_docs_v107 import router as fiscal_docs_v107_router
app.include_router(review_v107_router)
app.include_router(fiscal_docs_v107_router)

# v1.0.9 — motor contábil: parametrização, notas Domínio, lançamentos sugeridos e exportação.
from hub_motor_v109 import router as motor_v109_router
app.include_router(motor_v109_router)
from pendencias_909_v3211 import router as pendencias_909_router
app.include_router(pendencias_909_router)

# v1.1 — Radar 360 v2: painel de apresentação dos números (DRE mês a mês, patrimônio, indicadores).
from radar_v2 import router as radar_v2_router
app.include_router(radar_v2_router)

@app.get("/radar")
async def radar_page():
    return FileResponse(ROOT/"radar.html",media_type="text/html")

# v1.2 — Demonstrativos contábeis (DRE a partir do Balancete) e gestão dos relatórios importados.
from demonstrativos_v1 import router as demonstrativos_router
from sped_provisao_v327 import router as sped_provisao_router
app.include_router(sped_provisao_router)
app.include_router(demonstrativos_router)

@app.get("/provisao")
async def provisao_page():
    return FileResponse(ROOT/"provisao.html",media_type="text/html")

@app.get("/demonstrativos")
async def demonstrativos_page():
    return FileResponse(ROOT/"demonstrativos.html",media_type="text/html")

@app.get("/empresa")
async def empresa_page():
    return FileResponse(ROOT/"inicio.html",media_type="text/html")
from empresas_v1 import router as empresas_v1_router
app.include_router(empresas_v1_router)

# v1.3 — Conciliador de Razão: débitos × créditos de uma conta a partir do Razão da Domínio.
from razao_v14 import router as razao_v14_router
app.include_router(razao_v14_router)
from dre_cc_v3114 import router as _dre_cc_router   # v3.0.114: DRE por centro de custo (lançamentos com CC)
app.include_router(_dre_cc_router)

# v1.4 — perfil público da empresa (CNAE/atividade) para o painel.
from perfil_v15 import router as perfil_v15_router
app.include_router(perfil_v15_router)

# v1.9 — fechamento do mês (checklist, saldo do banco × Balancete, carteira) e busca em todas as fontes.
from fechamento_v19 import router as fechamento_v19_router
app.include_router(fechamento_v19_router)
from financeiro_unico_v19 import router as financeiro_unico_router
app.include_router(financeiro_unico_router)
from arquivos_v194 import router as arquivos_v194_router
app.include_router(arquivos_v194_router)
from contas_v195 import router as contas_v195_router
app.include_router(contas_v195_router)
from agentes_v196 import router as agentes_v196_router
app.include_router(agentes_v196_router)
from layouts_v197 import router as layouts_v197_router
app.include_router(layouts_v197_router)
from pergunte_v197 import router as pergunte_v197_router
app.include_router(pergunte_v197_router)

@app.get("/razao")
async def razao_page():
    return FileResponse(ROOT/"razao.html",media_type="text/html")


@app.get("/agentes")
async def agentes_page():
    return FileResponse(ROOT/"agentes.html",media_type="text/html")

# v1.9.8 — Controle de documentos da carteira e auditoria da ECD.
from controle_v198 import router as controle_v198_router
app.include_router(controle_v198_router)
from ecd_v198 import router as ecd_v198_router
app.include_router(ecd_v198_router)
from escritorio_v199 import router as escritorio_v199_router
app.include_router(escritorio_v199_router)
from fiscal_regras_v199 import router as fiscal_regras_v199_router
app.include_router(fiscal_regras_v199_router)
from folha_v199 import router as folha_v199_router
app.include_router(folha_v199_router)
from darf_v301 import router as darf_v301_router, ATIVO as _DARF_ATIVO
if _DARF_ATIVO:   # guardado: importação de DARF desligada por enquanto
    app.include_router(darf_v301_router)
from socios_v200 import router as socios_v200_router
app.include_router(socios_v200_router)
from apuracao_v200 import router as apuracao_v200_router
app.include_router(apuracao_v200_router)
from calendario_v200 import router as calendario_v200_router
app.include_router(calendario_v200_router)
from ensinar_v202 import router as ensinar_v202_router     # v2.0.2: ensinar a ler um arquivo que falhou
app.include_router(ensinar_v202_router)
app.include_router(_SV.router)                                # v2.1.0: login e usuários (modo servidor)
from acesso_v301 import router as _acesso_router                    # v3.0.1: empresas que cada usuário enxerga
app.include_router(_acesso_router)
from ferramentas_v301 import router as _ferramentas_router   # v3.0.1: ferramentas que cada usuário vê
app.include_router(_ferramentas_router)
from contas_balancete_v301 import router as _contas_bal_router   # v3.0.1: contas do balancete conciliadas no mês
app.include_router(_contas_bal_router)
import conta_v320 as _CT                                          # v3.0.20: convite, nova senha e duas etapas
app.include_router(_CT.router)
@app.get('/ativar')
async def ativar_page():
    return FileResponse(ROOT/'entrar.html',media_type='text/html')
@app.get('/redefinir')
async def redefinir_page():
    return FileResponse(ROOT/'entrar.html',media_type='text/html')
from razao_cruzamento_v320 import router as _razao_cruz_router   # v3.0.20: Razão — cruzamento entre contas
app.include_router(_razao_cruz_router)


@app.get('/entrar')
async def entrar_page():
    return FileResponse(ROOT/'entrar.html',media_type='text/html')


@app.get('/usuarios')
async def usuarios_page():
    return FileResponse(ROOT/'usuarios.html',media_type='text/html')


@app.get('/configuracoes')
async def configuracoes_page():
    # v3.0.221: hub Configurações (UI/UX v3.0.220) — só reúne atalhos; nenhuma tela foi movida.
    return FileResponse(ROOT/'configuracoes.html',media_type='text/html')

@app.get("/calendario")
async def calendario_page():
    return FileResponse(ROOT/"calendario.html",media_type="text/html")

@app.get("/apuracao")
async def apuracao_page():
    return FileResponse(ROOT/"apuracao.html",media_type="text/html")
from extrato_unico_v1910 import router as extrato_unico_router
app.include_router(extrato_unico_router)


@app.get("/controle")
async def controle_page():
    return FileResponse(ROOT/"controle.html",media_type="text/html")


@app.get("/carteira")
async def carteira_page():
    return FileResponse(ROOT/"carteira.html",media_type="text/html")


@app.get("/ecd")
async def ecd_page():
    return FileResponse(ROOT/"ecd.html",media_type="text/html")


from hospital_v330 import router as _hospital_router   # v3.0.30 (hospital): controladoria hospitalar (só administrador, só na empresa do hospital)
app.include_router(_hospital_router)
from diario_titulos_v339 import router as _diario_router   # v3.0.39: Diário de Títulos (complementa históricos)
app.include_router(_diario_router)
from notas_mv_v353 import router as _notas_mv_router   # v3.0.53: notas de entrada do SoulMV → planilha da Domínio
app.include_router(_notas_mv_router)
from provisao_xml_v356 import router as _prov_xml_router   # v3.0.56: provisão pelos XML (NF-e, NFS-e, CT-e)
app.include_router(_prov_xml_router)
from contas_novas_v358 import router as _contas_novas_router   # v3.0.58: contas novas → TXT do plano na Domínio
app.include_router(_contas_novas_router)
from carteira_v3106 import router as _carteira_router   # v3.0.106: carteira da equipe (controle de carteira)
app.include_router(_carteira_router)
from vero_voo_v3108 import router as _vero_voo_router   # v3.0.108: administrador faz o Vero voar na tela de um usuário
app.include_router(_vero_voo_router)
from controladoria_dominio_v3105 import router as _ctdom_router   # v3.0.105: Controladoria só com Balancete + Razão
app.include_router(_ctdom_router)
from centro_custo_conc_v3104 import router as _ccc_router   # v3.0.104: centro de custo nos lançamentos da conciliação
app.include_router(_ccc_router)
from realinhar_contas_v3098 import router as _realinhar_router   # v3.0.98: contas novas × plano reimportado da Domínio
app.include_router(_realinhar_router)
from controladoria_natureza_v3099 import router as _natureza_router   # v3.0.99: CAPEX × OPEX e composição pelo Razão
app.include_router(_natureza_router)
from fornecedores_pagos_v364 import router as _forn_pagos_router   # v3.0.64: pago × em aberto em Fornecedores
app.include_router(_forn_pagos_router)
from financeiro_compartilhado_v368 import router as _fin_comp_router   # v3.0.68: um financeiro para várias contas
app.include_router(_fin_comp_router)
from lote_zip_v369 import router as _lote_zip_router   # v3.0.69: zip no Importar arquivos do mês
app.include_router(_lote_zip_router)
from controladoria_v370 import router as _ctrl_router   # v3.0.70: Controladoria (visão gerencial)
app.include_router(_ctrl_router)
from controladoria_balancete_v372 import router as _ctrl_bal_router   # v3.0.72: balancete da Domínio com composição e CC
app.include_router(_ctrl_bal_router)
from layouts_fila_v374 import router as _layouts_router   # v3.0.74: fila de layouts novos (aprovar/recusar)
app.include_router(_layouts_router)
import auditor_v376 as _AUD                                  # v3.0.76: Saldovera Auditor (/auditor)
app.include_router(_AUD.router)
from uso_v387 import router as _uso_router              # v3.0.87: uso das telas e erros de JS (sem dado de empresa)
app.include_router(_uso_router)
from lanc_anteriores_v3122 import router as _lanc_ant_router   # v3.0.122: lançamentos anteriores da Domínio como fonte de natureza
app.include_router(_lanc_ant_router)
from previa_balancete_v3127 import router as _previa_router   # v3.0.127: prévia do balancete antes de gerar o arquivo
app.include_router(_previa_router)
from export_consolidado_v3130 import router as _consol_router   # v3.0.130: um arquivo com todas as contas do período
app.include_router(_consol_router)
from partes_relacionadas_v3131 import router as _pr_router   # v3.0.131: empresas do grupo / partes relacionadas
app.include_router(_pr_router)
from revisao_v3135 import router as _revisao_router   # v3.0.135: Revisão do fechamento (saldo explicado; só leitura)
app.include_router(_revisao_router)
from documentos_v3137 import router as _docs_router   # v3.0.137: excluir documentos guardados (um ou vários)
app.include_router(_docs_router)
import portal_v3148 as _PORTAL   # v3.0.148: portal do cliente (consulta, por empresa e por mês publicado)
app.include_router(_PORTAL.router)
@app.get('/portal')
def portal_page():
    return FileResponse(ROOT/'portal.html',media_type='text/html')
import escritorios_v3165 as _ESCR   # v3.0.165: separar as empresas por escritório
app.include_router(_ESCR.router)
import sieg_v3164 as _SIEG   # v3.0.164: buscar no SIEG os XML das notas (API para clientes SIEG, modo direto)
app.include_router(_SIEG.router)
import bens_patrimonio_v3176 as _BENS   # v3.0.176: bens do imobilizado no leiaute PMBEM do Patrimônio da Domínio
app.include_router(_BENS.router)
import sieg_auto_v3180 as _SIEGA   # v3.0.180: busca automática diária no SIEG por empresa habilitada
app.include_router(_SIEGA.router)
import recusas_v3180 as _RECUSAS   # v3.0.180: importações recusadas para o administrador
app.include_router(_RECUSAS.router)
import visoes_v3196 as _VISOES   # v3.0.196: visões da empresa (conjuntos de dados lado a lado, sem um apagar o outro)
app.include_router(_VISOES.router)
import rtc_v3154 as _RTC   # v3.0.154: tabelas oficiais IBS/CBS da Receita (consulta; conferência nas notas XML)
app.include_router(_RTC.router)
import reforma_v3153 as _REFORMA   # v3.0.153: simulador IBS/CBS (parâmetros do usuário, memória de cálculo)
app.include_router(_REFORMA.router)
import normas_v3150 as _NORMAS   # v3.0.150: base interna de normas (textos oficiais importados, por versão e vigência)
app.include_router(_NORMAS.router)
@app.get('/normas')
def normas_page():
    return FileResponse(ROOT/'normas.html',media_type='text/html')
import entrada_v3143 as _ENT   # v3.0.143: pasta de entrada (importa sozinho os relatórios da Domínio salvos nela)
app.include_router(_ENT.router)
import mv_entradas_v3161 as _MVENT   # v3.0.161: produtos das notas pelo relatório Entradas de Produtos do MV (sem XML)
app.include_router(_MVENT.router)
import convenios_rotas_v3189 as _CONV   # v3.0.189: Saldovera Saúde › Convênios (demonstrativo de pagamento TISS × extrato do banco)
app.include_router(_CONV.router)
@app.get('/convenios')
def convenios_page():
    return FileResponse(ROOT/'convenios.html',media_type='text/html')
@app.get('/saude')
def saude_page():   # v3.0.189: entrada do Saldovera Saúde (esfera separada da contabilidade)
    return FileResponse(ROOT/'saude.html',media_type='text/html')
import folha_lanc_v3199 as _FOLHAL   # v3.0.199: Provisões › Folha de pagamento (relatórios da folha viram lançamentos)
app.include_router(_FOLHAL.router)
import estoque_razao_v3201 as _ESTQ   # v3.0.201: conciliador de estoque (relatório do cliente × Razão da conta de estoque)
app.include_router(_ESTQ.router)
import logo_empresa_v3203 as _LOGO   # v3.0.203: logo da empresa no Book de Resultados
app.include_router(_LOGO.router)
import saude_rotas_v3190 as _SAUDE   # v3.0.190: glosas por motivo, contas sem retorno, caixa projetado, relatório do diretor
app.include_router(_SAUDE.router)
def _pagina_saude(arq):   # sem parâmetro na função servida: o nome do arquivo não pode vir do endereço
    def _f():
        return FileResponse(ROOT/arq, media_type='text/html')
    return _f
for _rota_s, _arq_s in (('/saude/glosas', 'saude_glosas.html'), ('/saude/retorno', 'saude_retorno.html'),
                        ('/saude/caixa', 'saude_caixa.html'), ('/saude/relatorio', 'saude_relatorio.html')):
    app.add_api_route(_rota_s, _pagina_saude(_arq_s), methods=['GET'], include_in_schema=False)

@app.get("/revisao")
async def revisao_page():
    return FileResponse(ROOT/"revisao.html",media_type="text/html")
