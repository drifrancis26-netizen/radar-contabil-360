"""v1.9.8 — Controle de documentos da carteira (todas as empresas do escritório).

O que resolve: ver, por competência, quem mandou a documentação do mês, quem mandou só parte e quem não mandou,
e o que exatamente falta (cada banco, cada aplicação, cada financeiro), para cobrar o cliente e destravar o trabalho.

Modelo:
- carteira_v20: empresas do escritório (CNPJ ou CPF), com equipe, responsável, grupo, regime, código Domínio,
  "contabilizado até", prazo próprio (dia do mês seguinte) e o vínculo com a empresa do Saldovera (mesmo documento).
- docs_itens_v20: documentos esperados por empresa — extrato de cada conta, extrato de cada aplicação, financeiro
  (por conta ou geral), outro. Vigência por competência (desde/até) para conta aberta ou encerrada no meio do ano.
- docs_status_v20: situação de cada item em cada mês (pendente, parcial, recebido, conferido, não se aplica) com
  observação, quem e quando. docs_mes_v20: situação do mês inteiro quando a empresa ainda não tem itens detalhados
  (é o que a planilha antiga registrava) e a nota do mês.
- docs_cobrancas_v20: cada cobrança feita ao cliente. docs_trilha_v20: toda alteração (nada é apagado).

Recebido × conferido: "recebido" = o documento chegou; "conferido" = alguém da equipe abriu, viu que é o período
inteiro, da conta certa, e que o saldo bate. O Saldovera marca sozinho só "recebido (importado)" quando o extrato
ou o financeiro daquela conta foi importado cobrindo o mês; "conferido" é sempre uma pessoa.
"""
from __future__ import annotations

from texto_pt import plur
import calendar
import io
import json
import re
import unicodedata
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form

from hub_api import _db, _local

router = APIRouter(prefix='/api/v20')
COMP = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')
ST_ITEM = ('pendente', 'parcial', 'recebido', 'conferido', 'na')
TIPOS = {'extrato': 'Extrato bancário', 'aplicacao': 'Extrato de aplicação', 'financeiro': 'Relatório financeiro', 'outro': 'Outro documento'}
SITUACOES = {'conferida': 'Conferida', 'completa': 'Recebida (falta conferir)', 'parcial': 'Parcial', 'nao_recebida': 'Não recebida',
             'sem_registro': 'Sem registro', 'na': 'Sem obrigação no mês'}
PRAZO_PADRAO = 10


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS carteira_v20 (
        id TEXT PRIMARY KEY, documento TEXT NOT NULL UNIQUE, nome TEXT NOT NULL, codigo_dominio TEXT NOT NULL DEFAULT '',
        equipe TEXT NOT NULL DEFAULT '', responsavel TEXT NOT NULL DEFAULT '', grupo TEXT NOT NULL DEFAULT '',
        regime TEXT NOT NULL DEFAULT '', contabilizado_ate TEXT NOT NULL DEFAULT '', prazo_dia INTEGER,
        observacao TEXT NOT NULL DEFAULT '', ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL, atualizado_em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS docs_itens_v20 (
        id TEXT PRIMARY KEY, carteira_id TEXT NOT NULL, tipo TEXT NOT NULL, descricao TEXT NOT NULL,
        bank_account_id TEXT NOT NULL DEFAULT '', desde TEXT NOT NULL DEFAULT '', ate TEXT NOT NULL DEFAULT '',
        ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS docs_status_v20 (
        carteira_id TEXT NOT NULL, competencia TEXT NOT NULL, item_id TEXT NOT NULL, status TEXT NOT NULL,
        obs TEXT NOT NULL DEFAULT '', por TEXT NOT NULL DEFAULT '', em TEXT NOT NULL, recebido_em TEXT NOT NULL DEFAULT '',
        PRIMARY KEY(carteira_id, competencia, item_id))''')
    db.execute('''CREATE TABLE IF NOT EXISTS docs_mes_v20 (
        carteira_id TEXT NOT NULL, competencia TEXT NOT NULL, status TEXT NOT NULL DEFAULT '', obs TEXT NOT NULL DEFAULT '',
        por TEXT NOT NULL DEFAULT '', em TEXT NOT NULL, recebido_em TEXT NOT NULL DEFAULT '', PRIMARY KEY(carteira_id, competencia))''')
    db.execute('''CREATE TABLE IF NOT EXISTS docs_cobrancas_v20 (
        id TEXT PRIMARY KEY, carteira_id TEXT NOT NULL, competencia TEXT NOT NULL, canal TEXT NOT NULL DEFAULT '',
        obs TEXT NOT NULL DEFAULT '', por TEXT NOT NULL DEFAULT '', em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS docs_trilha_v20 (
        em TEXT NOT NULL, por TEXT NOT NULL, carteira_id TEXT NOT NULL, competencia TEXT NOT NULL DEFAULT '',
        acao TEXT NOT NULL, antes TEXT NOT NULL DEFAULT '', depois TEXT NOT NULL DEFAULT '')''')
    db.execute('''CREATE TABLE IF NOT EXISTS docs_historico_v20 (
        competencia TEXT PRIMARY KEY, completa INTEGER, parcial INTEGER, nao_recebida INTEGER, sem_registro INTEGER,
        fonte TEXT NOT NULL, importado_em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS docs_config_v20 (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS docs_anexos_v20 (
        id TEXT PRIMARY KEY, carteira_id TEXT NOT NULL, competencia TEXT NOT NULL, item_id TEXT NOT NULL DEFAULT '',
        nome TEXT NOT NULL, sha256 TEXT NOT NULL, bytes INTEGER NOT NULL, destino TEXT NOT NULL DEFAULT 'anexo',
        detalhe TEXT NOT NULL DEFAULT '', por TEXT NOT NULL DEFAULT '', em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS pessoas_v20 (
        id TEXT PRIMARY KEY, nome TEXT NOT NULL, equipe TEXT NOT NULL DEFAULT '', papel TEXT NOT NULL DEFAULT 'analista',
        email TEXT NOT NULL DEFAULT '', ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS docs_status_comp ON docs_status_v20(competencia)')
    db.execute('CREATE INDEX IF NOT EXISTS docs_mes_comp ON docs_mes_v20(competencia)')


def _q(db, sql, args=()):
    try:
        return db.execute(sql, args).fetchall()
    except Exception:
        return []


def _so_digitos(s):
    return re.sub(r'\D', '', str(s or ''))


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', s).strip()


def _comp_ok(c):
    if not COMP.match(str(c or '')):
        raise HTTPException(422, 'Competência inválida (use AAAA-MM)')
    return c


def _mais(comp, n):
    a, m = int(comp[:4]), int(comp[5:7]) - 1 + n
    return f'{a + m // 12:04d}-{m % 12 + 1:02d}'


def _prazo(comp, dia):
    prox = _mais(comp, 1)
    a, m = int(prox[:4]), int(prox[5:7])
    return date(a, m, min(int(dia or PRAZO_PADRAO), calendar.monthrange(a, m)[1]))


def _config(db):
    c = {k: v for k, v in _q(db, 'SELECT chave,valor FROM docs_config_v20')}
    return {'prazo_dia': int(c.get('prazo_dia') or PRAZO_PADRAO)}


def _trilha(db, por, cid, comp, acao, antes='', depois=''):
    db.execute('INSERT INTO docs_trilha_v20 VALUES (?,?,?,?,?,?,?)', (_now(), por[:80], cid, comp, acao,
                                                                      json.dumps(antes, ensure_ascii=False) if not isinstance(antes, str) else antes,
                                                                      json.dumps(depois, ensure_ascii=False) if not isinstance(depois, str) else depois))


# ------------------------------------------------------------------ sinais automáticos (importações do Saldovera)

def _cobre(meta, comp):
    comps = meta.get('competences') or []
    if comp in comps:
        return True
    ini, fim = str(meta.get('start') or '')[:7], str(meta.get('end') or '')[:7]
    return bool(ini and fim and ini <= comp <= fim)


_PER_CACHE = {}


def _periodo_das_linhas(db, tab, sid, at=''):
    if (tab, sid, at) in _PER_CACHE:
        return _PER_CACHE[(tab, sid, at)]
    sql = 'SELECT rows_json FROM v08_sources WHERE id=?' if tab == 'v08_sources' else 'SELECT rows_json FROM extractions WHERE upload_id=?'
    r = _q(db, sql, (sid,))
    datas = []
    try:
        datas = sorted(str(x.get('data') or '')[:10] for x in json.loads(r[0][0] or '[]') if re.match(r'\d{4}-\d{2}-\d{2}', str(x.get('data') or '')))
    except Exception:
        pass
    out = {'start': datas[0], 'end': datas[-1]} if datas else {}
    if len(_PER_CACHE) > 5000:
        _PER_CACHE.clear()
    _PER_CACHE[(tab, sid, at)] = out
    return out


def _importados(db, comp):
    """{bank_account_id: {'extrato': data, 'financeiro': data}} para o mês, a partir dos arquivos importados."""
    out = {}
    for tab, kind_col, chave in (('uploads', "kind='bank'", 'extrato'), ('v08_sources', '1=1', 'financeiro')):
        for sid, meta, at in _q(db, f'SELECT id,metadata_json,imported_at FROM {tab} WHERE {kind_col}'):
            try:
                m = json.loads(meta or '{}')
            except Exception:
                continue
            if tab == 'v08_sources' and m.get('virtual'):
                continue
            bid = m.get('bank_id') or m.get('bank_account_id')
            if bid and not (m.get('competences') or (m.get('start') and m.get('end'))):
                m = {**m, **_periodo_das_linhas(db, tab, sid, at)}      # arquivo sem período no cabeçalho: usa as datas das linhas
            if bid and _cobre(m, comp):
                out.setdefault(bid, {})[chave] = (at or '')[:10]
    return out


# ------------------------------------------------------------------ cálculo da situação

def _vigente(item, comp):
    return item['ativo'] and (not item['desde'] or item['desde'] <= comp) and (not item['ate'] or comp <= item['ate'])


def _situacao_itens(estados):
    vals = [e for e in estados if e != 'na']
    if not estados:
        return 'sem_registro'
    if not vals:
        return 'na'
    if all(v == 'conferido' for v in vals):
        return 'conferida'
    if all(v in ('recebido', 'conferido') for v in vals):
        return 'completa'
    if any(v in ('recebido', 'conferido', 'parcial') for v in vals):
        return 'parcial'
    return 'nao_recebida'


MAPA_MES = {'conferido': 'conferida', 'recebido': 'completa', 'parcial': 'parcial', 'pendente': 'nao_recebida', 'na': 'na'}


def carregar(db, comps, cfg=None, hoje=None):
    """Monta a visão de cada empresa ativa da carteira para as competências pedidas."""
    _schema(db)
    cfg = cfg or _config(db)
    hoje = hoje or date.today()
    cart = [dict(zip(('id', 'documento', 'nome', 'codigo_dominio', 'equipe', 'responsavel', 'grupo', 'regime', 'contabilizado_ate',
                      'prazo_dia', 'observacao', 'ativo'), r))
            for r in _q(db, 'SELECT id,documento,nome,codigo_dominio,equipe,responsavel,grupo,regime,contabilizado_ate,prazo_dia,observacao,ativo '
                            'FROM carteira_v20 WHERE ativo=1 ORDER BY nome')]
    saldovera = {r[0]: r[1] for r in _q(db, 'SELECT cnpj,company_id FROM companies')}
    # tributação cadastrada na empresa do Saldovera: preenche a coluna Regime de quem está sem
    regime_cadastro = {r[0]: r[1] for r in _q(db, 'SELECT company_id,tax_regime FROM v08_company_meta') if r[1]}
    itens = {}
    for r in _q(db, 'SELECT id,carteira_id,tipo,descricao,bank_account_id,desde,ate,ordem,ativo FROM docs_itens_v20 ORDER BY ordem,descricao'):
        it = dict(zip(('id', 'carteira_id', 'tipo', 'descricao', 'bank_account_id', 'desde', 'ate', 'ordem', 'ativo'), r))
        itens.setdefault(it['carteira_id'], []).append(it)
    marca = '?,' * len(comps)
    st = {}
    for cid, comp, iid, s, obs, por, em, rec in _q(db, f'SELECT carteira_id,competencia,item_id,status,obs,por,em,recebido_em FROM docs_status_v20 WHERE competencia IN ({marca[:-1]})', comps):
        st[(cid, comp, iid)] = {'status': s, 'obs': obs, 'por': por, 'em': em, 'recebido_em': rec}
    mes = {}
    for cid, comp, s, obs, por, em, rec in _q(db, f'SELECT carteira_id,competencia,status,obs,por,em,recebido_em FROM docs_mes_v20 WHERE competencia IN ({marca[:-1]})', comps):
        mes[(cid, comp)] = {'status': s, 'obs': obs, 'por': por, 'em': em, 'recebido_em': rec}
    cob = {}
    for cid, comp, em, canal in _q(db, f'SELECT carteira_id,competencia,MAX(em),canal FROM docs_cobrancas_v20 WHERE competencia IN ({marca[:-1]}) GROUP BY carteira_id,competencia', comps):
        cob[(cid, comp)] = {'em': em, 'canal': canal}
    ncob = {(a, b): n for a, b, n in _q(db, f'SELECT carteira_id,competencia,COUNT(*) FROM docs_cobrancas_v20 WHERE competencia IN ({marca[:-1]}) GROUP BY carteira_id,competencia', comps)}
    auto = {c: _importados(db, c) for c in comps}
    out = []
    for e in cart:
        e['company_id'] = saldovera.get(e['documento'], '')
        if not e['regime'] and e['company_id'] and regime_cadastro.get(e['company_id']):
            e['regime'] = regime_cadastro[e['company_id']]
            e['regime_do_cadastro'] = True
        e['itens'] = itens.get(e['id'], [])
        e['meses'] = {}
        for comp in comps:
            vig = [it for it in e['itens'] if _vigente(it, comp)]
            linhas, registrado = [], False
            for it in vig:
                r = st.get((e['id'], comp, it['id']))
                imp = auto[comp].get(it['bank_account_id'], {}) if it['bank_account_id'] else {}
                imp_data = imp.get('financeiro' if it['tipo'] == 'financeiro' else 'extrato')
                if r:
                    registrado = True
                    linhas.append({**it, **r, 'origem': 'manual', 'importado_em': imp_data or ''})
                elif imp_data:
                    registrado = True
                    linhas.append({**it, 'status': 'recebido', 'obs': '', 'por': 'Saldovera', 'em': imp_data, 'recebido_em': imp_data,
                                   'origem': 'importacao', 'importado_em': imp_data})
                else:
                    linhas.append({**it, 'status': 'pendente', 'obs': '', 'por': '', 'em': '', 'recebido_em': '', 'origem': 'padrao', 'importado_em': ''})
            m = mes.get((e['id'], comp))
            if vig:
                sit = _situacao_itens([l['status'] for l in linhas]) if registrado else 'sem_registro'
                if not registrado and m and m['status'] in MAPA_MES:      # mês marcado por inteiro (planilha antiga)
                    sit = MAPA_MES[m['status']]
            else:
                sit = MAPA_MES.get((m or {}).get('status'), 'sem_registro')
            prazo = _prazo(comp, e['prazo_dia'] or cfg['prazo_dia'])
            recebido_em = max([l['recebido_em'] for l in linhas if l['status'] in ('recebido', 'conferido') and l['recebido_em']] + ([m['recebido_em']] if m and m.get('recebido_em') else []), default='')
            concluida = sit in ('completa', 'conferida', 'na')
            atraso = (hoje - prazo).days if not concluida and hoje > prazo else 0
            falta = [l['descricao'] + (f' ({l["obs"]})' if l['obs'] else '') for l in linhas if l['status'] in ('pendente', 'parcial')]
            # o que o cliente mandou no mês anterior e não mandou neste (só para quem tem documentos detalhados)
            ant_comp = _mais(comp, -1)
            faltou = []
            if vig and ant_comp in comps:
                veio_antes = {l['id'] for l in e['meses'].get(ant_comp, {}).get('itens', []) if l['status'] in ('recebido', 'conferido')}
                faltou = [l['descricao'] for l in linhas if l['id'] in veio_antes and l['status'] == 'pendente']
            e['meses'][comp] = {'situacao': sit, 'itens': linhas, 'mes': m, 'prazo': prazo.isoformat(), 'atraso_dias': atraso, 'faltou_vs_anterior': faltou,
                                'recebido_em': recebido_em, 'no_prazo': bool(recebido_em and concluida and recebido_em[:10] <= prazo.isoformat()),
                                'falta': falta, 'cobranca': cob.get((e['id'], comp)), 'cobrancas': ncob.get((e['id'], comp), 0),
                                'a_conferir': sum(1 for l in linhas if l['status'] == 'recebido')}
        out.append(e)
    return out


def _filtra(lista, f):
    q = _norm(f.get('q'))
    qd = _so_digitos(f.get('q'))

    def ok(e):
        if f.get('equipe') and e['equipe'] != f['equipe']:
            return False
        if f.get('responsavel') and e['responsavel'] != f['responsavel']:
            return False
        if f.get('grupo') and e['grupo'] != f['grupo']:
            return False
        if f.get('regime') and e['regime'] != f['regime']:
            return False
        if q and not (q in _norm(e['nome']) or (qd and len(qd) >= 3 and qd in e['documento']) or q == _norm(e['codigo_dominio']) or q in _norm(e['grupo'])):
            return False
        return True
    return [e for e in lista if ok(e)]


# ------------------------------------------------------------------ rotas: leitura

def _filtros(req):
    return {k: req.query_params.get(k, '') for k in ('equipe', 'responsavel', 'grupo', 'regime', 'q', 'situacao')}


@router.get('/controle')
def controle(req: Request, comp: str):
    _local(req, False)
    _comp_ok(comp)
    f = _filtros(req)
    with _db() as db:
        cfg = _config(db)
        todas = carregar(db, [_mais(comp, -1), comp], cfg)
    lista = _filtra(todas, f)
    if f['situacao'] == 'atrasada':
        lista = [e for e in lista if e['meses'][comp]['atraso_dias'] > 0]
    elif f['situacao'] == 'a_conferir':
        lista = [e for e in lista if e['meses'][comp]['a_conferir']]
    elif f['situacao'] == 'regrediu':
        lista = [e for e in lista if e['meses'][comp].get('faltou_vs_anterior')]
    elif f['situacao']:
        lista = [e for e in lista if e['meses'][comp]['situacao'] == f['situacao']]
    opc = {k: sorted({e[k] for e in todas if e[k]}) for k in ('equipe', 'responsavel', 'grupo', 'regime')}
    return {'competencia': comp, 'config': cfg, 'opcoes': opc, 'total_carteira': len(todas), 'empresas': lista, 'situacoes': SITUACOES, 'tipos': TIPOS}


def _contagem(lista, comp):
    c = {k: 0 for k in SITUACOES}
    for e in lista:
        c[e['meses'][comp]['situacao']] += 1
    base = len(lista) - c['na']
    c['empresas'] = len(lista)
    c['base'] = base
    c['concluidas'] = c['completa'] + c['conferida']
    c['pct_concluida'] = round(100 * c['concluidas'] / base) if base else 0
    c['pct_conferida'] = round(100 * c['conferida'] / base) if base else 0
    c['atrasadas'] = sum(1 for e in lista if e['meses'][comp]['atraso_dias'] > 0)
    c['a_conferir'] = sum(1 for e in lista if e['meses'][comp]['a_conferir'])
    c['regrediram'] = sum(1 for e in lista if e['meses'][comp].get('faltou_vs_anterior'))
    rec = [e for e in lista if e['meses'][comp]['recebido_em'] and e['meses'][comp]['situacao'] in ('completa', 'conferida')]
    c['no_prazo'] = sum(1 for e in rec if e['meses'][comp]['no_prazo'])
    c['pct_no_prazo'] = round(100 * c['no_prazo'] / len(rec)) if rec else None
    return c


@router.get('/controle/painel')
def painel(req: Request, comp: str):
    _local(req, False)
    _comp_ok(comp)
    f = _filtros(req)
    ano = comp[:4]
    comps = [f'{ano}-{m:02d}' for m in range(1, 13)]
    with _db() as db:
        cfg = _config(db)
        todas = carregar(db, comps, cfg)
        hist = {r[0]: dict(zip(('completa', 'parcial', 'nao_recebida', 'sem_registro', 'fonte'), r[1:6]))
                for r in _q(db, 'SELECT competencia,completa,parcial,nao_recebida,sem_registro,fonte FROM docs_historico_v20 WHERE competencia LIKE ?', (ano + '%',))}
    lista = _filtra(todas, f)
    atual = _contagem(lista, comp)
    evolucao = []
    for c in comps:
        k = _contagem(lista, c)
        detalhado = any(e['meses'][c]['situacao'] != 'sem_registro' for e in lista)
        h = hist.get(c)
        if not detalhado and h and not any(f.get(x) for x in ('equipe', 'responsavel', 'grupo', 'regime', 'q')):
            evolucao.append({'competencia': c, 'fonte': 'planilha', 'conferida': 0, 'completa': h['completa'] or 0, 'parcial': h['parcial'] or 0,
                             'nao_recebida': h['nao_recebida'] or 0, 'sem_registro': h['sem_registro'] or 0, 'atrasadas': None})
        else:
            evolucao.append({'competencia': c, 'fonte': 'saldovera' if detalhado else 'vazio', **{x: k[x] for x in ('conferida', 'completa', 'parcial', 'nao_recebida', 'sem_registro', 'atrasadas')}})
    grupos = {}
    for chave in ('equipe', 'responsavel'):
        g = {}
        for e in lista:
            g.setdefault(e[chave] or 'Sem ' + chave, []).append(e)
        grupos[chave] = sorted(({'nome': n, **{k: v for k, v in _contagem(es, comp).items() if k in ('empresas', 'base', 'conferida', 'completa', 'parcial', 'nao_recebida', 'sem_registro', 'atrasadas', 'pct_concluida', 'a_conferir')}}
                                for n, es in g.items()), key=lambda x: (-x['atrasadas'], -(x['base'] - x['completa'] - x['conferida']), x['nome']))
    # o que trava: documentos que faltam, por tipo
    travas = {k: {'tipo': k, 'rotulo': v, 'itens': 0, 'empresas': 0} for k, v in TIPOS.items()}
    for e in lista:
        tipos = set()
        for l in e['meses'][comp]['itens']:
            if l['status'] in ('pendente', 'parcial'):
                travas[l['tipo']]['itens'] += 1
                tipos.add(l['tipo'])
        for t in tipos:
            travas[t]['empresas'] += 1
    sem_itens = sum(1 for e in lista if not any(_vigente(i, comp) for i in e['itens']))
    regrediram = [{'id': e['id'], 'nome': e['nome'], 'equipe': e['equipe'], 'responsavel': e['responsavel'], 'falta': e['meses'][comp]['faltou_vs_anterior']}
                  for e in lista if e['meses'][comp].get('faltou_vs_anterior')]
    cobrar = sorted((e for e in lista if e['meses'][comp]['situacao'] in ('parcial', 'nao_recebida', 'sem_registro') and e['meses'][comp]['atraso_dias'] > 0),
                    key=lambda e: (-e['meses'][comp]['atraso_dias'], e['meses'][comp]['situacao'] != 'parcial', e['nome']))
    cobrar_out = [{'id': e['id'], 'nome': e['nome'], 'documento': e['documento'], 'equipe': e['equipe'], 'responsavel': e['responsavel'],
                   'situacao': e['meses'][comp]['situacao'], 'atraso_dias': e['meses'][comp]['atraso_dias'], 'falta': e['meses'][comp]['falta'],
                   'cobranca': e['meses'][comp]['cobranca'], 'cobrancas': e['meses'][comp]['cobrancas']} for e in cobrar[:60]]
    return {'competencia': comp, 'config': cfg, 'atual': atual, 'evolucao': evolucao, 'por_equipe': grupos['equipe'], 'por_responsavel': grupos['responsavel'],
            'travas': [t for t in travas.values() if t['itens']], 'sem_itens': sem_itens, 'cobrar': cobrar_out, 'cobrar_total': len(cobrar),
            'regrediram': regrediram[:40], 'regrediram_total': len(regrediram),
            'situacoes': SITUACOES}


@router.get('/controle/ano')
def ano(req: Request, ano: str):
    _local(req, False)
    if not re.fullmatch(r'\d{4}', ano or ''):
        raise HTTPException(422, 'Ano inválido')
    f = _filtros(req)
    comps = [f'{ano}-{m:02d}' for m in range(1, 13)]
    with _db() as db:
        lista = _filtra(carregar(db, comps), f)
    return {'ano': ano, 'competencias': comps, 'empresas': [{'id': e['id'], 'nome': e['nome'], 'documento': e['documento'], 'equipe': e['equipe'], 'responsavel': e['responsavel'],
                                                             'meses': {c: {'situacao': e['meses'][c]['situacao'], 'atraso_dias': e['meses'][c]['atraso_dias'],
                                                                           'falta': len(e['meses'][c]['falta'])} for c in comps}} for e in lista]}


@router.get('/controle/empresa/{cid}')
def empresa(req: Request, cid: str, comp: str):
    _local(req, False)
    _comp_ok(comp)
    with _db() as db:
        e = next((x for x in carregar(db, [_mais(comp, -1), comp]) if x['id'] == cid), None)
        if not e:
            raise HTTPException(404, 'Empresa não encontrada na carteira')
        e['anexos'] = [dict(zip(('id', 'item_id', 'nome', 'bytes', 'destino', 'detalhe', 'por', 'em'), r))
                       for r in _q(db, 'SELECT id,item_id,nome,bytes,destino,detalhe,por,em FROM docs_anexos_v20 WHERE carteira_id=? AND competencia=? ORDER BY em DESC', (cid, comp))]
        e['cobrancas_lista'] = [dict(zip(('em', 'canal', 'obs', 'por'), r)) for r in _q(db, 'SELECT em,canal,obs,por FROM docs_cobrancas_v20 WHERE carteira_id=? AND competencia=? ORDER BY em DESC', (cid, comp))]
        e['trilha'] = [dict(zip(('em', 'por', 'competencia', 'acao', 'antes', 'depois'), r)) for r in _q(db, 'SELECT em,por,competencia,acao,antes,depois FROM docs_trilha_v20 WHERE carteira_id=? ORDER BY em DESC LIMIT 40', (cid,))]
        e['contas_saldovera'] = [dict(zip(('id', 'name', 'compe', 'branch', 'account_number', 'account_type'), r))
                                 for r in _q(db, 'SELECT id,name,compe,branch,account_number,account_type FROM bank_accounts WHERE company_id=? ORDER BY name', (e['company_id'],))] if e['company_id'] else []
    return e


# ------------------------------------------------------------------ rotas: escrita

def _por(obj):
    return str(obj.get('por') or '').strip()[:80] or 'equipe'


@router.post('/controle/status')
async def marcar(req: Request):
    """Marca itens e/ou o mês inteiro. Aceita lote: {'por', 'marcas': [{carteira_id, competencia, item_id|'', status, obs}]}."""
    _local(req)
    obj = await req.json()
    por = _por(obj)
    marcas = obj.get('marcas') or []
    if not isinstance(marcas, list) or not marcas or len(marcas) > 5000:
        raise HTTPException(422, 'Nada para marcar')
    with _db() as db:
        _schema(db)
        validos = {r[0] for r in _q(db, 'SELECT id FROM carteira_v20')}
        itens = {r[0]: r[1] for r in _q(db, 'SELECT id,carteira_id FROM docs_itens_v20')}
        n = 0
        for mk in marcas:
            cid, comp, iid = str(mk.get('carteira_id') or ''), _comp_ok(mk.get('competencia')), str(mk.get('item_id') or '')
            status, obs = str(mk.get('status') or ''), str(mk.get('obs') if mk.get('obs') is not None else '')[:500]
            if cid not in validos:
                raise HTTPException(404, 'Empresa não encontrada na carteira')
            if status not in ST_ITEM + ('',):
                raise HTTPException(422, 'Situação inválida')
            if iid and itens.get(iid) != cid:
                raise HTTPException(422, 'Documento esperado não pertence a esta empresa')
            agora = _now()
            if iid:
                ant = db.execute('SELECT status,obs,recebido_em FROM docs_status_v20 WHERE carteira_id=? AND competencia=? AND item_id=?', (cid, comp, iid)).fetchone()
                if not status:                 # volta ao padrão (pendente / automático)
                    db.execute('DELETE FROM docs_status_v20 WHERE carteira_id=? AND competencia=? AND item_id=?', (cid, comp, iid))
                else:
                    rec = (ant[2] if ant and ant[2] else '') if status in ('recebido', 'conferido') else ''
                    rec = rec or (agora[:10] if status in ('recebido', 'conferido') else '')
                    if 'recebido_em' in mk and status in ('recebido', 'conferido') and re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(mk['recebido_em'] or '')):
                        rec = mk['recebido_em']
                    db.execute('INSERT OR REPLACE INTO docs_status_v20 VALUES (?,?,?,?,?,?,?,?)', (cid, comp, iid, status, obs if 'obs' in mk else (ant[1] if ant else ''), por, agora, rec))
                _trilha(db, por, cid, comp, 'item:' + iid, {'status': ant[0], 'obs': ant[1]} if ant else '', {'status': status, 'obs': obs})
            else:
                ant = db.execute('SELECT status,obs,recebido_em FROM docs_mes_v20 WHERE carteira_id=? AND competencia=?', (cid, comp)).fetchone()
                novo_obs = obs if 'obs' in mk else (ant[1] if ant else '')
                novo_st = status if 'status' in mk else (ant[0] if ant else '')
                rec = (ant[2] if ant else '') or (agora[:10] if novo_st in ('recebido', 'conferido') else '')
                if novo_st not in ('recebido', 'conferido'):
                    rec = ''
                db.execute('INSERT OR REPLACE INTO docs_mes_v20 VALUES (?,?,?,?,?,?,?)', (cid, comp, novo_st, novo_obs, por, agora, rec))
                _trilha(db, por, cid, comp, 'mes', {'status': ant[0], 'obs': ant[1]} if ant else '', {'status': novo_st, 'obs': novo_obs})
            n += 1
    return {'ok': True, 'marcados': n}


@router.post('/controle/cobranca')
async def cobranca(req: Request):
    _local(req)
    obj = await req.json()
    por = _por(obj)
    ids = obj.get('carteira_ids') or ([obj.get('carteira_id')] if obj.get('carteira_id') else [])
    comp = _comp_ok(obj.get('competencia'))
    canal = str(obj.get('canal') or '')[:40]
    with _db() as db:
        _schema(db)
        validos = {r[0] for r in _q(db, 'SELECT id FROM carteira_v20')}
        for cid in ids:
            if cid not in validos:
                raise HTTPException(404, 'Empresa não encontrada na carteira')
            db.execute('INSERT INTO docs_cobrancas_v20 VALUES (?,?,?,?,?,?,?)', (uuid.uuid4().hex, cid, comp, canal, str(obj.get('obs') or '')[:500], por, _now()))
            _trilha(db, por, cid, comp, 'cobranca', '', {'canal': canal, 'obs': obj.get('obs') or ''})
    return {'ok': True, 'registradas': len(ids)}


def _doc_ok(d):
    d = _so_digitos(d)
    if len(d) == 14 or len(d) == 11:
        return d
    raise HTTPException(422, 'CNPJ (14 dígitos) ou CPF (11 dígitos) obrigatório')


CAMPOS = ('nome', 'codigo_dominio', 'equipe', 'responsavel', 'grupo', 'regime', 'contabilizado_ate', 'observacao')


@router.post('/controle/empresa')
async def salvar_empresa(req: Request):
    _local(req)
    obj = await req.json()
    por = _por(obj)
    with _db() as db:
        _schema(db)
        cid = str(obj.get('id') or '')
        ant = db.execute('SELECT documento,' + ','.join(CAMPOS) + ',prazo_dia,ativo FROM carteira_v20 WHERE id=?', (cid,)).fetchone() if cid else None
        doc = _doc_ok(obj.get('documento') if obj.get('documento') is not None else (ant[0] if ant else ''))
        dados = {k: str(obj.get(k) if obj.get(k) is not None else (ant[i + 1] if ant else '')).strip()[:250] for i, k in enumerate(CAMPOS)}
        if len(dados['nome']) < 2:
            raise HTTPException(422, 'Nome obrigatório')
        prazo = obj.get('prazo_dia') if 'prazo_dia' in obj else (ant[len(CAMPOS) + 1] if ant else None)
        prazo = int(prazo) if prazo not in (None, '') else None
        if prazo is not None and not 1 <= prazo <= 28:
            raise HTTPException(422, 'Prazo: dia entre 1 e 28 do mês seguinte')
        ativo = int(bool(obj.get('ativo', ant[-1] if ant else 1)))
        outro = db.execute('SELECT id FROM carteira_v20 WHERE documento=? AND id<>?', (doc, cid)).fetchone()
        if outro:
            raise HTTPException(409, 'Já existe uma empresa da carteira com este CNPJ/CPF')
        agora = _now()
        if ant:
            db.execute('UPDATE carteira_v20 SET documento=?,' + ','.join(f'{k}=?' for k in CAMPOS) + ',prazo_dia=?,ativo=?,atualizado_em=? WHERE id=?',
                       (doc, *[dados[k] for k in CAMPOS], prazo, ativo, agora, cid))
        else:
            cid = 'ct_' + doc
            db.execute('INSERT INTO carteira_v20 (id,documento,' + ','.join(CAMPOS) + ',prazo_dia,ativo,criado_em,atualizado_em) VALUES (?,?,' + '?,' * len(CAMPOS) + '?,?,?,?)',
                       (cid, doc, *[dados[k] for k in CAMPOS], prazo, ativo, agora, agora))
        _trilha(db, por, cid, '', 'empresa', dict(zip(('documento',) + CAMPOS, ant[:len(CAMPOS) + 1])) if ant else '', {'documento': doc, **dados, 'prazo_dia': prazo, 'ativo': ativo})
    return {'ok': True, 'id': cid}


@router.post('/controle/itens')
async def salvar_itens(req: Request):
    """Substitui a lista de documentos esperados de uma empresa. Item removido vira inativo (o histórico fica)."""
    _local(req)
    obj = await req.json()
    por = _por(obj)
    cid = str(obj.get('carteira_id') or '')
    novos = obj.get('itens') or []
    with _db() as db:
        _schema(db)
        if not db.execute('SELECT 1 FROM carteira_v20 WHERE id=?', (cid,)).fetchone():
            raise HTTPException(404, 'Empresa não encontrada na carteira')
        atuais = {r[0]: r for r in _q(db, 'SELECT id,tipo,descricao,bank_account_id,desde,ate,ativo FROM docs_itens_v20 WHERE carteira_id=?', (cid,))}
        vistos = set()
        for ordem, it in enumerate(novos):
            tipo = str(it.get('tipo') or '')
            if tipo not in TIPOS:
                raise HTTPException(422, 'Tipo de documento inválido')
            desc = str(it.get('descricao') or '').strip()[:160]
            if not desc:
                raise HTTPException(422, 'Descreva o documento (ex.: Itaú ag. 1234 c/c 56789-0)')
            desde, ate = str(it.get('desde') or ''), str(it.get('ate') or '')
            for c in (desde, ate):
                if c and not COMP.match(c):
                    raise HTTPException(422, 'Vigência inválida (use AAAA-MM)')
            iid = str(it.get('id') or '')
            if iid and iid in atuais:
                db.execute('UPDATE docs_itens_v20 SET tipo=?,descricao=?,bank_account_id=?,desde=?,ate=?,ordem=?,ativo=1 WHERE id=?',
                           (tipo, desc, str(it.get('bank_account_id') or ''), desde, ate, ordem, iid))
            else:
                iid = uuid.uuid4().hex[:16]
                db.execute('INSERT INTO docs_itens_v20 VALUES (?,?,?,?,?,?,?,?,1,?)', (iid, cid, tipo, desc, str(it.get('bank_account_id') or ''), desde, ate, ordem, _now()))
            vistos.add(iid)
        for iid in set(atuais) - vistos:
            db.execute('UPDATE docs_itens_v20 SET ativo=0 WHERE id=?', (iid,))
        _trilha(db, por, cid, '', 'itens', [list(r[1:]) for r in atuais.values()], [[i.get('tipo'), i.get('descricao')] for i in novos])
    return {'ok': True, 'itens': len(novos)}


@router.post('/controle/config')
async def salvar_config(req: Request):
    _local(req)
    obj = await req.json()
    d = int(obj.get('prazo_dia') or PRAZO_PADRAO)
    if not 1 <= d <= 28:
        raise HTTPException(422, 'Prazo: dia entre 1 e 28 do mês seguinte')
    with _db() as db:
        _schema(db)
        db.execute('INSERT OR REPLACE INTO docs_config_v20 VALUES (?,?)', ('prazo_dia', str(d)))
    return {'ok': True, 'prazo_dia': d}


# ------------------------------------------------------------------ importação da planilha da carteira

_MES_ABR = {'jan': 1, 'fev': 2, 'mar': 3, 'abr': 4, 'mai': 5, 'jun': 6, 'jul': 7, 'ago': 8, 'set': 9, 'out': 10, 'nov': 11, 'dez': 12}
_SIT_PLANILHA = {'recebido': 'recebido', 'completa': 'recebido', 'completo': 'recebido', 'conferido': 'conferido', 'parcial': 'parcial',
                 'nao recebido': 'pendente', 'pendente': 'pendente', 'nao se aplica': 'na', 'sem movimento': 'na'}


def _comp_texto(s, ano_padrao=None):
    t = _norm(s)
    m = re.search(r'\b(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-z]*\W*(\d{4})', t)
    if m:
        return f'{m.group(2)}-{_MES_ABR[m.group(1)]:02d}'
    m = re.search(r'\b(\d{1,2})[/-](\d{4})\b', t) or re.search(r'\b(\d{4})-(\d{2})\b', t)
    if m:
        a, b = m.groups()
        return f'{a}-{int(b):02d}' if len(a) == 4 else f'{b}-{int(a):02d}'
    m = re.fullmatch(r'(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-z]*', t)
    if m and ano_padrao:
        return f'{ano_padrao}-{_MES_ABR[m.group(1)]:02d}'
    return None


def _doc_celula(v):
    """CNPJ/CPF de uma célula. Se o Excel guardou como número, os zeros à esquerda somem: recompõe pelo dígito verificador."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        d = str(int(v))
        if len(d) <= 11 and _cpf_valido(d.zfill(11)):
            return d.zfill(11)
        return d.zfill(14) if len(d) <= 14 else d
    return _so_digitos(v)


def _cpf_valido(d):
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        r = sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10 % 11
        if r % 10 != int(d[n]):
            return False
    return True


def modelo_planilha():
    """Planilha-modelo para a carteira (dados de exemplo inventados)."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Empresas'
    cab = ['Empresa', 'CNPJ / CPF', 'Código Domínio', 'Equipe', 'Responsável', 'Grupo', 'Regime', 'Contabilizado até', 'Situação', 'Observação']
    ws.append(cab)
    for col in 'BC':                      # CNPJ e código como texto: o Excel não come os zeros à esquerda
        for r in range(2, 2000):
            ws[f'{col}{r}'].number_format = '@'
    for cel in ws[1]:
        cel.font = Font(bold=True, color='FFFFFF')
        cel.fill = PatternFill('solid', fgColor='0F4C5C')
    for col, w in zip('ABCDEFGHIJ', (46, 22, 15, 14, 16, 16, 18, 18, 14, 36)):
        ws.column_dimensions[col].width = w
    ins = wb.create_sheet('Instruções')
    for linha in ['Como preencher a planilha da carteira',
                  'Obrigatórias: Empresa e CNPJ / CPF (com ou sem pontuação; formate a coluna como Texto para não perder zeros à esquerda).',
                  'Opcionais: Código Domínio, Equipe, Responsável, Grupo, Regime, Contabilizado até (AAAA-MM), Observação.',
                  'Situação (opcional): Recebido, Parcial, Não recebido ou Sem movimento — vale para a competência do título "Período: Set/2026"',
                  '  numa linha acima do cabeçalho; sem esse período, a coluna é ignorada.',
                  'A ordem das colunas não importa. Texto entre parênteses no fim do nome vira observação.',
                  'Exemplo: EMPRESA EXEMPLO LTDA | 11.222.333/0001-81 | 123 | EQUIPE A | ANA | GRUPO X | Lucro Presumido | 2026-07 | | ',
                  'Reimportar atualiza o cadastro; campo vazio não apaga o que já existe e nada que a equipe marcou no Saldovera é sobrescrito.']:
        ins.append([linha])
    ins.column_dimensions['A'].width = 120
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def ler_planilha(raw: bytes):
    """Lê a planilha de controle da carteira (formato do relatório gerencial DMF). Tolerante a colunas fora de ordem."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    periodo = None
    for ws in wb.worksheets:
        for row in ws.iter_rows(max_row=12, values_only=True):
            for v in row:
                if isinstance(v, str) and _norm(v).startswith('periodo'):
                    periodo = periodo or _comp_texto(v.split(':', 1)[-1])
    empresas, marcas, historico, avisos = [], [], [], []

    def cabecalho(ws, exigidos):
        # cada item de `exigidos` é um rótulo ou uma tupla de rótulos alternativos
        for i, row in enumerate(ws.iter_rows(max_row=15, values_only=True)):
            nomes = [_norm(v) for v in row]
            if all(any(n.startswith(a) for n in nomes for a in (e if isinstance(e, tuple) else (e,))) for e in exigidos):
                return i, nomes
        return None, None

    NOME = ('empresa', 'razao social', 'nome')
    DOC = ('cnpj', 'cpf', 'documento', 'inscricao')
    for ws in wb.worksheets:
        nome_aba = _norm(ws.title)
        if not nome_aba.startswith(('pendencias', 'observacoes', 'painel', 'resumo', 'instruc')):
            i, cab = cabecalho(ws, (NOME, DOC))
            if i is None:
                continue
            col = lambda *alvos: next((k for k, n in enumerate(cab) if any(n.startswith(a) for a in alvos)), None)
            c = {k: col(*v) for k, v in {'nome': NOME, 'doc': DOC, 'cod': ('codigo dominio', 'codigo'), 'equipe': ('equipe',),
                                          'resp': ('responsavel',), 'grupo': ('grupo',), 'regime': ('regime',), 'contab': ('contabilizado',),
                                          'sit': ('situacao',), 'obs': ('observacao',)}.items()}
            for n_linha, row in enumerate(ws.iter_rows(min_row=i + 2, values_only=True), start=i + 2):
                g = lambda k: (row[c[k]] if c[k] is not None and c[k] < len(row) else None)
                nome = str(g('nome') or '').strip()
                doc = _doc_celula(g('doc'))
                if not nome and not doc:
                    continue
                if len(doc) not in (11, 14):
                    avisos.append(f'Linha {n_linha}: "{nome[:50]}" sem CNPJ/CPF válido — não importada.')
                    continue
                cod = str(g('cod') or '').strip()
                obs_emp = ''
                if cod and not re.fullmatch(r'\d+', cod):
                    obs_emp, cod = cod, ''
                contab = g('contab')
                contab = contab.strftime('%Y-%m') if hasattr(contab, 'strftime') else (str(contab or '')[:7] if re.match(r'\d{4}-\d{2}', str(contab or '')) else '')
                empresas.append({'documento': doc, 'nome': nome, 'codigo_dominio': cod, 'equipe': str(g('equipe') or '').strip(),
                                 'responsavel': str(g('resp') or '').strip(), 'grupo': str(g('grupo') or '').strip(), 'regime': str(g('regime') or '').strip(),
                                 'contabilizado_ate': contab, 'observacao': obs_emp})
                # nome com anotação entre parênteses ("... LTDA (temos acesso ao sistema e bancos)"): a nota vai para a observação
                mn = re.match(r'^(.*?\S)\s*\(([^()]*[a-zà-ú][^()]*)\)\s*$', nome)
                if mn:
                    nome = mn.group(1)
                    empresas[-1]['nome'] = nome
                    empresas[-1]['observacao'] = '; '.join(x for x in (obs_emp, mn.group(2)) if x)
                st = _SIT_PLANILHA.get(_norm(g('sit')))
                if st == 'recebido':          # na planilha antiga "Recebido" só era marcado depois de conferir a documentação
                    st = 'conferido'
                obs_col = str(g('obs') or '').strip()
                if st and periodo:
                    marcas.append({'documento': doc, 'competencia': periodo, 'status': st, 'obs': obs_col})
                elif obs_col:            # sem situação do mês, a observação é da empresa
                    empresas[-1]['observacao'] = '; '.join(x for x in (empresas[-1]['observacao'], obs_col) if x)
        elif nome_aba.startswith(('pendencias', 'observacoes')):
            i, cab = cabecalho(ws, ('empresa', 'cnpj', 'mes'))
            if i is None:
                continue
            col = lambda *alvos: next((k for k, n in enumerate(cab) if any(n.startswith(a) for a in alvos)), None)
            cd, cm, cs, co = col('cnpj'), col('mes'), col('situacao'), col('observacao')
            for row in ws.iter_rows(min_row=i + 2, values_only=True):
                doc = _so_digitos(row[cd] if cd is not None else '')
                comp = _comp_texto(row[cm], (periodo or '')[:4]) if cm is not None and row[cm] else None
                if hasattr(row[cm] if cm is not None else None, 'strftime'):
                    comp = row[cm].strftime('%Y-%m')
                if len(doc) in (11, 14) and comp:
                    marcas.append({'documento': doc, 'competencia': comp, 'status': _SIT_PLANILHA.get(_norm(row[cs] if cs is not None else ''), ''),
                                   'obs': str(row[co] or '').strip() if co is not None else ''})
        elif nome_aba.startswith('painel'):
            # quadro "Evolução no ano": só totais por mês (sem empresa) — vira histórico agregado
            rows = list(ws.iter_rows(values_only=True))
            for k, row in enumerate(rows):
                nomes = [_norm(v) for v in row]
                if nomes[:2] == ['mes', 'completa'] and periodo:
                    for r in rows[k + 1:k + 13]:
                        comp = _comp_texto(r[0], periodo[:4]) if r and r[0] else None
                        if not comp:
                            break
                        if comp > periodo:
                            continue       # a planilha repete o retrato do mês atual nos meses futuros: não é histórico
                        historico.append({'competencia': comp, 'completa': r[1], 'parcial': r[2], 'nao_recebida': r[3], 'sem_registro': r[4]})
    wb.close()
    return {'periodo': periodo, 'empresas': empresas, 'marcas': marcas, 'historico': historico, 'avisos': avisos}


@router.post('/controle/importar')
async def importar(req: Request, file: UploadFile = File(...), aplicar: str = Form('0'), por: str = Form('')):
    _local(req)
    raw = await file.read()
    def _corpo():  # v1.9.10: trabalho pesado fora do laço do servidor
        nonlocal por
        if not raw.startswith(b'PK'):
            raise HTTPException(422, 'Envie a planilha em .xlsx')
        try:
            lido = ler_planilha(raw)
        except Exception as e:
            raise HTTPException(422, f'Não consegui ler a planilha: {e}')
        por = (por or 'importação').strip()[:80]
        with _db() as db:
            _schema(db)
            existentes = {r[0]: r[1] for r in _q(db, 'SELECT documento,id FROM carteira_v20')}
            novas = [e for e in lido['empresas'] if e['documento'] not in existentes]
            ja_marcados = {(r[0], r[1]) for r in _q(db, 'SELECT carteira_id,competencia FROM docs_mes_v20 WHERE status<>""')}
            resumo = {'periodo': lido['periodo'], 'empresas_na_planilha': len(lido['empresas']), 'novas': len(novas),
                      'atualizadas': len(lido['empresas']) - len(novas), 'situacoes': len([m for m in lido['marcas'] if m['status']]),
                      'meses_historico': len(lido['historico']), 'avisos': lido['avisos'][:30],
                      'equipes': sorted({e['equipe'] for e in lido['empresas'] if e['equipe']}),
                      'preservadas': 0}
            if aplicar not in ('1', 'true', 'sim'):
                return {'ok': True, 'aplicado': False, 'resumo': resumo}
            agora = _now()
            for e in lido['empresas']:
                cid = existentes.get(e['documento'])
                if cid:      # atualiza cadastro; não apaga o que a equipe já preencheu no Saldovera (campo vazio na planilha não sobrescreve)
                    cols = [k for k in CAMPOS if e.get(k)]
                    if cols:
                        db.execute('UPDATE carteira_v20 SET ' + ','.join(f'{k}=?' for k in cols) + ',atualizado_em=? WHERE id=?', (*[e[k] for k in cols], agora, cid))
                else:
                    cid = 'ct_' + e['documento']
                    db.execute('INSERT INTO carteira_v20 (id,documento,' + ','.join(CAMPOS) + ',prazo_dia,ativo,criado_em,atualizado_em) VALUES (?,?,' + '?,' * len(CAMPOS) + 'NULL,1,?,?)',
                               (cid, e['documento'], *[e[k] for k in CAMPOS], agora, agora))
                    existentes[e['documento']] = cid
            for m in lido['marcas']:
                cid = existentes.get(m['documento'])
                if not cid:
                    continue
                if (cid, m['competencia']) in ja_marcados:          # já registrado no Saldovera: a planilha não sobrescreve
                    resumo['preservadas'] += 1
                    continue
                ant = db.execute('SELECT obs FROM docs_mes_v20 WHERE carteira_id=? AND competencia=?', (cid, m['competencia'])).fetchone()
                obs = m['obs'] or (ant[0] if ant else '')
                db.execute('INSERT OR REPLACE INTO docs_mes_v20 VALUES (?,?,?,?,?,?,?)', (cid, m['competencia'], m['status'], obs, por, agora, ''))
            for h in lido['historico']:
                db.execute('INSERT OR REPLACE INTO docs_historico_v20 VALUES (?,?,?,?,?,?,?)', (h['competencia'], h['completa'], h['parcial'], h['nao_recebida'], h['sem_registro'],
                                                                                                 'planilha:' + (file.filename or '')[:80], agora))
            _trilha(db, por, '*', lido['periodo'] or '', 'importacao', '', {'arquivo': file.filename, **{k: resumo[k] for k in ('novas', 'atualizadas', 'situacoes')}})
        return {'ok': True, 'aplicado': True, 'resumo': resumo}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)


@router.get('/controle/modelo')
def baixar_modelo(req: Request):
    _local(req, False)
    from fastapi.responses import Response
    return Response(modelo_planilha(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': 'attachment; filename="modelo_carteira_saldovera.xlsx"'})


@router.post('/controle/itens/sugerir')
async def sugerir_itens(req: Request):
    """Sugere os documentos esperados a partir das contas cadastradas na empresa do Saldovera (mesmo CNPJ)."""
    _local(req, False)
    obj = await req.json()
    cid = str(obj.get('carteira_id') or '')
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT documento FROM carteira_v20 WHERE id=?', (cid,)).fetchone()
        if not r:
            raise HTTPException(404, 'Empresa não encontrada na carteira')
        comp_row = db.execute('SELECT company_id FROM companies WHERE cnpj=?', (r[0],)).fetchone()
        if not comp_row:
            return {'itens': [], 'mensagem': 'Esta empresa ainda não está cadastrada no Saldovera; inclua os documentos manualmente.'}
        contas = _q(db, 'SELECT id,name,compe,branch,account_number,account_type FROM bank_accounts WHERE company_id=? ORDER BY name', (comp_row[0],))
    itens = []
    for bid, nome, compe, ag, conta, tipo in contas:
        rot = f'{nome} ag. {ag} c/c {conta}'.strip()
        aplic = 'aplic' in _norm(tipo) or 'invest' in _norm(tipo)
        itens.append({'tipo': 'aplicacao' if aplic else 'extrato', 'descricao': rot, 'bank_account_id': bid})
        if not aplic:
            itens.append({'tipo': 'financeiro', 'descricao': f'Financeiro — {rot}', 'bank_account_id': bid})
    return {'itens': itens, 'mensagem': f'{plur(len(contas), "conta cadastrada", "contas cadastradas")} no Saldovera.'}


@router.get('/controle/mensagem/{cid}')
def mensagem(req: Request, cid: str, comp: str):
    """Texto de cobrança com exatamente o que falta (para WhatsApp/e-mail). Nada é enviado pelo Saldovera."""
    _local(req, False)
    _comp_ok(comp)
    with _db() as db:
        e = next((x for x in carregar(db, [comp]) if x['id'] == cid), None)
    if not e:
        raise HTTPException(404, 'Empresa não encontrada na carteira')
    m = e['meses'][comp]
    mes = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'][int(comp[5:]) - 1]
    if m['falta']:
        corpo = '\n'.join(f'• {f}' for f in m['falta'])
    elif m['situacao'] in ('sem_registro', 'nao_recebida'):
        corpo = '• extratos de todas as contas bancárias e aplicações\n• relatório do financeiro (contas pagas e recebidas)'
    else:
        corpo = ''
    texto = (f'Olá! Tudo bem?\n\nPara fecharmos a contabilidade de {mes}/{comp[:4]} da {e["nome"]}, ainda precisamos de:\n{corpo}\n\n'
             f'Prazo combinado: {m["prazo"][8:10]}/{m["prazo"][5:7]}. Se algum desses não se aplica (conta sem movimento, aplicação resgatada), '
             'é só nos avisar.\n\nObrigado!') if corpo else ''
    return {'texto': texto, 'falta': m['falta']}


# ------------------------------------------------------------------ equipes e pessoas (tela do supervisor)

PAPEIS = {'supervisor': 'Supervisor', 'analista': 'Analista'}


def _slug(nome):
    return re.sub(r'[^a-z0-9]+', '-', _norm(nome)).strip('-')[:40] or 'pessoa'


def _semear_pessoas(db):
    """Na primeira abertura, cria as pessoas a partir de quem já está nas empresas da carteira."""
    if db.execute('SELECT COUNT(*) FROM pessoas_v20').fetchone()[0]:
        return
    vistos = {}
    for resp, eq in _q(db, 'SELECT responsavel,equipe FROM carteira_v20 WHERE ativo=1'):
        for nome, equipe, papel in ((resp, eq, 'analista'), (eq, eq, 'supervisor')):
            nome = (nome or '').strip()
            if nome and nome not in vistos:
                vistos[nome] = (equipe or '').strip(), papel
    agora = _now()
    for nome, (equipe, papel) in vistos.items():
        db.execute('INSERT OR IGNORE INTO pessoas_v20 (id,nome,equipe,papel,email,ativo,criado_em) VALUES (?,?,?,?,"",1,?)',
                   (_slug(nome), nome, equipe, papel, agora))


def _pessoas(db):
    return [dict(zip(('id', 'nome', 'equipe', 'papel', 'email', 'ativo'), r))
            for r in _q(db, 'SELECT id,nome,equipe,papel,email,ativo FROM pessoas_v20 ORDER BY equipe,papel DESC,nome')]


@router.get('/controle/equipes')
def equipes(req: Request):
    _local(req, False)
    with _db() as db:
        _schema(db)
        _semear_pessoas(db)
        pessoas = _pessoas(db)
        carteira = _q(db, 'SELECT equipe,responsavel,COUNT(*) FROM carteira_v20 WHERE ativo=1 GROUP BY equipe,responsavel')
    por_resp, por_eq, total = {}, {}, 0
    for eq, resp, n in carteira:
        por_resp[(resp or '').strip()] = por_resp.get((resp or '').strip(), 0) + n
        por_eq[(eq or '').strip()] = por_eq.get((eq or '').strip(), 0) + n
        total += n
    for p in pessoas:
        p['empresas'] = por_resp.get(p['nome'], 0)
    nomes = {p['nome'] for p in pessoas}
    grupos = {}
    for p in pessoas:
        grupos.setdefault(p['equipe'] or '', []).append(p)
    for eq in por_eq:
        grupos.setdefault(eq, [])
    out = [{'equipe': eq, 'empresas': por_eq.get(eq, 0), 'pessoas': sorted(ps, key=lambda x: (x['papel'] != 'supervisor', x['nome']))}
           for eq, ps in sorted(grupos.items(), key=lambda kv: (kv[0] == '', kv[0]))]
    orfas = [{'nome': n, 'empresas': q} for n, q in sorted(por_resp.items(), key=lambda kv: -kv[1]) if n and n not in nomes]
    return {'equipes': out, 'papeis': PAPEIS, 'total_empresas': total,
            'sem_responsavel': por_resp.get('', 0), 'sem_equipe': por_eq.get('', 0), 'responsaveis_fora_do_cadastro': orfas}


@router.post('/controle/pessoa')
async def salvar_pessoa(req: Request):
    """Cria, renomeia, muda de equipe/papel ou desativa. Renomear/mudar de equipe atualiza as empresas da pessoa."""
    _local(req)
    obj = await req.json()
    por = _por(obj)
    nome = str(obj.get('nome') or '').strip()[:80]
    if len(nome) < 2:
        raise HTTPException(422, 'Nome da pessoa obrigatório')
    equipe = str(obj.get('equipe') or '').strip()[:80]
    papel = obj.get('papel') if obj.get('papel') in PAPEIS else 'analista'
    with _db() as db:
        _schema(db)
        _semear_pessoas(db)
        pid = str(obj.get('id') or '')
        ant = db.execute('SELECT nome,equipe,papel FROM pessoas_v20 WHERE id=?', (pid,)).fetchone() if pid else None
        if db.execute('SELECT 1 FROM pessoas_v20 WHERE nome=? AND id<>?', (nome, pid or '')).fetchone():
            raise HTTPException(409, 'Já existe uma pessoa com esse nome')
        ativo = int(bool(obj.get('ativo', True)))
        if ant:
            db.execute('UPDATE pessoas_v20 SET nome=?,equipe=?,papel=?,email=?,ativo=? WHERE id=?',
                       (nome, equipe, papel, str(obj.get('email') or '').strip()[:120], ativo, pid))
            if ant[0] != nome:        # renomeou: as empresas acompanham
                db.execute('UPDATE carteira_v20 SET responsavel=? WHERE responsavel=?', (nome, ant[0]))
                if ant[1] == ant[0]:          # a equipe tinha o nome da pessoa (planilha antiga): renomeia junto
                    db.execute('UPDATE carteira_v20 SET equipe=? WHERE equipe=?', (nome, ant[0]))
                    db.execute('UPDATE pessoas_v20 SET equipe=? WHERE equipe=?', (nome, ant[0]))
            if equipe and ant[1] != equipe and obj.get('mover_empresas', True):
                db.execute('UPDATE carteira_v20 SET equipe=? WHERE responsavel=?', (equipe, nome))
        else:
            pid = _slug(nome)
            if db.execute('SELECT 1 FROM pessoas_v20 WHERE id=?', (pid,)).fetchone():
                pid = f'{pid}-{uuid.uuid4().hex[:4]}'
            db.execute('INSERT INTO pessoas_v20 VALUES (?,?,?,?,?,?,?)', (pid, nome, equipe, papel, str(obj.get('email') or '').strip()[:120], ativo, _now()))
        _trilha(db, por, '*', '', 'pessoa', dict(zip(('nome', 'equipe', 'papel'), ant)) if ant else '', {'nome': nome, 'equipe': equipe, 'papel': papel, 'ativo': ativo})
    return {'ok': True, 'id': pid}


@router.post('/controle/pessoa/excluir')
async def excluir_pessoa(req: Request):
    """Tira a pessoa do cadastro. As empresas dela vão para `mover_para` (outra pessoa) ou ficam sem responsável."""
    _local(req)
    obj = await req.json()
    por = _por(obj)
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT nome FROM pessoas_v20 WHERE id=?', (str(obj.get('id') or ''),)).fetchone()
        if not r:
            raise HTTPException(404, 'Pessoa não encontrada')
        destino = str(obj.get('mover_para') or '').strip()[:80]
        if destino and not db.execute('SELECT 1 FROM pessoas_v20 WHERE nome=?', (destino,)).fetchone():
            raise HTTPException(422, 'Escolha uma pessoa do cadastro para receber as empresas')
        n = db.execute('UPDATE carteira_v20 SET responsavel=? WHERE responsavel=?', (destino, r[0])).rowcount
        db.execute('DELETE FROM pessoas_v20 WHERE id=?', (str(obj.get('id')),))
        _trilha(db, por, '*', '', 'pessoa:excluir', {'nome': r[0]}, {'mover_para': destino, 'empresas': n})
    return {'ok': True, 'empresas_movidas': n, 'destino': destino}


@router.post('/controle/equipe')
async def salvar_equipe(req: Request):
    """Renomeia uma equipe (ou cria pelo cadastro de pessoas). Atualiza empresas e pessoas."""
    _local(req)
    obj = await req.json()
    por = _por(obj)
    de, para = str(obj.get('de') or '').strip()[:80], str(obj.get('para') or '').strip()[:80]
    if not para:
        raise HTTPException(422, 'Nome da equipe obrigatório')
    with _db() as db:
        _schema(db)
        n = db.execute('UPDATE carteira_v20 SET equipe=? WHERE equipe=?', (para, de)).rowcount
        db.execute('UPDATE pessoas_v20 SET equipe=? WHERE equipe=?', (para, de))
        _trilha(db, por, '*', '', 'equipe', {'nome': de}, {'nome': para, 'empresas': n})
    return {'ok': True, 'empresas': n}


@router.post('/controle/atribuir')
async def atribuir(req: Request):
    """Atribui (ou tira) responsável e equipe de várias empresas de uma vez."""
    _local(req)
    obj = await req.json()
    por = _por(obj)
    ids = [str(x) for x in (obj.get('carteira_ids') or [])][:5000]
    if not ids:
        raise HTTPException(422, 'Nenhuma empresa selecionada')
    resp = obj.get('responsavel')
    eq = obj.get('equipe')
    if resp is None and eq is None:
        raise HTTPException(422, 'Informe responsável e/ou equipe')
    with _db() as db:
        _schema(db)
        _semear_pessoas(db)
        campos, vals = [], []
        if resp is not None:
            resp = str(resp).strip()[:80]
            if resp and not db.execute('SELECT 1 FROM pessoas_v20 WHERE nome=?', (resp,)).fetchone():
                raise HTTPException(422, 'Responsável não está no cadastro de pessoas')
            campos.append('responsavel=?'); vals.append(resp)
            if eq is None and resp:      # sem equipe explícita, leva a equipe da pessoa
                p = db.execute('SELECT equipe FROM pessoas_v20 WHERE nome=?', (resp,)).fetchone()
                if p and p[0]:
                    campos.append('equipe=?'); vals.append(p[0])
        if eq is not None:
            campos.append('equipe=?'); vals.append(str(eq).strip()[:80])
        marca = ','.join('?' * len(ids))
        n = db.execute(f'UPDATE carteira_v20 SET {",".join(campos)},atualizado_em=? WHERE id IN ({marca})', (*vals, _now(), *ids)).rowcount
        _trilha(db, por, '*', '', 'atribuir', '', {'empresas': n, 'responsavel': resp, 'equipe': eq})
    return {'ok': True, 'empresas': n}


# ------------------------------------------------------------------ documentos carregados pela tela do Controle

ANEXO_MAX = 60 * 1024 * 1024
EXT_OK = re.compile(r'\.(pdf|ofx|csv|xlsx|xls|txt|zip|png|jpe?g)$', re.I)


@router.post('/controle/anexo')
async def anexar(req: Request, file: UploadFile = File(...), carteira_id: str = Form(...), competencia: str = Form(...),
                 item_id: str = Form(''), destino: str = Form('anexo'), detalhe: str = Form(''), por: str = Form(''),
                 marcar: str = Form('1')):
    """Guarda o arquivo que o cliente mandou, no mês e (se informado) no documento esperado, e marca como recebido.
    destino='importado' registra só a referência de um arquivo que a tela já importou na base da empresa."""
    import hashlib
    import hub_api
    _local(req)
    _comp_ok(competencia)
    nome = re.sub(r'[\\\\/:*?"<>|\x00-\x1f]', '_', str(file.filename or 'arquivo'))[:160]
    if not EXT_OK.search(nome):
        raise HTTPException(422, 'Tipo de arquivo não aceito (PDF, OFX, CSV, planilha, TXT, ZIP ou imagem)')
    raw = await file.read(ANEXO_MAX + 1)
    if len(raw) > ANEXO_MAX:
        raise HTTPException(413, 'Arquivo acima de 60 MB')
    if not raw:
        raise HTTPException(422, 'Arquivo vazio')
    por = (por or 'equipe').strip()[:80]
    with _db() as db:
        _schema(db)
        if not db.execute('SELECT 1 FROM carteira_v20 WHERE id=?', (carteira_id,)).fetchone():
            raise HTTPException(404, 'Empresa não encontrada na carteira')
        if item_id and not db.execute('SELECT 1 FROM docs_itens_v20 WHERE id=? AND carteira_id=?', (item_id, carteira_id)).fetchone():
            raise HTTPException(422, 'Documento esperado não pertence a esta empresa')
        sha = hashlib.sha256(raw).hexdigest()
        dup = db.execute('SELECT id FROM docs_anexos_v20 WHERE carteira_id=? AND competencia=? AND sha256=?', (carteira_id, competencia, sha)).fetchone()
        if dup:
            return {'ok': True, 'id': dup[0], 'duplicado': True}
        if destino != 'importado':
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', carteira_id):
                raise HTTPException(422, 'Empresa inválida')
            pasta = hub_api.STORE / 'controle_docs' / carteira_id / competencia
            pasta.mkdir(parents=True, exist_ok=True)
            (pasta / f'{sha}').write_bytes(raw)
        aid = uuid.uuid4().hex[:16]
        db.execute('INSERT INTO docs_anexos_v20 VALUES (?,?,?,?,?,?,?,?,?,?,?)', (aid, carteira_id, competencia, item_id, nome, sha, len(raw),
                                                                                 'importado' if destino == 'importado' else 'anexo', detalhe[:300], por, _now()))
        if item_id and marcar in ('1', 'true'):
            ant = db.execute('SELECT status FROM docs_status_v20 WHERE carteira_id=? AND competencia=? AND item_id=?', (carteira_id, competencia, item_id)).fetchone()
            if not ant or ant[0] in ('pendente', 'parcial'):
                db.execute('INSERT OR REPLACE INTO docs_status_v20 VALUES (?,?,?,?,?,?,?,?)', (carteira_id, competencia, item_id, 'recebido', f'arquivo: {nome}'[:500], por, _now(), _now()[:10]))
        _trilha(db, por, carteira_id, competencia, 'anexo', '', {'arquivo': nome, 'item': item_id, 'destino': destino})
    return {'ok': True, 'id': aid}


@router.post('/controle/anexo/{aid}/item')
async def anexo_item(req: Request, aid: str):
    """Diz a qual documento esperado o arquivo corresponde (e marca o documento como recebido)."""
    _local(req)
    obj = await req.json()
    por = _por(obj)
    item_id = str(obj.get('item_id') or '')
    with _db() as db:
        _schema(db)
        a = db.execute('SELECT carteira_id,competencia,nome FROM docs_anexos_v20 WHERE id=?', (aid,)).fetchone()
        if not a:
            raise HTTPException(404, 'Arquivo não encontrado')
        if item_id and not db.execute('SELECT 1 FROM docs_itens_v20 WHERE id=? AND carteira_id=?', (item_id, a[0])).fetchone():
            raise HTTPException(422, 'Documento esperado não pertence a esta empresa')
        db.execute('UPDATE docs_anexos_v20 SET item_id=? WHERE id=?', (item_id, aid))
        if item_id:
            ant = db.execute('SELECT status FROM docs_status_v20 WHERE carteira_id=? AND competencia=? AND item_id=?', (a[0], a[1], item_id)).fetchone()
            if not ant or ant[0] in ('pendente', 'parcial'):
                db.execute('INSERT OR REPLACE INTO docs_status_v20 VALUES (?,?,?,?,?,?,?,?)', (a[0], a[1], item_id, 'recebido', f'arquivo: {a[2]}'[:500], por, _now(), _now()[:10]))
        _trilha(db, por, a[0], a[1], 'anexo:item', '', {'arquivo': a[2], 'item': item_id})
    return {'ok': True}


@router.get('/controle/anexo/{aid}')
def baixar_anexo(req: Request, aid: str):
    import hub_api
    from fastapi.responses import Response
    from urllib.parse import quote
    _local(req, False)
    with _db() as db:
        _schema(db)
        a = db.execute('SELECT carteira_id,competencia,nome,sha256,destino FROM docs_anexos_v20 WHERE id=?', (aid,)).fetchone()
    if not a:
        raise HTTPException(404, 'Arquivo não encontrado')
    if a[4] == 'importado':
        raise HTTPException(409, 'Este arquivo foi importado na empresa: abra-o pela Conciliação')
    f = hub_api.STORE / 'controle_docs' / a[0] / a[1] / a[3]
    if not f.is_file():
        raise HTTPException(404, 'Arquivo não está mais na pasta de dados')
    return Response(f.read_bytes(), media_type='application/octet-stream',
                    headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(a[2])}", 'X-Content-Type-Options': 'nosniff'})


@router.post('/controle/anexo/{aid}/excluir')
async def excluir_anexo(req: Request, aid: str):
    """Tira o arquivo do mês. A marcação do documento esperado não é desfeita sozinha (pode ter sido conferido)."""
    import hub_api
    _local(req)
    obj = await req.json()
    por = _por(obj)
    with _db() as db:
        _schema(db)
        a = db.execute('SELECT carteira_id,competencia,nome,sha256,destino FROM docs_anexos_v20 WHERE id=?', (aid,)).fetchone()
        if not a:
            raise HTTPException(404, 'Arquivo não encontrado')
        db.execute('DELETE FROM docs_anexos_v20 WHERE id=?', (aid,))
        resto = db.execute('SELECT 1 FROM docs_anexos_v20 WHERE carteira_id=? AND competencia=? AND sha256=?', (a[0], a[1], a[3])).fetchone()
        _trilha(db, por, a[0], a[1], 'anexo:excluir', {'arquivo': a[2]}, '')
    if a[4] != 'importado' and not resto:
        (hub_api.STORE / 'controle_docs' / a[0] / a[1] / a[3]).unlink(missing_ok=True)
    return {'ok': True}
