"""v1.9.10 — modo SÓ EXTRATO: a empresa ainda não tem sistema financeiro (empresa nova, por exemplo).

Espelho do modo "só financeiro" (financeiro_unico_v19): a partir de um extrato já gravado, cria um financeiro
DERIVADO com as mesmas linhas (data, valor, histórico, referência do banco), marcado com origem "extrato". Assim a
Conciliação, o motor de sugestões (notas, regras, memória, transferências, folha, IA), a aprovação humana e o arquivo
do sistema contábil funcionam sem mudança. Nada é aprovado sozinho; o extrato original não é alterado; o financeiro derivado
pode ser excluído como qualquer financeiro, e um financeiro de verdade importado depois passa a ser usado no lugar dele.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import only, company_record, make_tables
from hub_v08 import ensure_plan, source_tables

router = APIRouter(prefix='/api/v17')
ORIGEM = 'extrato'


def eh_do_extrato(meta):
    return isinstance(meta, dict) and meta.get('origem') == ORIGEM


@router.post('/company/{company_id}/so-extrato')
async def criar(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    bid = str(obj.get('bank_upload_id') or '')
    with _db() as db:
        make_tables(db); source_tables(db); company_record(db, cid)
        r = db.execute('''SELECT u.filename,u.sha256,u.metadata_json,e.rows_json FROM uploads u JOIN extractions e ON e.upload_id=u.id AND e.company_id=u.company_id
                          WHERE u.company_id=? AND u.id=? AND u.kind='bank' ''', (cid, bid)).fetchone()
        if not r:
            raise HTTPException(404, 'Extrato não encontrado nesta empresa')
        nome, sha, meta, rows = r[0], r[1], json.loads(r[2] or '{}'), json.loads(r[3] or '[]')
        if meta.get('origem'):
            raise HTTPException(409, 'Este extrato já é derivado de um financeiro')
        if not meta.get('bank_id'):
            raise HTTPException(409, 'O extrato precisa estar vinculado a uma conta bancária cadastrada')
        if not rows:
            raise HTTPException(422, 'Extrato sem movimentos')
        chave = hashlib.sha256(f'so-extrato:{sha}'.encode()).hexdigest()
        ja = db.execute("SELECT id FROM v08_sources WHERE company_id=? AND kind='finance' AND sha256=?", (cid, chave)).fetchone()
        if ja:
            return {'finance_source_id': ja[0], 'criado': False, 'linhas': len(rows)}
        linhas = [{'data': str(x.get('data') or '')[:10], 'valor': x.get('valor'), 'documento': str(x.get('referencia') or i + 1),
                   'descricao': str(x.get('descricao') or ''), 'linha': i + 1, 'origem': 'extrato'} for i, x in enumerate(rows)]
        datas = sorted(l['data'] for l in linhas if l['data'])
        m = {'origem': ORIGEM, 'bank_id': meta['bank_id'], 'bank_upload_id': bid, 'count': len(linhas),
             'start': meta.get('start') or (datas[0] if datas else ''), 'end': meta.get('end') or (datas[-1] if datas else ''),
             'warnings': ['Sem relatório financeiro: as linhas vêm do próprio extrato. Não há confronto entre extrato e financeiro; '
                          'confira cada contrapartida antes de aprovar.']}
        fid = secrets.token_urlsafe(15)
        inserido = db.execute('INSERT OR IGNORE INTO v08_sources VALUES (?,?,?,?,?,?,?,?)', (fid, cid, 'finance', chave, f'Sem financeiro · {nome}'[:200],
                   json.dumps(m, ensure_ascii=False), json.dumps(linhas, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
        if not inserido.rowcount:
            fid = db.execute("SELECT id FROM v08_sources WHERE company_id=? AND kind='finance' AND sha256=?", (cid, chave)).fetchone()[0]
    return {'finance_source_id': fid, 'criado': bool(inserido.rowcount), 'linhas': len(linhas)}
