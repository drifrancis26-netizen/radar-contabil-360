"""v3.0.106 — Carteira da equipe: controle estratégico de carteira (o que a Emily fazia na planilha), dentro do Saldovera.

Para cada empresa da carteira e cada mês, a situação de cada rotina: fechamento contábil, bancos, fiscal, folha,
EFD-Reinf e receita financeira (LP trimestral, LR mensal). A líder molda tudo: rotinas, periodicidade, situações
(com cor e "conta como feito"), a quem cada rotina se aplica (regime, matriz/filial), prazo e a equipe.

Acesso: ferramenta "carteira" (vem desligada; o administrador libera por usuário em Usuários › Ferramentas).
Nada é feito sozinho: o Saldovera só SUGERE "importado" em Bancos quando a empresa (mesmo CNPJ) tem extrato importado
cobrindo o mês; aplicar a sugestão é sempre uma pessoa. Toda mudança fica na trilha (quem, quando, de → para).
"""
from __future__ import annotations

import io
import json
import re
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

router = APIRouter(prefix='/api/v31/carteira')
ANO = 2026
COMP = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')
TONS = ('ok', 'and', 'pend', 'cli', 'erro', 'na')     # verde, azul, âmbar, roxo (cliente), vermelho, cinza
FORA = ('BAIXADA', 'INAPTA', 'NÃO É MAIS CLIENTE', 'NAO E MAIS CLIENTE')

CRITERIOS = {   # o que pode compor o "fechado" automático (painel da empresa no Saldovera)
    'extrato': 'Extratos de todas as contas bancárias importados',
    'conciliacao': 'Todos os movimentos do extrato com decisão (aprovado ou rejeitado)',
    'arquivo': 'Arquivo do sistema contábil gerado no Saldovera para o mês',
    'notas': 'Notas de entrada e saída do sistema contábil importadas',
    'balancete': 'Balancete do mês importado',
    'saldo_banco': 'Saldo do banco confere com o Balancete',
    'txt': 'Arquivo importado no sistema contábil (marcado no painel da empresa)',
    'apuracao': 'Apuração dos impostos conferida (marcada no painel da empresa)',
    'entrega': 'Demonstrativos conferidos e enviados (marcado no painel da empresa)',
}
PADRAO = {
    'inicio': '',
    'equipe': [{'nome': 'EMILY', 'papel': 'líder'}, {'nome': 'JEFERSON', 'papel': ''}, {'nome': 'CINTIA', 'papel': ''}],
    'substituir': {'MARCOS': 'CINTIA'},
    'obrigacoes': [
        {'k': 'fechamento', 'nome': 'Fechamento contábil', 'per': 'mensal', 'meses': list(range(1, 13)), 'mf': 'matriz', 'regimes': [], 'prazo': 20,
         'auto': {'fonte': 'fechamento', 'modo': 'automatico', 'criterios': ['extrato', 'conciliacao', 'arquivo', 'balancete', 'apuracao', 'entrega']},
         'status': [{'v': 'FECHADO', 't': 'ok'}, {'v': 'EM ANDAMENTO', 't': 'and'}, {'v': 'PENDENTE', 't': 'pend'}]},
        {'k': 'banco', 'nome': 'Bancos', 'per': 'mensal', 'meses': list(range(1, 13)), 'mf': 'matriz', 'regimes': [], 'prazo': 10,
         'auto': {'fonte': 'banco', 'modo': 'automatico', 'criterios': []},
         'status': [{'v': 'IMPORTADO', 't': 'ok'}, {'v': 'NÃO IMPORTADO', 't': 'erro'}, {'v': 'PENDENTE', 't': 'pend'}]},
        {'k': 'fiscal', 'nome': 'Fiscal', 'per': 'mensal', 'meses': list(range(1, 13)), 'mf': 'todas', 'regimes': [], 'prazo': 10,
         'status': [{'v': 'IMPORTADO', 't': 'ok'}, {'v': 'PENDENTE', 't': 'pend'}, {'v': 'ERRO', 't': 'erro'}]},
        {'k': 'folha', 'nome': 'Folha', 'per': 'mensal', 'meses': list(range(1, 13)), 'mf': 'todas', 'regimes': [], 'prazo': 10,
         'status': [{'v': 'INTEGRADO', 't': 'ok'}, {'v': 'CALCULADO', 't': 'and'}, {'v': 'ERRO', 't': 'erro'}]},
        {'k': 'reinf', 'nome': 'EFD-Reinf', 'per': 'trimestral', 'meses': [1, 4, 7, 10], 'mf': 'todas', 'regimes': [], 'prazo': 15,
         'status': [{'v': 'ENTREGUE', 't': 'ok'}, {'v': 'PENDENTE', 't': 'pend'}]},
        {'k': 'rf_lp', 'nome': 'Receita financeira LP', 'per': 'trimestral', 'meses': [1, 4, 7, 10], 'mf': 'todas', 'regimes': ['LUCRO PRESUMIDO'], 'prazo': None, 'rf': True,
         'status': [{'v': 'ENTREGUE', 't': 'ok'}, {'v': 'PENDENTE', 't': 'pend'}, {'v': 'PENDENTE ENVIO DO CLIENTE', 't': 'cli'}]},
        {'k': 'rf_lr', 'nome': 'Receita financeira LR', 'per': 'mensal', 'meses': list(range(1, 13)), 'mf': 'todas', 'regimes': ['LUCRO REAL'], 'prazo': None, 'rf': True,
         'status': [{'v': 'ENTREGUE', 't': 'ok'}, {'v': 'PENDENTE', 't': 'pend'}, {'v': 'PENDENTE ENVIO DO CLIENTE', 't': 'cli'}]},
    ],
}
ABAS = {'FECHAMENTO': 'fechamento', 'BANCO': 'banco', 'FISCAL': 'fiscal', 'FOLHA': 'folha', 'EFD REINF': 'reinf',
        'RECEITA FINANCEIRA LP': 'rf_lp', 'RECEITA FINANCEIRA LR': 'rf_lr'}


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _db():
    from hub_api import _db as abre
    return abre()


def _quem(req) -> str:
    try:
        import usuarios_v210 as SV
        u = SV.usuario_da_sessao(req) if SV.servidor() else None
        return (u.get('nome') or u.get('email')) if u else 'Operador local'
    except Exception:
        return 'Operador local'


def _ctx(req, gravar=False):
    from hub_api import _local
    _local(req, gravar)
    return _quem(req)


def _schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS cart_cfg_v3106 (id TEXT PRIMARY KEY, dados TEXT NOT NULL, em TEXT NOT NULL)')
    db.execute('''CREATE TABLE IF NOT EXISTS cart_emp_v3106 (id TEXT PRIMARY KEY, doc TEXT, cod TEXT, responsavel TEXT, grupo TEXT, nome TEXT,
        mf TEXT, situacao TEXT, regime TEXT, obs TEXT, ativa INTEGER NOT NULL DEFAULT 1, so TEXT, em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS cart_st_v3106 (emp TEXT NOT NULL, obrig TEXT NOT NULL, comp TEXT NOT NULL, status TEXT NOT NULL,
        obs TEXT, por TEXT, em TEXT NOT NULL, PRIMARY KEY(emp, obrig, comp))''')
    db.execute('''CREATE TABLE IF NOT EXISTS cart_rf_v3106 (emp TEXT NOT NULL, comp TEXT NOT NULL, linhas TEXT NOT NULL, por TEXT, em TEXT NOT NULL,
        enviado_em TEXT, enviado_por TEXT, PRIMARY KEY(emp, comp))''')
    db.execute('''CREATE TABLE IF NOT EXISTS cart_trilha_v3106 (em TEXT NOT NULL, por TEXT, emp TEXT, obrig TEXT, comp TEXT, de TEXT, para TEXT, obs TEXT)''')


def _mes_anterior():
    h = date.today()
    return f'{h.year - (h.month == 1)}-{(h.month - 2) % 12 + 1:02d}'


def config(db) -> dict:
    _schema(db)
    r = db.execute("SELECT dados FROM cart_cfg_v3106 WHERE id='cfg'").fetchone()
    c = json.loads(r[0]) if r else json.loads(json.dumps(PADRAO))
    if not COMP.match(str(c.get('inicio') or '')):
        c['inicio'] = _mes_anterior()     # antes do início do controle nada conta como atrasado
    return c


def _dec(v):
    from decimal import Decimal, InvalidOperation
    t = str(v or '').strip().replace('R$', '').replace(' ', '')
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    try:
        return Decimal(t or '0').quantize(Decimal('0.01'))
    except InvalidOperation:
        return Decimal('0')


def _up(t):
    return re.sub(r'\s+', ' ', str(t or '')).strip().upper()


def _doc(t):
    d = re.sub(r'\D', '', str(t or ''))
    return d.zfill(14) if 12 <= len(d) < 14 else (d.zfill(11) if 9 <= len(d) < 11 else d)


def aplica(ob: dict, e: dict) -> bool:
    """A rotina vale para esta empresa? (ativa, matriz/filial, regime e a lista própria 'só' da empresa)"""
    if not e.get('ativa'):
        return False
    so = e.get('so') or []
    if isinstance(so, str):
        so = [x for x in so.split(',') if x]
    if so and ob['k'] not in so:
        return False
    if ob.get('mf') == 'matriz' and _up(e.get('mf')) == 'FILIAL':
        return False
    regs = [_up(r) for r in ob.get('regimes') or []]
    return not regs or _up(e.get('regime')) in regs


def _emps(db):
    cols = ('id', 'doc', 'cod', 'responsavel', 'grupo', 'nome', 'mf', 'situacao', 'regime', 'obs', 'ativa', 'so', 'em')
    out = []
    for r in db.execute('SELECT ' + ','.join(cols) + ' FROM cart_emp_v3106'):
        e = dict(zip(cols, r)); e['so'] = [x for x in (e['so'] or '').split(',') if x]; e['ativa'] = bool(e['ativa'])
        out.append(e)
    out.sort(key=lambda e: (_up(e['grupo']) or '~', _up(e['nome']), _up(e['mf']) != 'MATRIZ', e['doc']))
    return out


def _cos(db):
    try:
        return {re.sub(r'\D', '', c or ''): (cid, nm) for cid, c, nm in db.execute('SELECT company_id,cnpj,name FROM companies')}
    except Exception:
        return {}


def criterios_mes(db, cid, comp, cache) -> dict:
    """{critério: (ok, detalhe)} da empresa no mês — o mesmo que o painel da empresa mostra (fechamento_v19), sem o Razão."""
    import fechamento_v19 as F
    if cid not in cache:
        cache[cid] = {'ext': F._extratos(db, cid), 'bals': F._balancetes(db, cid),
                      'bancos': {r[0]: (r[1], r[2], r[3]) for r in db.execute('SELECT id,dominio_code,name,account_number FROM bank_accounts WHERE company_id=?', (cid,))},
                      'marc': {(c, it): st for c, it, st in db.execute('SELECT competencia,item,status FROM fechamento_v19 WHERE company_id=?', (cid,))}
                      if F._q(db, "SELECT 1 FROM sqlite_master WHERE name='fechamento_v19'") else {}}
    x = cache[cid]
    ini, fim = F._limites(comp)
    ext = [e for e in x['ext'] if comp in e['competencias']]
    out = {}
    cob = {e['bank_id'] for e in ext}
    tot = len(x['bancos']) or len(cob)
    n = len(cob & set(x['bancos'])) if x['bancos'] else len(cob)
    out['extrato'] = (bool(tot) and n >= tot, f'{n} de {tot} contas bancárias' if tot else 'nenhuma conta bancária cadastrada')
    total = decid = 0
    for e in ext:
        r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, e['id'])).fetchone()
        total += len(json.loads(r[0])) if r else 0
        decid += db.execute("SELECT COUNT(*) FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=? AND status IN ('APROVADO','REJEITADO')", (cid, e['id'])).fetchone()[0]
    out['conciliacao'] = (bool(total) and decid >= total, f'{decid} de {total} movimentos com decisão' if total else 'sem extrato do mês')
    try:
        exp = db.execute('SELECT COUNT(*) FROM motor_exportados_v349 WHERE company_id=? AND data BETWEEN ? AND ?', (cid, ini, fim)).fetchone()[0]
    except Exception:
        exp = 0
    out['arquivo'] = (exp > 0 and out['conciliacao'][0], f'{exp} lançamentos já foram para o arquivo do sistema contábil' if exp else 'arquivo do sistema contábil ainda não gerado')
    tipos = set()
    try:
        for tipo, meta in db.execute('SELECT tipo,metadata_json FROM motor_fiscal_v109 WHERE company_id=?', (cid,)):
            m = json.loads(meta or '{}')
            if str(m.get('start') or '')[:10] <= fim and str(m.get('end') or '')[:10] >= fim:
                tipos.add(tipo)
    except Exception:
        pass
    out['notas'] = ({'entradas', 'saidas'} <= tipos, 'entradas e saídas importadas' if {'entradas', 'saidas'} <= tipos else 'falta relatório de notas do sistema contábil')
    bm = [b for b in x['bals'] if b['end'][:7] == comp]
    out['balancete'] = (bool(bm), 'balancete importado' if bm else 'sem balancete do mês')
    confs = [F.conferencia_saldo(db, cid, e, x['bals'], x['bancos']) for e in ext]
    out['saldo_banco'] = (bool(confs) and all(c['status'] == 'ok' for c in confs), 'saldos conferem' if confs and all(c['status'] == 'ok' for c in confs)
                          else ('sem extrato' if not confs else next(c['detalhe'] for c in confs if c['status'] != 'ok')))
    for k, rot in (('txt', 'arquivo importado no sistema contábil'), ('apuracao', 'apuração conferida'), ('entrega', 'demonstrativos enviados')):
        st = x['marc'].get((comp, k))
        out[k] = (st in ('feito', 'na'), (rot if st == 'feito' else 'não se aplica' if st == 'na' else f'falta marcar "{rot}" no painel da empresa'))
    return out


def automaticos(db, cfg, emps, ano) -> dict:
    """{emp_id: {obrig: {comp: {'v': situação sugerida, 'feito': bool, 'itens': [[rótulo, ok, detalhe]], 'modo'}}}}.
    Só para empresas já cadastradas no Saldovera (mesmo CNPJ) e meses até o atual. Quem marca à mão sempre vence."""
    cos = _cos(db)
    hoje = date.today().strftime('%Y-%m')
    cache, out = {}, {}
    autos = [ob for ob in cfg['obrigacoes'] if (ob.get('auto') or {}).get('fonte')]
    if not autos:
        return {}
    for e in emps:
        co = cos.get(e['doc'])
        if not co:
            continue
        for ob in autos:
            if not aplica(ob, e):
                continue
            au, tom = ob['auto'], {s['t']: s['v'] for s in reversed(ob['status'])}
            for m in ob['meses']:
                comp = f'{ano}-{m:02d}'
                if comp > hoje:
                    continue
                try:
                    cr = criterios_mes(db, co[0], comp, cache)
                except Exception:
                    continue
                if au['fonte'] == 'banco':
                    ok, det = cr['extrato']
                    itens = [[CRITERIOS['extrato'], ok, det]]
                    if not ok and det.startswith('0 de'):
                        continue
                    v = tom.get('ok') if ok else (tom.get('and') or tom.get('pend'))
                else:
                    itens = [[CRITERIOS[c], cr[c][0], cr[c][1]] for c in au['criterios'] if c in cr]
                    n = sum(1 for i in itens if i[1])
                    if not n:
                        continue
                    v = tom.get('ok') if n == len(itens) else (tom.get('and') or tom.get('pend'))
                if v:
                    out.setdefault(e['id'], {}).setdefault(ob['k'], {})[comp] = {'v': v, 'feito': v == tom.get('ok') and all(i[1] for i in itens),
                                                                                 'itens': itens, 'modo': au['modo']}
    return out


def vinculos(db, emps) -> dict:
    """Empresa da carteira → empresa do Saldovera (mesmo CNPJ; filial sem cadastro próprio aponta para a matriz)."""
    cos = _cos(db)
    raiz = {}
    for d, v in cos.items():
        if len(d) == 14 and d[8:12] == '0001':
            raiz[d[:8]] = v
    out = {}
    for e in emps:
        if e['doc'] in cos:
            out[e['id']] = {'cid': cos[e['doc']][0], 'nome': cos[e['doc']][1]}
        elif len(e['doc']) == 14 and e['doc'][:8] in raiz:
            out[e['id']] = {'cid': raiz[e['doc'][:8]][0], 'nome': raiz[e['doc'][:8]][1], 'pela_matriz': True}
    return out


# ------------------------------------------------------------------ rotas

@router.get('')
def rota_tudo(req: Request, ano: int = ANO):
    _ctx(req)
    if not 2020 <= ano <= 2100:
        raise HTTPException(422, 'Ano inválido')
    with _db() as db:
        cfg = config(db)
        emps = _emps(db)
        st = {}
        for emp, ob, comp, status, obs, por, em in db.execute('SELECT emp,obrig,comp,status,obs,por,em FROM cart_st_v3106 WHERE comp LIKE ?', (f'{ano}-%',)):
            st.setdefault(emp, {}).setdefault(ob, {})[comp] = [status, obs or '', por or '', em]
        auto = automaticos(db, cfg, emps, ano)
        vin = vinculos(db, emps)
        try:
            import acesso_v301 as AC
            perm = AC.permitidas(req)
        except Exception:
            perm = None
        for v in vin.values():
            v['acesso'] = perm is None or v['cid'] in perm
        rf = {}
        for emp, comp, linhas, env in db.execute('SELECT emp,comp,linhas,enviado_em FROM cart_rf_v3106 WHERE comp LIKE ?', (f'{ano}-%',)):
            ls = json.loads(linhas or '[]')
            rf.setdefault(emp, {})[comp] = {'n': len(ls), 'rend': str(sum((_dec(l.get('rendimento')) for l in ls), _dec(0))), 'enviado': env or ''}
    return {'ano': ano, 'hoje': date.today().isoformat(), 'config': cfg, 'empresas': emps, 'status': st, 'auto': auto, 'vinculos': vin,
            'criterios': CRITERIOS, 'rf': rf}


@router.post('/status')
async def rota_status(req: Request):
    """{itens: [{emp, obrig, comp, status ('' apaga), obs?}]} — uma ou várias células (ações em lote)."""
    quem = _ctx(req, True)
    o = await req.json()
    itens = o.get('itens') if isinstance(o, dict) else None
    if not isinstance(itens, list) or not 1 <= len(itens) <= 5000:
        raise HTTPException(422, 'Informe de 1 a 5000 células')
    agora = _agora()
    with _db() as db:
        cfg = config(db)
        obs_ok = {ob['k']: {s['v'] for s in ob['status']} | {'NÃO SE APLICA'} for ob in cfg['obrigacoes']}
        ids = {r[0] for r in db.execute('SELECT id FROM cart_emp_v3106')}
        n = 0
        for it in itens:
            emp, ob, comp = str(it.get('emp') or ''), str(it.get('obrig') or ''), str(it.get('comp') or '')
            status = _up(it.get('status'))
            if emp not in ids or ob not in obs_ok or not COMP.match(comp):
                raise HTTPException(422, 'Célula inválida')
            if status and status not in obs_ok[ob]:
                raise HTTPException(422, f'Situação "{status}" não existe nesta rotina')
            ant = db.execute('SELECT status,obs FROM cart_st_v3106 WHERE emp=? AND obrig=? AND comp=?', (emp, ob, comp)).fetchone()
            obs = str(it['obs'])[:500] if 'obs' in it and it['obs'] is not None else (ant[1] if ant else '')
            if ant and ant[0] == status and (ant[1] or '') == (obs or ''):
                continue
            if status:
                db.execute('INSERT OR REPLACE INTO cart_st_v3106 VALUES (?,?,?,?,?,?,?)', (emp, ob, comp, status, obs, quem, agora))
            else:
                db.execute('DELETE FROM cart_st_v3106 WHERE emp=? AND obrig=? AND comp=?', (emp, ob, comp))
            db.execute('INSERT INTO cart_trilha_v3106 VALUES (?,?,?,?,?,?,?,?)', (agora, quem, emp, ob, comp, ant[0] if ant else '', status, obs))
            n += 1
    return {'ok': True, 'alteradas': n, 'por': quem, 'em': agora}


@router.post('/empresa')
async def rota_empresa(req: Request):
    """Cria ou altera uma empresa (id vazio = nova); {excluir: true} tira da carteira (a trilha fica)."""
    quem = _ctx(req, True)
    o = await req.json()
    agora = _agora()
    with _db() as db:
        _schema(db)
        eid = str(o.get('id') or '')
        if o.get('excluir'):
            db.execute('DELETE FROM cart_emp_v3106 WHERE id=?', (eid,))
            db.execute('DELETE FROM cart_st_v3106 WHERE emp=?', (eid,))
            db.execute('INSERT INTO cart_trilha_v3106 VALUES (?,?,?,?,?,?,?,?)', (agora, quem, eid, '', '', 'empresa', 'excluída', ''))
            return {'ok': True}
        nome = re.sub(r'\s+', ' ', str(o.get('nome') or '')).strip()[:160]
        if not nome:
            raise HTTPException(422, 'Informe o nome da empresa')
        cfg = config(db)
        so = [k for k in (o.get('so') or []) if k in {ob['k'] for ob in cfg['obrigacoes']}]
        dados = (_doc(o.get('doc')), str(o.get('cod') or '').strip()[:20], _up(o.get('responsavel'))[:40], _up(o.get('grupo'))[:80], nome,
                 'Filial' if _up(o.get('mf')) == 'FILIAL' else 'Matriz', _up(o.get('situacao'))[:60], _up(o.get('regime'))[:60],
                 str(o.get('obs') or '').strip()[:500], 0 if o.get('ativa') is False else 1, ','.join(so))
        if eid:
            if not db.execute('SELECT 1 FROM cart_emp_v3106 WHERE id=?', (eid,)).fetchone():
                raise HTTPException(404, 'Empresa não encontrada')
            db.execute('UPDATE cart_emp_v3106 SET doc=?,cod=?,responsavel=?,grupo=?,nome=?,mf=?,situacao=?,regime=?,obs=?,ativa=?,so=?,em=? WHERE id=?', (*dados, agora, eid))
        else:
            eid = uuid.uuid4().hex[:16]
            db.execute('INSERT INTO cart_emp_v3106 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', (eid, *dados, agora))
        db.execute('INSERT INTO cart_trilha_v3106 VALUES (?,?,?,?,?,?,?,?)', (agora, quem, eid, '', '', 'empresa', 'cadastro salvo', nome))
    return {'ok': True, 'id': eid}


@router.post('/responsavel')
async def rota_responsavel(req: Request):
    """{ids: [...], responsavel} — redistribui várias empresas de uma vez."""
    quem = _ctx(req, True)
    o = await req.json()
    ids, resp = o.get('ids') or [], _up(o.get('responsavel'))[:40]
    if not ids or not resp:
        raise HTTPException(422, 'Escolha as empresas e o responsável')
    agora = _agora()
    with _db() as db:
        _schema(db)
        for i in ids[:2000]:
            db.execute('UPDATE cart_emp_v3106 SET responsavel=?,em=? WHERE id=?', (resp, agora, str(i)))
        db.execute('INSERT INTO cart_trilha_v3106 VALUES (?,?,?,?,?,?,?,?)', (agora, quem, '', '', '', 'responsável', resp, f'{len(ids)} empresas'))
    return {'ok': True}


@router.post('/config')
async def rota_config(req: Request):
    """Rotinas, situações, equipe e substituições. {padrao: true} volta ao modelo da planilha."""
    quem = _ctx(req, True)
    o = await req.json()
    with _db() as db:
        _schema(db)
        if o.get('padrao'):
            db.execute("DELETE FROM cart_cfg_v3106 WHERE id='cfg'")
            return config(db)
        obs, vistos = [], set()
        for ob in (o.get('obrigacoes') or [])[:30]:
            k = re.sub(r'[^a-z0-9_]', '', str(ob.get('k') or '').lower())[:30] or uuid.uuid4().hex[:8]
            if k in vistos:
                raise HTTPException(422, f'Rotina repetida: {k}')
            vistos.add(k)
            nome = re.sub(r'\s+', ' ', str(ob.get('nome') or '')).strip()[:60]
            if not nome:
                raise HTTPException(422, 'Toda rotina precisa de nome')
            per = 'trimestral' if ob.get('per') == 'trimestral' else ('anual' if ob.get('per') == 'anual' else 'mensal')
            meses = sorted({int(m) for m in (ob.get('meses') or []) if str(m).isdigit() and 1 <= int(m) <= 12}) or \
                ([1, 4, 7, 10] if per == 'trimestral' else ([12] if per == 'anual' else list(range(1, 13))))
            st = []
            for s in (ob.get('status') or [])[:12]:
                v = _up(s.get('v'))[:40]
                if v and v != 'NÃO SE APLICA' and v not in {x['v'] for x in st}:
                    st.append({'v': v, 't': s.get('t') if s.get('t') in TONS else 'pend'})
            if not st:
                raise HTTPException(422, f'A rotina "{nome}" precisa de ao menos uma situação')
            prazo = ob.get('prazo')
            prazo = int(prazo) if str(prazo or '').isdigit() and 1 <= int(prazo) <= 31 else None
            au = ob.get('auto') or {}
            auto = {'fonte': au.get('fonte') if au.get('fonte') in ('banco', 'fechamento') else '',
                    'modo': 'sugestao' if au.get('modo') == 'sugestao' else 'automatico',
                    'criterios': [c for c in (au.get('criterios') or []) if c in CRITERIOS]}
            if auto['fonte'] == 'fechamento' and not auto['criterios']:
                raise HTTPException(422, f'Escolha ao menos um critério de fechado automático em "{nome}"')
            obs.append({'k': k, 'nome': nome, 'per': per, 'meses': meses, 'mf': 'matriz' if ob.get('mf') == 'matriz' else 'todas',
                        'regimes': [_up(r)[:40] for r in (ob.get('regimes') or []) if _up(r)][:10], 'prazo': prazo,
                        **({'auto': auto} if auto['fonte'] else {}), **({'rf': True} if ob.get('rf') else {}), 'status': st})
        if not obs:
            raise HTTPException(422, 'Mantenha ao menos uma rotina')
        equipe = []
        for p in (o.get('equipe') or [])[:30]:
            n = _up(p.get('nome'))[:40]
            if n and n not in {x['nome'] for x in equipe}:
                equipe.append({'nome': n, 'papel': str(p.get('papel') or '').strip()[:30]})
        sub = {_up(k)[:40]: _up(v)[:40] for k, v in (o.get('substituir') or {}).items() if _up(k) and _up(v)}
        ini = str(o.get('inicio') or '')
        dados = {'obrigacoes': obs, 'equipe': equipe, 'substituir': sub, 'inicio': ini if COMP.match(ini) else _mes_anterior()}
        db.execute("INSERT OR REPLACE INTO cart_cfg_v3106 VALUES ('cfg',?,?)", (json.dumps(dados, ensure_ascii=False), _agora()))
        db.execute('INSERT INTO cart_trilha_v3106 VALUES (?,?,?,?,?,?,?,?)', (_agora(), quem, '', '', '', 'configuração', 'salva', ''))
    return dados


@router.get('/trilha')
def rota_trilha(req: Request, emp: str = '', limite: int = 200):
    _ctx(req)
    with _db() as db:
        _schema(db)
        q, a = 'SELECT em,por,emp,obrig,comp,de,para,obs FROM cart_trilha_v3106', []
        if emp:
            q += ' WHERE emp=?'; a.append(emp)
        rows = db.execute(q + ' ORDER BY em DESC LIMIT ?', (*a, max(1, min(limite, 2000)))).fetchall()
    return {'trilha': [dict(zip(('em', 'por', 'emp', 'obrig', 'comp', 'de', 'para', 'obs'), r)) for r in rows]}


def ler_planilha(raw: bytes, cfg: dict):
    """A planilha "CONTROLE DE CARTEIRA": aba GERAL (cadastro) + uma aba por rotina com os meses nas colunas."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    sub = cfg.get('substituir') or {}
    def cab(ws):
        for i, row in enumerate(ws.iter_rows(min_row=1, max_row=6, values_only=True), 1):
            if row and any(_up(c) == 'CNPJ / CPF' for c in row):
                return i, [c for c in row]
        return None, None
    nomes = {_up(n): n for n in wb.sheetnames}
    if 'GERAL' not in nomes:
        raise ValueError('A planilha precisa da aba GERAL (CNPJ / CPF, COD, EQUIPE, RESPONSÁVEL, GRUPO, EMPRESAS…)')
    ws = wb[nomes['GERAL']]
    lin, h = cab(ws)
    if not lin:
        raise ValueError('Aba GERAL sem a linha de títulos "CNPJ / CPF"')
    ix = {_up(c): i for i, c in enumerate(h) if c}
    pega = lambda r, k: r[ix[k]] if k in ix and ix[k] < len(r) else None
    emps = []
    for r in ws.iter_rows(min_row=lin + 1, values_only=True):
        doc, nome = _doc(pega(r, 'CNPJ / CPF')), re.sub(r'\s+', ' ', str(pega(r, 'EMPRESAS') or '')).strip()
        if not (doc or nome):
            continue
        resp = _up(pega(r, 'RESPONSÁVEL'))
        situ, obs = _up(pega(r, 'MOVIMENTO FISCAL 2026')), str(pega(r, 'OBSERVAÇÕES') or '').strip()
        cod = pega(r, 'COD')
        emps.append({'doc': doc, 'cod': str(int(cod)) if isinstance(cod, (int, float)) else str(cod or '').strip(), 'responsavel': sub.get(resp, resp),
                     'grupo': _up(pega(r, 'GRUPO')), 'nome': nome, 'mf': 'Filial' if _up(pega(r, 'MATRIZ/FILIAL')) == 'FILIAL' else 'Matriz',
                     'situacao': situ, 'regime': _up(pega(r, 'REGIME TRIBUTARIO')), 'obs': obs,
                     'ativa': not any(f in situ or f in _up(obs) for f in FORA)})
    status = []
    validos = {ob['k']: {s['v'] for s in ob['status']} | {'NÃO SE APLICA'} for ob in cfg['obrigacoes']}
    for aba, k in ABAS.items():
        if aba not in nomes or k not in validos:
            continue
        ws = wb[nomes[aba]]
        lin, h = cab(ws)
        if not lin:
            continue
        meses = {i: c.strftime('%Y-%m') for i, c in enumerate(h) if isinstance(c, (datetime, date))}
        idoc, inome = [i for i, c in enumerate(h) if _up(c) == 'CNPJ / CPF'][0], [i for i, c in enumerate(h) if _up(c) == 'EMPRESAS']
        for r in ws.iter_rows(min_row=lin + 1, values_only=True):
            doc = _doc(r[idoc] if idoc < len(r) else '')
            nome = re.sub(r'\s+', ' ', str(r[inome[0]] if inome and inome[0] < len(r) else '')).strip()
            for i, comp in meses.items():
                v = _up(r[i]) if i < len(r) else ''
                if v in validos[k]:
                    status.append({'doc': doc, 'nome': nome, 'obrig': k, 'comp': comp, 'status': v})
    return emps, status


@router.post('/importar')
async def rota_importar(req: Request, file: UploadFile = File(...)):
    """Importa a planilha. Empresa já cadastrada (mesmo CNPJ/CPF + mesmo nome) é atualizada, não duplicada; as
    situações da planilha só preenchem células vazias (nada que a equipe marcou aqui é sobrescrito)."""
    quem = _ctx(req, True)
    raw = await file.read()
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(413, 'Planilha grande demais')
    with _db() as db:
        cfg = config(db)
        try:
            emps, sts = ler_planilha(raw, cfg)
        except ValueError as e:
            raise HTTPException(422, str(e))
        except Exception:
            raise HTTPException(422, 'Não consegui ler a planilha (.xlsx)')
        agora = _agora()
        atual = {(e['doc'], _up(e['nome'])): e['id'] for e in _emps(db)}
        novas = alteradas = 0
        for e in emps:
            chave = (e['doc'], _up(e['nome']))
            dados = (e['doc'], e['cod'], e['responsavel'], e['grupo'], e['nome'], e['mf'], e['situacao'], e['regime'], e['obs'], int(e['ativa']), '')
            if chave in atual:
                db.execute('UPDATE cart_emp_v3106 SET doc=?,cod=?,responsavel=?,grupo=?,nome=?,mf=?,situacao=?,regime=?,obs=?,ativa=?,so=COALESCE(so,?),em=? WHERE id=?',
                           (*dados, agora, atual[chave])); alteradas += 1
            else:
                eid = uuid.uuid4().hex[:16]; atual[chave] = eid
                db.execute('INSERT INTO cart_emp_v3106 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', (eid, *dados, agora)); novas += 1
        por_doc = {}
        for (d, n), i in atual.items():
            por_doc.setdefault(d, []).append((n, i))
        ns = 0
        for s in sts:
            cands = por_doc.get(s['doc']) or []
            eid = next((i for n, i in cands if n == _up(s['nome'])), cands[0][1] if len(cands) == 1 else None)
            if not eid or db.execute('SELECT 1 FROM cart_st_v3106 WHERE emp=? AND obrig=? AND comp=?', (eid, s['obrig'], s['comp'])).fetchone():
                continue
            db.execute('INSERT INTO cart_st_v3106 VALUES (?,?,?,?,?,?,?)', (eid, s['obrig'], s['comp'], s['status'], '', quem + ' (planilha)', agora)); ns += 1
        db.execute('INSERT INTO cart_trilha_v3106 VALUES (?,?,?,?,?,?,?,?)', (agora, quem, '', '', '', 'planilha', file.filename or '', f'{novas} novas, {alteradas} atualizadas, {ns} situações'))
    return {'ok': True, 'novas': novas, 'atualizadas': alteradas, 'situacoes': ns, 'empresas': len(emps)}


# ------------------------------------------------------------------ receita financeira (aplicações: rendimento e IRRF)

def _periodo(ob, comp):
    """Meses que a célula cobre: trimestral = o trimestre que começa no mês da célula; senão só o mês."""
    y, m = int(comp[:4]), int(comp[5:])
    n = 3 if ob and ob.get('per') == 'trimestral' else 1
    return [f'{y}-{mm:02d}' for mm in range(m, min(12, m + n - 1) + 1)]


def _linhas_rf(db, emp, comps):
    out = {}
    for comp, linhas, por, em, env, envp in db.execute('SELECT comp,linhas,por,em,enviado_em,enviado_por FROM cart_rf_v3106 WHERE emp=? AND comp IN (%s)'
                                                      % ','.join('?' * len(comps)), (emp, *comps)):
        out[comp] = {'linhas': json.loads(linhas or '[]'), 'por': por, 'em': em, 'enviado_em': env, 'enviado_por': envp}
    return out


@router.get('/rf')
def rota_rf(req: Request, emp: str, obrig: str, comp: str):
    _ctx(req)
    if not COMP.match(comp):
        raise HTTPException(422, 'Competência inválida')
    with _db() as db:
        cfg = config(db)
        e = next((x for x in _emps(db) if x['id'] == emp), None)
        if not e:
            raise HTTPException(404, 'Empresa não encontrada')
        ob = next((o for o in cfg['obrigacoes'] if o['k'] == obrig), None)
        meses = _periodo(ob, comp)
        dados = _linhas_rf(db, emp, meses)
        # aplicações já usadas antes (para "copiar do mês anterior" / sugerir nomes)
        ant = db.execute('SELECT linhas FROM cart_rf_v3106 WHERE emp=? AND comp<? ORDER BY comp DESC LIMIT 1', (emp, meses[0])).fetchone()
        modelo = [{'banco': l.get('banco', ''), 'aplicacao': l.get('aplicacao', '')} for l in json.loads(ant[0])] if ant else []
    return {'empresa': e, 'obrig': obrig, 'meses': meses, 'dados': dados, 'modelo': modelo}


@router.post('/rf')
async def rota_rf_salvar(req: Request):
    """{emp, comp, linhas: [{banco, aplicacao, rendimento, irrf, obs}]} — um mês."""
    quem = _ctx(req, True)
    o = await req.json()
    emp, comp = str(o.get('emp') or ''), str(o.get('comp') or '')
    if not COMP.match(comp):
        raise HTTPException(422, 'Competência inválida')
    linhas = []
    for l in (o.get('linhas') or [])[:200]:
        banco, apl = re.sub(r'\s+', ' ', str(l.get('banco') or '')).strip()[:80], re.sub(r'\s+', ' ', str(l.get('aplicacao') or '')).strip()[:120]
        rend, irrf = _dec(l.get('rendimento')), _dec(l.get('irrf'))
        if not (banco or apl or rend or irrf):
            continue
        if rend < 0 or irrf < 0:
            raise HTTPException(422, 'Rendimento e IRRF não podem ser negativos')
        if irrf > rend and rend:
            raise HTTPException(422, f'IRRF maior que o rendimento em "{apl or banco}"')
        cnpj = re.sub(r'\D', '', str(l.get('cnpj') or ''))     # v3.0.107: CNPJ da fonte pagadora (opcional, mas se vier tem de ser válido)
        if cnpj and not cnpj_valido(cnpj):
            raise HTTPException(422, f'CNPJ da fonte pagadora inválido em "{apl or banco}"')
        linhas.append({'banco': banco, 'cnpj': cnpj, 'aplicacao': apl, 'rendimento': str(rend), 'irrf': str(irrf), 'obs': str(l.get('obs') or '').strip()[:200]})
    agora = _agora()
    with _db() as db:
        _schema(db)
        if not db.execute('SELECT 1 FROM cart_emp_v3106 WHERE id=?', (emp,)).fetchone():
            raise HTTPException(404, 'Empresa não encontrada')
        if linhas:
            db.execute('INSERT INTO cart_rf_v3106 (emp,comp,linhas,por,em) VALUES (?,?,?,?,?) ON CONFLICT(emp,comp) DO UPDATE SET linhas=excluded.linhas,por=excluded.por,em=excluded.em',
                       (emp, comp, json.dumps(linhas, ensure_ascii=False), quem, agora))
        else:
            db.execute('DELETE FROM cart_rf_v3106 WHERE emp=? AND comp=?', (emp, comp))
        db.execute('INSERT INTO cart_trilha_v3106 VALUES (?,?,?,?,?,?,?,?)', (agora, quem, emp, 'rf', comp, '', 'receita financeira', f'{len(linhas)} aplicações'))
    return {'ok': True, 'linhas': linhas}


def cnpj_valido(d: str) -> bool:
    d = re.sub(r'\D', '', d or '')
    if len(d) != 14 or d == d[0] * 14:
        return False
    for n in (12, 13):
        pesos = list(range(n - 7, 1, -1)) + list(range(9, 1, -1))
        r = sum(int(a) * b for a, b in zip(d[:n], pesos)) % 11
        if int(d[n]) != (0 if r < 2 else 11 - r):
            return False
    return True


def _rf_tabela(db, emp, meses):
    dados = _linhas_rf(db, emp, meses)
    out = []
    for m in meses:
        for l in (dados.get(m) or {}).get('linhas') or []:
            r, i = _dec(l['rendimento']), _dec(l['irrf'])
            out.append([m, l['banco'], l['aplicacao'], r, i, r - i, l.get('obs', ''), l.get('cnpj', '')])
    return out


@router.get('/rf/exportar')
def rota_rf_exportar(req: Request, emp: str, obrig: str, comp: str, formato: str = 'xlsx'):
    """Excel (para o fiscal) ou página para imprimir/salvar em PDF, com todas as aplicações do período."""
    from fastapi.responses import Response, HTMLResponse
    quem = _ctx(req)
    quando = _agora_local()
    if not COMP.match(comp):
        raise HTTPException(422, 'Competência inválida')
    with _db() as db:
        cfg = config(db)
        e = next((x for x in _emps(db) if x['id'] == emp), None)
        if not e:
            raise HTTPException(404, 'Empresa não encontrada')
        ob = next((o for o in cfg['obrigacoes'] if o['k'] == obrig), None)
        meses = _periodo(ob, comp)
        tab = _rf_tabela(db, emp, meses)
    MES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
    nm = lambda c: f'{MES[int(c[5:]) - 1]}/{c[:4]}'
    per = nm(meses[0]) + (f' a {nm(meses[-1])}' if len(meses) > 1 else '')
    tr, ti = sum((r[3] for r in tab), _dec(0)), sum((r[4] for r in tab), _dec(0))
    doc = e['doc']
    docf = re.sub(r'^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$', r'\1.\2.\3/\4-\5', doc) if len(doc) == 14 else doc
    base = re.sub(r'[^A-Za-z0-9]+', '_', e['nome'])[:40] + '_receita_financeira_' + meses[0]
    if formato == 'xlsx':
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        Fx = lambda **k: Font(name=FONTE_XL, size=k.pop('size', 10), color=k.pop('color', COR['ink']), **k)
        fina = Side(style='thin', color=COR['line']); bd = Border(left=fina, right=fina, top=fina, bottom=fina)
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Receita financeira'; ws.sheet_view.showGridLines = False
        for rr in (1, 2, 3):
            for cc in range(1, 9):
                ws.cell(rr, cc).fill = PatternFill('solid', fgColor=COR['brand'])
            ws.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=8)
        ws['A1'] = 'SALDOVERA'; ws['A1'].font = Fx(size=9, bold=True, color=COR['accent'])
        ws['A2'] = 'Receita financeira de aplicações'; ws['A2'].font = Font(name='Georgia', size=16, bold=True, color='FFFFFF'); ws.row_dimensions[2].height = 26
        ws['A3'] = f'{e["nome"]} · para o setor fiscal (apuração)'; ws['A3'].font = Fx(color='DCEBEE')
        info = [('Empresa', f'{e["nome"]} · CNPJ/CPF {docf} · código contábil {e["cod"]} · {e["regime"].title()}'), ('Período', per),
                ('Exportado por', quem), ('Exportado em', quando.strftime('%d/%m/%Y às %H:%M'))]
        for i, (k, v) in enumerate(info):
            ws.cell(5 + i, 1, k).font = Fx(size=9, bold=True, color=COR['muted']); ws.cell(5 + i, 2, v).font = Fx(bold=i in (1, 2))
            ws.merge_cells(start_row=5 + i, start_column=2, end_row=5 + i, end_column=8)
        H = 10
        for j, n in enumerate(['Mês', 'Banco', 'CNPJ fonte pagadora', 'Aplicação', 'Rendimento bruto', 'IRRF retido', 'Rendimento líquido', 'Observação'], 1):
            c = ws.cell(H, j, n); c.font = Fx(bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor=COR['brand']); c.border = bd
            c.alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[H].height = 24
        rr = H + 1
        for i, r in enumerate(tab):
            for j, v in enumerate([nm(r[0]), r[1], _fmt_doc(r[7]), r[2], float(r[3]), float(r[4]), float(r[5]), r[6]], 1):
                c = ws.cell(rr, j, v); c.font = Fx(); c.border = bd
                if i % 2:
                    c.fill = PatternFill('solid', fgColor=COR['bg'])
                if 5 <= j <= 7:
                    c.number_format = '#,##0.00'
                if j == 3:
                    c.alignment = Alignment(horizontal='center')
            rr += 1
        if not tab:
            ws.cell(rr, 1, 'Nenhuma aplicação informada no período.').font = Fx(color=COR['muted']); rr += 1
        for j, v in enumerate(['Total', '', '', '', float(tr), float(ti), float(tr - ti), ''], 1):
            c = ws.cell(rr, j, v); c.font = Fx(bold=True, color=COR['brand']); c.fill = PatternFill('solid', fgColor=COR['brand_soft']); c.border = bd
            if 5 <= j <= 7:
                c.number_format = '#,##0.00'
        ws.freeze_panes = f'A{H + 1}'
        for col, w in zip('ABCDEFGH', (12, 22, 21, 34, 17, 15, 18, 28)):
            ws.column_dimensions[col].width = w
        ws.oddFooter.left.text = f'Saldovera · exportado por {quem} em {quando.strftime("%d/%m/%Y %H:%M")}'
        ws.page_setup.orientation = 'landscape'; ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.page_setup.fitToHeight = 0
        bio = io.BytesIO(); wb.save(bio)
        return Response(bio.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        headers={'Content-Disposition': f'attachment; filename="{base}.xlsx"'})
    br = lambda v: f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    from html import escape as h
    linhas = ''.join(f'<tr><td>{nm(r[0])}</td><td>{h(r[1])}</td><td class=c>{_fmt_doc(r[7]) or '—'}</td><td>{h(r[2])}</td><td class=v>{br(r[3])}</td><td class=v>{br(r[4])}</td><td class=v>{br(r[5])}</td><td>{h(r[6])}</td></tr>' for r in tab)
    html = f"""<!doctype html><html lang=pt-BR><head><meta charset=utf-8><title>{h(base)}</title><style>
      body{{font:13px/1.45 system-ui,-apple-system,'Segoe UI',sans-serif;color:#12242B;margin:32px}} h1{{font-size:18px;margin:0 0 4px}} p{{margin:0 0 16px;color:#4a5b61}}
      table{{width:100%;border-collapse:collapse}} th,td{{padding:7px 9px;border-bottom:1px solid #dcd6ca;text-align:left}} th{{background:#0F4C5C;color:#fff;font-weight:600}}
      .v{{text-align:right;font-variant-numeric:tabular-nums}} .c{{text-align:center;white-space:nowrap;font-variant-numeric:tabular-nums}} tfoot td{{font-weight:700;border-top:2px solid #0F4C5C}} footer{{margin-top:20px;font-size:11px;color:#6b7b80}}
      @media print{{body{{margin:12mm}} button{{display:none}}}}</style></head><body>
      <button onclick="print()" style="float:right">Imprimir / salvar em PDF</button>
      <h1>Receita financeira de aplicações</h1><p class=quem>Exportado por <b>{h(quem)}</b> em {quando.strftime('%d/%m/%Y às %H:%M')}</p><p><b>{h(e['nome'])}</b> · CNPJ/CPF {docf} · código contábil {h(e['cod'])} · {h(e['regime'].title())} · período {per}</p>
      <table><thead><tr><th>Mês</th><th>Banco</th><th class=c>CNPJ fonte pagadora</th><th>Aplicação</th><th class=v>Rendimento bruto</th><th class=v>IRRF retido</th><th class=v>Rendimento líquido</th><th>Observação</th></tr></thead>
      <tbody>{linhas or '<tr><td colspan=8>Nenhuma aplicação informada no período.</td></tr>'}</tbody>
      <tfoot><tr><td colspan=4>Total</td><td class=v>{br(tr)}</td><td class=v>{br(ti)}</td><td class=v>{br(tr - ti)}</td><td></td></tr></tfoot></table>
      <footer>Exportado por <b>{h(quem)}</b> no Saldovera em {quando.strftime('%d/%m/%Y às %H:%M')} para o setor fiscal (apuração).</footer>
      <script>setTimeout(()=>print(),400)</script></body></html>"""
    return HTMLResponse(html)


@router.post('/rf/enviado')
async def rota_rf_enviado(req: Request):
    """{emp, obrig, comp} — marca a receita financeira do período como entregue ao fiscal (situação ENTREGUE)."""
    quem = _ctx(req, True)
    o = await req.json()
    emp, obrig, comp = str(o.get('emp') or ''), str(o.get('obrig') or ''), str(o.get('comp') or '')
    if not COMP.match(comp):
        raise HTTPException(422, 'Competência inválida')
    agora = _agora()
    with _db() as db:
        cfg = config(db)
        ob = next((x for x in cfg['obrigacoes'] if x['k'] == obrig), None)
        if not ob:
            raise HTTPException(404, 'Rotina não encontrada')
        meses = _periodo(ob, comp)
        if not _rf_tabela(db, emp, meses):
            raise HTTPException(422, 'Informe as aplicações do período antes de marcar como entregue')
        for m in meses:
            db.execute('UPDATE cart_rf_v3106 SET enviado_em=?,enviado_por=? WHERE emp=? AND comp=?', (agora, quem, emp, m))
        v = next((s['v'] for s in ob['status'] if s['t'] == 'ok'), 'ENTREGUE')
        ant = db.execute('SELECT status FROM cart_st_v3106 WHERE emp=? AND obrig=? AND comp=?', (emp, obrig, comp)).fetchone()
        db.execute('INSERT OR REPLACE INTO cart_st_v3106 VALUES (?,?,?,?,?,?,?)', (emp, obrig, comp, v, 'enviada ao fiscal', quem, agora))
        db.execute('INSERT INTO cart_trilha_v3106 VALUES (?,?,?,?,?,?,?,?)', (agora, quem, emp, obrig, comp, ant[0] if ant else '', v, 'receita financeira enviada ao fiscal'))
    return {'ok': True, 'status': v}


# ---------------------------------------------------------------- v3.0.107: exportar a carteira em Excel
COR = {'brand': '0F4C5C', 'brand_soft': 'E4EFF1', 'ink': '12242B', 'muted': '5D6C72', 'line': 'E5E1D8', 'bg': 'F7F5F0', 'accent': 'F2A541'}
TOM_XL = {'ok': ('E5F4EC', '1C7B51', 'Concluído'), 'and': ('E9F1FA', '2F6FB0', 'Em andamento'), 'pend': ('FDF3E1', '9A6211', 'Pendente'),
          'cli': ('F0EDFA', '5D4BB8', 'Aguardando cliente'), 'erro': ('FBEAE6', 'B03A26', 'Erro / problema'), 'na': ('EFECE5', '5D6C72', 'Não se aplica')}
FONTE_XL = 'Segoe UI'
MES_TXT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']


def _agora_local():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo('America/Sao_Paulo'))
    except Exception:
        return datetime.now()


def _fmt_doc(d):
    d = d or ''
    if len(d) == 14:
        return f'{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}'
    if len(d) == 11:
        return f'{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}'
    return d


def _cap(s):
    return ' '.join(w[:1].upper() + w[1:].lower() if w not in ('LTDA', 'ME', 'EPP', 'S/A', 'SA', 'EIRELI') else w for w in str(s or '').split(' '))


def _situacoes(cfg, emps, st, auto, ano, inicio):
    """{(emp, obrig, comp): (valor, tom, automatico, atrasada, obs, por)} — a mesma regra da tela (manual vence o automático)."""
    hoje = date.today()
    hm = hoje.strftime('%Y-%m')
    out = {}
    for e in emps:
        for ob in cfg['obrigacoes']:
            if not aplica(ob, e):
                continue
            toms = {s['v']: s['t'] for s in ob['status']}
            for m in ob['meses']:
                c = f'{ano}-{m:02d}'
                x = ((st.get(e['id']) or {}).get(ob['k']) or {}).get(c)
                au = ((auto.get(e['id']) or {}).get(ob['k']) or {}).get(c)
                usa = not x and au and au.get('modo') == 'automatico'
                v = x[0] if x else (au['v'] if usa else '')
                t = ('na' if v == 'NÃO SE APLICA' else toms.get(v, 'pend')) if v else ''
                if ob.get('prazo'):
                    y2, m2 = (ano + 1, 1) if m == 12 else (ano, m + 1)
                    import calendar
                    pz = date(y2, m2, min(int(ob['prazo']), calendar.monthrange(y2, m2)[1]))
                    vencida = pz < hoje
                else:
                    vencida = c < hm
                atr = c >= inicio and t not in ('ok', 'na') and vencida and c <= hm
                out[(e['id'], ob['k'], c)] = (v, t, bool(usa), atr, (x[1] if x else ''), (x[2] if x else ('Saldovera' if usa else '')))
    return out


def planilha_carteira(cfg, emps, sits, vin, ano, quem, quando, filtros):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.comments import Comment
    F = lambda **k: Font(name=FONTE_XL, size=k.pop('size', 10), color=k.pop('color', COR['ink']), **k)
    fill = lambda c: PatternFill('solid', fgColor=c)
    fina = Side(style='thin', color=COR['line'])
    borda = Border(left=fina, right=fina, top=fina, bottom=fina)
    hm = date.today().strftime('%Y-%m')
    wb = openpyxl.Workbook()

    def cabecalho(ws, titulo, ncols):
        ncols = max(ncols, 6)
        ult = get_column_letter(ncols)
        ws.sheet_view.showGridLines = False
        for r in (1, 2, 3):
            for col in range(1, ncols + 1):
                ws.cell(r, col).fill = fill(COR['brand'])
        ws.merge_cells(f'A1:{ult}1'); ws.merge_cells(f'A2:{ult}2'); ws.merge_cells(f'A3:{ult}3')
        ws['A1'] = 'SALDOVERA'; ws['A1'].font = F(size=9, bold=True, color=COR['accent'])
        ws['A2'] = titulo; ws['A2'].font = Font(name='Georgia', size=16, bold=True, color='FFFFFF')
        ws['A3'] = f'Carteira da equipe · ano {ano}'; ws['A3'].font = F(size=10, color='DCEBEE')
        ws.row_dimensions[2].height = 26
        info = [('Exportado por', quem), ('Exportado em', quando.strftime('%d/%m/%Y às %H:%M')), ('Filtros', filtros or 'nenhum (carteira completa)')]
        for i, (k, v) in enumerate(info):
            r = 5 + i
            ws.cell(r, 1, k).font = F(size=9, bold=True, color=COR['muted'])
            ws.cell(r, 2, v).font = F(size=10, bold=(i < 2))
            ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=ncols)
        return 9                                              # primeira linha livre

    def titulos(ws, r, nomes, larg=None):
        for i, n in enumerate(nomes, 1):
            c = ws.cell(r, i, n)
            c.font = F(bold=True, color='FFFFFF'); c.fill = fill(COR['brand']); c.border = borda
            c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.row_dimensions[r].height = 30
        for i, w in enumerate(larg or [], 1):
            ws.column_dimensions[get_column_letter(i)].width = w

    def corpo(c, zebra=False, num=None, centro=False):
        c.font = F(); c.border = borda
        if zebra:
            c.fill = fill(COR['bg'])
        if num:
            c.number_format = num
        c.alignment = Alignment(horizontal='center' if centro else None, vertical='center')

    feito = lambda t: t in ('ok', 'na')
    obs = cfg['obrigacoes']
    por_cel = {}
    for k, v in sits.items():
        por_cel.setdefault((k[1], k[2]), []).append(v)
    emp_id = {e['id']: e for e in emps if e['ativa']}
    # ---------------- Resumo
    ws = wb.active; ws.title = 'Resumo'
    r = cabecalho(ws, 'Resumo da carteira', 14)
    ativas = [e for e in emps if e['ativa']]
    ws.cell(r, 1, 'Empresas no arquivo').font = F(size=9, bold=True, color=COR['muted']); ws.cell(r, 2, len(emps)).font = F(bold=True)
    ws.cell(r + 1, 1, 'Ativas na carteira').font = F(size=9, bold=True, color=COR['muted']); ws.cell(r + 1, 2, len(ativas)).font = F(bold=True)
    ws.cell(r + 2, 1, 'Ligadas ao Saldovera').font = F(size=9, bold=True, color=COR['muted']); ws.cell(r + 2, 2, sum(1 for e in emps if e['id'] in vin)).font = F(bold=True)
    r += 4
    ws.cell(r, 1, '% concluído por rotina e mês').font = F(size=12, bold=True, color=COR['brand']); r += 1
    titulos(ws, r, ['Rotina', *MES_TXT, 'Atrasadas'], [30] + [11] * 12 + [12]); r += 1
    for i, ob in enumerate(obs):
        ws.cell(r, 1, ob['nome']); corpo(ws.cell(r, 1), i % 2)
        atr = 0
        for m in range(1, 13):
            c = ws.cell(r, m + 1)
            comp = f'{ano}-{m:02d}'
            vals = por_cel.get((ob['k'], comp), [])
            atr += sum(1 for v in vals if v[3])
            if m not in ob['meses'] or not vals:
                c.value = '—' if m in ob['meses'] else ''
                corpo(c, i % 2, centro=True); c.font = F(color=COR['muted'])
                continue
            p = sum(1 for v in vals if feito(v[1])) / len(vals)
            c.value = p; corpo(c, False, '0%', True)
            if (cfg.get('inicio') or '0000-00') <= comp <= hm:
                c.fill = fill(TOM_XL['ok'][0] if p >= .9 else TOM_XL['pend'][0] if p >= .5 else TOM_XL['erro'][0])
                c.font = F(bold=True, color=TOM_XL['ok'][1] if p >= .9 else TOM_XL['pend'][1] if p >= .5 else TOM_XL['erro'][1])
        c = ws.cell(r, 14, atr); corpo(c, i % 2, '#,##0', True)
        if atr:
            c.font = F(bold=True, color=TOM_XL['erro'][1])
        r += 1
    r += 1
    ini = cfg.get('inicio') or ''
    ws.cell(r, 1, 'Por responsável' + (f' (desde {MES_TXT[int(ini[5:]) - 1]}/{ini[:4]}, início do controle)' if COMP.match(ini) else '')).font = F(size=12, bold=True, color=COR['brand']); r += 1
    titulos(ws, r, ['Responsável', 'Empresas', 'Rotinas', 'Concluídas', '% feito', 'Atrasadas', 'Com erro']); r += 1
    pessoas = {}
    for e in ativas:
        p = pessoas.setdefault(e['responsavel'] or '(sem responsável)', [set(), 0, 0, 0, 0])
        p[0].add(e['id'])
    for (eid, k, c), v in sits.items():
        e = emp_id.get(eid)
        if not e or c > hm or c < (cfg.get('inicio') or '0000-00'):
            continue
        p = pessoas.setdefault(e['responsavel'] or '(sem responsável)', [set(), 0, 0, 0, 0])
        p[1] += 1; p[2] += feito(v[1]); p[3] += v[3]; p[4] += v[1] == 'erro'
    for i, (n, p) in enumerate(sorted(pessoas.items())):
        vals = [_cap(n), len(p[0]), p[1], p[2], (p[2] / p[1]) if p[1] else 0, p[3], p[4]]
        for j, v in enumerate(vals, 1):
            c = ws.cell(r, j, v); corpo(c, i % 2, '0%' if j == 5 else ('#,##0' if j > 1 else None), j > 1)
        if p[3]:
            ws.cell(r, 6).font = F(bold=True, color=TOM_XL['erro'][1])
        r += 1
    r += 1
    ws.cell(r, 1, 'Legenda das cores').font = F(size=12, bold=True, color=COR['brand']); r += 1
    for t, (bg, fg, nome) in TOM_XL.items():
        c = ws.cell(r, 1, nome); c.fill = fill(bg); c.font = F(bold=True, color=fg); c.border = borda; r += 1
    ws.cell(r, 1, 'Texto em vermelho e negrito = passou do prazo sem concluir · itálico = marcado automaticamente pelo Saldovera · célula com comentário = tem observação.').font = F(size=9, color=COR['muted'])
    ws.freeze_panes = 'A10'

    # ---------------- Empresas
    ws = wb.create_sheet('Empresas')
    cols = ['Grupo', 'Empresa', 'CNPJ / CPF', 'Cód. Domínio', 'Matriz / Filial', 'Responsável', 'Regime', 'Movimento', 'Na carteira', 'Saldovera', 'Observação']
    r = cabecalho(ws, 'Empresas da carteira', len(cols))
    titulos(ws, r, cols, [22, 42, 20, 12, 13, 16, 18, 16, 12, 16, 36]); h = r; r += 1
    for i, e in enumerate(emps):
        v = vin.get(e['id'])
        vals = [_cap(e['grupo']), e['nome'], _fmt_doc(e['doc']), e['cod'], _cap(e['mf']), _cap(e['responsavel']), _cap(e['regime']), _cap(e['situacao']),
                'Sim' if e['ativa'] else 'Não', ('Ligada pela matriz' if v.get('pela_matriz') else 'Ligada') if v else ('Falta cadastrar' if len(e['doc']) == 14 else '—'), e['obs'] or '']
        for j, x in enumerate(vals, 1):
            c = ws.cell(r, j, x); corpo(c, i % 2, centro=j in (3, 4, 5, 9))
        if not e['ativa']:
            ws.cell(r, 9).font = F(color=COR['muted'])
        if v:
            ws.cell(r, 10).font = F(color=TOM_XL['ok'][1], bold=True)
        elif len(e['doc']) == 14:
            ws.cell(r, 10).font = F(color=TOM_XL['pend'][1])
        r += 1
    ws.freeze_panes = ws.cell(h + 1, 3)
    ws.auto_filter.ref = f'A{h}:{get_column_letter(len(cols))}{max(r - 1, h)}'

    # ---------------- uma aba por rotina
    for ob in obs:
        es = [e for e in emps if aplica(ob, e)]
        meses = ob['meses']
        cols = ['Grupo', 'Empresa', 'Cód.', 'Responsável', *[MES_TXT[m - 1] for m in meses], '% concluído', 'Atrasadas']
        nome = re.sub(r'[\[\]\*\?/\\:]', '', ob['nome'])[:31]
        ws = wb.create_sheet(nome)
        r = cabecalho(ws, ob['nome'], len(cols))
        info = f"{ob['per'].capitalize()}" + (f" · prazo dia {ob['prazo']} do mês seguinte" if ob.get('prazo') else '') + \
               (f" · só {', '.join(_cap(x) for x in ob['regimes'])}" if ob.get('regimes') else '') + (' · só matriz' if ob.get('mf') == 'matriz' else '') + \
               f" · {len(es)} empresas"
        ws.cell(8, 1, 'Rotina').font = F(size=9, bold=True, color=COR['muted']); ws.cell(8, 2, info).font = F(size=10)
        ws.merge_cells(start_row=8, start_column=2, end_row=8, end_column=len(cols))
        titulos(ws, r + 1, cols, [22, 42, 9, 15, *[12] * len(meses), 12, 11]); h = r + 1; r += 2
        for i, e in enumerate(es):
            base = [_cap(e['grupo']), e['nome'], e['cod'], _cap(e['responsavel'])]
            for j, x in enumerate(base, 1):
                c = ws.cell(r, j, x); corpo(c, i % 2, centro=j == 3)
            tt = ff = aa = 0
            for j, m in enumerate(meses, 5):
                comp = f'{ano}-{m:02d}'
                v, t, au, atr, ob_txt, por = sits.get((e['id'], ob['k'], comp), ('', '', False, False, '', ''))
                c = ws.cell(r, j, v or '')
                c.border = borda; c.alignment = Alignment(horizontal='center', vertical='center')
                if t:
                    bg, fg, _ = TOM_XL[t]; c.fill = fill(bg); c.font = F(size=9, bold=True, color=fg, italic=au)
                else:
                    c.font = F(size=9, color=COR['muted'])
                    if i % 2:
                        c.fill = fill(COR['bg'])
                if atr:
                    c.font = F(size=9, bold=True, color=TOM_XL['erro'][1], italic=au)
                    if not v:
                        c.value = 'ATRASADA'
                nota = ' · '.join(x for x in (ob_txt, f'por {por}' if por else '') if x)
                if ob_txt:
                    c.comment = Comment(nota, 'Saldovera')
                if comp <= hm:
                    tt += 1; ff += feito(t)
                aa += atr
            c = ws.cell(r, 5 + len(meses), (ff / tt) if tt else None); corpo(c, i % 2, '0%', True)
            c = ws.cell(r, 6 + len(meses), aa or None); corpo(c, i % 2, '#,##0', True)
            if aa:
                c.font = F(bold=True, color=TOM_XL['erro'][1])
            r += 1
        if not es:
            ws.cell(r, 1, 'Nenhuma empresa desta rotina no filtro.').font = F(color=COR['muted'])
        ws.freeze_panes = ws.cell(h + 1, 3)
        ws.auto_filter.ref = f'A{h}:{get_column_letter(len(cols))}{max(r - 1, h)}'
    for w in wb.worksheets:
        w.page_setup.orientation = 'landscape'; w.page_setup.fitToWidth = 1; w.page_setup.fitToHeight = 0
        w.sheet_properties.pageSetUpPr.fitToPage = True
        w.print_title_rows = '1:3'
        w.oddFooter.left.text = f'Saldovera · exportado por {quem} em {quando.strftime("%d/%m/%Y %H:%M")}'
        w.oddFooter.right.text = 'Página &P de &N'
    wb.properties.creator = quem
    wb.properties.title = f'Carteira da equipe {ano}'
    bio = io.BytesIO(); wb.save(bio)
    return bio.getvalue()


@router.post('/exportar')
async def rota_exportar(req: Request):
    """{ano, ids?: [empresas visíveis no filtro], filtros?: texto} → Excel da carteira no padrão Saldovera,
    com quem exportou e quando no cabeçalho. Só leitura."""
    from fastapi.responses import Response
    quem = _ctx(req)
    o = await req.json()
    try:
        ano = int(o.get('ano') or ANO)
    except (TypeError, ValueError):
        raise HTTPException(422, 'Ano inválido')
    if not 2020 <= ano <= 2100:
        raise HTTPException(422, 'Ano inválido')
    ids = o.get('ids')
    filtros = re.sub(r'\s+', ' ', str(o.get('filtros') or '')).strip()[:300]
    with _db() as db:
        cfg = config(db)
        emps = _emps(db)
        if isinstance(ids, list):
            q = {str(x) for x in ids}
            emps = [e for e in emps if e['id'] in q]
        st = {}
        for emp, ob, comp, status, obs, por, em in db.execute('SELECT emp,obrig,comp,status,obs,por,em FROM cart_st_v3106 WHERE comp LIKE ?', (f'{ano}-%',)):
            st.setdefault(emp, {}).setdefault(ob, {})[comp] = [status, obs or '', por or '', em]
        auto = automaticos(db, cfg, emps, ano)
        vin = vinculos(db, emps)
    sits = _situacoes(cfg, emps, st, auto, ano, cfg.get('inicio') or '0000-00')
    quando = _agora_local()
    dados = planilha_carteira(cfg, emps, sits, vin, ano, quem, quando, filtros)
    nome = f'Carteira_da_equipe_{ano}_{quando.strftime("%Y%m%d_%H%M")}.xlsx'
    return Response(dados, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nome}"'})
