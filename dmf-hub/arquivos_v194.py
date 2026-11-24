"""v1.9.4 — Excluir extrato ou relatório financeiro importado por engano (pedido do usuário: SC AGRO
importou extrato e financeiro e quer trabalhar só com o financeiro).

Regras:
- primeiro o operador vê o impacto (quantos movimentos, quantos lançamentos aprovados, o que mais sai);
  a exclusão só acontece com confirmação explícita;
- o arquivo original continua guardado na pasta da empresa (só o registro de importação sai); reimportar
  o mesmo arquivo depois funciona normalmente;
- decisões ligadas ao extrato (aprovações, confronto, respostas do cliente) saem junto, porque deixam de
  ter a que se referir; a trilha de auditoria registra a exclusão com quem/quando/quantos;
- excluir um financeiro também exclui o "extrato virtual" do modo só financeiro feito a partir dele;
- nada é lançado no sistema contábil aqui. O que já foi exportado e importado no sistema contábil continua lá.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import only, company_record, make_tables
from hub_v08 import source_tables

router = APIRouter(prefix='/api/v18')


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _q(db, sql, args=()):
    try:
        return db.execute(sql, args).fetchall()
    except Exception:            # tabela de um módulo ainda não usado nesta base
        return []


def _x(db, sql, args=()):
    try:
        return db.execute(sql, args).rowcount
    except Exception:
        return 0


def _periodo(m):
    a, b = str(m.get('start') or '')[:10], str(m.get('end') or '')[:10]
    br = lambda d: f'{d[8:10]}/{d[5:7]}/{d[:4]}' if len(d) == 10 else d
    return f'{br(a)} a {br(b)}' if a and b else 'período não informado'


def _impacto_extrato(db, cid, uid):
    up = db.execute("SELECT filename,metadata_json FROM uploads WHERE company_id=? AND id=? AND kind='bank'", (cid, uid)).fetchone()
    if not up:
        raise HTTPException(404, 'Extrato não encontrado nesta empresa')
    m = json.loads(up[1] or '{}')
    ext = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
    aprov = (_q(db, "SELECT COUNT(*) FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=? AND status='APROVADO'", (cid, uid)) or [(0,)])[0][0]
    rejeit = (_q(db, "SELECT COUNT(*) FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=? AND status='REJEITADO'", (cid, uid)) or [(0,)])[0][0]
    respostas = (_q(db, 'SELECT COUNT(*) FROM motor_client_notes_v109 WHERE company_id=? AND bank_upload_id=?', (cid, uid)) or [(0,)])[0][0]
    virtual = m.get('origem') == 'financeiro'
    return {'tipo': 'extrato', 'id': uid, 'arquivo': 'Modo só financeiro' if virtual else up[0], 'virtual': virtual,
            'periodo': _periodo(m), 'movimentos': len(json.loads(ext[0])) if ext else 0,
            'aprovados': aprov, 'rejeitados': rejeit, 'respostas_cliente': respostas}


def _virtuais_do_financeiro(db, cid, fid):
    out = []
    for uid, meta in db.execute("SELECT id,metadata_json FROM uploads WHERE company_id=? AND kind='bank'", (cid,)):
        m = json.loads(meta or '{}')
        if m.get('origem') == 'financeiro' and m.get('finance_source_id') == fid:
            out.append(uid)
    return out


def _impacto_financeiro(db, cid, fid):
    row = db.execute("SELECT filename,metadata_json,rows_json FROM v08_sources WHERE company_id=? AND id=? AND kind='finance'", (cid, fid)).fetchone()
    if not row:
        raise HTTPException(404, 'Relatório financeiro não encontrado nesta empresa')
    m = json.loads(row[1] or '{}')
    virt = [_impacto_extrato(db, cid, u) for u in _virtuais_do_financeiro(db, cid, fid)]
    confirm = (_q(db, "SELECT COUNT(*) FROM review_decisions_v107 WHERE company_id=? AND finance_source_id=?", (cid, fid)) or [(0,)])[0][0]
    return {'tipo': 'financeiro', 'id': fid, 'arquivo': row[0], 'periodo': _periodo(m), 'movimentos': len(json.loads(row[2] or '[]')),
            'modo_so_financeiro': virt, 'aprovados': sum(v['aprovados'] for v in virt), 'confirmacoes_confronto': confirm}


def _apagar_extrato(db, cid, uid, quando, motivo):
    imp = _impacto_extrato(db, cid, uid)
    n = {}
    n['aprovacoes'] = _x(db, 'DELETE FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=?', (cid, uid))
    n['respostas'] = _x(db, 'DELETE FROM motor_client_notes_v109 WHERE company_id=? AND bank_upload_id=?', (cid, uid))
    n['confronto'] = _x(db, 'DELETE FROM review_decisions_v107 WHERE company_id=? AND bank_upload_id=?', (cid, uid))
    _x(db, 'DELETE FROM v08_approvals WHERE company_id=? AND bank_upload_id=?', (cid, uid))
    # v1.9.5: extrato usado para conferir um modo só financeiro da mesma conta: as linhas que vinham só dele
    #   (depois das linhas do financeiro) deixam de existir; as decisões delas saem junto
    meta_x = json.loads((db.execute('SELECT metadata_json FROM uploads WHERE company_id=? AND id=?', (cid, uid)).fetchone() or ['{}'])[0] or '{}')
    if not meta_x.get('origem') and meta_x.get('bank_id'):
        for vid, vm in db.execute("SELECT id,metadata_json FROM uploads WHERE company_id=? AND kind='bank'", (cid,)).fetchall():
            vm = json.loads(vm or '{}')
            if vm.get('origem') == 'financeiro' and vm.get('bank_id') == meta_x['bank_id']:
                fr = db.execute('SELECT rows_json FROM v08_sources WHERE company_id=? AND id=?', (cid, vm.get('finance_source_id'))).fetchone()
                if fr:
                    n['linhas_do_extrato'] = _x(db, 'DELETE FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=? AND bank_row>=?',
                                                (cid, vid, len(json.loads(fr[0] or '[]'))))
    db.execute('DELETE FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid))
    db.execute("DELETE FROM uploads WHERE company_id=? AND id=? AND kind='bank'", (cid, uid))
    from hub_motor_v109 import _schema as _ms
    _ms(db)
    db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)',
               (secrets.token_urlsafe(14), cid, uid, -1, 'EXCLUIR_EXTRATO', json.dumps({**imp, **n}, ensure_ascii=False), motivo, quando, 'OPERADOR_LOCAL'))
    return imp


def _apagar_financeiro(db, cid, fid, quando, motivo):
    imp = _impacto_financeiro(db, cid, fid)
    for v in imp['modo_so_financeiro']:
        _apagar_extrato(db, cid, v['id'], quando, 'Financeiro de origem excluído')
    _x(db, 'DELETE FROM review_decisions_v107 WHERE company_id=? AND finance_source_id=?', (cid, fid))
    _x(db, 'DELETE FROM v08_approvals WHERE company_id=? AND finance_source_id=?', (cid, fid))
    db.execute("DELETE FROM v08_sources WHERE company_id=? AND id=? AND kind='finance'", (cid, fid))
    from hub_motor_v109 import _schema as _ms
    _ms(db)
    db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)',
               (secrets.token_urlsafe(14), cid, fid, -1, 'EXCLUIR_FINANCEIRO', json.dumps(imp, ensure_ascii=False), motivo, quando, 'OPERADOR_LOCAL'))
    return imp


@router.get('/company/{company_id}/arquivos/{tipo}/{item_id}/impacto')
def impacto(company_id: str, tipo: str, item_id: str, req: Request):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        make_tables(db); source_tables(db); company_record(db, cid)
        if tipo == 'extrato':
            return _impacto_extrato(db, cid, item_id)
        if tipo == 'financeiro':
            return _impacto_financeiro(db, cid, item_id)
    raise HTTPException(404, 'Tipo de arquivo desconhecido')


@router.post('/company/{company_id}/arquivos/{tipo}/{item_id}/excluir')
async def excluir(company_id: str, tipo: str, item_id: str, req: Request):
    _local(req); cid = only(company_id)
    obj = await req.json()
    if obj.get('confirmado') is not True:
        raise HTTPException(422, 'Confirme a exclusão')
    motivo = str(obj.get('motivo') or '').strip()[:300] or 'Excluído pelo operador'
    quando = _now()
    with _db() as db:
        make_tables(db); source_tables(db); company_record(db, cid)
        if tipo == 'extrato':
            imp = _apagar_extrato(db, cid, item_id, quando, motivo)
            return {'deleted': True, **imp}
        if tipo == 'financeiro':
            imp = _apagar_financeiro(db, cid, item_id, quando, motivo)
            return {'deleted': True, **imp}
    raise HTTPException(404, 'Tipo de arquivo desconhecido')
