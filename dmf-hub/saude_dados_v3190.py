"""v3.0.190: Saldovera Saúde — guarda e painéis de Glosas, Contas sem retorno, Caixa projetado e Relatório do diretor.
Só sqlite3; sem FastAPI. Nada é lançado, baixado, cobrado nem pago: tudo são pontos para revisão e estimativas.

Tabelas (por empresa)
  saude_analises_v3190   Demonstrativo de Análise de Conta já lido e fechado (saude_v3190.ler_analise), sem dado de paciente
  saude_enviados_v3190   o que o hospital informa que enviou à operadora (lote/protocolo, data, valor)
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import convenios_dados_v3189 as G
import convenios_v3189 as C
import saude_v3190 as S

Z = Decimal('0')
CENT = Decimal('0.01')
PRAZO_REFERENCIA = 74          # dias; média de recebimento dos hospitais da Anahp no 1º tri/2026 (73,84). Só quando a empresa não tem histórico.
_saida = G._saida


def _agora():
    return datetime.now(timezone.utc).isoformat()


def _tabelas(db):
    G._tabelas(db)
    db.execute('''CREATE TABLE IF NOT EXISTS saude_analises_v3190 (company_id TEXT NOT NULL, registro_ans TEXT NOT NULL, numero TEXT NOT NULL,
        operadora TEXT NOT NULL, data_emissao TEXT NOT NULL, glosa TEXT NOT NULL, dados_json TEXT NOT NULL, sha256 TEXT NOT NULL,
        filename TEXT NOT NULL, importado_em TEXT NOT NULL, PRIMARY KEY(company_id, registro_ans, numero))''')
    db.execute('''CREATE TABLE IF NOT EXISTS saude_enviados_v3190 (id INTEGER PRIMARY KEY AUTOINCREMENT, company_id TEXT NOT NULL,
        registro_ans TEXT NOT NULL, operadora TEXT NOT NULL, lote TEXT NOT NULL DEFAULT '', protocolo TEXT NOT NULL DEFAULT '',
        data_envio TEXT NOT NULL, valor TEXT NOT NULL, obs TEXT NOT NULL DEFAULT '', por TEXT NOT NULL DEFAULT '', criado_em TEXT NOT NULL)''')


def _dec_json(o):
    if isinstance(o, list):
        return [_dec_json(x) for x in o]
    if isinstance(o, dict):
        return {k: (Decimal(v) if k in ('valor', 'informado', 'processado', 'liberado', 'glosa') and isinstance(v, str) else _dec_json(v))
                for k, v in o.items()}
    return o


# ------------------------------------------------------------------------------------------------ análise de conta
def importar_analise(db, cid, conteudo, filename=''):
    lidos = S.ler_analise(conteudo)
    _tabelas(db)
    sha = hashlib.sha256(bytes(conteudo)).hexdigest()
    prontos, novos, rep = [], 0, 0
    for d in lidos:
        js = G._para_json(d)
        r = db.execute('SELECT dados_json FROM saude_analises_v3190 WHERE company_id=? AND registro_ans=? AND numero=?',
                       (cid, d['operadora']['registro_ans'], d['numero'])).fetchone()
        if r and r[0] != js:
            raise G.Conflito(f'O demonstrativo de análise {d["numero"]} já foi importado com valores diferentes. '
                             'Exclua o anterior antes de importar este. Nada foi gravado.')
        prontos.append((d, js, bool(r)))
    for d, js, existe in prontos:
        if existe:
            rep += 1
            continue
        db.execute('INSERT INTO saude_analises_v3190 VALUES (?,?,?,?,?,?,?,?,?,?)',
                   (cid, d['operadora']['registro_ans'], d['numero'], d['operadora']['nome'], d['data_emissao'] or '',
                    str(d['glosa']), js, sha, str(filename or '')[:250], _agora()))
        novos += 1
    return {'novos': novos, 'repetidos': rep, 'sha256': sha,
            'demonstrativos': [{'operadora': d['operadora']['nome'] or d['operadora']['registro_ans'], 'numero': d['numero'],
                                'data_emissao': d['data_emissao'], 'glosa': str(d['glosa'])} for d, _, _ in prontos]}


def excluir_analise(db, cid, registro_ans, numero):
    _tabelas(db)
    return db.execute('DELETE FROM saude_analises_v3190 WHERE company_id=? AND registro_ans=? AND numero=?', (cid, registro_ans, numero)).rowcount


def analises(db, cid, inicio='0000-00-00', fim='9999-99-99'):
    _tabelas(db)
    out = []
    for js, fn in db.execute('''SELECT dados_json, filename FROM saude_analises_v3190 WHERE company_id=? AND data_emissao BETWEEN ? AND ?
            ORDER BY data_emissao, registro_ans, numero''', (cid, inicio, fim)):
        d = _dec_json(json.loads(js))
        d['arquivo'] = fn
        out.append(d)
    return out


def glosas_painel(db, cid, inicio, fim):
    dem = analises(db, cid, inicio, fim)
    mot = defaultdict(lambda: {'descricao': '', 'valor': Z, 'guias': 0, 'itens': 0, 'operadoras': set()})
    ops = defaultdict(lambda: {'operadora': '', 'registro_ans': '', 'demonstrativos': 0, 'informado': Z, 'liberado': Z, 'glosa': Z, 'motivo_maior': ''})
    procs = defaultdict(lambda: {'descricao': '', 'valor': Z, 'itens': 0})
    guias = []
    por_op_mot = defaultdict(lambda: defaultdict(lambda: Z))
    for d in dem:
        o = ops[d['operadora']['registro_ans']]
        o['operadora'] = d['operadora']['nome'] or d['operadora']['registro_ans']
        o['registro_ans'] = d['operadora']['registro_ans']
        o['demonstrativos'] += 1
        for k in ('informado', 'liberado', 'glosa'):
            o[k] += d[k]
        for m in d['motivos']:
            x = mot[m['codigo']]
            x['valor'] += m['valor']
            x['guias'] += m['guias']
            x['itens'] += m['itens']
            x['descricao'] = x['descricao'] or m['descricao']
            x['operadoras'].add(o['operadora'])
            por_op_mot[o['registro_ans']][m['codigo']] += m['valor']
        for p in d['procedimentos']:
            x = procs[p['codigo']]
            x['valor'] += p['valor']
            x['itens'] += p['itens']
            x['descricao'] = x['descricao'] or p['descricao']
        for g in d['guias_glosadas']:
            guias.append(dict(g, operadora=o['operadora'], demonstrativo=d['numero']))
    for ans, ms in por_op_mot.items():
        ops[ans]['motivo_maior'] = max(ms.items(), key=lambda kv: kv[1])[0] if ms else ''
    tot = {k: sum((d[k] for d in dem), Z) for k in ('informado', 'liberado', 'glosa')}
    lista_m = sorted(({'codigo': k, 'descricao': v['descricao'], 'valor': v['valor'], 'guias': v['guias'], 'itens': v['itens'],
                       'operadoras': sorted(v['operadoras']),
                       'pct': (v['valor'] * 100 / tot['glosa']).quantize(CENT) if tot['glosa'] else Z} for k, v in mot.items()),
                     key=lambda x: (-x['valor'], x['codigo']))
    lista_o = sorted(ops.values(), key=lambda x: (-x['glosa'], x['registro_ans']))
    for o in lista_o:
        o['glosa_pct'] = (o['glosa'] * 100 / o['informado']).quantize(CENT) if o['informado'] else Z
    # tendência: glosa sobre o apresentado nos 6 meses até o fim do período (todas as análises importadas)
    tendencia = []
    fim_d = date.fromisoformat(fim)
    for i in range(5, -1, -1):
        a, m = fim_d.year, fim_d.month - i
        while m <= 0:
            a, m = a - 1, m + 12
        ini_m = date(a, m, 1)
        fim_m = (date(a + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        dm = analises(db, cid, ini_m.isoformat(), fim_m.isoformat())
        inf = sum((d['informado'] for d in dm), Z)
        glo = sum((d['glosa'] for d in dm), Z)
        tendencia.append({'mes': f'{a:04d}-{m:02d}', 'informado': inf, 'glosa': glo,
                          'pct': (glo * 100 / inf).quantize(CENT) if inf else None})
    return _saida({'periodo': {'inicio': inicio, 'fim': fim}, 'totais': dict(tot, demonstrativos=len(dem),
                   glosa_pct=(tot['glosa'] * 100 / tot['informado']).quantize(CENT) if tot['informado'] else Z),
                   'motivos': lista_m, 'operadoras': lista_o,
                   'procedimentos': sorted(({'codigo': k, **v} for k, v in procs.items()), key=lambda x: -x['valor'])[:10],
                   'guias': sorted(guias, key=lambda g: -g['glosa'])[:200], 'tendencia': tendencia,
                   'demonstrativos': [{'operadora': d['operadora']['nome'] or d['operadora']['registro_ans'], 'registro_ans': d['operadora']['registro_ans'],
                                       'numero': d['numero'], 'data_emissao': d['data_emissao'], 'glosa': d['glosa'], 'arquivo': d.get('arquivo', '')} for d in dem]})


# ------------------------------------------------------------------------------------------------ enviados e sem retorno
def _valor_br(v):
    s = str(v if v is not None else '').replace('R$', '').replace('\xa0', '').replace(' ', '').strip()
    if not s:
        raise ValueError('Informe o valor.')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        d = Decimal(s).quantize(CENT)
    except InvalidOperation:
        raise ValueError(f'Valor inválido: {str(v)[:20]}.')
    if d <= 0:
        raise ValueError('O valor enviado precisa ser maior que zero.')
    return d


def _data_br(v):
    s = str(v or '').strip()
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', s)
    if m:
        s = f'{m.group(3)}-{m.group(2)}-{m.group(1)}'
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        raise ValueError(f'Data inválida: {str(v)[:20]}.')


def operadoras_conhecidas(db, cid):
    _tabelas(db)
    nomes = {}
    for t in ('conv_demonstrativos_v3189', 'saude_analises_v3190', 'saude_enviados_v3190'):
        for ans, nome in db.execute(f'SELECT registro_ans, operadora FROM {t} WHERE company_id=?', (cid,)):
            if nome or ans not in nomes:
                nomes[ans] = nome or nomes.get(ans, '')
    return [{'registro_ans': k, 'operadora': v} for k, v in sorted(nomes.items(), key=lambda kv: (kv[1] or kv[0]))]


def _uma_operadora(db, cid, ans, nome):
    ans = re.sub(r'\D', '', str(ans or ''))
    nome = str(nome or '').strip()[:120]
    if not ans and nome:
        for o in operadoras_conhecidas(db, cid):
            if o['operadora'].strip().upper() == nome.upper():
                ans = o['registro_ans']
                break
    if not ans:
        raise ValueError('Informe o registro ANS da operadora (6 dígitos) ou o nome de uma operadora já importada.')
    if len(ans) != 6:
        raise ValueError('O registro ANS tem 6 dígitos.')
    if not nome:
        nome = next((o['operadora'] for o in operadoras_conhecidas(db, cid) if o['registro_ans'] == ans), '')
    return ans, nome or ans


def adicionar_enviado(db, cid, o, por=''):
    _tabelas(db)
    ans, nome = _uma_operadora(db, cid, o.get('registro_ans'), o.get('operadora'))
    lote, prot = str(o.get('lote') or '').strip()[:40], str(o.get('protocolo') or '').strip()[:40]
    if not lote and not prot:
        raise ValueError('Informe o número do lote ou do protocolo.')
    dt, v = _data_br(o.get('data_envio')), _valor_br(o.get('valor'))
    if dt > date.today().isoformat():
        raise ValueError('A data de envio não pode ser futura.')
    dup = db.execute('SELECT id FROM saude_enviados_v3190 WHERE company_id=? AND registro_ans=? AND lote=? AND protocolo=?', (cid, ans, lote, prot)).fetchone()
    if dup:
        raise ValueError('Esse lote/protocolo já está na lista.')
    cur = db.execute('INSERT INTO saude_enviados_v3190 (company_id, registro_ans, operadora, lote, protocolo, data_envio, valor, obs, por, criado_em) VALUES (?,?,?,?,?,?,?,?,?,?)',
                     (cid, ans, nome, lote, prot, dt, str(v), str(o.get('obs') or '')[:300], por, _agora()))
    return {'id': cur.lastrowid}


def importar_enviados(db, cid, texto, por=''):
    """Planilha colada ou CSV com ponto e vírgula: operadora (nome ou registro ANS); lote; protocolo; data de envio; valor.
    Tudo ou nada: se uma linha estiver errada, nada é gravado e a resposta diz qual."""
    _tabelas(db)
    texto = str(texto or '').strip()
    if not texto:
        raise ValueError('Cole as linhas da planilha.')
    sep = '\t' if '\t' in texto.splitlines()[0] else ';'
    linhas = [l for l in csv.reader(io.StringIO(texto), delimiter=sep) if any(c.strip() for c in l)]
    if linhas and not re.search(r'\d', ''.join(linhas[0][3:5])):
        linhas = linhas[1:]                                     # cabeçalho
    if len(linhas) > 2000:
        raise ValueError('Até 2.000 linhas por vez.')
    db.execute('SAVEPOINT env')
    try:
        for i, l in enumerate(linhas, 1):
            l = (l + [''] * 5)[:5]
            op = l[0].strip()
            try:
                adicionar_enviado(db, cid, {'registro_ans': op if re.fullmatch(r'\d{6}', op) else '', 'operadora': '' if re.fullmatch(r'\d{6}', op) else op,
                                            'lote': l[1], 'protocolo': l[2], 'data_envio': l[3], 'valor': l[4]}, por)
            except ValueError as e:
                raise ValueError(f'Linha {i}: {e} Nada foi gravado.')
        db.execute('RELEASE env')
    except Exception:
        db.execute('ROLLBACK TO env')
        db.execute('RELEASE env')
        raise
    return {'novos': len(linhas)}


def excluir_enviado(db, cid, id_):
    _tabelas(db)
    return db.execute('DELETE FROM saude_enviados_v3190 WHERE company_id=? AND id=?', (cid, int(id_))).rowcount


def _retornos(db, cid):
    """O que a operadora já respondeu, por lote e por protocolo: demonstrativos de pagamento e de análise."""
    ret = {}
    for d in G.demonstrativos(db, cid, '0000-00-00', '9999-99-99'):
        ans = d['operadora']['registro_ans']
        for p in d['protocolos']:
            r = {'fonte': 'pagamento', 'demonstrativo': d['numero'], 'data': d['data_pagamento'], 'liberado': p['liberado'], 'glosa': p['glosa']}
            if p.get('protocolo'):
                ret[(ans, 'P:' + p['protocolo'])] = r
            if p.get('lote'):
                ret[(ans, 'L:' + p['lote'])] = r
    for d in analises(db, cid):
        ans = d['operadora']['registro_ans']
        for p in d['protocolos']:
            r = {'fonte': 'analise', 'demonstrativo': d['numero'], 'data': d['data_emissao'], 'liberado': p['liberado'], 'glosa': p['glosa']}
            for k in (('P:' + p['protocolo']) if p.get('protocolo') else None, ('L:' + p['lote']) if p.get('lote') else None):
                if k and (ans, k) not in ret:                      # o pagamento vale mais que a análise
                    ret[(ans, k)] = r
    return ret


def _pagos(db, cid):
    pg = set()
    for d in G.demonstrativos(db, cid, '0000-00-00', '9999-99-99'):
        for p in d['protocolos']:
            pg.add((d['operadora']['registro_ans'], p.get('protocolo') or '', p.get('lote') or ''))
    return pg


def analisados_sem_pagamento(db, cid, hoje):
    """Protocolos com análise de conta (valor liberado) e sem demonstrativo de pagamento que os cite."""
    pagos = _pagos(db, cid)
    prot_pagos = {(a, p) for a, p, _ in pagos if p}
    lote_pagos = {(a, l) for a, _, l in pagos if l}
    out = []
    for d in analises(db, cid):
        ans = d['operadora']['registro_ans']
        for p in d['protocolos']:
            if p['liberado'] <= 0 or (ans, p['protocolo']) in prot_pagos or (p.get('lote') and (ans, p['lote']) in lote_pagos):
                continue
            base = p.get('data_protocolo') or d['data_emissao']
            dias = (hoje - date.fromisoformat(base)).days if base else 0
            out.append({'operadora': d['operadora']['nome'] or ans, 'registro_ans': ans, 'demonstrativo': d['numero'], 'protocolo': p['protocolo'],
                        'lote': p.get('lote', ''), 'data_protocolo': base, 'data_analise': d['data_emissao'], 'liberado': p['liberado'],
                        'dias': dias, 'faixa': S.faixa(max(dias, 0))})
    return sorted(out, key=lambda x: -x['dias'])


def enviados(db, cid):
    _tabelas(db)
    return [{'id': r[0], 'registro_ans': r[1], 'operadora': r[2], 'lote': r[3], 'protocolo': r[4], 'data_envio': r[5], 'valor': Decimal(r[6]),
             'obs': r[7], 'por': r[8]} for r in db.execute(
        'SELECT id, registro_ans, operadora, lote, protocolo, data_envio, valor, obs, por FROM saude_enviados_v3190 WHERE company_id=? ORDER BY data_envio', (cid,))]


def retorno_painel(db, cid, hoje=None):
    hoje = hoje or date.today()
    env, faixas = S.envelhecer(enviados(db, cid), _retornos(db, cid), hoje)
    sem_pg = analisados_sem_pagamento(db, cid, hoje)
    f2 = {n: Z for n, _, _ in S.FAIXAS}
    for x in sem_pg:
        f2[x['faixa']] += x['liberado']
    por_op = defaultdict(lambda: {'operadora': '', 'registro_ans': '', 'sem_retorno': Z, 'sem_pagamento': Z, 'mais_90': Z})
    for e in env:
        if e['situacao'] == 'sem_retorno':
            o = por_op[e['registro_ans']]
            o.update(operadora=e['operadora'], registro_ans=e['registro_ans'])
            o['sem_retorno'] += e['valor']
            if e['faixa'] == 'mais_90':
                o['mais_90'] += e['valor']
    for x in sem_pg:
        o = por_op[x['registro_ans']]
        o.update(operadora=x['operadora'], registro_ans=x['registro_ans'])
        o['sem_pagamento'] += x['liberado']
        if x['faixa'] == 'mais_90':
            o['mais_90'] += x['liberado']
    tot_sr = sum(faixas.values(), Z)
    tot_sp = sum(f2.values(), Z)
    return _saida({'hoje': hoje.isoformat(), 'enviados': env, 'faixas_sem_retorno': faixas, 'analisados_sem_pagamento': sem_pg,
                   'faixas_sem_pagamento': f2, 'operadoras': sorted(por_op.values(), key=lambda o: -(o['sem_retorno'] + o['sem_pagamento'])),
                   'totais': {'sem_retorno': tot_sr, 'sem_pagamento': tot_sp, 'em_aberto': tot_sr + tot_sp,
                              'mais_90': faixas['mais_90'] + f2['mais_90'], 'enviados': len(env),
                              'respondidos': sum(1 for e in env if e['situacao'] == 'respondido')},
                   'operadoras_conhecidas': operadoras_conhecidas(db, cid)})


# ------------------------------------------------------------------------------------------------ caixa projetado
def movimentos_banco(db, cid):
    """Todos os movimentos dos extratos importados: (id, data, valor com sinal). E o último saldo de cada conta."""
    try:
        ups = db.execute("SELECT id, metadata_json FROM uploads WHERE company_id=? AND kind='bank'", (cid,)).fetchall()
    except sqlite3.OperationalError:
        return [], []
    movs, saldos = [], {}
    for uid, mj in ups:
        try:
            meta = json.loads(mj or '{}')
        except ValueError:
            meta = {}
        sf = meta.get('saldo_final') or {}
        v = G._valor(sf.get('valor')) if isinstance(sf, dict) else None
        dt = str(sf.get('data') or '')[:10] if isinstance(sf, dict) else ''
        if re.fullmatch(r'\d{2}/\d{2}/\d{4}', dt):
            dt = f'{dt[6:]}-{dt[3:5]}-{dt[:2]}'
        conta = str(meta.get('bank_id') or uid)
        if v is not None and len(dt) == 10 and (conta not in saldos or dt > saldos[conta]['data']):
            saldos[conta] = {'conta': conta, 'data': dt, 'saldo': v}
        r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
        for i, x in enumerate(json.loads(r[0]) if r else []):
            d, val = str(x.get('data') or '')[:10], G._valor(x.get('valor'))
            if len(d) == 10 and val is not None:
                movs.append((f'{uid}:{i}', d, val))
    return movs, sorted(saldos.values(), key=lambda s: s['conta'])


def _nome_contas(db, cid):
    try:
        return {r[0]: ' '.join(x for x in (r[1], r[2]) if x) for r in db.execute('SELECT id, name, account_number FROM bank_accounts WHERE company_id=?', (cid,))}
    except sqlite3.OperationalError:
        return {}


def caixa_painel(db, cid, hoje=None, saida_semanal=None, outras_semanal=None, prazo_padrao=None, semanas=12):
    hoje = hoje or date.today()
    movs, saldos = movimentos_banco(db, cid)
    nomes = _nome_contas(db, cid)
    saldo = sum((s['saldo'] for s in saldos), Z) if saldos else None
    data_saldo = max((s['data'] for s in saldos), default='')
    # médias dos últimos 90 dias do extrato (até a data do saldo)
    ref = date.fromisoformat(data_saldo) if data_saldo else hoje
    ini90 = (ref - timedelta(days=89)).isoformat()
    janela = [m for m in movs if ini90 <= m[1] <= ref.isoformat()]
    conv_ids = set()
    if janela:
        p = G.painel(db, cid, (ref - timedelta(days=95)).isoformat(), ref.isoformat())
        # créditos de convênio, inclusive os duvidosos (mais de um candidato), ficam fora de "outras entradas": a projeção não conta duas vezes
        conv_ids = {l['credito']['id'] for l in p['linhas'] if l.get('credito')} | {c['id'] for l in p['linhas'] for c in l.get('candidatos') or []}
    dias_hist = (ref - max(date.fromisoformat(min(m[1] for m in janela)), ref - timedelta(days=89))).days + 1 if janela else 0
    sem = Decimal(max(dias_hist, 1)) / 7
    media_saida = (sum((-m[2] for m in janela if m[2] < 0), Z) / sem).quantize(CENT) if janela else Z
    media_outras = (sum((m[2] for m in janela if m[2] > 0 and m[0] not in conv_ids), Z) / sem).quantize(CENT) if janela else Z
    premissas = {'saida_semanal': saida_semanal if saida_semanal is not None else media_saida,
                 'outras_entradas_semanal': outras_semanal if outras_semanal is not None else media_outras,
                 'saida_calculada': media_saida, 'outras_calculada': media_outras, 'dias_de_historico': dias_hist,
                 'saida_editada': saida_semanal is not None, 'outras_editada': outras_semanal is not None}
    # prazo e glosa históricos por operadora
    pares, hist = defaultdict(list), defaultdict(lambda: [Z, Z])
    for d in G.demonstrativos(db, cid, '0000-00-00', '9999-99-99'):
        ans = d['operadora']['registro_ans']
        for pr in d['protocolos']:
            if pr.get('data_protocolo'):
                pares[ans].append((pr['data_protocolo'], d['data_pagamento']))
        hist[ans][0] += d['informado']
        hist[ans][1] += d['glosa']
    padrao = int(prazo_padrao) if prazo_padrao else PRAZO_REFERENCIA
    prazos = {ans: S.prazo_mediano(ps) for ans, ps in pares.items()}

    def prazo(ans):
        return prazos.get(ans) or padrao

    def fator(ans):
        inf, glo = hist.get(ans, [Z, Z])
        return (1 - glo / inf) if inf else Decimal('1')
    entradas = []
    for d in G.demonstrativos(db, cid, hoje.isoformat(), '9999-99-99'):          # pagamento já anunciado para frente
        if d['a_receber'] > 0:
            entradas.append({'data': d['data_pagamento'], 'valor': d['a_receber'], 'origem': 'demonstrativo de pagamento',
                             'operadora': d['operadora']['nome'] or d['operadora']['registro_ans'], 'ref': d['numero'], 'base': 'anunciado'})
    for x in analisados_sem_pagamento(db, cid, hoje):
        dt = (date.fromisoformat(x['data_protocolo']) + timedelta(days=prazo(x['registro_ans']))).isoformat() if x['data_protocolo'] else hoje.isoformat()
        entradas.append({'data': dt, 'valor': x['liberado'], 'origem': 'analisado e não pago', 'operadora': x['operadora'], 'ref': x['protocolo'],
                         'base': f'liberado na análise; protocolo + {prazo(x["registro_ans"])} dias'})
    env, _ = S.envelhecer(enviados(db, cid), _retornos(db, cid), hoje)
    for e in env:
        if e['situacao'] != 'sem_retorno':
            continue
        f = fator(e['registro_ans'])
        dt = (date.fromisoformat(e['data_envio']) + timedelta(days=prazo(e['registro_ans']))).isoformat()
        entradas.append({'data': dt, 'valor': (e['valor'] * f).quantize(CENT), 'origem': 'enviado sem retorno', 'operadora': e['operadora'],
                         'ref': e['protocolo'] or e['lote'], 'base': f'enviado − glosa histórica ({str(((1 - f) * 100).quantize(CENT)).replace(".", ",")}%); envio + {prazo(e["registro_ans"])} dias'})
    proj = S.projetar_caixa(saldo, hoje.isoformat(), entradas, premissas['saida_semanal'], premissas['outras_entradas_semanal'], semanas)
    vencidas = [e for e in entradas if e['data'] < hoje.isoformat()]
    return _saida({'hoje': hoje.isoformat(), 'saldo': {'valor': saldo, 'data': data_saldo,
                   'contas': [dict(s, nome=nomes.get(s['conta'], '')) for s in saldos],
                   'defasagem_dias': (hoje - date.fromisoformat(data_saldo)).days if data_saldo else None},
                   'premissas': dict(premissas, prazo_padrao=padrao, prazo_padrao_editado=bool(prazo_padrao),
                                     prazos=[{'registro_ans': k, 'dias': v, 'amostras': len(pares[k])} for k, v in sorted(prazos.items()) if v]),
                   'entradas': sorted(entradas, key=lambda e: e['data']), 'entradas_atrasadas': len(vencidas),
                   'total_entradas': sum((e['valor'] for e in entradas), Z),
                   **proj})


# ------------------------------------------------------------------------------------------------ relatório do diretor
def relatorio(db, cid, inicio, fim, hoje=None):
    hoje = hoje or date.today()
    conv = G.painel(db, cid, inicio, fim)
    glo = glosas_painel(db, cid, inicio, fim)
    ret = retorno_painel(db, cid, hoje)
    cx = caixa_painel(db, cid, hoje)
    return {'periodo': {'inicio': inicio, 'fim': fim}, 'gerado_em': hoje.isoformat(),
            'convenios': {'totais': conv['totais'], 'operadoras': conv['operadoras'], 'retencoes': conv['retencoes'], 'extrato': conv['extrato']},
            'glosas': {'totais': glo['totais'], 'motivos': glo['motivos'][:5], 'operadoras': glo['operadoras'], 'tendencia': glo['tendencia'],
                       'procedimentos': glo['procedimentos'][:5]},
            'retorno': {'totais': ret['totais'], 'faixas_sem_retorno': ret['faixas_sem_retorno'], 'faixas_sem_pagamento': ret['faixas_sem_pagamento'],
                        'operadoras': ret['operadoras'][:8]},
            'caixa': {'saldo': cx['saldo'], 'menor': cx['menor'], 'negativas': cx['negativas'], 'semanas': cx['semanas'],
                      'premissas': {k: cx['premissas'][k] for k in ('saida_semanal', 'outras_entradas_semanal', 'prazo_padrao', 'dias_de_historico')}}}
