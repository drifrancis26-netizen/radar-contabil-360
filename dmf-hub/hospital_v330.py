"""v3.0.30 — Controladoria hospitalar (Rede Longevus / Hospital Casa de Retiro São Francisco).

Ferramenta da empresa, como Radar, Razão e Demonstrativos, mas só aparece e só responde:
- na empresa cujo CNPJ é o do pacote de dados do hospital (não mistura com as outras empresas da carteira);
- para administrador, no modo online (no modo local, quem está neste computador).

Dados: o "pacote do hospital" (saldovera_hospital_pacote*.json), já conferido contra os totais impressos de cada
relatório do SoulMV e dos extratos, fica na pasta do hospital (SALDOVERA_HOSPITAL_PASTA; padrão: OneDrive DMF ›
Documents › HCRSF). Ao abrir a ferramenta, o servidor lê o pacote mais novo e grava no banco da Saldovera
(arquivos.db) se ele mudou (mesmo hash = nada a fazer). Nada é importado à mão.
Edições do usuário (esperado aprovado, situação das tratativas, do lote 21 e do fechamento) ficam em
hosp_estado_v330, com quem e quando. Nada é lançado, baixado ou alterado no MV ou no sistema contábil.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse

router = APIRouter()
ROOT = Path(__file__).resolve().parent
CHAVE_OK = re.compile(r'^[a-zA-Z0-9_.:-]{1,80}$')
MAX_VALOR = 20_000


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def pastas() -> list[Path]:
    env = os.environ.get('SALDOVERA_HOSPITAL_PASTA', '').strip()
    if env:
        return [Path(p) for p in env.split(os.pathsep) if p.strip()]
    h = Path.home()
    return [h / 'OneDrive - DMF' / 'Documents' / 'HCRSF', h / 'Documents' / 'HCRSF', ROOT / 'dados_hospital']


def _pacote_mais_novo():
    achados = []
    for p in pastas():
        try:
            achados += [f for f in p.glob('saldovera_hospital_pacote*.json') if f.is_file()]
        except OSError:
            continue
    return max(achados, key=lambda f: f.stat().st_mtime) if achados else None


def _schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS hosp_pacotes_v330 (company_id TEXT NOT NULL, sha TEXT NOT NULL, nome TEXT NOT NULL, '
               'versao TEXT, carregado_em TEXT NOT NULL, conteudo TEXT NOT NULL, PRIMARY KEY(company_id, sha))')
    db.execute('CREATE TABLE IF NOT EXISTS hosp_estado_v330 (company_id TEXT NOT NULL, chave TEXT NOT NULL, valor TEXT NOT NULL, '
               'em TEXT NOT NULL, por TEXT, PRIMARY KEY(company_id, chave))')
    db.execute('CREATE TABLE IF NOT EXISTS hosp_historico_v330 (company_id TEXT NOT NULL, chave TEXT NOT NULL, valor TEXT NOT NULL, '
               'em TEXT NOT NULL, por TEXT)')


def _usuario(req: Request):
    import usuarios_v210 as SV
    return SV.usuario_da_sessao(req) if SV.servidor() else None


def _pode(req: Request) -> bool:
    import usuarios_v210 as SV
    if not SV.servidor():
        return True                      # modo local: só este computador
    u = SV.usuario_da_sessao(req)
    return bool(u and u.get('papel') == 'admin')


def _cnpj_empresa(db, cid):
    from hub_setup import company_record
    return re.sub(r'\D', '', company_record(db, cid)[0] or '')


def _ler_pacote(f: Path):
    raw = f.read_bytes()
    obj = json.loads(raw.decode('utf-8'))
    if obj.get('formato') != 'saldovera-hospital/1':
        raise HTTPException(422, f'{f.name}: não é um pacote do hospital')
    return hashlib.sha256(raw).hexdigest(), obj, raw


def sincronizar(db, cid):
    """Grava no banco o pacote mais novo da pasta, se for diferente do último. Devolve (sha, versão, novo?)."""
    _schema(db)
    cnpj = _cnpj_empresa(db, cid)
    f = _pacote_mais_novo()
    ult = db.execute('SELECT sha, versao FROM hosp_pacotes_v330 WHERE company_id=? ORDER BY carregado_em DESC LIMIT 1', (cid,)).fetchone()
    if not f:
        return (ult[0], ult[1], False) if ult else (None, None, False)
    sha, obj, raw = _ler_pacote(f)
    if re.sub(r'\D', '', obj.get('cnpj', '')) != cnpj:
        raise HTTPException(409, 'O pacote do hospital é de outro CNPJ. Abra a ferramenta na empresa do hospital.')
    if ult and ult[0] == sha:
        return sha, ult[1], False
    db.execute('INSERT OR IGNORE INTO hosp_pacotes_v330 VALUES (?,?,?,?,?,?)',
               (cid, sha, f.name, obj.get('versao'), _agora(), raw.decode('utf-8')))
    db.execute('UPDATE hosp_pacotes_v330 SET carregado_em=? WHERE company_id=? AND sha=?', (_agora(), cid, sha))
    return sha, obj.get('versao'), True


def _contexto(req: Request, company_id: str, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, gravar)
    cid = only(company_id)
    if not _pode(req):
        raise HTTPException(403, 'A controladoria hospitalar é só para administrador.')
    return cid, _db


@router.get('/hospital')
async def pagina(req: Request):
    if not _pode(req):
        c = req.query_params.get('c', '')
        alvo = ('/empresa?c=' + c + '&bloqueada=1') if re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', c) else '/?bloqueada=1'
        return RedirectResponse(alvo, status_code=303)
    return FileResponse(ROOT / 'hospital.html', media_type='text/html')


@router.get('/api/v330/hospital/ativo')
async def ativo(req: Request, c: str = ''):
    """Para a barra superior: a aba Hospital aparece só na empresa do hospital e para quem pode."""
    from hub_api import _db, _local
    from hub_setup import only
    try:
        _local(req, False)
        cid = only(c)
    except HTTPException:
        return {'ativo': False}
    if not _pode(req):
        return {'ativo': False}
    f = _pacote_mais_novo()
    with _db() as db:
        _schema(db)
        try:
            cnpj = _cnpj_empresa(db, cid)
        except HTTPException:
            return {'ativo': False}
        if db.execute('SELECT 1 FROM hosp_pacotes_v330 WHERE company_id=? LIMIT 1', (cid,)).fetchone():
            return {'ativo': True}
    if not f:
        return {'ativo': False}
    try:
        _, obj, _ = _ler_pacote(f)
    except (HTTPException, ValueError, OSError):
        return {'ativo': False}
    return {'ativo': re.sub(r'\D', '', obj.get('cnpj', '')) == cnpj}


@router.get('/api/v330/company/{company_id}/hospital')
async def dados(company_id: str, req: Request):
    cid, _db = _contexto(req, company_id)
    with _db() as db:
        sha, versao, novo = sincronizar(db, cid)
        if not sha:
            raise HTTPException(404, 'Esta empresa não tem a controladoria hospitalar ligada. Ela aparece quando o pacote do hospital '
                                '(saldovera_hospital_pacote.json) está na pasta do hospital deste computador.')
        conteudo = db.execute('SELECT conteudo, nome, carregado_em FROM hosp_pacotes_v330 WHERE company_id=? AND sha=?', (cid, sha)).fetchone()
        estado = {k: {'valor': json.loads(v), 'em': em, 'por': por} for k, v, em, por in
                  db.execute('SELECT chave, valor, em, por FROM hosp_estado_v330 WHERE company_id=?', (cid,))}
    obj = json.loads(conteudo[0])
    return {'pacote': {'sha': sha, 'nome': conteudo[1], 'versao': versao, 'carregado_em': conteudo[2], 'atualizado_agora': novo},
            'docs': obj['docs'], 'estado': estado}


@router.post('/api/v330/company/{company_id}/hospital/estado')
async def gravar_estado(company_id: str, req: Request):
    cid, _db = _contexto(req, company_id, True)
    obj = await req.json()
    chave = str(obj.get('chave') or '')
    if not CHAVE_OK.fullmatch(chave) or not chave.split('_', 1)[0] in ('esp', 'lote', 'trat', 'fech', 'pos'):
        raise HTTPException(422, 'Chave inválida')
    valor = json.dumps(obj.get('valor'), ensure_ascii=False)
    if len(valor) > MAX_VALOR:
        raise HTTPException(413, 'Valor grande demais')
    u = _usuario(req)
    por = (u or {}).get('email') or 'local'
    with _db() as db:
        _schema(db)
        db.execute('INSERT INTO hosp_estado_v330 VALUES (?,?,?,?,?) ON CONFLICT(company_id, chave) DO UPDATE SET '
                   'valor=excluded.valor, em=excluded.em, por=excluded.por', (cid, chave, valor, _agora(), por))
        db.execute('INSERT INTO hosp_historico_v330 VALUES (?,?,?,?,?)', (cid, chave, valor, _agora(), por))
    return {'ok': True, 'em': _agora(), 'por': por}


@router.get('/api/v330/company/{company_id}/hospital/historico')
async def historico(company_id: str, req: Request, chave: str = ''):
    cid, _db = _contexto(req, company_id)
    with _db() as db:
        _schema(db)
        q = 'SELECT chave, valor, em, por FROM hosp_historico_v330 WHERE company_id=?' + (' AND chave=?' if chave else '') + ' ORDER BY em DESC LIMIT 200'
        rows = db.execute(q, (cid, chave) if chave else (cid,)).fetchall()
    return {'itens': [{'chave': k, 'valor': json.loads(v), 'em': em, 'por': por} for k, v, em, por in rows]}
