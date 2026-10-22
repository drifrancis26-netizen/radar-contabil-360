"""v1.9.5 — Contas do mês: todas as contas bancárias da empresa numa tela só.

Para empresa com muitas contas (SC AGRO: 16 contas em 9 estabelecimentos), em vez de abrir conta por conta:
  GET /api/v18/company/{id}/contas                    → contas cadastradas, meses disponíveis e o que foi importado
  GET /api/v18/company/{id}/contas/{bank_id}/resumo   → de uma conta no mês: modo, conferência com o banco,
                                                         lançamentos com conta, aprovados e prova do arquivo
Somente leitura: nada é aprovado nem alterado aqui.
"""
from __future__ import annotations

import json
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import only, company_record, make_tables
from hub_v08 import ensure_plan, source_tables

router = APIRouter(prefix='/api/v18')


def _fontes(db, cid):
    """Extratos (reais e do modo só financeiro) e financeiros da empresa, por conta bancária."""
    from financeiro_unico_v19 import eh_virtual
    out = {}
    for uid, nome, quando, meta in db.execute("SELECT id,filename,imported_at,metadata_json FROM uploads WHERE company_id=? AND kind='bank'", (cid,)):
        m = json.loads(meta or '{}')
        b = m.get('bank_id')
        if not b:
            continue
        item = {'id': uid, 'arquivo': nome, 'importado': quando, 'inicio': str(m.get('start') or '')[:10], 'fim': str(m.get('end') or '')[:10]}
        if eh_virtual(m):
            item['financeiro'] = m.get('finance_source_id')
            out.setdefault(b, {'extratos': [], 'virtuais': [], 'financeiros': []})['virtuais'].append(item)
        else:
            out.setdefault(b, {'extratos': [], 'virtuais': [], 'financeiros': []})['extratos'].append(item)
    for fid, nome, quando, meta in db.execute("SELECT id,filename,imported_at,metadata_json FROM v08_sources WHERE company_id=? AND kind='finance'", (cid,)):
        m = json.loads(meta or '{}')
        b = m.get('bank_id')
        if not b:
            continue
        out.setdefault(b, {'extratos': [], 'virtuais': [], 'financeiros': []})['financeiros'].append(
            {'id': fid, 'arquivo': nome, 'importado': quando, 'inicio': str(m.get('start') or '')[:10], 'fim': str(m.get('end') or '')[:10]})
    return out


def _do_mes(itens, mes):
    """O mais recente cujo período começa no mês (ou o cobre)."""
    cand = [x for x in itens if x['inicio'][:7] == mes or (x['inicio'][:7] <= mes <= x['fim'][:7] and x['inicio'])]
    return max(cand, key=lambda x: x['importado']) if cand else None


@router.get('/company/{company_id}/contas')
def contas(company_id: str, req: Request, mes: str = ''):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        make_tables(db); source_tables(db); company_record(db, cid)
        bancos = db.execute('SELECT id,name,compe,branch,account_number,dominio_code FROM bank_accounts WHERE company_id=? ORDER BY name', (cid,)).fetchall()
        f = _fontes(db, cid)
    meses = sorted({x['inicio'][:7] for v in f.values() for k in ('extratos', 'financeiros') for x in v[k] if x['inicio']}, reverse=True)
    mes = mes if mes in meses else (meses[0] if meses else '')
    lista = []
    for bid, nome, compe, ag, conta, cod in bancos:
        v = f.get(bid, {'extratos': [], 'virtuais': [], 'financeiros': []})
        fin, ext = _do_mes(v['financeiros'], mes), _do_mes(v['extratos'], mes)
        virt = next((x for x in v['virtuais'] if fin and x.get('financeiro') == fin['id']), None)
        lista.append({'bank_id': bid, 'nome': nome, 'compe': compe, 'agencia': ag, 'conta': conta, 'codigo': cod,
                      'financeiro': fin and {'id': fin['id'], 'arquivo': fin['arquivo']},
                      'extrato': ext and {'id': ext['id'], 'arquivo': ext['arquivo'], 'inicio': ext['inicio'], 'fim': ext['fim']},
                      'so_financeiro': virt and {'id': virt['id']}})
    return {'mes': mes, 'meses': meses, 'contas': lista}


@router.get('/company/{company_id}/contas/{bank_id}/resumo')
def resumo(company_id: str, bank_id: str, req: Request, mes: str = ''):
    _local(req, False); cid = only(company_id); ensure_plan(cid)
    from financeiro_unico_v19 import conferencia
    from hub_motor_v109 import _compute
    with _db() as db:
        make_tables(db); source_tables(db); company_record(db, cid)
        if not db.execute('SELECT 1 FROM bank_accounts WHERE company_id=? AND id=?', (cid, bank_id)).fetchone():
            raise HTTPException(404, 'Conta bancária não encontrada nesta empresa')
        v = _fontes(db, cid).get(bank_id, {'extratos': [], 'virtuais': [], 'financeiros': []})
        meses = sorted({x['inicio'][:7] for k in ('extratos', 'financeiros') for x in v[k] if x['inicio']}, reverse=True)
        mes = mes or (meses[0] if meses else '')
        fin, ext = _do_mes(v['financeiros'], mes), _do_mes(v['extratos'], mes)
        virt = next((x for x in v['virtuais'] if fin and x.get('financeiro') == fin['id']), None)
        out = {'bank_id': bank_id, 'mes': mes, 'modo': 'vazio', 'conferencia': None, 'lancamentos': None}
        if not fin and not ext:
            out['situacao'] = 'Nada importado neste mês.'
            return out
        if virt:
            out['modo'] = 'so_financeiro'
            c = conferencia(db, cid, virt['id'])
            out['conferencia'] = {k: c.get(k) for k in ('status', 'diferenca', 'saldo_banco', 'saldo_esperado', 'extrato_real', 'nao_explicado')}
            ids = (virt['id'], fin['id'])
        elif fin and ext:
            out['modo'] = 'extrato_financeiro'
            ids = (ext['id'], fin['id'])
        else:
            out['modo'] = 'so_extrato' if ext else 'so_financeiro_pendente'
            out['situacao'] = ('Falta o relatório financeiro desta conta.' if ext else
                               'Financeiro importado: falta o extrato ou ativar "usar só o financeiro" com o saldo do banco.')
            return out
        try:
            m, _ = _compute(db, cid, *ids)
        except HTTPException as e:
            out['situacao'] = str(e.detail)
            return out
    L = m['items']
    aprov = sum(1 for s in L if s['decision']['status'] == 'APROVADO')
    com_conta = sum(1 for s in L if s['decision']['status'] == 'APROVADO' or s['status'] != 'PENDENTE')
    alertas = sum(1 for s in L if s.get('alerta'))
    f = m.get('fechamento') or {}
    out['lancamentos'] = {'total': len(L), 'com_conta': com_conta, 'reconhecidos': sum(1 for s in L if s['layer'] != 'PENDENTE'), 'aprovados': aprov, 'alertas': alertas,
                          'fora_do_banco': sum(1 for s in L if s.get('fora_do_banco')),
                          'valor': str(sum((abs(Decimal(s['amount'])) for s in L), Decimal(0)))}
    out['prova'] = {k: f.get(k) for k in ('diferenca_com_tudo_aprovado', 'saldo_com_tudo_aprovado', 'saldo_banco')} if f else None
    out['ids'] = {'bank_upload_id': ids[0], 'finance_source_id': ids[1]}
    return out
