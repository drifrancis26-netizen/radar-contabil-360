"""v1.9.9 — Dados do escritório (marca própria nos demonstrativos).

Cada escritório que usa o Saldovera cadastra o próprio nome e logotipo; os demonstrativos (DRE, Balanço) passam a sair
com a faixa do escritório no topo e "Elaborado por <escritório>" no rodapé. Sem cadastro, nada muda.
O logotipo fica na pasta de dados (escritorio/logo.*); SVG é aceito só sem scripts nem referências externas."""
from __future__ import annotations

import json
import re

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response

import hub_api
from hub_api import _local

router = APIRouter(prefix='/api/v20')
TIPOS = {'svg': 'image/svg+xml', 'png': 'image/png', 'jpg': 'image/jpeg'}


def _pasta():
    p = hub_api.STORE / 'escritorio'
    p.mkdir(parents=True, exist_ok=True)
    return p


def dados():
    p = _pasta()
    try:
        d = json.loads((p / 'escritorio.json').read_text(encoding='utf-8'))
    except Exception:
        d = {}
    logo = next((ext for ext in TIPOS if (p / f'logo.{ext}').exists()), '')
    return {'nome': d.get('nome', ''), 'rodape': d.get('rodape', ''), 'mostrar': d.get('mostrar', True), 'logo': bool(logo), 'logo_tipo': logo,
            'versao': int((p / f'logo.{logo}').stat().st_mtime) if logo else 0}


@router.get('/escritorio')
def obter(req: Request):
    _local(req, False)
    return dados()


@router.post('/escritorio')
async def salvar(req: Request):
    _local(req)
    obj = await req.json()
    d = {'nome': str(obj.get('nome') or '').strip()[:120], 'rodape': str(obj.get('rodape') or '').strip()[:200], 'mostrar': bool(obj.get('mostrar', True))}
    (_pasta() / 'escritorio.json').write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    return dados()


@router.post('/escritorio/logo')
async def enviar_logo(req: Request, file: UploadFile = File(...)):
    _local(req)
    raw = await file.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise HTTPException(413, 'Logotipo acima de 1 MB')
    if raw.startswith(b'\x89PNG'):
        ext = 'png'
    elif raw[:3] == b'\xff\xd8\xff':
        ext = 'jpg'
    elif b'<svg' in raw[:2000]:
        t = raw.decode('utf-8', 'ignore').lower()
        if re.search(r'<script|on\w+\s*=|javascript:|<foreignobject|href\s*=\s*["\']?(?:https?:|//)', t):
            raise HTTPException(422, 'SVG com script ou link externo não é aceito')
        ext = 'svg'
    else:
        raise HTTPException(422, 'Envie o logotipo em SVG, PNG ou JPG')
    p = _pasta()
    for e in TIPOS:
        (p / f'logo.{e}').unlink(missing_ok=True)
    (p / f'logo.{ext}').write_bytes(raw)
    return dados()


@router.post('/escritorio/logo/remover')
async def remover_logo(req: Request):
    _local(req)
    for e in TIPOS:
        (_pasta() / f'logo.{e}').unlink(missing_ok=True)
    return dados()


@router.get('/escritorio/logo')
def logo(req: Request):
    _local(req, False)
    d = dados()
    if not d['logo']:
        raise HTTPException(404, 'Sem logotipo')
    return Response((_pasta() / f'logo.{d["logo_tipo"]}').read_bytes(), media_type=TIPOS[d['logo_tipo']],
                    headers={'Cache-Control': 'no-cache', 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'"})
