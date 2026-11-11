"""v3.0.68: um relatório financeiro para várias contas bancárias (ex.: contas a pagar da Tortareli, que não diz o banco).

Como fica seguro:
- o relatório é ligado EXPLICITAMENTE às contas escolhidas pelo operador (metadata bank_ids); nada é adivinhado;
- ao conciliar a conta A, um lançamento do financeiro sai da lista de A quando casou com o extrato de OUTRA conta
  ligada (mesmo valor e data, ou grupo/resíduo, ou par confirmado lá) e A não tem um movimento de mesma data e valor;
- se A e B têm movimento de mesma data e valor, o lançamento fica disponível nas duas e é contado como "em dúvida";
- lançamento que não casou com nenhum extrato continua pendente em todas — é o que precisa de atenção (cartão,
  dinheiro, extrato que falta, erro);
- as posições das linhas do financeiro não mudam (decisões já tomadas continuam valendo).
Nada é aprovado, baixado ou lançado aqui.
"""
from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/v22')
NEUTRO_DATA = '1900-01-01'


def contas(fm: dict) -> list:
    ids = [str(x) for x in (fm.get('bank_ids') or []) if str(x)]
    if not ids and fm.get('bank_id'):
        ids = [str(fm['bank_id'])]
    return ids


def compartilhado(fm: dict) -> bool:
    return len(contas(fm)) > 1


def aceita_conta(fm: dict, bank_id: str) -> bool:
    return bool(bank_id) and str(bank_id) in contas(fm)


def _sobrepoe(a0, a1, b0, b1):
    return bool(a0 and b0) and str(a0)[:10] <= str(b1 or b0)[:10] and str(b0)[:10] <= str(a1 or a0)[:10]


def _usados(r, rejeitados):
    """Linhas do financeiro que o confronto de um extrato usou (par forte/revisão, grupo, resíduo vinculado)."""
    usados = set()
    for x in r.get('strong', []) + r.get('review', []):
        if (x['bank_row'], x['finance_row']) not in rejeitados:
            usados.add(x['finance_row'])
    for g in r.get('groups', []):
        usados.update(g.get('finance_rows', []))
    for x in r.get('residual', []):
        if x.get('tipo') == 'LOTE_DO_DIA' or x.get('vincula') is False:
            continue
        if len(x.get('bank_rows') or []) == 1:
            usados.update(x.get('finance_rows') or [])
    return usados


def reivindicados(db, cid, bm, fid, fm, fraw, fjson, braw_a):
    """{linha do financeiro: nome da outra conta} + resumo (contas, extratos que faltam, em dúvida)."""
    from hub_review_v107 import _build_memo, _cent, _iso
    nomes = {i: f'{n} · {c or "sem número"}' for i, n, c in db.execute('SELECT id,name,account_number FROM bank_accounts WHERE company_id=?', (cid,))}
    meus = set()
    for x in braw_a:
        try:
            meus.add((_iso(x.get('data')), _cent(x.get('valor'))))
        except Exception:
            continue
    donos, faltam, duvida = {}, [], set()
    for outra in [c for c in contas(fm) if c != bm.get('bank_id')]:
        ups = []
        for uid, meta, rows in db.execute('''SELECT u.id,u.metadata_json,e.rows_json FROM uploads u JOIN extractions e
                ON e.upload_id=u.id AND e.company_id=u.company_id WHERE u.company_id=? AND u.kind='bank' ORDER BY u.imported_at DESC''', (cid,)):
            m = json.loads(meta or '{}')
            if m.get('bank_id') != outra or m.get('origem') == 'financeiro':
                continue
            if _sobrepoe(m.get('start'), m.get('end'), fm.get('start'), fm.get('end')):
                ups.append((uid, rows))
        if not ups:
            faltam.append(nomes.get(outra, 'conta sem cadastro'))
            continue
        for uid, rows in ups:
            braw = json.loads(rows)
            try:
                r = _build_memo(rows, fjson, braw, fraw)
            except Exception:
                continue
            dec = {(b, f): s for b, f, s in db.execute('''SELECT bank_row,finance_row,status FROM review_decisions_v107
                    WHERE company_id=? AND bank_upload_id=? AND finance_source_id=?''', (cid, uid, fid))}
            usados = _usados(r, {k for k, s in dec.items() if s == 'REJEITADO'})
            usados |= {f for (b, f), s in dec.items() if s == 'CONFIRMADO'}
            for j in usados:
                if not 0 <= j < len(fraw):
                    continue
                try:
                    k = (_iso(fraw[j].get('data')), _cent(fraw[j].get('valor')))
                except Exception:
                    continue
                if k in meus:                 # esta conta também tem movimento igual: o operador decide
                    duvida.add(j)
                    continue
                donos.setdefault(j, nomes.get(outra, 'outra conta'))
    for j in duvida:
        donos.pop(j, None)
    return donos, {'contas': [nomes.get(c, c) for c in contas(fm)], 'faltam_extratos': faltam, 'em_duvida': len(duvida)}


def neutralizar(fraw, donos):
    """Mesma lista (mesmas posições), com as linhas de outra conta sem data/valor que case com este extrato."""
    return [dict(x, data=NEUTRO_DATA, valor='0', _outra_conta=donos[i]) if i in donos else x for i, x in enumerate(fraw)]


def aplicar(db, cid, bm, fid, fm, fraw, fjson, braw):
    """Para hub_review_v107._result: devolve (fraw para o confronto, fjson, info) — info None se não é compartilhado."""
    if not compartilhado(fm):
        return fraw, fjson, None
    donos, info = reivindicados(db, cid, bm, fid, fm, fraw, fjson, braw)
    info['outra_conta'] = [{'row': j, 'date': str(fraw[j].get('data', ''))[:10], 'amount': str(fraw[j].get('valor', '')),
                            'description': fraw[j].get('descricao', ''), 'conta': c} for j, c in sorted(donos.items())]
    info['outra_conta_total'] = str(sum((abs(_dec(fraw[j].get('valor'))) for j in donos), _dec('0')))
    if not donos:
        return fraw, fjson, info
    neutro = neutralizar(fraw, donos)
    return neutro, json.dumps(neutro, ensure_ascii=False, sort_keys=True), info


def _dec(v):
    from decimal import Decimal
    from hub_review_v107 import dec
    try:
        return dec(v)
    except Exception:
        return Decimal('0')


def finalizar(r, info, donos_rows):
    """Tira do "só no financeiro" as linhas que são de outra conta e põe o resumo no resultado."""
    if info is None:
        return r
    r['only_finance'] = [x for x in r.get('only_finance', []) if x['row'] not in donos_rows]
    info['nenhum_banco'] = len(r['only_finance'])
    r['compartilhado'] = info
    return r


# ------------------------------------------------------------------ escolher as contas de um financeiro salvo

@router.post('/company/{company_id}/financeiro/{source_id}/contas')
async def definir_contas(company_id: str, source_id: str, req: Request):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req)
    cid = only(company_id)
    obj = await req.json()
    ids = [str(x) for x in (obj.get('bank_ids') or []) if str(x)]
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise HTTPException(422, 'Escolha ao menos uma conta bancária')
    if obj.get('confirmed') is not True:
        raise HTTPException(422, 'Confirme que este relatório traz pagamentos de todas as contas escolhidas')
    with _db() as db:
        validas = {i for (i,) in db.execute('SELECT id FROM bank_accounts WHERE company_id=?', (cid,))}
        if not set(ids) <= validas:
            raise HTTPException(404, 'Conta bancária não cadastrada nesta empresa')
        row = db.execute("SELECT metadata_json FROM v08_sources WHERE company_id=? AND id=? AND kind='finance'", (cid, source_id)).fetchone()
        if not row:
            raise HTTPException(404, 'Relatório financeiro não encontrado')
        m = json.loads(row[0] or '{}')
        if m.get('source') == 'GERENTE_MAX' and len(ids) > 1:
            raise HTTPException(409, 'O Gerente MAX traz a conta impressa: ele vale só para a conta dele')
        antes = contas(m)
        m['bank_ids'] = ids
        if m.get('bank_id') not in ids:
            m['bank_id'] = ids[0]
        m.setdefault('warnings', [])
        m['warnings'] = [w for w in m['warnings'] if not w.startswith('Relatório usado em ')]
        if len(ids) > 1:
            m['warnings'].append(f'Relatório usado em {len(ids)} contas (escolhido pelo operador em '
                                 f'{datetime.now():%d/%m/%Y %H:%M}): cada lançamento fica na conta cujo extrato o tiver.')
        db.execute('UPDATE v08_sources SET metadata_json=? WHERE company_id=? AND id=?', (json.dumps(m, ensure_ascii=False), cid, source_id))
    return {'saved': True, 'bank_ids': ids, 'antes': antes}
