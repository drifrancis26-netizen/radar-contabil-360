"""v3.0.189 (em construção): Convênios — rotas. A regra está em convenios_v3189 (leitor) e convenios_dados_v3189 (guarda e painel).

GET|POST /api/v3189/company/{id}/saude                      a empresa abre direto no Saldovera Saúde? (interruptor)
GET    /api/v3189/company/{id}/convenios?inicio=&fim=        painel do período (datas de pagamento)
POST   /api/v3189/company/{id}/convenios/importar            XML do Demonstrativo de Pagamento TISS (exige o token da tela)
POST   /api/v3189/company/{id}/convenios/decisao             confirmação humana: recebido | cobrar | '' (desfaz)
DELETE /api/v3189/company/{id}/convenios/{registro}/{numero} exclui um demonstrativo importado

O XML original fica em <dados>/convenios/<empresa>/<sha256>.xml, sem alteração. Nada é lançado nem baixado.
"""
import re

from fastapi import APIRouter, HTTPException, Request, UploadFile

import convenios_dados_v3189 as G
import convenios_v3189 as C

router = APIRouter(prefix='/api/v3189', tags=['convênios'])
MAX = C.MAX_BYTES
_DATA = re.compile(r'\d{4}-\d{2}-\d{2}')
_CHAVE = re.compile(r'[A-Za-z0-9._-]{1,40}')


def _ctx(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, gravar)
    return only(company_id), _db


def _quem(req):
    try:
        import acesso_v301
        u = acesso_v301.usuario(req)
    except Exception:
        u = None
    return (u or {}).get('nome') or (u or {}).get('email') or 'Este computador'


def _periodo(inicio, fim):
    if not (_DATA.fullmatch(inicio or '') and _DATA.fullmatch(fim or '')) or fim < inicio:
        raise HTTPException(422, 'Informe o período (data inicial e final).')
    try:
        from datetime import date
        d0, d1 = date.fromisoformat(inicio), date.fromisoformat(fim)
    except ValueError:
        raise HTTPException(422, 'Período com data inválida.')
    if (d1 - d0).days > 366:
        raise HTTPException(422, 'O período aceita até um ano.')


def _guardar_original(cid, sha, raw):
    from hub_api import STORE
    pasta = STORE / 'convenios' / cid
    pasta.mkdir(parents=True, exist_ok=True)
    alvo = pasta / f'{sha}.xml'
    if not alvo.exists():
        alvo.write_bytes(raw)


@router.get('/company/{company_id}/saude')
def r_saude(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        return {'ativa': G.saude_ativa(db, cid)}


@router.post('/company/{company_id}/saude')
async def r_saude_definir(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    try:
        o = await req.json()
    except Exception:
        o = None
    if not isinstance(o, dict) or not isinstance(o.get('ativa'), bool):
        raise HTTPException(422, 'Informe se a empresa usa o Saldovera Saúde.')
    with _db() as db:
        return G.saude_definir(db, cid, o['ativa'])


@router.get('/company/{company_id}/convenios')
def r_painel(company_id: str, req: Request, inicio: str = '', fim: str = ''):
    cid, _db = _ctx(req, company_id)
    _periodo(inicio, fim)
    with _db() as db:
        return G.painel(db, cid, inicio, fim)


@router.post('/company/{company_id}/convenios/importar')
async def r_importar(company_id: str, req: Request, file: UploadFile):
    cid, _db = _ctx(req, company_id, True)
    raw = await file.read(MAX + 1)
    if len(raw) > MAX:
        raise HTTPException(413, 'Arquivo grande demais para um demonstrativo de pagamento.')
    from starlette.concurrency import run_in_threadpool

    def _faz():
        with _db() as db:
            r = G.importar(db, cid, raw, file.filename or '')
        _guardar_original(cid, r['sha256'], raw)
        return r
    try:
        return await run_in_threadpool(_faz)
    except G.Conflito as e:
        raise HTTPException(409, str(e))
    except C.ArquivoRecusado as e:
        raise HTTPException(422, str(e))


@router.post('/company/{company_id}/convenios/decisao')
async def r_decisao(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    try:
        o = await req.json()
    except Exception:
        raise HTTPException(422, 'Envie os dados da decisão.')
    if not isinstance(o, dict):
        raise HTTPException(422, 'Envie os dados da decisão.')
    reg, num = str(o.get('registro_ans') or ''), str(o.get('numero') or '')
    if not (_CHAVE.fullmatch(reg) and _CHAVE.fullmatch(num)):
        raise HTTPException(422, 'Demonstrativo inválido.')
    por = _quem(req)
    try:
        with _db() as db:
            return G.decidir(db, cid, reg, num, str(o.get('situacao') or ''), str(o.get('credito_ref') or '')[:120],
                             str(o.get('obs') or ''), por)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.delete('/company/{company_id}/convenios/{registro_ans}/{numero}')
def r_excluir(company_id: str, registro_ans: str, numero: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    if not (_CHAVE.fullmatch(registro_ans) and _CHAVE.fullmatch(numero)):
        raise HTTPException(422, 'Demonstrativo inválido.')
    with _db() as db:
        if not G.excluir(db, cid, registro_ans, numero):
            raise HTTPException(404, 'Demonstrativo não encontrado.')
    return {'ok': True}
