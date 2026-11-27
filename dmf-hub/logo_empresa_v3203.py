"""v3.0.203 — Logo da empresa para o Book de Resultados (Controladoria).

Cada empresa pode ter um logo próprio (PNG ou JPEG), guardado na pasta de dados (fora do programa e fora do Git). O Book o usa
na capa e no trilho das páginas; sem logo, o Book sai como sempre. Não toca em lançamentos nem no banco."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import Response

router = APIRouter(prefix='/api/v22')
MAX = 600 * 1024
TIPOS = {'png': 'image/png', 'jpg': 'image/jpeg'}


def _ctx(req, company_id, gravar=False):
    from hub_api import _local
    from hub_setup import only
    _local(req, gravar)
    return only(company_id)


def _pasta():
    import hub_api
    p = hub_api.STORE / 'logos'
    p.mkdir(parents=True, exist_ok=True)
    return p


def _tipo(raw: bytes):
    if raw[:8] == b'\x89PNG\r\n\x1a\n':
        return 'png'
    if raw[:3] == b'\xff\xd8\xff':
        return 'jpg'
    return None


def _base(cid):
    """v3.0.204 — a visão de uma empresa usa o logo da empresa principal quando não tem um próprio."""
    try:
        import visoes_v3196 as V
        from hub_api import _db
        with _db() as db:
            return V.base_de(db, cid) or cid
    except Exception:
        return cid


def _achar(cid, herdar=True):
    for ext in TIPOS:
        p = _pasta() / f'{cid}.{ext}'
        if p.is_file():
            return p, ext
    if herdar:
        base = _base(cid)
        if base and base != cid:
            return _achar(base, False)
    return None, None


@router.get('/logos')
def rota_lista(req: Request):
    """v3.0.204 — empresas que têm logo (a lista de empresas e a barra de cima mostram o logo no lugar das iniciais)."""
    from hub_api import _local
    _local(req, False)
    ids = {p.stem for p in _pasta().iterdir() if p.is_file() and p.suffix.lstrip('.') in TIPOS}
    try:                                                     # as visões herdam o logo da principal
        import visoes_v3196 as V
        from hub_api import _db
        with _db() as db:
            V._schema(db)
            ids |= {r[0] for r in db.execute('SELECT company_id, base_id FROM empresa_visoes_v3196').fetchall() if r[1] in ids}
    except Exception:
        pass
    return {'ids': sorted(ids)}


@router.get('/company/{company_id}/logo')
def rota_ver(company_id: str, req: Request):
    cid = _ctx(req, company_id)
    p, ext = _achar(cid)
    if not p:
        raise HTTPException(404, 'Esta empresa não tem logo')
    return Response(p.read_bytes(), media_type=TIPOS[ext], headers={'Cache-Control': 'no-store'})


@router.post('/company/{company_id}/logo')
async def rota_gravar(company_id: str, req: Request, file: UploadFile):
    cid = _ctx(req, company_id, True)
    raw = await file.read(MAX + 1)
    if len(raw) > MAX:
        raise HTTPException(413, 'O logo passa de 600 KB. Use uma imagem menor (cerca de 500 × 500 pontos basta).')
    ext = _tipo(raw)
    if not ext:
        raise HTTPException(422, 'Envie o logo em PNG ou JPEG')
    for outro in TIPOS:
        (_pasta() / f'{cid}.{outro}').unlink(missing_ok=True)
    (_pasta() / f'{cid}.{ext}').write_bytes(raw)
    return {'ok': True, 'tipo': ext, 'bytes': len(raw)}


@router.delete('/company/{company_id}/logo')
def rota_apagar(company_id: str, req: Request):
    cid = _ctx(req, company_id, True)
    havia = False
    for ext in TIPOS:
        p = _pasta() / f'{cid}.{ext}'
        if p.is_file():
            p.unlink()
            havia = True
    return {'ok': True, 'havia': havia}
