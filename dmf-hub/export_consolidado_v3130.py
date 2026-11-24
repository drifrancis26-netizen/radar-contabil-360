"""v3.0.130: um arquivo do sistema contábil com TODAS as contas bancárias da empresa no período (um ou vários meses).

Para refazer um período (ex.: junho a setembro, três bancos) num TXT só, em vez de um arquivo por banco e por mês.
Para cada conta bancária e cada mês do período usa o mesmo par extrato + financeiro da tela "Contas do mês" (o mais
recente do mês). Regras de sempre: só aprovados, só dentro do período, nada do que já foi para o sistema contábil (salvo
"gerar de novo"), aprovação com ponto de revisão bloqueia, o mesmo movimento de extratos reimportados entra uma vez.
Empresa com centro de custo nas contas de resultado gera por conta (leiaute de lote com CC).
"""
from __future__ import annotations

import json
import secrets
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from hub_api import _db, _local
from hub_setup import only, make_tables
from hub_v08 import ensure_plan, source_tables
from texto_pt import plur

router = APIRouter(prefix='/api/v11')


def meses(ini, fim):
    a, b = date.fromisoformat(ini), date.fromisoformat(fim)
    y, m, out = a.year, a.month, []
    while (y, m) <= (b.year, b.month):
        out.append(f'{y:04d}-{m:02d}')
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def pares(db, cid, ini, fim):
    """[(bank_id, mês, extrato_id, financeiro_id, nome do arquivo)] e o que ficou de fora (conta/mês sem par)."""
    from contas_v195 import _fontes, _do_mes
    fontes = _fontes(db, cid)
    usar, fora = [], []
    for bank_id, v in fontes.items():
        for mes in meses(ini, fim):
            fin, ext = _do_mes(v['financeiros'], mes), _do_mes(v['extratos'], mes)
            virt = next((x for x in v['virtuais'] if fin and x.get('financeiro') == fin['id']), None)
            if virt:
                usar.append((bank_id, mes, virt['id'], fin['id']))
            elif fin and ext:
                usar.append((bank_id, mes, ext['id'], fin['id']))
            elif fin or ext:
                fora.append((bank_id, mes, 'falta o financeiro' if ext else 'falta o extrato'))
    return usar, fora


def montar(db, cid, ini, fim, repetir=False):
    """Aprovados de todas as contas no período: (itens [(out, s)], já exportados, fora, alertas)."""
    from hub_motor_v109 import _compute, _chave_exp
    import calendar
    usar, fora = pares(db, cid, ini, fim)
    itens, vistos, ja, alertas = [], set(), {}, []
    for bank_id, mes, bid, fid in usar:
        try:
            out, plan = _compute(db, cid, bid, fid)
        except HTTPException as e:
            fora.append((bank_id, mes, str(e.detail)))
            continue
        y, m = int(mes[:4]), int(mes[5:])
        a, b = max(ini, f'{mes}-01'), min(fim, f'{mes}-{calendar.monthrange(y, m)[1]:02d}')
        for s in sorted(out['items'], key=lambda s: (s['date'], s['bank_row'])):
            _chave_exp(out, s)                      # numeração estável das repetições no mesmo dia
        for s in out['items']:
            if s['decision']['status'] != 'APROVADO' or not (a <= str(s['date'])[:10] <= b):
                continue
            ch = _chave_exp(out, s)
            if ch in vistos:
                continue
            vistos.add(ch)
            if s.get('alerta'):
                alertas.append((out, s))
            itens.append((out, s, ch))
    if itens and not repetir:
        chaves = [ch for _, _, ch in itens]
        for i in range(0, len(chaves), 500):
            lote = chaves[i:i + 500]
            q = ','.join('?' * len(lote))
            ja.update({k: em for k, em in db.execute(f'SELECT chave, em FROM motor_exportados_v349 WHERE company_id=? AND chave IN ({q})', (cid, *lote))})
        itens = [x for x in itens if x[2] not in ja]
    return itens, ja, fora, alertas


@router.get('/company/{company_id}/motor/export-consolidado')
def export_consolidado(company_id: str, req: Request, inicio: str = '', fim: str = '', usuario: str = '', repetir: int = 0):
    _local(req, True); cid = only(company_id); ensure_plan(cid)      # v3.0.158: grava "exportado": exige o token da tela (CSRF)
    from hub_motor_v109 import (_br, _chave_usuario, _export_settings, _now, _plan, _schema, _schema_exportados,
                                _usuario_dominio, nome_arquivo)
    from hub_setup import company_record
    import re
    if not (re.fullmatch(r'\d{4}-\d{2}-\d{2}', inicio or '') and re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim or '')) or fim < inicio:
        raise HTTPException(422, 'Informe o período (data inicial e final)')
    if (date.fromisoformat(fim) - date.fromisoformat(inicio)).days > 400:
        raise HTTPException(422, 'Período de no máximo 13 meses por arquivo')
    with _db() as db:
        make_tables(db); source_tables(db); _schema(db); _schema_exportados(db)
        import centro_custo_conc_v3104 as _CCC
        if _CCC.modo(db, cid):
            raise HTTPException(409, 'Esta empresa usa centro de custo nas contas de resultado: gere o arquivo por conta bancária '
                                     '(leiaute de lote com centro de custo).')
        itens, ja, fora, alertas = montar(db, cid, inicio, fim, bool(repetir))
        cfg = _export_settings(db, cid)
        plan = _plan(db, cid)
        cnpj, nome = company_record(db, cid)
    if alertas:
        out, s = alertas[0]
        raise HTTPException(409, f'{plur(len(alertas), "lançamento aprovado precisa", "lançamentos aprovados precisam")} de revisão antes de '
                                 f'exportar. Ex.: {out.get("bank_name", "")} {_br(s["date"])} {s["amount"]}: {s["alerta"]}')
    if not itens:
        raise HTTPException(409, f'Nenhum lançamento aprovado de {_br(inicio)} a {_br(fim)}' + (
            f' que ainda não tenha ido para o sistema contábil: os {len(ja)} desse período já foram. Se você excluiu essa importação no '
            'sistema contábil, marque "Gerar de novo tudo do período".' if ja else '') + (
            f' ({plur(len(fora), "conta/mês ficou", "contas/meses ficaram")} de fora: {fora[0][2]}).' if fora else ''))
    if not cfg.get('dominio_company_code'):
        raise HTTPException(409, 'Informe o código da empresa no sistema contábil na configuração da exportação')
    if usuario:
        cfg['usuario'] = _usuario_dominio(usuario)
    from export_dominio_txt import gerar
    itens.sort(key=lambda x: (str(x[1]['date'])[:10], str(x[0].get('bank_code') or ''), x[1]['bank_row']))
    lancs = [{'date': s['date'], **ln} for _, s, _ in itens for ln in s['lines']]
    contas = {k for k, v in plan.items() if v['analytical']}
    try:
        body, info = gerar(cfg['dominio_company_code'], cnpj, inicio, fim, lancs, contas,
                           controle_cabecalho=cfg['controle_cabecalho'], usuario=cfg['usuario'],
                           complemento_02=cfg['complemento_02'], sequencia=cfg['sequencia'], bom=cfg['bom'])
    except ValueError as e:
        raise HTTPException(422, str(e))
    bancos = sorted({str(o.get('bank_name') or o.get('bank_code') or '') for o, _, _ in itens})
    with _db() as db:
        _, quem = _chave_usuario(req)
        agora = _now()
        db.executemany('INSERT OR REPLACE INTO motor_exportados_v349 VALUES (?,?,?,?,?)',
                       [(cid, ch, o['bank_upload_id'], str(s['date'])[:10], agora) for o, s, ch in itens])
        db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)', (secrets.token_urlsafe(14), cid, 'consolidado', -1,
                   'EXPORTADO_DOMINIO', json.dumps({'lancamentos': info['lancamentos'], 'usuario_dominio': cfg['usuario'], 'inicio': inicio,
                                                    'fim': fim, 'bancos': bancos, 'consolidado': True}),
                   f'Arquivo do sistema contábil consolidado ({len(bancos)} contas) com usuário {cfg["usuario"]}', agora, quem))
    base = nome_arquivo(nome, 'TODAS_AS_CONTAS', inicio, fim)
    return Response(body, media_type='text/plain; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{base}.txt"', 'X-DMF-Usuario-Dominio': cfg['usuario'],
                             'X-DMF-Lancamentos': str(info['lancamentos']), 'X-DMF-Ja-Exportados': str(0 if repetir else len(ja)),
                             'X-DMF-Periodo': f'{inicio}|{fim}', 'X-DMF-Contas': str(len(bancos)),
                             'X-DMF-Fora': str(len(fora))})
