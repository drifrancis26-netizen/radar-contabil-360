"""v3.0.114 — DRE por centro de custo (caso da Rede Longevus, mas vale para qualquer empresa que use CC no resultado).

O Balancete da Domínio não traz centro de custo. A fonte com CC é o arquivo de lançamentos em lote (leiaute 11758:
data;débito;crédito;valor;;histórico;inicia lote;;CC débito;CC crédito) — o mesmo que vai para a Domínio. Aqui ele é
importado, conferido (cada lote fecha; conta existe no plano) e usado só para abrir o resultado por centro de custo.
O saldo continua vindo do Balancete: a conferência mostra, conta a conta, se a soma dos centros de custo bate com o
movimento do Balancete do período. Nada é lançado; o arquivo original fica guardado."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import company_record, only

router = APIRouter(prefix='/api/v13')
Z = Decimal('0')
SEM = 'sem'          # linhas de resultado sem centro de custo
MAX_BYTES = 20 * 1024 * 1024


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS dre_cc_arquivos_v3114 (
        company_id TEXT NOT NULL, sha256 TEXT NOT NULL, nome TEXT NOT NULL, inicio TEXT NOT NULL, fim TEXT NOT NULL,
        linhas_json TEXT NOT NULL, importado_em TEXT NOT NULL, por TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (company_id, sha256))''')
    # v3.0.141: arquivos que cobrem o período inteiro (Razão com centro de custo): valem para todos os dias de início a fim
    db.execute('CREATE TABLE IF NOT EXISTS dre_cc_completos_v3141 (company_id TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY (company_id, sha256))')


def _iso(d: str) -> str:
    return f'{d[6:10]}-{d[3:5]}-{d[0:2]}' if re.fullmatch(r'\d\d/\d\d/\d{4}', d or '') else ''


def ler(raw: bytes) -> dict:
    """Lê o TXT 11758. Devolve {'linhas': [[data_iso, conta, 'D'|'C', valor, cc, historico]], 'inicio','fim','lotes'}.
    Recusa (ValueError) se algum lote não fechar ou a linha estiver fora do leiaute."""
    try:
        txt = raw.decode('utf-8')
    except UnicodeDecodeError:
        txt = raw.decode('cp1252', errors='replace')
    linhas, lotes, atual, erros = [], [], None, []
    for n, ln in enumerate(txt.splitlines(), 1):
        if not ln.strip():
            continue
        f = ln.split(';')
        if len(f) < 8 or not re.fullmatch(r'\d\d/\d\d/\d{4}', f[0].strip()):
            erros.append(f'linha {n}: fora do leiaute (data;débito;crédito;valor;;histórico;lote;;CC débito;CC crédito)')
            continue
        f += [''] * (10 - len(f))
        try:
            v = Decimal(f[3].strip().replace('.', '').replace(',', '.'))
        except InvalidOperation:
            erros.append(f'linha {n}: valor inválido "{f[3]}"'); continue
        if v <= 0:
            erros.append(f'linha {n}: valor deve ser positivo'); continue
        deb, cre = f[1].strip(), f[2].strip()
        if not deb and not cre:
            erros.append(f'linha {n}: sem conta de débito nem de crédito'); continue
        if f[6].strip() == '1' or atual is None:
            atual = {'linha': n, 'saldo': Z}; lotes.append(atual)
        data, hist = _iso(f[0].strip()), f[5].strip()[:200]
        if deb:
            linhas.append([data, deb, 'D', str(v), f[8].strip(), hist]); atual['saldo'] += v
        if cre:
            linhas.append([data, cre, 'C', str(v), f[9].strip(), hist]); atual['saldo'] -= v
    abertos = [l for l in lotes if l['saldo'] != 0]
    erros += [f'lote que começa na linha {l["linha"]} não fecha (diferença {l["saldo"]})' for l in abertos[:10]]
    if erros:
        raise ValueError('; '.join(erros[:12]))
    if not linhas:
        raise ValueError('Arquivo sem lançamentos')
    datas = sorted(l[0] for l in linhas)
    return {'linhas': linhas, 'inicio': datas[0], 'fim': datas[-1], 'lotes': len(lotes)}


def _plano(db, cid, version):
    return {str(c): {'cls': str(cl or ''), 'desc': d or '', 'a': bool(a)} for c, cl, d, a in db.execute(
        'SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, version))}


def _linhas_periodo(db, cid, ini_iso, fim_iso):
    """Lançamentos dos arquivos importados dentro do período. Se dois arquivos cobrirem o mesmo dia, vale o mais recente
    para esse dia (reimportar um mês corrigido substitui o anterior). v3.0.141: o Razão com centro de custo cobre todos os
    dias do período dele (mesmo os sem lançamento de resultado), então substitui os arquivos de lote desses dias."""
    _schema(db)
    from datetime import date, timedelta
    completos = {r[0] for r in db.execute('SELECT sha256 FROM dre_cc_completos_v3141 WHERE company_id=?', (cid,))}
    dono = {}
    arqs = db.execute('SELECT sha256,linhas_json,importado_em,inicio,fim FROM dre_cc_arquivos_v3114 WHERE company_id=? ORDER BY importado_em', (cid,)).fetchall()
    por_sha = {}
    for sha, lj, em, ini, fim in arqs:
        ls = json.loads(lj); por_sha[sha] = ls
        dias = {l[0] for l in ls}
        if sha in completos and re.fullmatch(r'\d{4}-\d{2}-\d{2}', ini or '') and re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim or ''):
            d, f = date.fromisoformat(ini), date.fromisoformat(fim)
            while d <= f:
                dias.add(d.isoformat()); d += timedelta(days=1)
        for d in dias:
            dono[d] = sha
    return [l for sha, ls in por_sha.items() for l in ls if ini_iso <= l[0] <= fim_iso and dono.get(l[0]) == sha]


def _norm(t):
    import unicodedata
    t = unicodedata.normalize('NFKD', str(t or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', t).strip().upper()


def ler_cadastro(raw: bytes) -> list:
    """v3.0.141: relatório "Centros de Custos" da Domínio (PDF): [{'code', 'nome', 'depto'}]. Confere com o total impresso
    ("Total de centros de custos listados: N"). ValueError se não for esse relatório ou se a contagem não bater."""
    import razao_dominio as RD
    linhas = [ln for pg in RD.paginas(raw) for ln in pg]
    textos = [' '.join(t for _, _, t in ln['runs']) for ln in linhas]
    if not any(t.strip().upper() == 'CENTROS DE CUSTOS' for t in textos):
        raise ValueError('não é o relatório "Centros de Custos" da Domínio')
    out, total = [], None
    for ln, t in zip(linhas, textos):
        m = re.search(r'Total de centros de custos listados:\s*(\d+)', t)
        if m:
            total = int(m.group(1)); continue
        r = [x for _, _, x in ln['runs']]
        if len(r) >= 2 and re.fullmatch(r'\d{1,9}', r[0]) and not r[1].startswith('Descri'):
            depto = ' '.join(r[3:]) if len(r) >= 4 and re.fullmatch(r'\d{1,9}', r[2]) else ' '.join(r[2:])
            out.append({'code': r[0], 'nome': re.sub(r'\s+', ' ', r[1]).strip()[:60], 'depto': depto.strip()[:60]})
    if not out:
        raise ValueError('nenhum centro de custo encontrado no relatório')
    if total is not None and total != len(out):
        raise ValueError(f'o relatório diz {total} centros e foram lidos {len(out)}')
    return out


def gravar_cadastro(db, cid, cad):
    """Grava o cadastro no mesmo lugar dos setores (Provisões/Conciliação usam a mesma lista). O nome da Domínio prevalece."""
    import notas_mv_v353 as NM
    NM.mais_setores(db, cid, [])
    for c in cad:
        db.execute('INSERT OR REPLACE INTO notas_setores_v359 VALUES (?,?,?,?)', (cid, c['code'], c['nome'].upper(), _agora()))
    return len(cad)


def gravar_razao(db, cid, lido, nome, sha):
    """v3.0.141: Razão da Domínio emitido com quebra por centro de custo → lançamentos com CC das contas de resultado (3 e 4),
    no mesmo formato do arquivo de lote 11758. O nome do centro no Razão é casado com o cadastro (sem acento/maiúsculas);
    nome sem código no cadastro recusa o arquivo (nada é gravado). "Sem Centro de Custo" fica sem código."""
    import razao_dominio as RD
    if not lido['metadata'].get('por_centro'):
        raise ValueError('o Razão não foi emitido com quebra por centro de custo')
    if not lido.get('conferido'):
        raise ValueError('a leitura do Razão não fechou com os saldos do relatório')
    _schema(db)
    cad = {}
    for code, nm in db.execute('SELECT code,nome FROM notas_setores_v359 WHERE company_id=?', (cid,)) if _tem(db, 'notas_setores_v359') else []:
        cad.setdefault(_norm(nm), set()).add(code)
    linhas, faltam, ambiguos = [], set(), set()
    for c in lido['contas']:
        if str(c['classificacao'])[:1] not in ('3', '4'):
            continue
        ctr = c.get('centro') or ''
        if not ctr or RD.SEM_CENTRO.match(ctr):
            code = ''
        else:
            cs = cad.get(_norm(ctr), set())
            if len(cs) != 1:
                (ambiguos if cs else faltam).add(ctr); continue
            code = next(iter(cs))
        for e in c['lancamentos']:
            d = _iso(e['data'])
            if e['debito']:
                linhas.append([d, c['codigo'], 'D', str(e['debito']), code, (e['historico'] or '')[:200]])
            if e['credito']:
                linhas.append([d, c['codigo'], 'C', str(e['credito']), code, (e['historico'] or '')[:200]])
    if faltam or ambiguos:
        raise ValueError(('centros do Razão sem código no cadastro: ' + ', '.join(sorted(faltam)) + '. ' if faltam else '')
                         + ('centros com o mesmo nome no cadastro: ' + ', '.join(sorted(ambiguos)) + '. ' if ambiguos else '')
                         + 'Importe o relatório "Centros de Custos" da Domínio (mesmo botão) e depois o Razão de novo')
    ini, fim = _iso(lido['metadata']['inicio']), _iso(lido['metadata']['fim'])
    if not ini or not fim:
        raise ValueError('o Razão não traz o período')
    db.execute('INSERT OR REPLACE INTO dre_cc_arquivos_v3114 VALUES (?,?,?,?,?,?,?,?)',
               (cid, sha, str(nome)[:200], ini, fim, json.dumps(linhas, ensure_ascii=False), _agora(), ''))
    db.execute('INSERT OR REPLACE INTO dre_cc_completos_v3141 VALUES (?,?)', (cid, sha))
    centros = {l[4] for l in linhas if l[4]}
    return {'inicio': ini, 'fim': fim, 'linhas': len(linhas), 'centros': len(centros),
            'resultado_sem_cc': sum(1 for l in linhas if not l[4])}


def _tem(db, t):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())


def _e_resultado(cls):
    return cls[:1] in ('3', '4')


def movimento_por_cc(db, cid, version, base):
    """{cc: {conta: [débito, crédito]}} das contas de resultado no período do Balancete escolhido."""
    ini, fim = _iso(base.get('start') or ''), _iso(base.get('end') or '')
    plano = _plano(db, cid, version)
    out, fora = {}, set()
    for data, conta, lado, v, cc, h in _linhas_periodo(db, cid, ini, fim):
        p = plano.get(conta)
        if not p:
            fora.add(conta); continue
        if not _e_resultado(p['cls']):
            continue
        m = out.setdefault(cc or SEM, {}).setdefault(conta, [Z, Z])
        m[0 if lado == 'D' else 1] += Decimal(v)
    return out, plano, sorted(fora)


def registro(db, cid, version, base, cc):
    """'Balancete' só do centro de custo, no formato que demonstrativos_v1.montar espera."""
    mov, plano, _ = movimento_por_cc(db, cid, version, base)
    contas = mov.get(cc, {})
    por_cls = {p['cls']: c for c, p in plano.items() if p['cls']}
    soma = {}
    rows = []
    for conta, (d, c) in contas.items():
        cls = plano[conta]['cls']
        rows.append({'codigo': conta, 'classificacao': cls, 'descricao': plano[conta]['desc'], 'debito': str(d), 'credito': str(c),
                     'analitica': 'SIM'})
        partes = cls.split('.')
        for i in range(1, len(partes)):
            pre = '.'.join(partes[:i])
            s = soma.setdefault(pre, [Z, Z]); s[0] += d; s[1] += c
    for pre, (d, c) in soma.items():
        cod = por_cls.get(pre, 'S' + pre)
        rows.append({'codigo': cod, 'classificacao': pre, 'descricao': plano.get(cod, {}).get('desc', pre), 'debito': str(d), 'credito': str(c),
                     'analitica': 'NAO'})
    meta = dict((base['_data'].get('metadata') or {}))
    meta['warnings'] = []
    return {'metadata': meta, 'rows': rows}


def centros_nomes(db, cid):
    """Nomes dos CCs: cadastro do Saldovera (setores do MV / CCs incluídos à mão) e, para o que faltar, o nome que vem
    no histórico dos lançamentos (ex.: "FOLHA 09/2026 ... - CC 11 FARMACIA GERAL")."""
    nomes = {}
    try:
        import centro_custo_conc_v3104 as CCC
        nomes = {c['code']: c['nome'] for c in CCC.centros(db, cid) if c.get('nome')}
    except Exception:
        pass
    try:                                    # v3.0.141: cadastro importado da Domínio, mesmo sem notas/conciliação
        if _tem(db, 'notas_setores_v359'):
            for c, nm in db.execute('SELECT code,nome FROM notas_setores_v359 WHERE company_id=?', (cid,)):
                if nm and not nomes.get(c):
                    nomes[c] = nm
    except Exception:
        pass
    try:
        _schema(db)
        vistos = {}
        for (lj,) in db.execute('SELECT linhas_json FROM dre_cc_arquivos_v3114 WHERE company_id=?', (cid,)):
            for l in json.loads(lj):
                m = re.search(r'\bCC\s+(\d{1,4})\s+([A-ZÀ-Ú0-9][A-ZÀ-Ú0-9 /().&-]{2,60})$', (l[5] or '').upper())
                if m and m.group(1) == (l[4] or m.group(1)):
                    vistos.setdefault(m.group(1), {}).setdefault(m.group(2).strip(), 0)
                    vistos[m.group(1)][m.group(2).strip()] += 1
        for cc, ns in vistos.items():
            if not nomes.get(cc):
                nomes[cc] = max(ns.items(), key=lambda kv: kv[1])[0]
    except Exception:
        pass
    return nomes


def resumo(db, cid, version, base):
    """Resultado por centro de custo + conferência com o movimento do Balancete."""
    mov, plano, fora = movimento_por_cc(db, cid, version, base)
    nomes = centros_nomes(db, cid)
    lista = []
    for cc, contas in mov.items():
        rec = sum((c - d for k, (d, c) in contas.items() if plano[k]['cls'].startswith('3')), Z)
        cus = sum((d - c for k, (d, c) in contas.items() if plano[k]['cls'].startswith('4')), Z)
        lista.append({'cc': cc, 'nome': 'Sem centro de custo' if cc == SEM else nomes.get(cc, ''), 'receitas': str(rec),
                      'custos_despesas': str(cus), 'resultado': str(rec - cus), 'contas': len(contas)})
    lista.sort(key=lambda x: (x['cc'] == SEM, Decimal(x['resultado'])))
    # conferência: soma dos CCs × movimento do Balancete, por conta analítica de resultado
    tot = {}
    for contas in mov.values():
        for k, (d, c) in contas.items():
            t = tot.setdefault(k, [Z, Z]); t[0] += d; t[1] += c
    bal = {}
    for r in (base['_data'].get('rows') or []):
        cls = str(r.get('classificacao') or '')
        if not _e_resultado(cls) or r.get('analitica') == 'NAO':
            continue
        try:
            bal[str(r.get('codigo'))] = (Decimal(str(r.get('debito') or 0)), Decimal(str(r.get('credito') or 0)), cls, r.get('descricao') or '')
        except InvalidOperation:
            continue
    # só analíticas do plano (o Balancete traz as sintéticas também)
    bal = {k: v for k, v in bal.items() if plano.get(k, {}).get('a', True) or k in tot}
    difs = []
    for k in set(bal) | set(tot):
        bd, bc, cls, desc = bal.get(k, (Z, Z, plano.get(k, {}).get('cls', ''), plano.get(k, {}).get('desc', '')))
        if k not in bal and k in plano and not plano[k]['a']:
            continue
        td, tc = tot.get(k, [Z, Z])
        if (bd - bc) != (td - tc):
            difs.append({'conta': k, 'cls': cls, 'desc': desc, 'balancete': str(bd - bc), 'centros': str(td - tc), 'diferenca': str((td - tc) - (bd - bc))})
    difs.sort(key=lambda x: -abs(Decimal(x['diferenca'])))
    tem = bool(mov)
    return {'tem_dados': tem, 'centros': lista, 'nomes': nomes,
            'conferencia': {'ok': tem and not difs, 'contas_com_diferenca': len(difs), 'itens': difs[:40],
                            'resultado_balancete': str(sum((v[1] - v[0] for v in bal.values()), Z)),
                            'resultado_centros': str(sum((c - d for v in mov.values() for d, c in v.values()), Z))},
            'contas_fora_do_plano': fora[:20]}


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


@router.get('/company/{company_id}/dre-cc')
def info(company_id: str, req: Request, balancete: str = ''):
    _local(req, False); cid = only(company_id)
    import demonstrativos_v1 as DV
    version = DV._plan_active_or_empty(cid)
    with _db() as db:
        _schema(db)
        arqs = [{'sha': s, 'nome': n, 'inicio': i, 'fim': f, 'linhas': len(json.loads(lj)), 'importado_em': em, 'por': p}
                for s, n, i, f, lj, em, p in db.execute('SELECT sha256,nome,inicio,fim,linhas_json,importado_em,por FROM dre_cc_arquivos_v3114 '
                                                         'WHERE company_id=? ORDER BY inicio', (cid,))]
        base, _, _, bals = DV._ctx(db, cid, version, balancete, '')
        r = resumo(db, cid, version, base) if base and arqs else None
        import centro_custo_conc_v3104 as CCC
        usa_cc = CCC.modo(db, cid)
    return {'arquivos': arqs, 'resumo': r, 'usa_cc': bool(usa_cc) or bool(arqs),
            'periodo': {'inicio': base.get('start'), 'fim': base.get('end')} if base else None}


@router.post('/company/{company_id}/dre-cc/importar')
async def importar(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    form = await req.form(max_files=1, max_fields=2)
    try:
        up = form.get('file')
        if not up:
            raise HTTPException(422, 'Escolha o arquivo de lançamentos (.txt)')
        raw = await up.read(MAX_BYTES + 1)
        nome = str(up.filename or 'lancamentos.txt')[:200]
    finally:
        await form.close()
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, 'Arquivo acima de 20 MB')
    if raw[:5] == b'%PDF-':
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(_importar_pdf, cid, raw, nome)
    try:
        lido = ler(raw)
    except ValueError as e:
        raise HTTPException(422, f'Arquivo recusado: {e}. Nada foi gravado.')
    import demonstrativos_v1 as DV
    version = DV._plan_active_or_empty(cid)
    sha = hashlib.sha256(raw).hexdigest()
    with _db() as db:
        _schema(db); company_record(db, cid)
        plano = _plano(db, cid, version)
        fora = sorted({l[1] for l in lido['linhas'] if l[1] not in plano})
        if plano and fora:
            raise HTTPException(422, f'{len(fora)} conta(s) do arquivo não existem no plano de contas importado '
                                     f'({", ".join(fora[:8])}). Importe o plano atualizado antes. Nada foi gravado.')
        sem_cc = sum(1 for l in lido['linhas'] if l[1] in plano and _e_resultado(plano[l[1]]['cls']) and not l[4])
        try:
            import usuarios_v210 as U
            u = U.usuario_da_sessao(req) if U.servidor() else None
            por = (u or {}).get('nome') or ''
        except Exception:
            por = ''
        db.execute('INSERT OR REPLACE INTO dre_cc_arquivos_v3114 VALUES (?,?,?,?,?,?,?,?)',
                   (cid, sha, nome, lido['inicio'], lido['fim'], json.dumps(lido['linhas'], ensure_ascii=False), _agora(), por))
    try:
        import hub_api
        pasta = hub_api.STORE / 'dre_cc' / cid; pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f'{sha}.txt').write_bytes(raw)          # original guardado como veio
    except Exception:
        pass
    return {'saved': True, 'inicio': lido['inicio'], 'fim': lido['fim'], 'lotes': lido['lotes'], 'linhas': len(lido['linhas']),
            'resultado_sem_cc': sem_cc}


def _importar_pdf(cid, raw, nome):
    """v3.0.141: PDF da Domínio — relatório "Centros de Custos" (cadastro) ou "Razão" emitido com quebra por centro de custo."""
    import razao_dominio as RD
    sha = hashlib.sha256(raw).hexdigest()
    try:
        cad = ler_cadastro(raw)
    except ValueError as e:
        cad, erro_cad = None, str(e)
    if cad is not None:
        with _db() as db:
            company_record(db, cid)
            n = gravar_cadastro(db, cid, cad)
        return {'saved': True, 'tipo': 'cadastro', 'centros': n}
    if 'não é o relatório' not in erro_cad:
        raise HTTPException(422, f'Cadastro de centros de custos recusado: {erro_cad}. Nada foi gravado.')
    try:
        lido = RD.ler(raw)
    except Exception:
        raise HTTPException(422, 'PDF não reconhecido. Use o relatório "Razão" da Domínio emitido com quebra por centro de custo '
                                 'ou o relatório "Centros de Custos". Nada foi gravado.')
    with _db() as db:
        cnpj, _ = company_record(db, cid)
        if lido['metadata'].get('cnpj') and cnpj and lido['metadata']['cnpj'] != re.sub(r'\D', '', cnpj):
            raise HTTPException(409, 'O Razão é de outro CNPJ. Confira a empresa antes de importar. Nada foi gravado.')
        if not lido['conferido']:
            raise HTTPException(422, {'mensagem': 'A leitura do Razão não fechou com os saldos do relatório; nada foi gravado.', 'avisos': lido['avisos'][:20]})
        try:
            r = gravar_razao(db, cid, lido, nome, sha)
        except ValueError as e:
            raise HTTPException(422, f'Razão recusado: {e}. Nada foi gravado.')
    try:
        import hub_api
        pasta = hub_api.STORE / 'dre_cc' / cid; pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f'{sha}.pdf').write_bytes(raw)          # original guardado como veio
    except Exception:
        pass
    return {'saved': True, 'tipo': 'razao', **r}


@router.delete('/company/{company_id}/dre-cc/arquivos/{sha}')
def excluir(company_id: str, sha: str, req: Request):
    _local(req); cid = only(company_id)
    if not re.fullmatch(r'[0-9a-f]{64}', sha):
        raise HTTPException(422, 'Arquivo inválido')
    with _db() as db:
        _schema(db)
        if not db.execute('DELETE FROM dre_cc_arquivos_v3114 WHERE company_id=? AND sha256=?', (cid, sha)).rowcount:
            raise HTTPException(404, 'Arquivo não encontrado')
    return {'excluido': True}
