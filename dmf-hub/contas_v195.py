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
    from extrato_unico_v1910 import eh_do_extrato
    out = {}
    for uid, nome, quando, meta in db.execute("SELECT id,filename,imported_at,metadata_json FROM uploads WHERE company_id=? AND kind='bank'", (cid,)):
        m = json.loads(meta or '{}')
        b = m.get('bank_id')
        if not b:
            continue
        item = {'id': uid, 'arquivo': nome, 'importado': quando, 'inicio': str(m.get('start') or '')[:10], 'fim': str(m.get('end') or '')[:10]}
        if eh_virtual(m):
            item['financeiro'] = m.get('finance_source_id')
            out.setdefault(b, {'extratos': [], 'virtuais': [], 'financeiros': [], 'derivados': []})['virtuais'].append(item)
        else:
            out.setdefault(b, {'extratos': [], 'virtuais': [], 'financeiros': [], 'derivados': []})['extratos'].append(item)
    for fid, nome, quando, meta in db.execute("SELECT id,filename,imported_at,metadata_json FROM v08_sources WHERE company_id=? AND kind='finance'", (cid,)):
        m = json.loads(meta or '{}')
        ids = list(dict.fromkeys([m.get('bank_id'), *(m.get('bank_ids') or [])]))
        derivado = eh_do_extrato(m)
        if derivado:
            ids = ids[:1]
        for b in (i for i in ids if i):
            fontes = out.setdefault(b, {'extratos': [], 'virtuais': [], 'financeiros': [], 'derivados': []})
            fontes['derivados' if derivado else 'financeiros'].append(
                {'id': fid, 'arquivo': nome, 'importado': quando, 'inicio': str(m.get('start') or '')[:10],
                 'fim': str(m.get('end') or '')[:10], 'extrato_id': m.get('bank_upload_id')})
    return out


def mes_principal(inicio, fim):
    """v3.0.45: o mês do arquivo é o que tem mais dias no período (financeiro de 02/01 a 13/02 é de janeiro).
    Antes valia qualquer mês tocado, e o arquivo de janeiro aparecia também em fevereiro."""
    from datetime import date, timedelta
    try:
        a = date.fromisoformat(str(inicio)[:10]); b = date.fromisoformat(str(fim or inicio)[:10])
    except ValueError:
        return str(inicio or '')[:7]
    if b < a:
        a, b = b, a
    dias = {}
    d = a
    while d <= b and len(dias) < 400:
        k = d.isoformat()[:7]; dias[k] = dias.get(k, 0) + 1; d += timedelta(days=1)
    return max(sorted(dias), key=lambda k: dias[k]) if dias else str(inicio)[:7]


def _do_mes(itens, mes):
    """O mais recente cujo mês principal é o mês pedido."""
    cand = [x for x in itens if x['inicio'] and mes_principal(x['inicio'], x['fim']) == mes]
    return max(cand, key=lambda x: x['importado']) if cand else None


@router.get('/company/{company_id}/contas')
def contas(company_id: str, req: Request, mes: str = ''):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        make_tables(db); source_tables(db); company_record(db, cid)
        bancos = db.execute('SELECT id,name,compe,branch,account_number,dominio_code FROM bank_accounts WHERE company_id=? ORDER BY name', (cid,)).fetchall()
        f = _fontes(db, cid)
    meses = sorted({mes_principal(x['inicio'], x['fim']) for v in f.values() for k in ('extratos', 'financeiros') for x in v[k] if x['inicio']}, reverse=True)
    mes = mes if mes in meses else (meses[0] if meses else '')
    lista = []
    for bid, nome, compe, ag, conta, cod in bancos:
        v = f.get(bid, {'extratos': [], 'virtuais': [], 'financeiros': [], 'derivados': []})
        fin, ext = _do_mes(v['financeiros'], mes), _do_mes(v['extratos'], mes)
        virt = next((x for x in v['virtuais'] if fin and x.get('financeiro') == fin['id']), None)
        derivado = next((x for x in v['derivados'] if ext and x['extrato_id'] == ext['id']), None)
        lista.append({'bank_id': bid, 'nome': nome, 'compe': compe, 'agencia': ag, 'conta': conta, 'codigo': cod,
                      'financeiro': fin and {'id': fin['id'], 'arquivo': fin['arquivo']},
                      'extrato': ext and {'id': ext['id'], 'arquivo': ext['arquivo'], 'inicio': ext['inicio'], 'fim': ext['fim']},
                      'so_financeiro': virt and {'id': virt['id']}, 'so_extrato': not fin and derivado and {'id': derivado['id']}})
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
        v = _fontes(db, cid).get(bank_id, {'extratos': [], 'virtuais': [], 'financeiros': [], 'derivados': []})
        meses = sorted({mes_principal(x['inicio'], x['fim']) for k in ('extratos', 'financeiros') for x in v[k] if x['inicio']}, reverse=True)
        mes = mes or (meses[0] if meses else '')
        fin, ext = _do_mes(v['financeiros'], mes), _do_mes(v['extratos'], mes)
        virt = next((x for x in v['virtuais'] if fin and x.get('financeiro') == fin['id']), None)
        derivado = next((x for x in v['derivados'] if ext and x['extrato_id'] == ext['id']), None)
        out = {'bank_id': bank_id, 'mes': mes, 'modo': 'vazio', 'conferencia': None, 'lancamentos': None}
        # v3.0.45: a tela de baixo abre exatamente nestes arquivos (vazio = nada), nunca nos de outro mês
        out['ids'] = {'bank_upload_id': (virt or ext or {}).get('id', ''), 'finance_source_id': (fin or {}).get('id', '')}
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
        elif ext and derivado:
            out['modo'] = 'so_extrato'
            ids = (ext['id'], derivado['id'])
        else:
            out['modo'] = 'so_extrato_pendente' if ext else 'so_financeiro_pendente'
            out['situacao'] = ('Extrato importado. Abra a conta e clique em “Usar só o extrato”.' if ext else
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


# ------------------------------------------------------------------ importação em lote (vários arquivos do mês)

def _digitos(v):
    import re
    return re.sub(r'\D', '', str(v or '')).lstrip('0')


def casar_conta(kind, meta, bancos):
    """Conta cadastrada que corresponde à conta impressa no arquivo. Devolve (bank_id, motivo)."""
    import re
    from bank_adapters import name_key
    if kind == 'finance':
        impressa = str(meta.get('account_printed') or meta.get('account') or '')
        alvo = _digitos(meta.get('account') or impressa)
        nome_banco = name_key(re.sub(r'(?i)\bBANCO\b', '', str(meta.get('bank_printed') or '')))
    else:
        impressa = str(meta.get('account') or '')
        alvo = _digitos(impressa)
        nome_banco = name_key(str(meta.get('bank') or '')) if meta.get('bank') != 'OFX' else ''
    if not alvo:
        return None, 'O arquivo não traz o número da conta: escolha a conta.'
    achados = []
    for bid, nome, compe, ag, conta, cod in bancos:
        c = _digitos(conta)
        if not c:
            continue
        mesma = (c == alvo or (kind == 'finance' and not re.search(r'-\s*[\dXx]\s*$', impressa) and len(alvo) >= 5 and c.startswith(alvo))
                 # OFX do Itaú: ACCTID = agência + conta ("8885" + "997869")
                 or (kind == 'bank' and meta.get('bank') == 'OFX' and _digitos(ag) and alvo == _digitos(ag) + c))
        if mesma and (not nome_banco or nome_banco in name_key(nome) or name_key(nome) in nome_banco):
            achados.append(bid)
    if len(achados) == 1:
        return achados[0], f'Conta {impressa} cadastrada.'
    if len(achados) > 1:
        return None, f'Mais de uma conta cadastrada com o número {impressa}: escolha.'
    return None, f'Conta {impressa} não está cadastrada nesta empresa: cadastre-a ou escolha outra.'


@router.post('/company/{company_id}/lote/identificar')
async def lote_identificar(company_id: str, req: Request):
    """Lê UM arquivo (sem gravar nada) e diz o que é, de que conta e de que período."""
    _local(req); cid = only(company_id); ensure_plan(cid)
    from starlette.concurrency import run_in_threadpool
    from hub_imports import identify_document, process
    form = await req.form(max_files=1, max_fields=2)
    try:
        up = form.get('file')
        if not up:
            raise HTTPException(422, 'Selecione um arquivo')
        raw = await up.read(150 * 1024 * 1024 + 1)
        nome = up.filename
    finally:
        await form.close()
    if len(raw) > 150 * 1024 * 1024:
        raise HTTPException(413, 'Arquivo acima de 150 MB')
    try:
        idn = await run_in_threadpool(identify_document, raw, nome)
    except ValueError as e:
        return {'arquivo': nome, 'tipo': None, 'erro': str(e)}
    kind = idn.get('kind')
    out = {'arquivo': nome, 'tipo': kind, 'nome_tipo': idn.get('name')}
    if kind not in ('bank', 'finance'):
        return out
    if idn.get('dividir'):               # v3.0.155: extrato com várias contas: a tela pede as partes (uma por conta) e lê cada uma
        out['dividir'] = True
        return out
    try:
        r = await run_in_threadpool(process, raw, nome, kind)
    except ValueError as e:
        out['erro'] = str(e)
        return out
    m = r.get('metadata', {})
    with _db() as db:
        make_tables(db)
        bancos = db.execute('SELECT id,name,compe,branch,account_number,dominio_code FROM bank_accounts WHERE company_id=?', (cid,)).fetchall()
        if m.get('multi_contas'):
            import sistema_controle_v320 as SC
            guardados = SC.vinculos(db, cid)
    if m.get('multi_contas'):
        # v3.0.20: um PDF com várias contas (e meses) vira uma linha por conta e mês no lote
        partes = []
        for p in m.get('partes') or []:
            bid, motivo = (None, '') if p['caixa'] or p['sem_movimento'] else SC.sugerir_conta(p, bancos, guardados)
            if not bid and not (p['caixa'] or p['sem_movimento']) and not p.get('conta') and len(bancos) == 1:
                bid, motivo = bancos[0][0], 'Única conta cadastrada (o relatório não diz a conta): confira.'   # v3.0.65
            partes.append({'parte': p['parte'], 'secao': p['secao'], 'mes': p['mes'], 'inicio': p['inicio'], 'fim': p['fim'],
                           'linhas': p['linhas'], 'saldo_inicial': p['saldo_inicial'], 'saldo_final': p['saldo_final'],
                           'caixa': p['caixa'], 'sem_movimento': p['sem_movimento'], 'conferido': p['conferido'],
                           'avisos': p['avisos'][:3], 'centavos': p['centavos'], 'bank_id': bid, 'motivo': motivo})
        out.update(multi_contas=True, partes=partes, inicio=str(m.get('start') or '')[:10], fim=str(m.get('end') or '')[:10])
        return out
    bid, motivo = casar_conta(kind, m, bancos)
    sf = m.get('saldo_final') if isinstance(m.get('saldo_final'), dict) else None
    # saldo de fechamento de cada dia (último do dia), para usar o do último dia do financeiro
    por_dia = {}
    for d in m.get('daily_balances') or []:
        if isinstance(d, dict) and d.get('data'):
            por_dia[str(d['data'])[:10]] = d.get('valor')
    out.update(bank_id=bid, motivo=motivo, linhas=len(r.get('rows', [])),
               inicio=str(m.get('start') or '')[:10], fim=str(m.get('end') or '')[:10],
               conta_impressa=m.get('account_printed') or m.get('account') or '',
               banco_impresso=m.get('bank_printed') or m.get('bank') or '',
               saldo_final=sf, saldo_por_dia=por_dia, avisos=[w for w in m.get('warnings', []) if 'DIVERG' in w.upper() or 'difere' in w][:3])
    return out
