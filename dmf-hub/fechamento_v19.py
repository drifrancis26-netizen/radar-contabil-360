"""v1.9 — Fechamento do mês: checklist por empresa e competência, conferência do saldo do banco
com o Balancete, painel da carteira (todas as empresas) e busca "onde está esse valor?".

Regras do projeto preservadas:
- só leitura das fontes; nada é lançado, baixado ou aprovado aqui;
- o Balancete é a fonte de saldo: o extrato é conferido CONTRA ele, nunca o contrário;
- o que o Saldovera verifica sozinho aparece como "automático"; o operador pode marcar um
  item como feito ou "não se aplica" (tabela aditiva com quem/quando/observação);
- item divergente só é dado como feito com observação (explicação da diferença).
"""
from __future__ import annotations

from texto_pt import plur
import calendar
import json
import re
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import only, company_record

router = APIRouter(prefix='/api/v16')
Z = Decimal('0')
TOL = Decimal('0.01')
COMP = r'\d{4}-(?:0[1-9]|1[0-2])'
MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']

ITENS = [
    ('extrato', 'Extrato do mês importado', 'auto'),
    ('financeiro', 'Financeiro do mês importado', 'auto'),
    ('notas', 'Notas de entrada e saída do sistema contábil', 'auto'),
    ('conciliacao', 'Movimentos do extrato com decisão', 'auto'),
    ('provisoes', 'Notas do mês (XML) classificadas e exportadas', 'auto'),       # v3.0.162
    ('contas_novas', 'Contas novas enviadas ao sistema contábil antes dos lançamentos', 'auto'),  # v3.0.162
    ('balancete', 'Balancete do mês importado', 'auto'),
    ('plano', 'Balancete sem conta fora do plano do Saldovera', 'auto'),            # v3.0.162
    ('saldo_banco', 'Saldo do banco confere com o Balancete', 'auto'),
    ('transitorias', 'Contas transitórias e de pendências zeradas', 'auto'),        # v3.0.162
    ('razao', 'Razão de clientes e fornecedores revisado', 'auto'),
    ('txt', 'Arquivo importado no sistema contábil', 'manual'),
    ('apuracao', 'Apuração dos impostos conferida', 'manual'),   # v3.0.106: entra no critério de fechado da Carteira da equipe
    ('entrega', 'Demonstrativos conferidos e enviados ao cliente', 'manual'),
]
ROTULO = {k: r for k, r, _ in ITENS}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS fechamento_v19 (
        company_id TEXT NOT NULL, competencia TEXT NOT NULL, item TEXT NOT NULL, status TEXT NOT NULL,
        responsavel TEXT NOT NULL DEFAULT '', nota TEXT NOT NULL DEFAULT '', em TEXT NOT NULL,
        PRIMARY KEY(company_id,competencia,item))''')


def _q(db, sql, args=()):
    try:
        return db.execute(sql, args).fetchall()
    except Exception:            # tabela ainda não criada numa base nova
        return []


def D(v):
    s = str(v if v is not None else '').replace('R$', '').replace('\xa0', '').replace(' ', '').strip()
    if not s:
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _iso(d):
    """'31/08/2026' ou '2026-08-31' -> '2026-08-31'."""
    d = str(d or '')
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', d)
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else d[:10]


def _br(iso):
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}' if len(iso or '') >= 10 else (iso or '')


def _limites(comp):
    a, m = int(comp[:4]), int(comp[5:7])
    return f'{comp}-01', f'{comp}-{calendar.monthrange(a, m)[1]:02d}'


def nome_mes(comp):
    return f'{MESES[int(comp[5:7]) - 1]} de {comp[:4]}'


def _m(v):
    """Valor para ler: 1.234,56 (negativo com sinal)."""
    if v is None:
        return '–'
    q = Decimal(v).quantize(Decimal('0.01'))
    return ('-' if q < 0 else '') + f'{abs(q):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _s(v):
    return None if v is None else str(Decimal(v).quantize(Decimal('0.01')))


# ------------------------------------------------------------------ fontes

def _extratos(db, cid):
    out = []
    for uid, fn, meta, created in _q(db, "SELECT id,filename,metadata_json,imported_at FROM uploads WHERE company_id=? AND kind='bank'", (cid,)):
        m = json.loads(meta or '{}')
        comps = m.get('competences') or sorted({str(m.get(k) or '')[:7] for k in ('start', 'end') if m.get(k)})
        out.append({'id': uid, 'filename': fn, 'meta': m, 'bank_id': m.get('bank_id'), 'start': m.get('start'), 'end': m.get('end'),
                    'competencias': comps, 'created_at': created})
    return out


def _balancetes(db, cid):
    out = []
    for rid, fn, js, at in _q(db, "SELECT id,filename,result_json,created_at FROM analysis_v1 WHERE company_id=? AND kind='balancete' ORDER BY created_at DESC", (cid,)):
        d = json.loads(js); m = d.get('metadata') or {}
        out.append({'id': rid, 'filename': fn, 'start': _iso(m.get('start')), 'end': _iso(m.get('end')), 'rows': d.get('rows') or [], 'saved_at': at})
    return out


def saldo_extrato(meta):
    """(data ISO, saldo) do fim do extrato: LEDGERBAL do OFX ou o último saldo diário do PDF."""
    sf = meta.get('saldo_final') or {}
    if sf.get('data') and D(sf.get('valor')) is not None:
        return _iso(sf['data']), D(sf['valor'])
    bal = [b for b in (meta.get('daily_balances') or []) if b.get('data') and D(b.get('valor')) is not None]
    if bal:
        b = max(bal, key=lambda x: _iso(x['data']))
        return _iso(b['data']), D(b['valor'])
    return None, None


def conferencia_saldo(db, cid, extrato, bals=None, bancos=None):
    """Saldo final do extrato × saldo da conta banco no Balancete que termina no mesmo mês."""
    bancos = bancos if bancos is not None else {r[0]: (r[1], r[2], r[3]) for r in _q(db, 'SELECT id,dominio_code,name,account_number FROM bank_accounts WHERE company_id=?', (cid,))}
    banco = bancos.get(extrato['bank_id'])
    nome_banco = f'{banco[1]} {banco[2]}'.strip() if banco else 'Conta bancária'
    out = {'extrato_id': extrato['id'], 'banco': nome_banco, 'status': 'sem_dado'}
    data, saldo = saldo_extrato(extrato['meta'])
    if data is None:
        out['detalhe'] = ('Modo só financeiro: informe na Conciliação o saldo final que o banco mostra.'
                          if extrato['meta'].get('origem') == 'financeiro' else
                          'O extrato não traz o saldo final (OFX sem LEDGERBAL ou PDF sem saldos diários).')
        return out
    out.update(data_extrato=data, saldo_extrato=_s(saldo))
    if not banco or not banco[0]:
        out['detalhe'] = 'A conta bancária não tem código reduzido do sistema contábil cadastrado.'
        return out
    bals = bals if bals is not None else _balancetes(db, cid)
    cands = [b for b in bals if b['end'][:7] == data[:7] and b['end'] >= data]
    if not cands:
        out['detalhe'] = f'Nenhum Balancete importado termina em {nome_mes(data[:7])}.'
        return out
    b = cands[0]
    linha = next((r for r in b['rows'] if str(r.get('codigo')) == str(banco[0])), None)
    contabil = D(linha.get('saldo_atual')) if linha else Z
    dif = saldo - (contabil or Z)
    out.update(balancete_id=b['id'], data_balancete=b['end'], saldo_balancete=_s(contabil), diferenca=_s(dif),
               conta=str(banco[0]), conta_nome=(linha or {}).get('descricao', ''),
               status='ok' if abs(dif) < TOL else 'divergente')
    if out['status'] == 'ok':
        out['detalhe'] = f'Extrato em {_br(data)}: R$ {_m(saldo)} = Balancete em {_br(b["end"])}: R$ {_m(contabil)}.'
    else:
        out['detalhe'] = (f'Extrato em {_br(data)}: R$ {_m(saldo)}; Balancete em {_br(b["end"])}: R$ {_m(contabil)}; diferença de R$ {_m(dif)}.'
                          + ('' if linha else ' A conta do banco não aparece no Balancete.'))
    return out


def competencias(db, cid):
    comps = set()
    for e in _extratos(db, cid):
        comps.update(c for c in e['competencias'] if re.fullmatch(COMP, c))
    for b in _balancetes(db, cid):
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', b['end']):
            comps.add(b['end'][:7])
    return sorted(comps, reverse=True)


# ------------------------------------------------------------------ checklist

def _auto(db, cid, comp):
    ini, fim = _limites(comp)
    ext_all = _extratos(db, cid)
    ext = [e for e in ext_all if comp in e['competencias']]
    bancos = {r[0]: (r[1], r[2], r[3]) for r in _q(db, 'SELECT id,dominio_code,name,account_number FROM bank_accounts WHERE company_id=?', (cid,))}
    bals = _balancetes(db, cid)
    st = {}

    # extrato por conta bancária cadastrada
    cobertas = {e['bank_id'] for e in ext}
    total_bancos = len(bancos) or len(cobertas)
    n = len(cobertas & set(bancos)) if bancos else len(cobertas)
    so_fin = len({e['bank_id'] for e in ext if e['meta'].get('origem') == 'financeiro'})
    st['extrato'] = ('ok' if total_bancos and n >= total_bancos else 'pendente',
                     (f'{n} de {plur(total_bancos, "conta bancária", "contas bancárias")}' + (f' ({so_fin} só pelo financeiro, sem extrato)' if so_fin else ''))
                     if total_bancos else 'Nenhuma conta bancária cadastrada.')

    fins = []
    for fid, meta, rows in _q(db, "SELECT id,metadata_json,rows_json FROM v08_sources WHERE company_id=? AND kind='finance'", (cid,)):
        m = json.loads(meta or '{}')
        s_, e_ = str(m.get('start') or '')[:10], str(m.get('end') or '')[:10]
        if not s_:
            datas = [str(r.get('data', ''))[:10] for r in json.loads(rows or '[]') if r.get('data')]
            s_, e_ = (min(datas), max(datas)) if datas else ('', '')
        if s_ and s_ <= fim and e_ >= ini:
            fins.append(fid)
    st['financeiro'] = ('ok' if fins else 'pendente', f'{plur(len(fins), "relatório", "relatórios")} do período' if fins else f'Nenhum financeiro cobre {nome_mes(comp)}.')

    tipos = set()
    for tipo, meta in _q(db, 'SELECT tipo,metadata_json FROM motor_fiscal_v109 WHERE company_id=?', (cid,)):
        m = json.loads(meta or '{}')
        if str(m.get('start') or '')[:10] <= fim and str(m.get('end') or '')[:10] >= fim:
            tipos.add(tipo)
    falta = [t for t in ('entradas', 'saidas') if t not in tipos]
    st['notas'] = ('ok' if not falta else 'pendente',
                   'Entradas e saídas cobrem o mês.' if not falta else 'Falta o relatório de ' + ' e '.join('entradas' if t == 'entradas' else 'saídas' for t in falta) + ' que cubra o mês.')

    total = decid = 0
    for e in ext:
        r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, e['id'])).fetchone()
        total += len(json.loads(r[0])) if r else 0
        decid += (_q(db, "SELECT COUNT(*) FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=? AND status IN ('APROVADO','REJEITADO')", (cid, e['id'])) or [(0,)])[0][0]
    st['conciliacao'] = ('ok' if total and decid >= total else 'pendente',
                         f'{decid} de {plur(total, "movimento aprovado ou rejeitado", "movimentos aprovados ou rejeitados")}' if total else 'Sem extrato do mês.')

    # v3.0.162: notas XML do mês (provisões): classificadas e exportadas. Empresa que não usa XML: não se aplica.
    try:
        from provisao_xml_v356 import situacao_mes
        px = situacao_mes(db, cid, comp)
    except Exception as ex:
        px = {'erro': str(ex)[:120]}
    if px is None:
        st['provisoes'] = ('na', 'A empresa não usa provisão por XML.')
    elif px.get('erro'):
        st['provisoes'] = ('pendente', f'Não foi possível ler as notas: {px["erro"]}')
    elif not px['notas']:
        st['provisoes'] = ('pendente', f'Nenhuma nota XML de {nome_mes(comp)} importada. Se não houve compra, marque "não se aplica".')
    else:
        falta_exp = px['prontas'] - px['exportadas'] if px['prontas'] > px['exportadas'] else 0
        ok = not px['revisar'] and px['exportadas'] >= px['notas']
        partes = [plur(px['notas'], 'nota', 'notas')]
        if px['revisar']:
            partes.append(f'{px["revisar"]} a classificar')
        if falta_exp:
            partes.append(f'{falta_exp} prontas sem exportar')
        partes.append(f'{px["exportadas"]} exportadas')
        st['provisoes'] = ('ok' if ok else 'pendente', ' · '.join(partes) + '.')

    # v3.0.162: conta criada no Saldovera precisa entrar na Domínio ANTES do arquivo de lançamentos
    try:
        from contas_novas_v358 import novas
        cn = [c for c in novas(db, cid) if not c['exportada_em']]
        todas_cn = len(novas(db, cid))
    except Exception:
        cn, todas_cn = [], 0
    if cn:
        st['contas_novas'] = ('pendente', f'{plur(len(cn), "conta nova ainda não enviada", "contas novas ainda não enviadas")} ao sistema contábil: '
                              + ', '.join(f'{c["code"]} {c["descricao"]}' for c in cn[:5]) + ('…' if len(cn) > 5 else '')
                              + '. Gere o TXT de contas novas e importe antes dos lançamentos.')
    else:
        st['contas_novas'] = ('ok' if todas_cn else 'na', 'Todas as contas novas já foram enviadas.' if todas_cn else 'Nenhuma conta criada no Saldovera.')

    bm = [b for b in bals if b['end'][:7] == comp]
    # v3.0.162: Balancete do mês com conta que o Saldovera não conhece (criada direto na Domínio) e contas de passagem com saldo
    if bm:
        fora = [r for r in bm[0]['rows'] if r.get('plan_match') is False]
        st['plano'] = ('divergente' if fora else 'ok',
                       (f'{plur(len(fora), "conta do Balancete não está", "contas do Balancete não estão")} no plano do Saldovera: '
                        + ', '.join(f'{r.get("codigo")} {r.get("descricao", "")[:40]}' for r in fora[:5]) + ('…' if len(fora) > 5 else '')
                        + '. Importe o plano atualizado do sistema contábil e o Balancete de novo.') if fora else 'Todas as contas do Balancete estão no plano.')
        trans = []
        for r in bm[0]['rows']:
            nome = unicodedata.normalize('NFD', str(r.get('descricao') or '')).encode('ascii', 'ignore').decode().upper()
            if re.search(r'TRANSITORI|PENDENCIA|A CLASSIFICAR|A IDENTIFICAR|NAO IDENTIFICAD', nome) and r.get('analitica') != 'NAO':
                v = D(r.get('saldo_atual'))
                if v is not None and abs(v) >= TOL:
                    trans.append((r.get('codigo'), r.get('descricao'), v))
        st['transitorias'] = ('divergente' if trans else 'ok',
                              ('Contas de passagem com saldo no fim do mês: ' + '; '.join(f'{c} {n[:40]} {_m(v)}' for c, n, v in trans[:6])
                               + ('…' if len(trans) > 6 else '') + '. Ponto para revisão: explique ou reclassifique.') if trans
                              else 'Nenhuma conta transitória ou de pendências com saldo.')
    else:
        st['plano'] = ('pendente', f'Sem Balancete de {nome_mes(comp)}.')
        st['transitorias'] = ('pendente', f'Sem Balancete de {nome_mes(comp)}.')
    st['balancete'] = ('ok' if bm else 'pendente', f'Balancete de {_br(bm[0]["start"])} a {_br(bm[0]["end"])}' if bm else f'Nenhum Balancete termina em {nome_mes(comp)}.')

    confs = [conferencia_saldo(db, cid, e, bals, bancos) for e in ext]
    if not confs:
        st['saldo_banco'] = ('pendente', 'Sem extrato do mês.')
    elif any(c['status'] == 'divergente' for c in confs):
        c = next(c for c in confs if c['status'] == 'divergente')
        st['saldo_banco'] = ('divergente', f'{c["banco"]}: {c["detalhe"]}')
    elif all(c['status'] == 'ok' for c in confs):
        # v1.9.12: uma conta por linha (a tela mostra cada linha separada; antes era um parágrafo corrido)
        st['saldo_banco'] = ('ok', '\n'.join(f'{c["banco"]}: {c["detalhe"]}' for c in confs))
    else:
        c = next(c for c in confs if c['status'] != 'ok')
        st['saldo_banco'] = ('pendente', f'{c["banco"]}: {c["detalhe"]}')

    contas = []
    for conta, nome, ini_r, fim_r in _q(db, 'SELECT conta,nome,inicio,fim FROM razao_v14_contas WHERE company_id=?', (cid,)):
        if _iso(ini_r) <= fim and _iso(fim_r) >= fim:
            contas.append((conta, nome))
    if not contas:
        st['razao'] = ('pendente', 'Nenhum Razão importado cobre o mês. Se a empresa não precisa, marque "não se aplica".')
    else:
        try:
            from razao_v14 import _visao, notas_e_revisao, _schema as _rs
            _rs(db)
            ok = 0
            for conta, _ in contas:
                c, itens, ativas, ocup, orfas, resumo = _visao(db, cid, conta)
                rev = notas_e_revisao(db, cid, conta, resumo, len(ativas))[1]
                ok += bool(rev and not rev['mudou'])
            st['razao'] = ('ok' if ok == len(contas) else 'pendente', f'{ok} de {plur(len(contas), "conta revisada", "contas revisadas")} e sem mudança depois')
        except Exception as ex:        # Razão ilegível não derruba o checklist
            st['razao'] = ('pendente', f'Não foi possível ler o Razão: {ex}')
    return st, confs


def checklist(db, cid, comp):
    _schema(db)
    auto, confs = _auto(db, cid, comp)
    marc = {r[0]: {'status': r[1], 'responsavel': r[2], 'nota': r[3], 'em': r[4]} for r in db.execute(
        'SELECT item,status,responsavel,nota,em FROM fechamento_v19 WHERE company_id=? AND competencia=?', (cid, comp))}
    itens = []
    for key, rot, tipo in ITENS:
        a = auto.get(key)
        m = marc.get(key)
        status = (m['status'] if m else None) or (a[0] if a else 'pendente')
        itens.append({'key': key, 'label': rot, 'tipo': tipo, 'auto': a[0] if a else None, 'detalhe': a[1] if a else '',
                      'status': status, 'marcacao': m})
    feitos = sum(1 for i in itens if i['status'] in ('ok', 'feito', 'na'))
    return {'competencia': comp, 'mes': nome_mes(comp), 'itens': itens, 'feitos': feitos, 'total': len(itens),
            'fechado': feitos == len(itens), 'saldos': confs}


@router.get('/company/{company_id}/fechamento')
def ver(company_id: str, req: Request, competencia: str = ''):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        comps = competencias(db, cid)
        if competencia and not re.fullmatch(COMP, competencia):
            raise HTTPException(422, 'Competência inválida (use AAAA-MM)')
        comp = competencia or (comps[0] if comps else datetime.now().strftime('%Y-%m'))
        out = checklist(db, cid, comp)
    out['competencias'] = [{'id': c, 'mes': nome_mes(c)} for c in (comps if comp in comps else [comp] + comps)]
    return out


@router.post('/company/{company_id}/fechamento')
async def marcar(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    try:
        obj = await req.json()
    except Exception:
        raise HTTPException(422, 'Corpo inválido')
    comp = str(obj.get('competencia') or '')
    item = str(obj.get('item') or '')
    status = str(obj.get('status') or '')
    if not re.fullmatch(COMP, comp): raise HTTPException(422, 'Competência inválida (use AAAA-MM)')
    if item not in ROTULO: raise HTTPException(422, 'Item desconhecido')
    if status not in ('feito', 'na', ''): raise HTTPException(422, 'Situação inválida')
    resp = re.sub(r'\s+', ' ', str(obj.get('responsavel') or '')).strip()[:80]
    nota = re.sub(r'\s+', ' ', str(obj.get('nota') or '')).strip()[:500]
    with _db() as db:
        company_record(db, cid); _schema(db)
        if not status:
            db.execute('DELETE FROM fechamento_v19 WHERE company_id=? AND competencia=? AND item=?', (cid, comp, item))
        else:
            if status in ('feito', 'na') and len(nota) < 3:
                auto, _ = _auto(db, cid, comp)
                if (auto.get(item) or ('',))[0] == 'divergente' or status == 'na':
                    raise HTTPException(422, 'Explique na observação por que o item está ' + ('feito mesmo com diferença.' if status == 'feito' else 'fora deste fechamento.'))
            db.execute('INSERT OR REPLACE INTO fechamento_v19 VALUES (?,?,?,?,?,?,?)', (cid, comp, item, status, resp, nota, _now()))
        return checklist(db, cid, comp)


@router.get('/carteira')
def carteira(req: Request):
    """Andamento do fechamento mais recente de cada empresa (tela Empresas)."""
    _local(req, False)
    out = {}
    from acesso_v301 import permitidas      # v3.0.1
    p = permitidas(req)
    with _db() as db:
        _schema(db)
        for (cid,) in _q(db, 'SELECT company_id FROM companies'):
            if p is not None and cid not in p:
                continue
            try:
                comps = competencias(db, cid)
                if not comps:
                    continue
                c = checklist(db, cid, comps[0])
                out[cid] = {'competencia': c['competencia'], 'mes': c['mes'], 'feitos': c['feitos'], 'total': c['total'],
                            'fechado': c['fechado'], 'divergentes': sum(1 for i in c['itens'] if i['status'] == 'divergente'),
                            'itens': [{'key': i['key'], 'label': i['label'], 'status': i['status']} for i in c['itens']]}
            except Exception as ex:      # uma empresa com fonte ilegível não esconde as outras
                out[cid] = {'erro': str(ex)[:200]}
    return {'carteira': out}


# ------------------------------------------------------------------ busca "onde está esse valor?"

def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').upper()).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]', ' ', s)).strip()


def interpretar(q):
    """'4.725,00', '4725', 'R$ 4725,5' → valor em centavos; qualquer outra coisa → palavras."""
    t = str(q or '').strip()
    m = re.fullmatch(r'-?\s*(?:R\$\s*)?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?', t)
    if not m:
        m2 = re.fullmatch(r'-?\s*(?:R\$\s*)?(\d+)\.(\d{1,2})', t)
        if m2:
            return int(m2.group(1)) * 100 + int(m2.group(2).ljust(2, '0')), []
        return None, [w for w in _norm(t).split() if len(w) >= 2]
    inteiro = int(m.group(1).replace('.', ''))
    return inteiro * 100 + int((m.group(2) or '0').ljust(2, '0')), []


def _cent(v):
    d = D(v)
    return None if d is None else int((abs(d) * 100).quantize(Decimal('1')))


def buscar(db, cid, q, limite=300):
    alvo, palavras = interpretar(q)
    if alvo is None and not palavras:
        return {'q': q, 'modo': 'vazio', 'resultados': [], 'total': 0}

    def bate(valores, *textos):
        if alvo is not None:
            return any(_cent(v) == alvo for v in valores if v not in (None, ''))
        t = _norm(' '.join(str(x or '') for x in textos))
        return all(w in t for w in palavras)

    res = []
    bancos = {r[0]: f'{r[1]} {r[2]}'.strip() for r in _q(db, 'SELECT id,name,account_number FROM bank_accounts WHERE company_id=?', (cid,))}
    for e in _extratos(db, cid):
        r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, e['id'])).fetchone()
        for x in (json.loads(r[0]) if r else []):
            if bate([x.get('valor')], x.get('descricao'), x.get('valor')):
                res.append({'fonte': 'extrato', 'fonte_nome': 'Extrato ' + bancos.get(e['bank_id'], ''), 'data': str(x.get('data', ''))[:10],
                            'descricao': x.get('descricao', ''), 'valor': _s(D(x.get('valor'))), 'onde': e['filename'],
                            'link': 'conciliar', 'q': x.get('descricao', '')})
    for fid, fn, rows in _q(db, "SELECT id,filename,rows_json FROM v08_sources WHERE company_id=? AND kind='finance'", (cid,)):
        for x in json.loads(rows or '[]'):
            if bate([x.get('valor')], x.get('descricao'), x.get('pessoa'), x.get('documento')):
                res.append({'fonte': 'financeiro', 'fonte_nome': 'Financeiro', 'data': str(x.get('data', ''))[:10],
                            'descricao': ' · '.join(v for v in (x.get('pessoa'), x.get('descricao')) if v), 'valor': _s(D(x.get('valor'))),
                            'onde': fn, 'link': 'conciliar', 'q': x.get('pessoa') or x.get('descricao') or ''})
    for tipo, fn, notas in _q(db, 'SELECT tipo,filename,notes_json FROM motor_fiscal_v109 WHERE company_id=?', (cid,)):
        for x in json.loads(notas or '[]'):
            if bate([x.get('valor'), x.get('valor_liquido')], x.get('parte_nome'), x.get('numero'), x.get('cfop')):
                sinal = Decimal('1') if tipo == 'saidas' else Decimal('-1')
                res.append({'fonte': 'nota_' + tipo, 'fonte_nome': 'Nota de ' + ('saída' if tipo == 'saidas' else 'entrada'),
                            'data': str(x.get('data', ''))[:10], 'descricao': f'NF {x.get("numero", "")} · {x.get("parte_nome", "")} · CFOP {x.get("cfop", "")}',
                            'valor': _s((D(x.get('valor')) or Z) * sinal), 'onde': fn, 'link': 'empresa', 'q': ''})
    for conta, nome, lanc in _q(db, 'SELECT conta,nome,lancamentos_json FROM razao_v14_contas WHERE company_id=?', (cid,)):
        for x in json.loads(lanc or '[]'):
            if bate([x.get('valor')], x.get('historico'), x.get('numero')):
                v = D(x.get('valor')) or Z
                res.append({'fonte': 'razao', 'fonte_nome': f'Razão {conta} · {nome}', 'data': _iso(x.get('data')),
                            'descricao': x.get('historico', ''), 'valor': _s(v if x.get('lado') == 'D' else -v),
                            'onde': f'lançamento {x.get("numero", "")} ({"débito" if x.get("lado") == "D" else "crédito"})',
                            'link': 'razao', 'conta': conta, 'q': str(x.get('valor') or '')})
    for b in _balancetes(db, cid)[:3]:
        for x in b['rows']:
            if x.get('analitica') == 'NAO':
                continue
            if bate([x.get('saldo_atual'), x.get('debito'), x.get('credito'), x.get('saldo_anterior_relatorio')], x.get('descricao'), x.get('classificacao')):
                if alvo is not None:
                    campo = next(k for k in ('saldo_atual', 'debito', 'credito', 'saldo_anterior_relatorio') if _cent(x.get(k)) == alvo)
                else:
                    campo = 'saldo_atual'
                rot = {'saldo_atual': 'saldo final', 'debito': 'total de débitos', 'credito': 'total de créditos', 'saldo_anterior_relatorio': 'saldo anterior'}[campo]
                res.append({'fonte': 'balancete', 'fonte_nome': 'Balancete', 'data': b['end'], 'descricao': f'{x.get("codigo")} · {x.get("descricao", "")} ({x.get("classificacao", "")})',
                            'valor': _s(D(x.get(campo))), 'onde': f'{rot} · {_br(b["start"])} a {_br(b["end"])}', 'link': 'demonstrativos', 'q': ''})
    res.sort(key=lambda r: r['data'] or '', reverse=True)
    por_fonte = {}
    for r in res:
        por_fonte[r['fonte']] = por_fonte.get(r['fonte'], 0) + 1
    return {'q': q, 'modo': 'valor' if alvo is not None else 'texto', 'valor': _s(Decimal(alvo) / 100) if alvo is not None else None,
            'total': len(res), 'por_fonte': por_fonte, 'resultados': res[:limite]}


@router.get('/company/{company_id}/busca')
def busca(company_id: str, req: Request, q: str = ''):
    _local(req, False); cid = only(company_id)
    if len(q) > 120: raise HTTPException(422, 'Busca muito longa')
    with _db() as db:
        company_record(db, cid)
        return buscar(db, cid, q)


# ------------------------------------------------------------------ Fiscal × Contábil (tela nova, v1.9.1)

@router.get('/company/{company_id}/fiscal')
def fiscal_contexto(company_id: str, req: Request):
    """Regras da conferência Fiscal × Contábil desta empresa e a última conferência feita.
    O cálculo continua em /api/v4/.../fiscal/reconcile (mesmas regras e mesma evidência ZIP)."""
    _local(req, False); cid = only(company_id)
    from dominio_compare import GRAOS_CNPJ, ACCOUNT_NATURE
    from engine import GRAOS_PRESET
    with _db() as db:
        cnpj, nome = company_record(db, cid)
        homologado = re.sub(r'\D', '', GRAOS_CNPJ) == re.sub(r'\D', '', str(cnpj))
        ver = (_q(db, 'SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)) or [(None,)])[0][0]
        nomes = {c: d for c, d in _q(db, 'SELECT code,description FROM plan_accounts WHERE version_id=?', (ver,))} if ver else {}
        ult = _q(db, "SELECT result_json,created_at FROM analysis_v1 WHERE company_id=? AND kind='fiscal' ORDER BY created_at DESC LIMIT 1", (cid,))
    regras = []
    if homologado:
        for r in GRAOS_PRESET:
            contas = [c.strip() for c in r['contas_contabeis'].split(';')]
            regras.append({'grupo': r['grupo'], 'acumuladores': [x.strip() for x in r['codigos_fiscais'].split(';')],
                           'contas': [{'codigo': c, 'nome': nomes.get(c, ''), 'natureza': ACCOUNT_NATURE.get(c, '')} for c in contas],
                           'operacional': r['operacional']})
    from fiscal_regras_v199 import regras_vigentes, rascunho
    with _db() as db:
        vig = None if homologado else regras_vigentes(db, cid)
        ras = None if homologado else rascunho(db, cid)
    if vig:
        homologado = True
        for r in vig['regras']:
            regras.append({'grupo': r['grupo'], 'acumuladores': r['acumuladores'], 'secao': r['secao'],
                           'contas': [{'codigo': c, 'nome': nomes.get(c, ''), 'natureza': r['natureza']} for c in r['contas']],
                           'operacional': r['operacional']})
    ultima = None
    if ult:
        rec = json.loads(ult[0][0]); rec['em'] = ult[0][1]
        ultima = rec
    return {'empresa': {'nome': nome, 'cnpj': cnpj}, 'homologado': homologado, 'regras': regras, 'ultima': ultima,
            'regras_da_empresa': bool(vig), 'aprovacao': ({'versao': vig['versao'], 'por': vig['por'], 'em': vig['em']} if vig else None),
            'rascunho': ras, 'pre_homologada': re.sub(r'\D', '', GRAOS_CNPJ) == re.sub(r'\D', '', str(cnpj))}
