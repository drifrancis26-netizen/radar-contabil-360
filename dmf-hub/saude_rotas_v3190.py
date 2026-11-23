"""v3.0.190: Saldovera Saúde — rotas de Glosas, Contas sem retorno, Caixa projetado e Relatório do diretor.
A regra está em saude_v3190 (puro) e saude_dados_v3190 (guarda e painéis). Nada é lançado, baixado, cobrado nem pago.

GET    /api/v3190/company/{id}/glosas?inicio=&fim=
POST   /api/v3190/company/{id}/glosas/importar                 XML do Demonstrativo de Análise de Conta (exige o token da tela)
DELETE /api/v3190/company/{id}/glosas/{registro}/{numero}
GET    /api/v3190/company/{id}/retorno
POST   /api/v3190/company/{id}/retorno/enviado                 um lote/protocolo enviado
POST   /api/v3190/company/{id}/retorno/planilha                várias linhas coladas (tudo ou nada)
DELETE /api/v3190/company/{id}/retorno/enviado/{n}
GET    /api/v3190/company/{id}/caixa?saida=&outras=&prazo=
GET    /api/v3190/company/{id}/relatorio?inicio=&fim=
"""
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request, UploadFile

import convenios_dados_v3189 as G
import convenios_rotas_v3189 as R
import convenios_v3189 as C
import saude_dados_v3190 as SD

router = APIRouter(prefix='/api/v3190', tags=['saldovera saúde'])


async def _json(req):
    try:
        o = await req.json()
    except Exception:
        o = None
    if not isinstance(o, dict):
        raise HTTPException(422, 'Envie os dados do formulário.')
    return o


def _guardar(cid, sha, raw):
    from hub_api import STORE
    pasta = STORE / 'saude' / cid
    pasta.mkdir(parents=True, exist_ok=True)
    alvo = pasta / f'{sha}.xml'
    if not alvo.exists():
        alvo.write_bytes(raw)


@router.get('/company/{company_id}/glosas')
def r_glosas(company_id: str, req: Request, inicio: str = '', fim: str = ''):
    cid, _db = R._ctx(req, company_id)
    R._periodo(inicio, fim)
    with _db() as db:
        return SD.glosas_painel(db, cid, inicio, fim)


@router.post('/company/{company_id}/glosas/importar')
async def r_glosas_importar(company_id: str, req: Request, file: UploadFile):
    cid, _db = R._ctx(req, company_id, True)
    raw = await file.read(C.MAX_BYTES + 1)
    if len(raw) > C.MAX_BYTES:
        raise HTTPException(413, 'Arquivo grande demais para um demonstrativo.')
    from starlette.concurrency import run_in_threadpool

    def _faz():
        with _db() as db:
            r = SD.importar_analise(db, cid, raw, file.filename or '')
        _guardar(cid, r['sha256'], raw)
        return r
    try:
        return await run_in_threadpool(_faz)
    except G.Conflito as e:
        raise HTTPException(409, str(e))
    except C.ArquivoRecusado as e:
        raise HTTPException(422, str(e))


@router.delete('/company/{company_id}/glosas/{registro_ans}/{numero}')
def r_glosas_excluir(company_id: str, registro_ans: str, numero: str, req: Request):
    cid, _db = R._ctx(req, company_id, True)
    if not (R._CHAVE.fullmatch(registro_ans) and R._CHAVE.fullmatch(numero)):
        raise HTTPException(422, 'Demonstrativo inválido.')
    with _db() as db:
        if not SD.excluir_analise(db, cid, registro_ans, numero):
            raise HTTPException(404, 'Demonstrativo não encontrado.')
    return {'ok': True}


@router.get('/company/{company_id}/retorno')
def r_retorno(company_id: str, req: Request):
    cid, _db = R._ctx(req, company_id)
    with _db() as db:
        return SD.retorno_painel(db, cid)


@router.post('/company/{company_id}/retorno/enviado')
async def r_enviado(company_id: str, req: Request):
    cid, _db = R._ctx(req, company_id, True)
    o = await _json(req)
    try:
        with _db() as db:
            return SD.adicionar_enviado(db, cid, o, R._quem(req))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post('/company/{company_id}/retorno/planilha')
async def r_planilha(company_id: str, req: Request):
    cid, _db = R._ctx(req, company_id, True)
    o = await _json(req)
    texto = str(o.get('texto') or '')
    if len(texto) > 500_000:
        raise HTTPException(413, 'Texto grande demais; envie em partes.')
    try:
        with _db() as db:
            return SD.importar_enviados(db, cid, texto, R._quem(req))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.delete('/company/{company_id}/retorno/enviado/{n}')
def r_enviado_excluir(company_id: str, n: int, req: Request):
    cid, _db = R._ctx(req, company_id, True)
    with _db() as db:
        if not SD.excluir_enviado(db, cid, n):
            raise HTTPException(404, 'Linha não encontrada.')
    return {'ok': True}


def _valor_param(s, nome):
    if s in (None, ''):
        return None
    try:
        v = Decimal(str(s).replace(',', '.')).quantize(Decimal('0.01'))
    except InvalidOperation:
        raise HTTPException(422, f'{nome} inválido.')
    if v < 0 or v > Decimal('999999999'):
        raise HTTPException(422, f'{nome} fora do intervalo.')
    return v


@router.get('/company/{company_id}/caixa')
def r_caixa(company_id: str, req: Request, saida: str = '', outras: str = '', prazo: str = ''):
    cid, _db = R._ctx(req, company_id)
    p = None
    if prazo:
        if not prazo.isdigit() or not (1 <= int(prazo) <= 365):
            raise HTTPException(422, 'Prazo entre 1 e 365 dias.')
        p = int(prazo)
    with _db() as db:
        return SD.caixa_painel(db, cid, None, _valor_param(saida, 'Saídas por semana'), _valor_param(outras, 'Outras entradas por semana'), p)


@router.get('/company/{company_id}/relatorio')
def r_relatorio(company_id: str, req: Request, inicio: str = '', fim: str = ''):
    cid, _db = R._ctx(req, company_id)
    R._periodo(inicio, fim)
    with _db() as db:
        return SD.relatorio(db, cid, inicio, fim)
