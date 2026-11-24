"""v3.0.104 — Centro de custo nos lançamentos da conciliação (empresas que usam CC nas contas de resultado).

Quando a empresa usa centro de custo nas contas de resultado (Provisões › modo "resultado", como a Rede Longevus):
  - ao aprovar um movimento cuja contrapartida é conta de resultado (classe 3 ou 4), o Saldovera pede o centro de custo
    (409 CENTRO_CUSTO com a lista do que falta e a sugestão: último CC usado na mesma conta);
  - os já aprovados recebem o CC depois, sem desaprovar (rota /motor/centro-custo);
  - o arquivo para o sistema contábil sai no MESMO leiaute das provisões e da folha (11758, lote com CC débito/crédito).
O CC vai só no lado da conta de resultado; banco, fornecedor e impostos ficam sem CC. Nada é lançado sozinho.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/v11')


def modo(db, cid) -> bool:
    try:
        r = db.execute('SELECT modo FROM notas_cc_cfg_v363 WHERE company_id=?', (cid,)).fetchone()
    except Exception:
        return False
    return bool(r and r[0] == 'resultado')


def e_resultado(plan, conta) -> bool:
    cls = str((plan.get(str(conta)) or {}).get('class_code') or '')
    return cls[:1] in ('3', '4')


def aplicar(lines, ccs, plan):
    """ccs: {índice da linha (str/int) ou '*': código do CC}. Põe cc_debit/cc_credit no lado de resultado."""
    if not ccs:
        return lines
    for i, ln in enumerate(lines):
        cc = str(ccs.get(str(i)) or ccs.get(i) or ccs.get('*') or '').strip()
        if not cc:
            continue
        if not re.fullmatch(r'\d{1,9}', cc):
            raise HTTPException(422, f'Centro de custo "{cc}": use o código numérico do sistema contábil')
        if e_resultado(plan, ln.get('debit')):
            ln['cc_debit'] = cc
        if e_resultado(plan, ln.get('credit')):
            ln['cc_credit'] = cc
    return lines


def faltam(lines, plan):
    return [i for i, ln in enumerate(lines)
            if (e_resultado(plan, ln.get('debit')) and not ln.get('cc_debit')) or (e_resultado(plan, ln.get('credit')) and not ln.get('cc_credit'))]


def conta_resultado(ln, plan):
    return ln.get('debit') if e_resultado(plan, ln.get('debit')) else ln.get('credit')


def ultimo_cc_por_conta(db, cid) -> dict:
    """Último CC usado em cada conta de resultado (aprovações da conciliação), para sugerir."""
    out = {}
    for lj, quando in db.execute("SELECT lines_json,reviewed_at FROM motor_decisions_v109 WHERE company_id=? AND status='APROVADO' ORDER BY reviewed_at", (cid,)):
        try:
            for ln in json.loads(lj or '[]'):
                for lado in ('debit', 'credit'):
                    if ln.get('cc_' + lado):
                        out[str(ln[lado])] = ln['cc_' + lado]
        except Exception:
            continue
    return out


def centros(db, cid) -> list:
    """Centros de custo conhecidos da empresa: setores das notas (MV e incluídos à mão) + os já usados na conciliação."""
    nomes = {}
    try:
        for (blob,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,)):
            for n in json.loads(blob).get('notas') or []:
                for r in n.get('rateio') or []:
                    if r.get('setor') and len(r.get('setor_nome') or '') > len(nomes.get(r['setor'], '')):
                        nomes[r['setor']] = r.get('setor_nome') or ''
    except Exception:
        pass
    try:
        for c, nm in db.execute('SELECT code,nome FROM notas_setores_v359 WHERE company_id=?', (cid,)):
            nomes.setdefault(c, nm)
    except Exception:
        pass
    for c in set(ultimo_cc_por_conta(db, cid).values()):
        nomes.setdefault(c, '')
    return [{'code': k, 'nome': v} for k, v in sorted(nomes.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0)]


def pendentes_de_cc(itens, plan):
    """Aprovados (já no extrato) com conta de resultado sem CC: [{bank_row, linha, conta, nome, valor, data, historico}]."""
    out = []
    for s in itens:
        if (s.get('decision') or {}).get('status') != 'APROVADO':
            continue
        for i in faltam(s.get('lines') or [], plan):
            ln = s['lines'][i]
            c = conta_resultado(ln, plan)
            out.append({'bank_row': s['bank_row'], 'linha': i, 'conta': c, 'nome': (plan.get(str(c)) or {}).get('description', ''),
                        'valor': ln.get('value'), 'data': s.get('date'), 'historico': ln.get('history') or s.get('history') or ''})
    return out


def arquivo_lote_cc(lancs) -> bytes:
    """Leiaute 11758 do sistema contábil (o mesmo das provisões e da folha): Data;Débito;Crédito;Valor;Cód.Hist;Complemento;
    Inicia lote;Matriz/Filial;CC débito;CC crédito — cada lançamento numa linha que abre o próprio lote."""
    linhas = []
    limpa = lambda t: re.sub(r'\s+', ' ', re.sub(r'[;\r\n\t]+', ' ', str(t or ''))).strip()[:200]
    for x in lancs:
        d = str(x['date'])[:10]
        linhas.append(';'.join([f'{d[8:10]}/{d[5:7]}/{d[:4]}', str(x['debit']), str(x['credit']), f"{Decimal(str(x['value'])).quantize(Decimal('0.01')):.2f}".replace('.', ','), '',
                                limpa(x.get('history')), '1', '', str(x.get('cc_debit') or ''), str(x.get('cc_credit') or '')]))
    return ('\r\n'.join(linhas) + '\r\n').encode('cp1252', errors='replace')


@router.get('/company/{company_id}/motor/centros-custo')
def rota_centros(company_id: str, req: Request, bank_upload_id: str = '', finance_source_id: str = ''):
    from hub_api import _db, _local
    from hub_setup import only
    from hub_motor_v109 import _compute
    _local(req, False); cid = only(company_id)
    with _db() as db:
        ativo = modo(db, cid)
        if not ativo:
            return {'ativo': False, 'centros': [], 'sugestao': {}, 'pendentes': []}
        out, plan = _compute(db, cid, bank_upload_id, finance_source_id)
        return {'ativo': True, 'centros': centros(db, cid), 'sugestao': ultimo_cc_por_conta(db, cid),
                'pendentes': pendentes_de_cc(out['items'], plan), 'bank_upload_id': out['bank_upload_id']}


@router.post('/company/{company_id}/motor/centro-custo')
async def rota_salvar(company_id: str, req: Request):
    """{bank_upload_id, itens: [{bank_row, ccs: {linha: cc}}]} — completa o CC de lançamentos JÁ aprovados (sem desaprovar)."""
    from hub_api import _db, _local
    from hub_setup import only
    from hub_motor_v109 import _plan
    import secrets
    _local(req); cid = only(company_id)
    o = await req.json()
    bid = str(o.get('bank_upload_id') or '')
    itens = o.get('itens')
    if not bid or not isinstance(itens, list) or not 1 <= len(itens) <= 5000:
        raise HTTPException(422, 'Informe o extrato e de 1 a 5000 lançamentos')
    agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    n = 0
    with _db() as db:
        plan = _plan(db, cid)
        for it in itens:
            r = db.execute("SELECT lines_json FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=? AND bank_row=? AND status='APROVADO'",
                           (cid, bid, it.get('bank_row'))).fetchone()
            if not r:
                raise HTTPException(404, f'Movimento {it.get("bank_row")} não está aprovado neste extrato')
            lines = aplicar(json.loads(r[0] or '[]'), it.get('ccs') or {}, plan)
            db.execute('UPDATE motor_decisions_v109 SET lines_json=? WHERE company_id=? AND bank_upload_id=? AND bank_row=?',
                       (json.dumps(lines), cid, bid, it.get('bank_row')))
            db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)',
                       (secrets.token_urlsafe(14), cid, bid, it.get('bank_row'), 'CENTRO_CUSTO', json.dumps(lines),
                        'Centro de custo informado no lançamento aprovado', agora, 'OPERADOR_LOCAL'))
            n += 1
    return {'saved': True, 'count': n}
