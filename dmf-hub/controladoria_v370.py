"""v3.0.70: Controladoria — visão gerencial em cima de tudo que já está importado na empresa.

Uma base única de "fatos" (linhas com mês, centro, pessoa, categoria, tipo, natureza, conta e valor), montada na hora a
partir do que o Saldovera já guarda — nada é digitado nem duplicado:
  folha       folha por centro de custo (Domínio › Movimentos), importada aqui
  compras     notas de entrada do MV, linha a linha do rateio (setor, conta/estoque do MV)
  notas_xml   notas dos XML (serviços e mercadorias que não vieram pelo MV)
  financeiro  relatório financeiro (pagamentos/recebimentos com favorecido)
  extratos    extratos bancários
  contabil    lançamentos já classificados: provisões (MV e XML) + conciliação aprovada

A tela (Explorar) cruza essas linhas do jeito que o operador quiser; o Painel e o Balancete gerencial são leituras
prontas das mesmas linhas. Tudo é leitura: nada é lançado, aprovado ou enviado ao sistema contábil daqui.
Valores trafegam em centavos inteiros (soma exata no navegador).
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request, UploadFile

router = APIRouter()
API = '/api/v22/company/{company_id}/controladoria'
Z = Decimal('0')
FONTES = {
    'folha': {'nome': 'Folha por centro de custo', 'dims': {'centro': 'Centro de custo', 'pessoa': 'Empregado', 'categoria': 'Rubrica',
                                                            'tipo': 'Tipo', 'natureza': 'Natureza', 'detalhe': 'Custo gerencial'}},
    'compras': {'nome': 'Compras e serviços (notas do MV)', 'dims': {'centro': 'Setor', 'pessoa': 'Fornecedor', 'categoria': 'Conta / estoque do MV',
                                                                     'tipo': 'Tipo', 'natureza': 'Conta de custo do MV'}},
    'notas_xml': {'nome': 'Notas dos XML', 'dims': {'centro': 'Setor', 'pessoa': 'Fornecedor', 'categoria': 'Serviço / natureza',
                                                    'tipo': 'Modelo', 'natureza': 'Grupo'}},
    'financeiro': {'nome': 'Financeiro (pagamentos e recebimentos)', 'dims': {'centro': 'Conta bancária', 'pessoa': 'Favorecido', 'categoria': 'Operação',
                                                                              'tipo': 'Entrada / saída', 'natureza': 'Histórico'}},
    'extratos': {'nome': 'Extratos bancários', 'dims': {'centro': 'Conta bancária', 'pessoa': 'Favorecido', 'categoria': 'Histórico',
                                                        'tipo': 'Entrada / saída', 'natureza': 'Situação'}},
    'contabil': {'nome': 'Lançamentos contábeis (classificados)', 'dims': {'centro': 'Centro de custo', 'pessoa': 'Origem', 'categoria': 'Conta contábil',
                                                                           'tipo': 'Débito / crédito', 'natureza': 'Grupo do plano'}},
}
CUSTO, FORA = 'Entra no custo', 'Fora do custo (desconto, informativo)'
COLS = ('mes', 'data', 'centro', 'pessoa', 'categoria', 'tipo', 'natureza', 'conta', 'doc', 'detalhe', 'valor')


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _tabelas(db):
    db.execute('''CREATE TABLE IF NOT EXISTS ctrl_folha_v370 (company_id TEXT NOT NULL, competencia TEXT NOT NULL, sha TEXT NOT NULL,
                  nome TEXT NOT NULL, em TEXT NOT NULL, dados TEXT NOT NULL, PRIMARY KEY(company_id, competencia))''')
    db.execute('''CREATE TABLE IF NOT EXISTS ctrl_cfg_v371 (company_id TEXT PRIMARY KEY, dados TEXT NOT NULL, em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS ctrl_orc_v371 (company_id TEXT NOT NULL, mes TEXT NOT NULL, indicador TEXT NOT NULL,
                  centro TEXT NOT NULL, valor TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id, mes, indicador, centro))''')
    db.execute('''CREATE TABLE IF NOT EXISTS ctrl_visoes_v370 (company_id TEXT NOT NULL, id TEXT NOT NULL, nome TEXT NOT NULL,
                  config TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id, id))''')


def _ctx(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, gravar)
    return only(company_id), _db


def _dec(v):
    if isinstance(v, Decimal):
        return v
    s = str(v or '0').strip()
    try:
        if ',' in s:
            s = s.replace('.', '').replace(',', '.')
        return Decimal(s)
    except Exception:
        return Z


def _f(mes='', data='', centro='', pessoa='', categoria='', tipo='', natureza='', conta='', doc='', detalhe='', valor=Z):
    data = str(data or '')[:10]
    return {'mes': mes or data[:7], 'data': data, 'centro': centro or '', 'pessoa': pessoa or '', 'categoria': categoria or '',
            'tipo': tipo or '', 'natureza': natureza or '', 'conta': conta or '', 'doc': str(doc or ''), 'detalhe': detalhe or '',
            'valor': valor}


# ------------------------------------------------------------------ fontes

# v3.0.71: encargos patronais e provisões que o relatório de movimentos não traz — ESTIMADOS por percentual que o
# operador informa (base: proventos que entram no custo, por empregado). Sem percentual, nada é estimado.
ENCARGOS = (('inss', 'INSS patronal (estimado)'), ('rat', 'RAT/FAP (estimado)'), ('terceiros', 'Terceiros/Sistema S (estimado)'),
            ('ferias', 'Provisão de férias + 1/3 (estimada)'), ('decimo', 'Provisão de 13º (estimada)'))
NAT_FOLHA_CONTABIL = ('Salários', 'Adicionais e gratificações', 'Férias', '13º salário', 'Rescisão', 'FGTS',
                      'Desconto INSS', 'Desconto IRRF', 'Desconto adiantamento', 'Outros descontos') + tuple(n for _, n in ENCARGOS) \
    + ('Encargos sobre provisões (estimado)',)
CFG_PADRAO = {'encargos': {k: '0' for k, _ in ENCARGOS}, 'encargos_sobre_provisoes': False, 'contas_folha': {}}


def config(db, cid):
    _tabelas(db)
    r = db.execute('SELECT dados FROM ctrl_cfg_v371 WHERE company_id=?', (cid,)).fetchone()
    c = json.loads(json.dumps(CFG_PADRAO))
    if r:
        g = json.loads(r[0])
        c['encargos'].update({k: str(v) for k, v in (g.get('encargos') or {}).items() if k in c['encargos']})
        c['encargos_sobre_provisoes'] = bool(g.get('encargos_sobre_provisoes'))
        c['contas_folha'] = {k: v for k, v in (g.get('contas_folha') or {}).items() if k in NAT_FOLHA_CONTABIL}
    return c


def fatos_folha(db, cid, cfg=None):
    cfg = cfg or config(db, cid)
    pct = {k: _dec(v) for k, v in cfg['encargos'].items() if _dec(v) > 0}
    out = []
    for comp, blob in db.execute('SELECT competencia,dados FROM ctrl_folha_v370 WHERE company_id=?', (cid,)):
        base = {}
        for l in json.loads(blob)['linhas']:
            out.append(_f(mes=comp, data=comp + '-01', centro=l['cc'], pessoa=l['empregado'], categoria=l['rubrica'], tipo=l['tipo'],
                          natureza=l['natureza'], detalhe=CUSTO if l['custo'] else FORA, valor=_dec(l['valor'])))
            if l['custo'] and l['natureza'] != 'FGTS':
                k = (l['cc'], l['empregado'])
                base[k] = base.get(k, Z) + _dec(l['valor'])
        if not pct:
            continue
        for (cc, emp), b in base.items():
            for k, nome in ENCARGOS:
                if k in pct:
                    v = (b * pct[k] / 100).quantize(Decimal('0.01'))
                    if v:
                        out.append(_f(mes=comp, data=comp + '-01', centro=cc, pessoa=emp, categoria=f'{nome} {_pct_br(pct[k])}%', tipo='Encargo (estimado)',
                                      natureza=nome, detalhe=CUSTO, valor=v))
            if cfg.get('encargos_sobre_provisoes') and (pct.get('ferias') or pct.get('decimo')):
                prov = b * (pct.get('ferias', Z) + pct.get('decimo', Z)) / 100
                taxa = pct.get('inss', Z) + pct.get('rat', Z) + pct.get('terceiros', Z) + Decimal('8')     # + FGTS 8%
                v = (prov * taxa / 100).quantize(Decimal('0.01'))
                if v:
                    out.append(_f(mes=comp, data=comp + '-01', centro=cc, pessoa=emp, categoria=f'Encargos sobre provisões {_pct_br(taxa)}%',
                                  tipo='Encargo (estimado)', natureza='Encargos sobre provisões (estimado)', detalhe=CUSTO, valor=v))
    return out


def _notas_mv(db, cid):
    import notas_mv_v353 as MV
    MV._tabelas(db)
    vistas, out = set(), []
    for sha, in db.execute('SELECT sha FROM notas_mv_arquivos_v353 WHERE company_id=? ORDER BY em DESC', (cid,)):
        try:
            lido, notas, regras, exc, imp, exp, nome = MV._estado(db, cid, sha)
        except Exception:
            continue
        for n in notas:
            if n['chave'] in vistas:
                continue
            vistas.add(n['chave'])
            out.append((n, regras, exc, imp))
    return out


def fatos_compras(db, cid):
    import notas_mv_v353 as MV
    out = []
    for n, *_ in _notas_mv(db, cid):
        sinal = -1 if n.get('devolucao') else 1
        tipo = ('Devolução' if n.get('devolucao') else 'Serviço' if MV.eh_servico(n) else 'Mercadoria')
        rat = n.get('rateio') or [{'setor': '', 'valor': n['total']}]
        for r in rat:
            cmv = ' '.join(x for x in (str(r.get('conta_mv') or ''), str(r.get('conta_mv_nome') or '')) if x)
            custo = ' '.join(x for x in (str(r.get('custo') or ''), str(r.get('custo_nome') or '')) if x)
            out.append(_f(data=n['emissao'], centro=r.get('setor') or '', pessoa=n['fornecedor'], categoria=cmv, tipo=tipo, natureza=custo,
                          conta=str(r.get('conta_dominio') or ''), doc=n['numero'], valor=sinal * _dec(r['valor'])))
    return out


def fatos_xml(db, cid):
    import provisao_xml_v356 as X
    out = []
    try:
        notas = [n for n in X._notas(db, cid) if not n.get('ignorada') and not n.get('tambem_no_mv')]   # v3.0.72: sem duplicar o MV
    except Exception:
        return out
    for n in notas:
        sv = n.get('servico') or {}
        cat = f'{sv.get("item", "")} {sv.get("descricao", "")}'.strip()
        out.append(_f(data=n.get('competencia') or n['emissao'], pessoa=n['fornecedor'], categoria=cat or n.get('modelo', ''),
                      tipo=n.get('modelo', ''), natureza=sv.get('grupo', '') if sv else '', doc=n['numero'],
                      detalhe=(n.get('descricao') or '')[:160], valor=-_dec(n['total']) if n.get('devolucao') else _dec(n['total'])))
    return out


def _bancos(db, cid):
    return {i: f'{n}' + (f' · {c}' if c else '') for i, n, c in db.execute('SELECT id,name,account_number FROM bank_accounts WHERE company_id=?', (cid,))}


def _pct_br(v):
    """v3.0.186: percentual com vírgula (20,0 → 20; 11,11 → 11,11), como nas telas."""
    t = format(Decimal(str(v)).normalize(), 'f')
    return t.replace('.', ',')


def fatos_financeiro(db, cid):
    from mv_extrato_v301 import OPERACOES, completar_mv
    bancos, out, vistos = _bancos(db, cid), [], set()
    try:
        fontes = db.execute("SELECT id,metadata_json,rows_json FROM v08_sources WHERE company_id=? AND kind='finance'", (cid,)).fetchall()
    except Exception:
        return out
    for i, meta, rows in fontes:
        m = json.loads(meta or '{}')
        if m.get('origem') in ('extrato', 'financeiro'):
            continue
        rows = json.loads(rows)
        completar_mv(rows)
        ids = m.get('bank_ids') or [m.get('bank_id')]
        conta = bancos.get(ids[0], '') if len(ids) == 1 else 'Várias contas'
        for r in rows:
            v = _dec(r.get('valor'))
            k = (str(r.get('data', ''))[:10], r.get('documento', ''), r.get('pessoa') or r.get('descricao', ''), str(v), r.get('parcela', ''))
            if k in vistos:                          # o mesmo título em dois relatórios importados
                continue
            vistos.add(k)
            op = OPERACOES.get(r.get('operacao') or '', '') or r.get('forma_pagamento') or ''
            sem = '(' + (op or re.sub(r'[\d/.-]+', ' ', str(r.get('descricao') or 'sem favorecido')).strip()[:32].strip() or 'sem favorecido') + ')'
            out.append(_f(data=r.get('data'), centro=conta, pessoa=r.get('pessoa') or sem, categoria=op or 'Outros',
                          tipo='Entrada' if v > 0 else 'Saída', natureza=(r.get('categoria') or r.get('historico_mv') or r.get('descricao') or '')[:90],
                          doc=r.get('documento', ''), detalhe=(r.get('descricao') or '')[:120], valor=v))
    return out


def _chave_hist(desc):
    t = re.sub(r'[\d./*-]+', ' ', str(desc or '').upper())
    return ' '.join(t.split()[:3]) or '(sem histórico)'


def fatos_extratos(db, cid):
    bancos, out = _bancos(db, cid), []
    for meta, rows in db.execute('''SELECT u.metadata_json,e.rows_json FROM uploads u JOIN extractions e ON e.upload_id=u.id AND e.company_id=u.company_id
            WHERE u.company_id=? AND u.kind='bank' ''', (cid,)):
        m = json.loads(meta or '{}')
        if m.get('origem') == 'financeiro':
            continue
        conta = bancos.get(m.get('bank_id'), m.get('bank') or '')
        for r in json.loads(rows):
            v = _dec(r.get('valor'))
            out.append(_f(data=r.get('data'), centro=conta, pessoa=r.get('favorecido') or '', categoria=_chave_hist(r.get('descricao')),
                          tipo='Entrada' if v > 0 else 'Saída', doc=r.get('documento', ''), detalhe=(r.get('descricao') or '')[:120], valor=v))
    return out


def _grupos(plano):
    """Nome do grupo de 1º nível do plano (pela classificação): '1' -> 'ATIVO'..."""
    por_classe = {str(p.get('class_code') or ''): p.get('description') or '' for p in plano.values()}
    return lambda conta: (lambda c: f'{c} {por_classe.get(c, "")}'.strip() if c else '(fora do plano)')(
        str((plano.get(conta) or {}).get('class_code') or '').split('.')[0])


def fatos_contabil(db, cid):
    """Partidas (débito +, crédito −) do que já está classificado: provisões do MV, provisões dos XML e conciliação aprovada."""
    import notas_mv_v353 as MV
    plano = MV._plano(db, cid)
    grupo = _grupos(plano)
    nome = lambda c: f'{c} {(plano.get(c) or {}).get("description", "")}'.strip()
    out, pend = [], {'notas': 0, 'valor': Z}

    def notas(lista, origem):
        for n, regras, exc, imp in lista:
            try:
                ls, _ = MV.lancamentos(n, MV._regra_da_nota(n, regras, exc), imp)
            except Exception:
                ls = None
            if not ls:
                pend['notas'] += 1
                pend['valor'] += _dec(n.get('total'))
                continue
            for l in ls:
                v = _dec(l['valor'])
                out.append(_f(data=n['emissao'], centro=l.get('cc') or '', pessoa=origem, categoria=nome(l['conta']),
                              tipo='Débito' if l['lado'] == 'D' else 'Crédito', natureza=grupo(l['conta']), conta=l['conta'],
                              doc=n['numero'], detalhe=(l.get('hist') or '')[:140], valor=v if l['lado'] == 'D' else -v))
    notas(_notas_mv(db, cid), 'Provisão (notas do MV)')
    try:
        import provisao_xml_v356 as X
        lido, ns, regras, exc, imp, exp = X._estado(db, cid)
        notas([(n, regras, exc, imp) for n in ns if not n.get('tambem_no_mv')], 'Provisão (XML)')   # v3.0.72: MV × XML uma vez só
    except Exception:
        pass
    # conciliação aprovada: a data é a do movimento do extrato
    rows_de = {}
    try:
        decs = db.execute("SELECT bank_upload_id,bank_row,lines_json FROM motor_decisions_v109 WHERE company_id=? AND status='APROVADO'", (cid,)).fetchall()
    except Exception:
        decs = []
    for uid, br, lines in decs:
        if uid not in rows_de:
            r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
            rows_de[uid] = json.loads(r[0]) if r else []
        rws = rows_de[uid]
        data = str(rws[br].get('data', ''))[:10] if 0 <= br < len(rws) else ''
        for l in json.loads(lines or '[]'):
            v = _dec(l.get('value'))
            for lado, c in (('D', l.get('debit')), ('C', l.get('credit'))):
                if c:
                    out.append(_f(data=data, pessoa='Conciliação bancária', categoria=nome(str(c)), tipo='Débito' if lado == 'D' else 'Crédito',
                                  natureza=grupo(str(c)), conta=str(c), detalhe=(l.get('history') or '')[:140], valor=v if lado == 'D' else -v))
    # v3.0.71: folha gerencial (com encargos estimados) nas naturezas que têm conta de débito e crédito configuradas
    cfg = config(db, cid)
    mapa = {k: v for k, v in cfg['contas_folha'].items() if v.get('debito') and v.get('credito')}
    sem = {}
    for f in fatos_folha(db, cid, cfg):
        if f['natureza'] not in NAT_FOLHA_CONTABIL or not f['valor']:
            continue
        m = mapa.get(f['natureza'])
        if not m:
            if f['detalhe'] == CUSTO:                       # custo da folha que ficou fora do balancete
                sem[f['mes']] = sem.get(f['mes'], Z) + f['valor']
            continue
        orig = 'Folha (estimado)' if f['tipo'] == 'Encargo (estimado)' else 'Folha'
        v = abs(f['valor'])
        for lado, c in (('D', m['debito']), ('C', m['credito'])):
            out.append(_f(mes=f['mes'], data=f['data'], centro=f['centro'], pessoa=orig, categoria=nome(c),
                          tipo='Débito' if lado == 'D' else 'Crédito', natureza=grupo(c), conta=c,
                          detalhe=f'{f["natureza"]} · {f["pessoa"]}'[:140], valor=v if lado == 'D' else -v))
    fatos_contabil.folha_sem_conta = {k: str(v) for k, v in sem.items()}
    fatos_contabil.pendentes = {'notas': pend['notas'], 'valor': str(pend['valor'])}
    return out


LEITORES = {'folha': fatos_folha, 'compras': fatos_compras, 'notas_xml': fatos_xml, 'financeiro': fatos_financeiro,
            'extratos': fatos_extratos, 'contabil': fatos_contabil}


def fatos(db, cid, fontes=None, de='', ate=''):
    _tabelas(db)
    saida = {}
    for k in (fontes or LEITORES):
        if k not in LEITORES:
            continue
        try:
            fs = LEITORES[k](db, cid)
        except Exception:
            fs = []
        fs = [f for f in fs if f['mes'] and (not de or f['mes'] >= de) and (not ate or f['mes'] <= ate)]
        saida[k] = fs
    return saida


def compacto(fs):
    """Linhas como listas, textos repetidos por índice, valor em centavos: leve para o navegador."""
    dic, idx, rows = [], {}, []

    def i(s):
        if s not in idx:
            idx[s] = len(dic)
            dic.append(s)
        return idx[s]
    for f in fs:
        rows.append([i(f[c]) for c in COLS[:-1]] + [int((f['valor'] * 100).to_integral_value())])
    return {'cols': list(COLS), 'dic': dic, 'rows': rows}


# ------------------------------------------------------------------ balancete gerencial

def _saldos_anteriores(db, cid, mes):
    """Saldo final do último balancete importado que termina antes do mês (por código de conta)."""
    melhor = None
    for uid, meta in db.execute("SELECT id,metadata_json FROM uploads WHERE company_id=? AND kind='balancete'", (cid,)):
        m = json.loads(meta or '{}')
        fim = str(m.get('end') or '')
        iso = f'{fim[6:10]}-{fim[3:5]}-{fim[:2]}' if re.fullmatch(r'\d{2}/\d{2}/\d{4}', fim) else fim[:10]
        if iso and iso[:7] < mes and (melhor is None or iso > melhor[0]):
            melhor = (iso, uid)
    if not melhor:
        return {}, ''
    r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, melhor[1])).fetchone()
    saldos = {}
    for x in json.loads(r[0]) if r else []:
        if x.get('analitica') == 'SIM':
            saldos[str(x['codigo'])] = _dec(x.get('saldo_atual'))
    return saldos, melhor[0]


def balancete(db, cid, mes):
    import notas_mv_v353 as MV
    if not re.fullmatch(r'\d{4}-\d{2}', mes or ''):
        raise HTTPException(422, 'Informe o mês (AAAA-MM)')
    plano = MV._plano(db, cid)
    grupo = _grupos(plano)
    cont = fatos_contabil(db, cid)
    ant, ant_data = _saldos_anteriores(db, cid, mes)
    contas = {}

    def c(cod):
        return contas.setdefault(cod, {'conta': cod, 'nome': (plano.get(cod) or {}).get('description', ''),
                                       'classe': str((plano.get(cod) or {}).get('class_code') or ''), 'grupo': grupo(cod),
                                       'anterior': ant.get(cod, Z), 'entre': Z, 'debito': Z, 'credito': Z, 'mes_anterior': Z, 'origens': {}})
    ant_mes = _mes_add(mes, -1)
    for f in cont:
        x = c(f['conta'])
        if f['mes'] == mes:
            if f['valor'] > 0:
                x['debito'] += f['valor']
            else:
                x['credito'] -= f['valor']
            x['origens'][f['pessoa']] = x['origens'].get(f['pessoa'], Z) + f['valor']
        elif ant_data and ant_data[:7] < f['mes'] < mes:
            x['entre'] += f['valor']                       # meses entre o balancete e o mês: entram no saldo de abertura
        if f['mes'] == ant_mes:
            x['mes_anterior'] += f['valor']
    for cod in ant:
        if cod in plano:
            c(cod)
    linhas = []
    for x in contas.values():
        abertura = x['anterior'] + x['entre']
        mov = x['debito'] - x['credito']
        if not (abertura or x['debito'] or x['credito'] or x['mes_anterior']):
            continue
        linhas.append({'conta': x['conta'], 'nome': x['nome'], 'classe': x['classe'], 'grupo': x['grupo'], 'abertura': str(abertura),
                       'debito': str(x['debito']), 'credito': str(x['credito']), 'movimento': str(mov), 'saldo': str(abertura + mov),
                       'mov_mes_anterior': str(x['mes_anterior']), 'origens': {k: str(v) for k, v in x['origens'].items()}})
    linhas.sort(key=lambda l: ([int(p) if p.isdigit() else 0 for p in l['classe'].split('.')] if l['classe'] else [9999], l['conta']))
    td = sum((_dec(l['debito']) for l in linhas), Z)
    tc = sum((_dec(l['credito']) for l in linhas), Z)
    folha_sem = getattr(fatos_contabil, 'folha_sem_conta', {}).get(mes, '0')
    return {'mes': mes, 'linhas': linhas, 'debitos': str(td), 'creditos': str(tc), 'fecha': td == tc,
            'saldo_anterior_de': ant_data, 'pendentes': getattr(fatos_contabil, 'pendentes', {'notas': 0, 'valor': '0'}),
            'folha_fora': folha_sem,
            'avisos': ['Balancete GERENCIAL: soma o que o Saldovera já classificou (provisões do MV e dos XML + conciliação aprovada). '
                       'Não substitui o balancete do sistema contábil: o que ainda não foi classificado e os lançamentos manuais não estão aqui; '
                       'a folha só entra nas naturezas com contas configuradas (e os encargos, quando informados, são ESTIMADOS).']
                      + ([f'Saldo de abertura: balancete importado que termina em {ant_data[8:]}/{ant_data[5:7]}/{ant_data[:4]}.'] if ant_data
                         else ['Sem balancete anterior importado: os saldos mostram só o movimento do mês.'])}


def _mes_add(mes, n):
    a, m = int(mes[:4]), int(mes[5:7]) + n
    while m > 12:
        a, m = a + 1, m - 12
    while m < 1:
        a, m = a - 1, m + 12
    return f'{a:04d}-{m:02d}'


# ------------------------------------------------------------------ rotas

@router.get('/controladoria')
async def pagina():
    from pathlib import Path
    from fastapi.responses import FileResponse
    return FileResponse(Path(__file__).resolve().parent / 'controladoria.html', media_type='text/html')


@router.get(API + '/fatos')
def rota_fatos(company_id: str, req: Request, fontes: str = '', de: str = '', ate: str = ''):
    cid, _db = _ctx(req, company_id)
    for v in (de, ate):
        if v and not re.fullmatch(r'\d{4}-\d{2}', v):
            raise HTTPException(422, 'Mês inválido (AAAA-MM)')
    pedidas = [f for f in fontes.split(',') if f] or list(LEITORES)
    with _db() as db:
        fs = fatos(db, cid, pedidas, de, ate)
        pend = getattr(fatos_contabil, 'pendentes', None) if 'contabil' in fs else None
    return {'fontes': {k: {**FONTES[k], 'linhas': len(v), 'meses': sorted({f['mes'] for f in v}), **compacto(v)} for k, v in fs.items()},
            'pendentes_contabil': pend}


@router.get(API + '/balancete')
def rota_balancete(company_id: str, req: Request, mes: str = ''):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _tabelas(db)
        return balancete(db, cid, mes)


@router.post(API + '/folha')
async def rota_folha(company_id: str, req: Request, file: UploadFile):
    import asyncio
    import folha_cc_v370 as FC
    from hub_setup import company_record
    cid, _db = _ctx(req, company_id, True)
    raw = await file.read(15 * 1024 * 1024 + 1)
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(413, 'Arquivo acima de 15 MB')
    if not raw.lstrip().startswith(b'%PDF-'):
        raise HTTPException(422, 'Envie o PDF do relatório "Movimentos" da folha por centro de custo')
    try:
        lido = await asyncio.to_thread(FC.ler, raw)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    with _db() as db:
        _tabelas(db)
        cnpj = re.sub(r'\D', '', company_record(db, cid)[0] or '')
        if lido['cnpj'] and cnpj and lido['cnpj'][:8] != cnpj[:8]:
            raise HTTPException(409, f'A folha é de outra empresa ({lido["empresa"]}, CNPJ {lido["cnpj"]}); nada foi importado.')
        ja = db.execute('SELECT sha FROM ctrl_folha_v370 WHERE company_id=? AND competencia=?', (cid, lido['competencia'])).fetchone()
        dados = {'linhas': [{**l, 'valor': str(l['valor']), 'informado': str(l['informado'])} for l in lido['linhas']],
                 'resumo': {k: str(lido[k]) for k in ('empresa', 'centros', 'empregados', 'total_impresso', 'proventos', 'descontos', 'fgts', 'custo')}}
        db.execute('INSERT OR REPLACE INTO ctrl_folha_v370 VALUES (?,?,?,?,?,?)',
                   (cid, lido['competencia'], lido['hash'], (file.filename or 'folha.pdf')[:180], _agora(), json.dumps(dados, ensure_ascii=False)))
    return {'salvo': True, 'competencia': lido['competencia'], 'substituiu': bool(ja), 'mesmo_arquivo': bool(ja and ja[0] == lido['hash']),
            'resumo': dados['resumo'], 'avisos': lido['avisos']}


@router.delete(API + '/folha/{competencia}')
def rota_folha_excluir(company_id: str, competencia: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    with _db() as db:
        _tabelas(db)
        n = db.execute('DELETE FROM ctrl_folha_v370 WHERE company_id=? AND competencia=?', (cid, competencia)).rowcount
    if not n:
        raise HTTPException(404, 'Folha não encontrada')
    return {'excluida': True}


@router.get(API + '/fontes')
def rota_fontes(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        fs = fatos(db, cid)
        folhas = [{'competencia': c, 'nome': n, 'em': e, **json.loads(d)['resumo']} for c, n, e, d in db.execute(
            'SELECT competencia,nome,em,dados FROM ctrl_folha_v370 WHERE company_id=? ORDER BY competencia DESC', (cid,))]
    meses = sorted({f['mes'] for v in fs.values() for f in v})
    return {'meses': meses, 'folhas': folhas,
            'fontes': [{'chave': k, 'nome': FONTES[k]['nome'], 'linhas': len(v),
                        'por_mes': {m: sum(1 for f in v if f['mes'] == m) for m in sorted({f['mes'] for f in v})}} for k, v in fs.items()]}


@router.get(API + '/visoes')
def rota_visoes(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _tabelas(db)
        return {'visoes': [{'id': i, 'nome': n, 'config': json.loads(c), 'em': e} for i, n, c, e in db.execute(
            'SELECT id,nome,config,em FROM ctrl_visoes_v370 WHERE company_id=? ORDER BY nome', (cid,))]}


@router.post(API + '/visoes')
async def rota_visao_salvar(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    obj = await req.json()
    nome = re.sub(r'\s+', ' ', str(obj.get('nome') or '')).strip()[:80]
    cfg = obj.get('config')
    if not nome or not isinstance(cfg, dict):
        raise HTTPException(422, 'Dê um nome à visão')
    blob = json.dumps(cfg, ensure_ascii=False)
    if len(blob) > 20_000 or cfg.get('fonte') not in FONTES:
        raise HTTPException(422, 'Configuração da visão inválida')
    vid = str(obj.get('id') or '')
    with _db() as db:
        _tabelas(db)
        if vid and not db.execute('SELECT 1 FROM ctrl_visoes_v370 WHERE company_id=? AND id=?', (cid, vid)).fetchone():
            vid = ''
        if not vid:
            mesmo = db.execute('SELECT id FROM ctrl_visoes_v370 WHERE company_id=? AND nome=?', (cid, nome)).fetchone()
            vid = mesmo[0] if mesmo else secrets.token_urlsafe(9)
        if db.execute('SELECT COUNT(*) FROM ctrl_visoes_v370 WHERE company_id=?', (cid,)).fetchone()[0] >= 100:
            raise HTTPException(409, 'Limite de 100 visões salvas por empresa')
        db.execute('INSERT OR REPLACE INTO ctrl_visoes_v370 VALUES (?,?,?,?,?)', (cid, vid, nome, blob, _agora()))
    return {'salva': True, 'id': vid, 'nome': nome}


@router.delete(API + '/visoes/{vid}')
def rota_visao_excluir(company_id: str, vid: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    with _db() as db:
        _tabelas(db)
        db.execute('DELETE FROM ctrl_visoes_v370 WHERE company_id=? AND id=?', (cid, vid))
    return {'excluida': True}


# ------------------------------------------------------------------ v3.0.71: configuração (encargos, contas da folha) e orçamento

def _pct(v):
    d = _dec(str(v).replace('%', '').strip() or '0')
    if d < 0 or d > 100:
        raise HTTPException(422, 'Percentual de encargo fora de 0 a 100')
    return str(d)


@router.get(API + '/config')
def rota_config(company_id: str, req: Request):
    import notas_mv_v353 as MV
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        c = config(db, cid)
        plano = MV._plano(db, cid)
    contas = sorted(((k, (v or {}).get('description', ''), str((v or {}).get('class_code') or '')) for k, v in plano.items()),
                    key=lambda x: ([int(p) if p.isdigit() else 0 for p in x[2].split('.')] if x[2] else [9999], x[0]))
    return {**c, 'naturezas': list(NAT_FOLHA_CONTABIL), 'encargos_nomes': dict(ENCARGOS),
            'plano': [{'conta': k, 'nome': n, 'classe': cl} for k, n, cl in contas]}


@router.post(API + '/config')
async def rota_config_salvar(company_id: str, req: Request):
    import notas_mv_v353 as MV
    cid, _db = _ctx(req, company_id, True)
    obj = await req.json()
    with _db() as db:
        _tabelas(db)
        c = config(db, cid)
        plano = MV._plano(db, cid)
        if 'encargos' in obj:
            c['encargos'] = {k: _pct((obj['encargos'] or {}).get(k, '0')) for k, _ in ENCARGOS}
        if 'encargos_sobre_provisoes' in obj:
            c['encargos_sobre_provisoes'] = bool(obj['encargos_sobre_provisoes'])
        if 'contas_folha' in obj:
            novo = {}
            for nat, m in (obj['contas_folha'] or {}).items():
                if nat not in NAT_FOLHA_CONTABIL or not isinstance(m, dict):
                    continue
                d, cr = str(m.get('debito') or '').strip(), str(m.get('credito') or '').strip()
                for x in (d, cr):
                    if x and x not in plano:
                        raise HTTPException(422, f'Conta {x} não existe no plano desta empresa ({nat})')
                    if x and (plano[x] or {}).get('analytical') is False:
                        raise HTTPException(422, f'Conta {x} é sintética; use uma conta analítica ({nat})')
                if d and cr and d == cr:
                    raise HTTPException(422, f'{nat}: débito e crédito na mesma conta')
                if d or cr:
                    novo[nat] = {'debito': d, 'credito': cr}
            c['contas_folha'] = novo
        db.execute('INSERT OR REPLACE INTO ctrl_cfg_v371 VALUES (?,?,?)', (cid, json.dumps(c, ensure_ascii=False), _agora()))
    return {'salvo': True, **c}


INDICADORES = {'folha': 'Custo da folha', 'compras': 'Compras e serviços'}


def realizado(db, cid, mes):
    """Realizado por centro: custo gerencial da folha (com encargos estimados) e compras do MV, no mês."""
    r = {'folha': {}, 'compras': {}}
    for f in fatos_folha(db, cid):
        if f['mes'] == mes and f['detalhe'] == CUSTO:
            r['folha'][f['centro']] = r['folha'].get(f['centro'], Z) + f['valor']
    for f in fatos_compras(db, cid):
        if f['mes'] == mes:
            r['compras'][f['centro'] or '(sem setor)'] = r['compras'].get(f['centro'] or '(sem setor)', Z) + f['valor']
    return r


def orcamento(db, cid, mes):
    _tabelas(db)
    orc = {'folha': {}, 'compras': {}}
    for ind, cc, v in db.execute('SELECT indicador,centro,valor FROM ctrl_orc_v371 WHERE company_id=? AND mes=?', (cid, mes)):
        if ind in orc:
            orc[ind][cc] = _dec(v)
    real = realizado(db, cid, mes)
    out = []
    for ind in INDICADORES:
        for cc in sorted(set(orc[ind]) | set(real[ind])):
            o, rl = orc[ind].get(cc), real[ind].get(cc, Z)
            out.append({'indicador': ind, 'centro': cc, 'orcado': None if o is None else str(o), 'realizado': str(rl),
                        'diferenca': None if o is None else str(rl - o),
                        'pct': None if not o else str((rl / o * 100).quantize(Decimal('0.1')))})
    meses = [m for (m,) in db.execute('SELECT DISTINCT mes FROM ctrl_orc_v371 WHERE company_id=? ORDER BY mes', (cid,))]
    return {'mes': mes, 'linhas': out, 'indicadores': INDICADORES, 'meses_com_orcamento': meses}


@router.get(API + '/orcamento')
def rota_orcamento(company_id: str, req: Request, mes: str = ''):
    cid, _db = _ctx(req, company_id)
    if not re.fullmatch(r'\d{4}-\d{2}', mes or ''):
        raise HTTPException(422, 'Informe o mês (AAAA-MM)')
    with _db() as db:
        return orcamento(db, cid, mes)


@router.post(API + '/orcamento')
async def rota_orcamento_salvar(company_id: str, req: Request):
    """Grava o orçado do mês (substitui o mês inteiro). {mes, linhas:[{indicador, centro, valor}]} ou {mes, copiar_de}."""
    cid, _db = _ctx(req, company_id, True)
    obj = await req.json()
    mes = str(obj.get('mes') or '')
    if not re.fullmatch(r'\d{4}-\d{2}', mes):
        raise HTTPException(422, 'Informe o mês (AAAA-MM)')
    with _db() as db:
        _tabelas(db)
        if obj.get('copiar_de'):
            lin = [{'indicador': i, 'centro': c, 'valor': v} for i, c, v in db.execute(
                'SELECT indicador,centro,valor FROM ctrl_orc_v371 WHERE company_id=? AND mes=?', (cid, str(obj['copiar_de'])))]
            if not lin:
                raise HTTPException(404, 'O mês de origem não tem orçamento')
        else:
            lin = obj.get('linhas') or []
        if len(lin) > 2000:
            raise HTTPException(422, 'Orçamento grande demais (máx. 2000 linhas)')
        novas = []
        for l in lin:
            ind, cc = str(l.get('indicador') or ''), re.sub(r'\s+', ' ', str(l.get('centro') or '')).strip()[:120]
            bruto = str(l.get('valor') if l.get('valor') is not None else '').strip()
            if ind not in INDICADORES or not cc or not bruto:
                continue
            if not re.fullmatch(r'-?[\d.]*,?\d+|-?\d+(\.\d+)?', bruto):
                raise HTTPException(422, f'Valor inválido em {cc}: {bruto[:20]}')
            v = _dec(bruto.replace('.', '') if re.fullmatch(r'\d{1,3}(\.\d{3})+', bruto) else bruto)   # "25.000" = 25 mil
            if v < 0:
                raise HTTPException(422, f'Orçado negativo em {cc}')
            novas.append((cid, mes, ind, cc, str(v), _agora()))
        db.execute('DELETE FROM ctrl_orc_v371 WHERE company_id=? AND mes=?', (cid, mes))
        db.executemany('INSERT OR REPLACE INTO ctrl_orc_v371 VALUES (?,?,?,?,?,?)', novas)
        return {**orcamento(db, cid, mes), 'salvo': True, 'gravadas': len(novas)}


def _existe(db, t):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())
