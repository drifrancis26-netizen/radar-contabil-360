"""v3.0.137 — Excluir documentos guardados (Início da empresa), um ou vários de uma vez.

Pedido do usuário: limpar importações repetidas ou erradas (vários "Contas.pdf", balancetes antigos)
sem ter de ir a cada tela. Regras:
- primeiro a tela mostra o impacto (o que sai junto: aprovações de conciliação, confirmações do
  confronto); a exclusão só acontece com confirmação explícita;
- extrato e financeiro usam a mesma exclusão que já existia (arquivos_v194), com a mesma trilha;
  balancete e comparativo seguem a regra do Demonstrativos (o original só sai quando nenhum outro
  registro da empresa o usa);
- o Plano de Contas em uso (o mais recente) não é excluído: importe o correto antes; versões
  antigas podem sair;
- nada é lançado no sistema contábil. Cada exclusão fica registrada com quando, arquivo e motivo.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

import hub_api
from hub_api import _db, _local
from hub_setup import only, company_record, make_tables
from hub_v08 import source_tables

router = APIRouter(prefix='/api/v5')
ORIGENS = ('plano', 'upload', 'source', 'analysis', 'movimento')
MAX_ITENS = 200


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS documentos_excluidos_v3137 (id TEXT PRIMARY KEY, company_id TEXT NOT NULL,
        origem TEXT NOT NULL, registro TEXT NOT NULL, kind TEXT NOT NULL, filename TEXT NOT NULL, sha256 TEXT NOT NULL,
        impacto_json TEXT NOT NULL, motivo TEXT NOT NULL, excluido_em TEXT NOT NULL)''')


def _apaga_arquivo(db, cid, tabela, coluna, sha, pasta, ext):
    """Remove o original só quando nenhum outro registro da empresa usa o mesmo conteúdo."""
    base = str(sha or '').split('#')[0]
    if not base or not all(ch in '0123456789abcdef' for ch in base):
        return
    try:
        if db.execute(f'SELECT 1 FROM {tabela} WHERE company_id=? AND ({coluna}=? OR {coluna} LIKE ?) LIMIT 1', (cid, base, base + '#%')).fetchone():
            return
    except Exception:
        return
    f = hub_api.STORE / pasta / cid / f'{base}{ext}'
    try:
        if f.is_file():
            f.unlink()
    except OSError:
        pass


def _plano_em_uso(db, cid):
    r = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
    return r[0] if r else None


def _registro(db, cid, origem, rid):
    """(kind, filename, sha256) do documento, ou 404."""
    q = {'plano': 'SELECT "plano",filename,hash FROM plan_versions WHERE company_id=? AND id=?',
         'upload': 'SELECT kind,filename,sha256 FROM uploads WHERE company_id=? AND id=?',
         'source': 'SELECT kind,filename,sha256 FROM v08_sources WHERE company_id=? AND id=?',
         'analysis': 'SELECT kind,filename,sha256 FROM analysis_v1 WHERE company_id=? AND id=?',
         'movimento': 'SELECT "movimento",filename,sha256 FROM v082_movement_results WHERE company_id=? AND sha256=? LIMIT 1'}[origem]
    r = db.execute(q, (cid, rid)).fetchone()
    if not r:
        raise HTTPException(404, 'Documento não encontrado nesta empresa (pode já ter sido excluído).')
    return r


def _impacto(db, cid, origem, rid):
    import arquivos_v194 as A
    kind, fn, sha = _registro(db, cid, origem, rid)
    out = {'origem': origem, 'id': rid, 'kind': kind, 'arquivo': fn, 'bloqueado': '', 'sai_junto': []}
    if origem == 'plano' and rid == _plano_em_uso(db, cid):
        out['bloqueado'] = 'É o Plano de Contas em uso. Importe o plano correto antes; aí este pode ser excluído.'
    elif origem == 'upload' and kind == 'bank':
        i = A._impacto_extrato(db, cid, rid)
        if i['aprovados'] or i['rejeitados']:
            out['sai_junto'].append(f"{i['aprovados'] + i['rejeitados']} decisões de conciliação deste extrato ({i['aprovados']} aprovadas)")
        if i['respostas_cliente']:
            out['sai_junto'].append(f"{i['respostas_cliente']} respostas do cliente")
    elif origem == 'source' and kind == 'finance':
        i = A._impacto_financeiro(db, cid, rid)
        if i['modo_so_financeiro']:
            out['sai_junto'].append(f"o modo só financeiro feito a partir dele ({i['aprovados']} aprovações)")
        if i['confirmacoes_confronto']:
            out['sai_junto'].append(f"{i['confirmacoes_confronto']} confirmações do confronto")
    return out


def _excluir(db, cid, origem, rid, quando, motivo):
    import arquivos_v194 as A
    imp = _impacto(db, cid, origem, rid)
    if imp['bloqueado']:
        raise HTTPException(409, imp['bloqueado'])
    kind, fn, sha = _registro(db, cid, origem, rid)
    if origem == 'upload' and kind == 'bank':
        A._apagar_extrato(db, cid, rid, quando, motivo)
    elif origem == 'source' and kind == 'finance':
        A._apagar_financeiro(db, cid, rid, quando, motivo)
    elif origem == 'upload':
        db.execute('DELETE FROM extractions WHERE company_id=? AND upload_id=?', (cid, rid))
        db.execute('DELETE FROM uploads WHERE company_id=? AND id=?', (cid, rid))
    elif origem == 'source':
        db.execute('DELETE FROM v08_sources WHERE company_id=? AND id=?', (cid, rid))
    elif origem == 'analysis':
        db.execute('DELETE FROM analysis_v1 WHERE company_id=? AND id=?', (cid, rid))
        _apaga_arquivo(db, cid, 'analysis_v1', 'sha256', sha, 'analysis_files', '.bin')
    elif origem == 'movimento':
        db.execute('DELETE FROM v082_movement_results WHERE company_id=? AND sha256=?', (cid, rid))
        _apaga_arquivo(db, cid, 'v082_movement_results', 'sha256', sha, 'movement_files', '.pdf')
    elif origem == 'plano':
        db.execute('DELETE FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, rid))
        db.execute('DELETE FROM plan_versions WHERE company_id=? AND id=?', (cid, rid))
        _apaga_arquivo(db, cid, 'plan_versions', 'hash', sha, 'plans', '.bin')
    db.execute('INSERT INTO documentos_excluidos_v3137 VALUES (?,?,?,?,?,?,?,?,?,?)',
               (secrets.token_urlsafe(12), cid, origem, rid, kind, fn, sha or '', json.dumps(imp, ensure_ascii=False), motivo, quando))
    return imp


def _itens(obj):
    itens = obj.get('itens') if isinstance(obj, dict) else None
    if not isinstance(itens, list) or not itens:
        raise HTTPException(422, 'Escolha ao menos um documento.')
    if len(itens) > MAX_ITENS:
        raise HTTPException(422, f'No máximo {MAX_ITENS} documentos por vez.')
    out = []
    for x in itens:
        o, i = str((x or {}).get('origem') or ''), str((x or {}).get('id') or '')
        if o not in ORIGENS or not i or len(i) > 200:
            raise HTTPException(422, 'Documento inválido.')
        if (o, i) not in out:
            out.append((o, i))
    return out


def _abre(db, cid):
    make_tables(db); source_tables(db); company_record(db, cid)
    from hub_v1 import tables
    from hub_v08 import _movement_table
    tables(db); _movement_table(db); _schema(db)


@router.post('/company/{company_id}/documents/impacto')
async def impacto(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    itens = _itens(await req.json())
    with _db() as db:
        _abre(db, cid)
        out = []
        for o, i in itens:
            try:
                out.append(_impacto(db, cid, o, i))
            except HTTPException as e:
                out.append({'origem': o, 'id': i, 'arquivo': '', 'bloqueado': str(e.detail), 'sai_junto': []})
    return {'itens': out}


@router.post('/company/{company_id}/documents/excluir')
async def excluir(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    obj = await req.json()
    if obj.get('confirmado') is not True:
        raise HTTPException(422, 'Confirme a exclusão')
    itens = _itens(obj)
    motivo = str(obj.get('motivo') or '').strip()[:300] or 'Excluído em Documentos guardados'
    quando = _now(); excluidos, mantidos = [], []
    with _db() as db:
        _abre(db, cid)
        for o, i in itens:
            sp = 'doc_' + secrets.token_hex(4)
            db.execute(f'SAVEPOINT {sp}')       # um documento que não pode sair não desfaz os outros
            try:
                imp = _excluir(db, cid, o, i, quando, motivo)
                db.execute(f'RELEASE {sp}')
                excluidos.append({'origem': o, 'id': i, 'arquivo': imp['arquivo']})
            except HTTPException as e:
                db.execute(f'ROLLBACK TO {sp}'); db.execute(f'RELEASE {sp}')
                mantidos.append({'origem': o, 'id': i, 'motivo': str(e.detail)})
    return {'excluidos': excluidos, 'mantidos': mantidos}
