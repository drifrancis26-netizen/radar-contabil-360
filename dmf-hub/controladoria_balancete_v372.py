"""v3.0.72 — Balancete do sistema contábil na Controladoria: saldos do sistema contábil, composição pelo Saldovera, centro de custo e grupos.

Regra (AGENTS.md / ACCOUNTING_RULES): o Balancete é a fonte de SALDO. Por isso esta visão parte do balancete que o
usuário importou do sistema contábil (Radar 360 › Balancete, .xlsx) e NUNCA soma nada por cima dele:

  saldo anterior + débitos − créditos = saldo atual          ← números do sistema contábil, como vieram (conferidos na leitura)
  movimento (débitos − créditos) = explicado + outros         ← composição
    explicado: o que o Saldovera já classificou nessa conta no período (provisões do MV e dos XML, conciliação aprovada,
               folha configurada), por origem e por centro de custo;
    outros:    a diferença — lançamentos feitos direto no sistema contábil (ou que o Saldovera ainda não tem).

Centro de custo: o balancete do sistema contábil não traz centro de custo; ele vem do que o Saldovera sabe (setor da nota/rateio,
centro de custo da folha). O que não tem centro de custo identificado aparece como "sem centro de custo", nunca rateado.

Grupos gerenciais: o usuário arrasta contas (ou uma conta sintética inteira, com as filhas) para grupos que ele cria
(ex.: "Custos assistenciais", "Despesas administrativas"). Só muda a apresentação; os números continuam os do sistema contábil.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

import controladoria_v370 as C

router = APIRouter()
API = '/api/v22/company/{company_id}/controladoria/balancete-dominio'
Z = Decimal('0')
SEM_CC = '(sem centro de custo)'
OUTROS = 'Outros lançamentos no sistema contábil'
RAZAO = 'Lançamentos do sistema contábil (Razão)'
MAX_GRUPOS = 60


def _iso(d):
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', str(d or '').strip())
    return f'{m[3]}-{m[2]}-{m[1]}' if m else str(d or '')[:10]


def _tab(db):
    db.execute('CREATE TABLE IF NOT EXISTS ctrl_bal_grupos_v372 (company_id TEXT PRIMARY KEY, dados TEXT NOT NULL, em TEXT NOT NULL)')


RADAR = 'a:'     # v3.0.100: balancete importado pelo Radar 360 (tabela analysis_v1), além do importado pela Controladoria/uploads


def balancetes(db, cid):
    """Balancetes do sistema contábil importados: [{'id', 'inicio', 'fim', 'nome', 'contas'}], o mais recente primeiro.
    v3.0.100: inclui o balancete importado no Radar 360 (PDF ou Excel) — antes só o da tabela uploads aparecia e a
    Controladoria pedia para importar de novo."""
    out = []
    for uid, meta, nome in db.execute("SELECT id,metadata_json,COALESCE(filename,'') FROM uploads WHERE company_id=? AND kind='balancete'", (cid,)):
        m = json.loads(meta or '{}')
        ini, fim = _iso(m.get('start')), _iso(m.get('end'))
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim or ''):
            out.append({'id': uid, 'inicio': ini, 'fim': fim, 'nome': nome, 'contas': m.get('count') or 0, 'escopo': m.get('scope') or '', 'em': ''})
    if C._existe(db, 'analysis_v1'):
        vistos = set()
        for aid, nome, em, rj in db.execute("SELECT id,filename,created_at,result_json FROM analysis_v1 WHERE company_id=? AND kind='balancete' "
                                            "ORDER BY created_at DESC", (cid,)):
            try:
                m = (json.loads(rj or '{}').get('metadata') or {})
            except Exception:
                continue
            ini, fim = _iso(m.get('start')), _iso(m.get('end'))
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim or '') or (ini, fim) in vistos:
                continue                      # do mesmo período, vale o importado por último
            vistos.add((ini, fim))
            out.append({'id': RADAR + aid, 'inicio': ini, 'fim': fim, 'nome': nome or '', 'contas': m.get('count') or 0,
                        'escopo': m.get('scope') or '', 'em': em or ''})
    out.sort(key=lambda b: (b['fim'], b['em'], b['inicio']), reverse=True)
    return out


def _linhas(db, cid, uid):
    if str(uid).startswith(RADAR):
        r = db.execute("SELECT result_json FROM analysis_v1 WHERE company_id=? AND id=? AND kind='balancete'", (cid, uid[len(RADAR):])).fetchone()
        if not r:
            raise HTTPException(404, 'Balancete não encontrado; importe de novo no Radar 360')
        return json.loads(r[0]).get('rows') or []
    r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
    if not r:
        raise HTTPException(404, 'Balancete sem linhas guardadas; importe de novo')
    return json.loads(r[0])


def _nivel(classe):
    return len([p for p in str(classe).split('.') if p])


def _pai(classe, classes):
    ps = str(classe).split('.')
    for k in range(len(ps) - 1, 0, -1):
        c = '.'.join(ps[:k])
        if c in classes:
            return c
    return ''


def _meses(ini, fim):
    a, m = int(ini[:4]), int(ini[5:7])
    out = []
    while f'{a:04d}-{m:02d}' <= fim[:7]:
        out.append(f'{a:04d}-{m:02d}')
        m += 1
        if m > 12:
            a, m = a + 1, 1
    return out


def grupos_salvos(db, cid):
    _tab(db)
    r = db.execute('SELECT dados FROM ctrl_bal_grupos_v372 WHERE company_id=?', (cid,)).fetchone()
    return json.loads(r[0]) if r else None


def grupos_padrao(linhas):
    """Sem grupos salvos: um grupo por conta sintética de 2º nível (ex.: 1.1 ATIVO CIRCULANTE, 4.1 CUSTOS...), com as contas
    de 3º nível dentro (as que o usuário vai arrastar). Conta analítica de 2º nível vira um grupo com ela mesma."""
    filhos = {}
    for l in linhas:
        if l['pai']:
            filhos.setdefault(l['pai'], []).append(l['classe'])
    nivel = 2 if any(not l['analitica'] and l['nivel'] == 2 for l in linhas) else 1
    out = []
    for l in linhas:
        if l['nivel'] == nivel and (not l['analitica'] or l['pai']):
            out.append({'nome': f'{l["classe"]} {l["nome"]}'.strip(), 'itens': filhos.get(l['classe']) or [l['classe']]})
    return out


def filtro_cc(cc='', modo=''):
    """v3.0.140: filtro de centro de custo vindo da tela. cc = códigos separados por vírgula ('sem' = sem centro de custo);
    modo 'so' (só os marcados) ou 'exceto' (tudo menos os marcados). Devolve None quando não há filtro."""
    cs = {c.strip() for c in re.split(r'[,;]+', str(cc or '')) if re.fullmatch(r'[\w.\-]{1,40}', c.strip())}
    modo = 'exceto' if str(modo).strip().lower() == 'exceto' else 'so'
    return {'modo': modo, 'centros': cs} if cs else None


def _nomes_cc(db, cid):
    try:
        import dre_cc_v3114 as DCC
        return DCC.centros_nomes(db, cid)
    except Exception:
        return {}


def _e_res(classe):
    return str(classe)[:1] in ('3', '4')


def aplicar_filtro_cc(db, cid, b, linhas, filtro):
    """v3.0.140: recorta as contas de RESULTADO do balancete pelo centro de custo (lançamentos do leiaute 11758 importados).
    O balancete do sistema contábil não tem centro de custo; para cada conta de resultado:
        resíduo = movimento do Balancete − soma de todos os CCs do arquivo  (conta como "sem centro de custo")
        filtrado = soma dos CCs que passam no filtro (+ resíduo, se "sem" passa)
    Assim "todos exceto 70" = Balancete − centro 70, e "só 70" = o que o arquivo tem no 70. Contas patrimoniais não se
    dividem por centro de custo e continuam com o saldo do Balancete. Saldo anterior das contas de resultado fica zero
    (o recorte mostra o movimento do período). Devolve {'ccmap': {conta: {centro: mov}}, 'avisos': [...]} ou None."""
    try:
        import dre_cc_v3114 as DCC
        ini, fim = b['inicio'] or b['fim'], b['fim']
        cl = DCC._linhas_periodo(db, cid, ini, fim)
        nomes = DCC.centros_nomes(db, cid)
    except Exception:
        cl, nomes = [], {}
    if not cl:
        return {'ccmap': None, 'avisos': ['Filtro de centro de custo NÃO aplicado no Balancete: não há lançamentos com centro de custo '
                                          'importados no período deste balancete (botão "Centro de custo: importar lançamentos").']}
    passa = (lambda k: k in filtro['centros']) if filtro['modo'] == 'so' else (lambda k: k not in filtro['centros'])
    an = {l['conta']: l for l in linhas if l['analitica'] and _e_res(l['classe'])}
    tot, sel, fora = {}, {}, set()
    for data, conta, lado, v, cc, h in cl:
        if conta not in an:
            fora.add(conta)
            continue
        k = cc or 'sem'
        i = 0 if lado == 'D' else 1
        tot.setdefault(conta, [Z, Z])[i] += Decimal(v)
        if passa(k):
            d = sel.setdefault(conta, {})
            d.setdefault(k, [Z, Z])[i] += Decimal(v)
    ccmap = {}
    for conta, l in an.items():
        td, tc = tot.get(conta, [Z, Z])
        por = {k: list(v) for k, v in sel.get(conta, {}).items()}
        if passa('sem'):
            rd, rc = l['debito'] - td, l['credito'] - tc
            if rd or rc:
                x = por.setdefault('sem', [Z, Z]); x[0] += rd; x[1] += rc
        deb = sum((v[0] for v in por.values()), Z)
        cre = sum((v[1] for v in por.values()), Z)
        l['anterior'], l['debito'], l['credito'], l['atual'] = Z, deb, cre, deb - cre
        ccmap[conta] = {(SEM_CC if k == 'sem' else k): v[0] - v[1] for k, v in por.items() if v[0] - v[1]}
    # sintéticas de resultado: soma das analíticas filhas (o saldo da Domínio não se divide por centro de custo)
    for l in linhas:
        if l['analitica'] or not _e_res(l['classe']):
            continue
        fs = [f for f in an.values() if f['classe'].startswith(l['classe'] + '.')]
        for k in ('anterior', 'debito', 'credito', 'atual'):
            l[k] = sum((f[k] for f in fs), Z)
    meses_b = set(_meses(b['inicio'] or b['fim'], b['fim']))
    faltam = sorted(meses_b - {l[0][:7] for l in cl})
    rot = lambda k: 'sem centro de custo' if k == 'sem' else (f'{k} · {nomes[k]}' if nomes.get(k) else k)
    desc = ', '.join(rot(k) for k in sorted(filtro['centros']))
    av = [('Filtro de centro de custo: ' + ('só ' if filtro['modo'] == 'so' else 'todos exceto ') + desc + '. '
           'As contas de resultado (grupos 3 e 4) mostram só o movimento do período desses centros; o saldo anterior delas fica zero. '
           'Ativo e passivo não se dividem por centro de custo e continuam com o saldo do Balancete, por isso débitos e créditos '
           'deixam de fechar nesta visão. O que o Balancete tem e o arquivo de centros de custo não tem conta como "sem centro de custo".')]
    if faltam:
        av.append('O arquivo de lançamentos com centro de custo não cobre ' + ', '.join(f'{m[5:]}/{m[:4]}' for m in faltam)
                  + ': nesses meses o movimento inteiro do Balancete conta como "sem centro de custo". Importe o arquivo desses meses.')
    if fora:
        av.append(f'{len(fora)} conta(s) do arquivo de centros de custo não estão neste balancete ({", ".join(sorted(fora)[:6])}).')
    return {'ccmap': ccmap, 'avisos': av}


def quebra_cc(db, cid, b, linhas):
    """v3.0.146: sem filtro, a coluna/lista de centros de custo das contas de resultado também vem do Razão por centro de
    custo (ou lote 11758). Antes vinha só dos fatos do Saldovera (MV/XML), desligados quando há Razão: tudo aparecia como
    "sem centro de custo" (Longevus, agosto/26). Não altera saldos. Resíduo (Balancete − arquivo) = sem centro de custo."""
    try:
        import dre_cc_v3114 as DCC
        cl = DCC._linhas_periodo(db, cid, b['inicio'] or b['fim'], b['fim'])
    except Exception:
        return None
    if not cl:
        return None
    an = {l['conta']: l for l in linhas if l['analitica'] and _e_res(l['classe'])}
    por = {}
    for _d, conta, lado, v, cc, _h in cl:
        if conta in an:
            x = por.setdefault(conta, {}).setdefault(cc or 'sem', Z)
            por[conta][cc or 'sem'] = x + (Decimal(v) if lado == 'D' else -Decimal(v))
    out = {}
    for conta, d in por.items():
        l = an[conta]
        res = (l['debito'] - l['credito']) - sum(d.values(), Z)
        if res:
            d['sem'] = d.get('sem', Z) + res
        out[conta] = {(SEM_CC if k == 'sem' else k): v for k, v in d.items() if v}
    return out


def montar(db, cid, uid='', filtro=None):
    bs = balancetes(db, cid)
    if not bs:
        return {'balancetes': [], 'linhas': []}
    b = next((x for x in bs if x['id'] == uid), bs[0])
    brutos = _linhas(db, cid, b['id'])
    linhas = []
    for x in brutos:
        cls = str(x.get('classificacao') or '')
        linhas.append({'conta': str(x.get('codigo') or ''), 'classe': cls, 'nome': x.get('descricao') or '', 'analitica': x.get('analitica') == 'SIM',
                       'anterior': C._dec(x.get('saldo_anterior_relatorio') or x.get('saldo_anterior')), 'debito': C._dec(x.get('debito')),
                       'credito': C._dec(x.get('credito')), 'atual': C._dec(x.get('saldo_atual'))})
    classes = {l['classe'] for l in linhas}
    for l in linhas:
        l['pai'] = _pai(l['classe'], classes)
        l['nivel'] = _nivel(l['classe'])
    fcc = aplicar_filtro_cc(db, cid, b, linhas, filtro) if filtro else None
    ccmap = (fcc or {}).get('ccmap')
    if not filtro:
        ccmap = quebra_cc(db, cid, b, linhas)
    # composição pelo Saldovera no período do balancete (só contas analíticas; o código reduzido é o mesmo da Domínio)
    meses = set(_meses(b['inicio'] or b['fim'], b['fim']))
    import controladoria_natureza_v3099 as N
    ncfg = N.config(db, cid)
    tem_razao = {r[0] for r in db.execute('SELECT conta FROM razao_v14_contas WHERE company_id=?', (cid,))} if C._existe(db, 'razao_v14_contas') else set()
    usa_sv = N.usa_saldovera(ncfg, bool(tem_razao))
    fatos = [f for f in C.fatos_contabil(db, cid) if f['mes'] in meses and f.get('conta')] if usa_sv else []
    por_conta = {}
    for f in fatos:
        x = por_conta.setdefault(f['conta'], {'origens': {}, 'cc': {}, 'n': 0, 'total': Z})
        x['origens'][f['pessoa']] = x['origens'].get(f['pessoa'], Z) + f['valor']
        cc = f['centro'] or SEM_CC
        x['cc'][cc] = x['cc'].get(cc, Z) + f['valor']
        x['total'] += f['valor']; x['n'] += 1
    codigos = {l['conta'] for l in linhas if l['analitica']}
    centros = set()
    for l in linhas:
        mov = l['debito'] - l['credito']
        l['movimento'] = mov
        if not l['analitica']:
            continue
        x = por_conta.get(l['conta'], {'origens': {}, 'cc': {}, 'n': 0, 'total': Z})
        outros = mov - x['total']
        rot = RAZAO if (not usa_sv and l['conta'] in tem_razao) else OUTROS
        l['origens'] = {**x['origens'], **({rot: outros} if outros else {})}
        cc = dict(x['cc'])
        if outros:
            cc[SEM_CC] = cc.get(SEM_CC, Z) + outros
        l['cc'] = {k: v for k, v in cc.items() if v}
        if ccmap is not None and l['conta'] in ccmap:
            l['cc'] = dict(ccmap[l['conta']])      # v3.0.140: recorte por centro de custo (arquivo 11758)
        l['explicado'] = x['total']
        l['fatos'] = x['n']
        centros |= set(l['cc'])
    # contas que o Saldovera movimentou e que não estão no balancete (conta nova, outro plano): avisar, não somar
    fora = sorted(c for c in por_conta if c not in codigos)
    # sintéticas: somam as filhas (a Domínio já traz o saldo; a composição por CC é a soma das analíticas)
    filhos = {}
    for l in linhas:
        if l['pai']:
            filhos.setdefault(l['pai'], []).append(l)
    por_classe = {l['classe']: l for l in linhas}

    def subir(l):
        if l['analitica']:
            return l.get('cc', {}), l.get('origens', {}), l.get('explicado', Z)
        cc, org, exp = {}, {}, Z
        for f in filhos.get(l['classe'], []):
            a, o, e = subir(f)
            for k, v in a.items():
                cc[k] = cc.get(k, Z) + v
            for k, v in o.items():
                org[k] = org.get(k, Z) + v
            exp += e
        l['cc'], l['origens'], l['explicado'] = {k: v for k, v in cc.items() if v}, {k: v for k, v in org.items() if v}, exp
        return l['cc'], l['origens'], exp
    for l in linhas:
        if not l['pai']:
            subir(l)
    # v3.0.99: natureza gerencial (CAPEX × OPEX…) pelas regras da empresa
    ntot = N.aplicar(ncfg, linhas)
    grupos = grupos_salvos(db, cid)
    padrao = grupos is None
    grupos = grupos if grupos is not None else grupos_padrao(linhas)
    td = sum((l['debito'] for l in linhas if l['analitica']), Z)
    tc = sum((l['credito'] for l in linhas if l['analitica']), Z)
    s = lambda v: str(v)
    return {
        'balancete': b, 'balancetes': bs, 'meses': sorted(meses),
        'linhas': [{**{k: l[k] for k in ('conta', 'classe', 'nome', 'analitica', 'pai', 'nivel')},
                    **{k: s(l[k]) for k in ('anterior', 'debito', 'credito', 'atual', 'movimento')},
                    'explicado': s(l.get('explicado', Z)), 'fatos': l.get('fatos', 0),
                    'origens': {k: s(v) for k, v in (l.get('origens') or {}).items()}, 'cc': {k: s(v) for k, v in (l.get('cc') or {}).items()},
                    **({'nat': {k: s(v) for k, v in l['nat'].items() if v}, 'nat_cc': {n: {k: s(v) for k, v in d.items() if v} for n, d in l['nat_cc'].items()}} if l.get('nat') else {}),
                    **({'razao': True} if l['conta'] in tem_razao else {})}
                   for l in linhas],
        'natureza': {**ncfg, 'totais': {k: s(v) for k, v in ntot.items()}},
        'razao_contas': len(tem_razao & codigos),
        'usa_saldovera': usa_sv, 'fonte_auto': ncfg.get('saldovera') is None,
        'centros': sorted(centros, key=lambda c: (c == SEM_CC, c)),
        'grupos': grupos, 'grupos_padrao': padrao,
        'debitos': s(td), 'creditos': s(tc), 'fecha': td == tc,
        'contas_fora_do_balancete': fora,
        'cc_nomes': _nomes_cc(db, cid),
        'filtro_cc': ({'modo': filtro['modo'], 'centros': sorted(filtro['centros']), 'aplicado': ccmap is not None} if filtro else None),
        'avisos': [f'Saldos e movimento do sistema contábil ({b["inicio"][8:]}/{b["inicio"][5:7]}/{b["inicio"][:4]} a {b["fim"][8:]}/{b["fim"][5:7]}/{b["fim"][:4]}). '
                   + ('O Saldovera não soma nada por cima: ele explica o movimento de cada conta pelo que já classificou (provisões, conciliação, folha); '
                      f'a diferença aparece como "{OUTROS}".' if usa_sv else
                      'Composição só pelo sistema contábil: Balancete (saldos) e Razão (lançamentos). Os relatórios do MV e o que o Saldovera classificou '
                      'não entram nesta visão; centro de custo vem das regras de natureza por conta.')]
                  + ([f'{len(fora)} conta(s) com lançamento no Saldovera no período não estão neste balancete ({", ".join(fora[:6])}): '
                      'confira se o balancete é do mesmo plano ou se faltou importar no sistema contábil.'] if fora else [])
                  + ((fcc or {}).get('avisos') or [])
                  + ([] if td == tc or ccmap is not None else ['Débitos e créditos das contas analíticas não fecham neste balancete: confira o arquivo do sistema contábil.']),
    }


@router.get(API)
def rota(company_id: str, req: Request, bal: str = '', cc: str = '', cc_modo: str = ''):
    cid, _db = C._ctx(req, company_id)
    with _db() as db:
        return montar(db, cid, bal, filtro_cc(cc, cc_modo))


@router.get(API + '/composicao')
def rota_composicao(company_id: str, req: Request, conta: str = '', bal: str = '', centro: str = ''):
    """Lançamentos do Saldovera que formam a parte "explicada" da conta (ou do grupo de contas) no período do balancete."""
    cid, _db = C._ctx(req, company_id)
    contas = {c for c in re.split(r'[,\s]+', conta or '') if c.isdigit()}
    if not contas or len(contas) > 2000:
        raise HTTPException(422, 'Informe a conta')
    with _db() as db:
        bs = balancetes(db, cid)
        if not bs:
            raise HTTPException(404, 'Nenhum balancete do sistema contábil importado')
        b = next((x for x in bs if x['id'] == bal), bs[0])
        meses = set(_meses(b['inicio'] or b['fim'], b['fim']))
        import controladoria_natureza_v3099 as N
        ncfg = N.config(db, cid)
        tem = C._existe(db, 'razao_v14_contas') and db.execute('SELECT 1 FROM razao_v14_contas WHERE company_id=? LIMIT 1', (cid,)).fetchone()
        usa_sv = N.usa_saldovera(ncfg, bool(tem))
        fs = [f for f in C.fatos_contabil(db, cid) if f['mes'] in meses and f['conta'] in contas
              and (not centro or (f['centro'] or SEM_CC) == centro)] if usa_sv else []
        classe = {str(x.get('codigo')): str(x.get('classificacao') or '') for x in _linhas(db, cid, b['id'])}
        rz = N.razao_da_conta(db, cid, sorted(contas), b['inicio'] or b['fim'], b['fim'])
        rz, cc_lanc, nomes = _cc_no_razao(db, cid, contas, b, rz)
    fs.sort(key=lambda f: (f['data'], f['pessoa'], f['doc']))
    nat = lambda f: N.natureza(ncfg, f['conta'], classe.get(f['conta'], ''), f['centro'] or SEM_CC) if N.no_escopo(ncfg, f['conta'], classe.get(f['conta'], '')) else ''
    if rz:
        rz['naturezas'] = {c: N.natureza(ncfg, c, classe.get(c, ''), SEM_CC) for c in rz['contas'] if N.no_escopo(ncfg, c, classe.get(c, ''))}
        rz['cortado'] = len(rz['lancamentos']) > 3000
        rz['lancamentos'] = rz['lancamentos'][:3000]
    return {'lancamentos': [{'data': f['data'], 'origem': f['pessoa'], 'conta': f['conta'], 'centro': f['centro'] or SEM_CC, 'doc': f['doc'],
                             'historico': f['detalhe'], 'valor': str(f['valor']), 'natureza': nat(f)} for f in fs[:1500]],
            'total': str(sum((f['valor'] for f in fs), Z)), 'quantidade': len(fs), 'cortado': len(fs) > 1500, 'razao': rz, 'usa_saldovera': usa_sv,
            'centro_custo': bool(cc_lanc), 'cc_nomes': nomes}


def _cc_no_razao(db, cid, contas, b, rz):
    """v3.0.142: põe em cada lançamento do Razão o centro de custo (e a chave para trocá-lo). Sem Razão importado na tela Razão,
    os lançamentos com centro de custo fazem o papel do Razão nas contas de resultado."""
    try:
        import dre_cc_v3114 as DCC
        ini, fim = b['inicio'] or b['fim'], b['fim']
        cc = DCC.lancamentos(db, cid, contas, ini, fim)
        nomes = DCC.centros_nomes(db, cid) if cc else {}
    except Exception:
        return rz, [], {}
    if not cc:
        return rz, cc, nomes
    por = {x['chave']: x for x in cc}
    if rz and rz.get('lancamentos'):
        ls = [[x['data'], x['conta'], x['lado'], x['valor'], '', x['historico']] for x in rz['lancamentos']]
        for (k, _), x in zip(DCC.chaves(ls), rz['lancamentos']):
            c = por.get(k)
            if c:
                x.update({'chave': k, 'centro': c['centro'], 'centro_fonte': c['centro_fonte'], **({'ajuste': c['ajuste']} if 'ajuste' in c else {})})
        return rz, cc, nomes
    resumo = {}
    for x in cc:
        r = resumo.setdefault(x['conta'], {'saldo_anterior': '0', 'debito': Z, 'credito': Z})
        r['debito' if x['lado'] == 'D' else 'credito'] += Decimal(x['valor'])
    for r in resumo.values():
        r['saldo_final'] = str(r['debito'] - r['credito']); r['debito'], r['credito'] = str(r['debito']), str(r['credito'])
    lanc = sorted(({**x, 'contrapartida': '', 'numero': ''} for x in cc), key=lambda x: (x['data'], x['conta']))
    return {'lancamentos': lanc[:3000], 'contas': resumo, 'repetidos': 0, 'repetidos_valor': '0', 'cortado': len(lanc) > 3000,
            'fonte': 'centro_custo'}, cc, nomes


@router.post(API + '/grupos')
async def rota_grupos(company_id: str, req: Request):
    """{grupos: [{nome, itens: [classificação ou código]}]} — ordem e conteúdo dos grupos gerenciais. {padrao: true} volta ao padrão."""
    cid, _db = C._ctx(req, company_id, True)
    o = await req.json()
    with _db() as db:
        _tab(db)
        if o.get('padrao'):
            db.execute('DELETE FROM ctrl_bal_grupos_v372 WHERE company_id=?', (cid,))
            return {'salvo': True, 'padrao': True}
        gs = o.get('grupos')
        if not isinstance(gs, list) or len(gs) > MAX_GRUPOS:
            raise HTTPException(422, f'Envie de 0 a {MAX_GRUPOS} grupos')
        limpos, vistos = [], set()
        for g in gs:
            nome = re.sub(r'\s+', ' ', str((g or {}).get('nome') or '')).strip()[:80]
            if not nome:
                raise HTTPException(422, 'Grupo sem nome')
            if nome.upper() in vistos:
                raise HTTPException(422, f'Dois grupos com o nome "{nome}"')
            vistos.add(nome.upper())
            itens = []
            for i in (g.get('itens') or [])[:3000]:
                i = str(i).strip()
                if re.fullmatch(r'\d+(\.\d+)*', i) and i not in itens:
                    itens.append(i)
            limpos.append({'nome': nome, 'itens': itens})
        todos = [i for g in limpos for i in g['itens']]
        if len(todos) != len(set(todos)):
            raise HTTPException(422, 'A mesma conta está em dois grupos')
        db.execute('INSERT OR REPLACE INTO ctrl_bal_grupos_v372 VALUES (?,?,?)', (cid, json.dumps(limpos, ensure_ascii=False), C._agora()))
    return {'salvo': True, 'grupos': limpos}
