"""v3.0.99 — Controladoria: natureza gerencial (CAPEX × OPEX, ou o que a empresa quiser) e composição pelo Razão.

Natureza gerencial
  O operador define as naturezas (padrão: OPEX e CAPEX) e uma lista ORDENADA de regras; a primeira que casa vence:
    centro  — centro de custo do lançamento do Saldovera (ex.: 70 = obras)            → CAPEX
    conta   — código reduzido ou começo da classificação (ex.: 1099, 1.3, 4.2.1.01.02) → CAPEX
  O que não casa vai para a natureza padrão. Só entram na conta as contas de "gasto" (escopo: começos de classificação,
  padrão 4 = custos e despesas e 1.3 = investimentos/imobilizado) ou as citadas numa regra de conta. Caixa, bancos,
  fornecedores, impostos a pagar não são gasto e ficam fora (senão a obra contaria duas vezes: na despesa e no passivo).
  O movimento da conta vem da Domínio (balancete); o centro de custo vem do que o Saldovera classificou; a parte que a
  Domínio tem e o Saldovera não identificou ("sem centro de custo") segue a regra da conta ou a padrão. Só apresentação.

Composição pelo Razão
  Com o Razão da Domínio importado (tela Razão), clicar numa conta do balancete mostra os lançamentos da própria Domínio
  no período, com a conferência: saldo anterior + débitos − créditos do Razão = números do balancete.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

import controladoria_v370 as C

router = APIRouter()
API = '/api/v22/company/{company_id}/controladoria/natureza'
Z = Decimal('0')
SEM_CC = '(sem centro de custo)'
PADRAO = {'naturezas': ['OPEX', 'CAPEX'], 'padrao': 'OPEX', 'escopo': ['4', '1.3'],
          'regras': [{'tipo': 'centro', 'valor': '70', 'natureza': 'CAPEX'},
                     {'tipo': 'conta', 'valor': '1099', 'natureza': 'CAPEX'},
                     {'tipo': 'conta', 'valor': '1.3', 'natureza': 'CAPEX'}]}


def _tab(db):
    db.execute('CREATE TABLE IF NOT EXISTS ctrl_natureza_v3099 (company_id TEXT PRIMARY KEY, dados TEXT NOT NULL, em TEXT NOT NULL)')


def config(db, cid) -> dict:
    _tab(db)
    r = db.execute('SELECT dados FROM ctrl_natureza_v3099 WHERE company_id=?', (cid,)).fetchone()
    return {**json.loads(r[0]), 'sugerido': False} if r else {**json.loads(json.dumps(PADRAO)), 'sugerido': True}


def _casa_conta(valor, conta, classe):
    v = str(valor).strip()
    return bool(v) and (conta == v or classe == v or classe.startswith(v + '.'))


def no_escopo(cfg, conta, classe) -> bool:
    return any(_casa_conta(e, conta, classe) for e in cfg.get('escopo') or []) or \
        any(r['tipo'] == 'conta' and _casa_conta(r['valor'], conta, classe) for r in cfg.get('regras') or [])


def natureza(cfg, conta, classe, centro) -> str:
    for r in cfg.get('regras') or []:
        if r['tipo'] == 'centro' and centro and centro != SEM_CC and str(centro).strip() == str(r['valor']).strip():
            return r['natureza']
        if r['tipo'] == 'conta' and _casa_conta(r['valor'], conta, classe):
            return r['natureza']
    return cfg.get('padrao') or 'OPEX'


def aplicar(cfg, linhas):
    """Em cada linha analítica do balancete gerencial (com 'cc' já montado), põe 'nat' {natureza: valor} e
    'nat_cc' {natureza: {centro: valor}}; devolve os totais por natureza (só contas de gasto)."""
    tot = {n: Z for n in cfg['naturezas']}
    for l in linhas:
        if not l['analitica'] or not no_escopo(cfg, l['conta'], l['classe']):
            continue
        nat, ncc = {}, {}
        cc = l.get('cc') or ({SEM_CC: l['movimento']} if l['movimento'] else {})
        for c, v in cc.items():
            n = natureza(cfg, l['conta'], l['classe'], c)
            nat[n] = nat.get(n, Z) + v
            ncc.setdefault(n, {})[c] = ncc.get(n, {}).get(c, Z) + v
        l['nat'], l['nat_cc'] = nat, ncc
        for n, v in nat.items():
            tot[n] = tot.get(n, Z) + v
    return tot


def razao_da_conta(db, cid, contas, inicio, fim):
    """Lançamentos do Razão da Domínio importado, no período do balancete. inicio/fim em AAAA-MM-DD."""
    out, resumo = [], {}
    try:
        rows = db.execute('SELECT conta,inicio,fim,saldo_anterior,total_debito,total_credito,saldo_final,lancamentos_json,filename '
                          'FROM razao_v14_contas WHERE company_id=? AND conta IN (%s)' % ','.join('?' * len(contas)), (cid, *contas)).fetchall()
    except Exception:
        return None
    if not rows:
        return None
    iso = lambda d: f'{d[6:10]}-{d[3:5]}-{d[:2]}' if re.fullmatch(r'\d{2}/\d{2}/\d{4}', str(d or '')) else str(d or '')[:10]
    for conta, ini, fi, ant, td, tc, sf, lj, arq in rows:
        ri, rf = iso(ini), iso(fi)
        cobre = ri <= inicio and rf >= fim
        ant_p, d_p, c_p = Decimal(ant), Z, Z
        for x in json.loads(lj or '[]'):
            v = Decimal(x['valor'])
            if x['data'] < inicio:                     # Razão começa antes do balancete: vira saldo anterior
                ant_p += v if x['lado'] == 'D' else -v
                continue
            if x['data'] > fim:
                continue
            d_p += v if x['lado'] == 'D' else Z
            c_p += v if x['lado'] == 'C' else Z
            out.append({'data': x['data'], 'conta': conta, 'historico': x['historico'], 'contrapartida': x.get('contrapartida') or '',
                        'numero': x.get('numero') or '', 'lado': x['lado'], 'valor': x['valor']})
        resumo[conta] = {'saldo_anterior': str(ant_p), 'debito': str(d_p), 'credito': str(c_p), 'saldo_final': str(ant_p + d_p - c_p),
                         'periodo_razao': [ri, rf], 'cobre_periodo': cobre and ri <= inicio, 'arquivo': arq,
                         'anterior_incompleto': ri > inicio}
    out.sort(key=lambda x: (x['data'], x['conta']))
    return {'lancamentos': out, 'contas': resumo}


@router.get(API)
def rota_config(company_id: str, req: Request):
    cid, _db = C._ctx(req, company_id)
    with _db() as db:
        return config(db, cid)


@router.post(API)
async def rota_salvar(company_id: str, req: Request):
    cid, _db = C._ctx(req, company_id, True)
    o = await req.json()
    with _db() as db:
        _tab(db)
        if o.get('padrao'):
            db.execute('DELETE FROM ctrl_natureza_v3099 WHERE company_id=?', (cid,))
            return config(db, cid)
        nats = []
        for n in o.get('naturezas') or []:
            n = re.sub(r'\s+', ' ', str(n or '')).strip()[:40]
            if n and n.upper() not in {x.upper() for x in nats}:
                nats.append(n)
        if not nats or len(nats) > 12:
            raise HTTPException(422, 'Informe de 1 a 12 naturezas (ex.: OPEX, CAPEX)')
        padrao = str(o.get('padrao') or nats[0]).strip()
        if padrao not in nats:
            raise HTTPException(422, 'A natureza padrão precisa estar na lista')
        escopo = [e for e in (str(x).strip() for x in (o.get('escopo') or [])) if re.fullmatch(r'\d+(\.\d+)*', e)][:40]
        regras = []
        for r in (o.get('regras') or [])[:300]:
            t, v, n = str(r.get('tipo') or ''), str(r.get('valor') or '').strip(), str(r.get('natureza') or '').strip()
            if t not in ('centro', 'conta') or not v:
                continue
            if n not in nats:
                raise HTTPException(422, f'A regra "{v}" aponta para a natureza "{n}", que não está na lista')
            if t == 'conta' and not re.fullmatch(r'\d+(\.\d+)*', v):
                raise HTTPException(422, f'Conta "{v}": use o código reduzido (1099) ou o começo da classificação (4.2.1)')
            regras.append({'tipo': t, 'valor': v[:40], 'natureza': n})
        dados = {'naturezas': nats, 'padrao': padrao, 'escopo': escopo, 'regras': regras}
        db.execute('INSERT OR REPLACE INTO ctrl_natureza_v3099 VALUES (?,?,?)', (cid, json.dumps(dados, ensure_ascii=False), C._agora()))
    return {**dados, 'sugerido': False}
