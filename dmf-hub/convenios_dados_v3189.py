"""v3.0.189 (em construção): Convênios — guarda dos demonstrativos e montagem do painel. Só sqlite3; sem FastAPI.

Tabelas (por empresa):
  conv_demonstrativos_v3189   um Demonstrativo de Pagamento TISS já lido e fechado (convenios_v3189.ler_demonstrativo)
  conv_decisoes_v3189         a confirmação da pessoa: "recebido" (com ou sem o crédito do banco apontado) ou "cobrar"

Regras
  - O original (XML) é guardado em disco pela rota, sem alteração; aqui fica o sha256 dele.
  - Importar de novo o mesmo arquivo não duplica. Mesmo número de demonstrativo com valores diferentes é recusado:
    a pessoa exclui o antigo antes (nada é sobrescrito em silêncio).
  - "Recebido" automático é só indício (um único crédito de mesmo valor perto da data). Confirmado é sempre humano.
  - "Em aberto" (o número principal) = não localizado + o que falta dos pagamentos a menor e dos marcados para cobrar.
  - Sem extrato do banco cobrindo a data do pagamento, a situação é "sem extrato", nunca "não localizado".
  - Nada é lançado nem baixado.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import convenios_v3189 as C

Z = Decimal('0')
CENT = Decimal('0.01')
DIAS_ANTES, DIAS_DEPOIS = 1, 5
_VALORES = ('informado', 'processado', 'liberado', 'glosa', 'debitos', 'creditos', 'a_receber')


class Conflito(ValueError):
    """Já existe um demonstrativo com o mesmo número e valores diferentes."""


def _tabelas(db):
    db.execute('''CREATE TABLE IF NOT EXISTS conv_demonstrativos_v3189 (company_id TEXT NOT NULL, registro_ans TEXT NOT NULL,
        numero TEXT NOT NULL, operadora TEXT NOT NULL, data_pagamento TEXT NOT NULL, a_receber TEXT NOT NULL,
        dados_json TEXT NOT NULL, sha256 TEXT NOT NULL, filename TEXT NOT NULL, importado_em TEXT NOT NULL,
        PRIMARY KEY(company_id, registro_ans, numero))''')
    db.execute('''CREATE TABLE IF NOT EXISTS conv_decisoes_v3189 (company_id TEXT NOT NULL, registro_ans TEXT NOT NULL,
        numero TEXT NOT NULL, situacao TEXT NOT NULL, credito_ref TEXT NOT NULL DEFAULT '', obs TEXT NOT NULL DEFAULT '',
        por TEXT NOT NULL DEFAULT '', em TEXT NOT NULL, PRIMARY KEY(company_id, registro_ans, numero))''')


def saude_ativa(db, cid):
    """A empresa abre direto no Saldovera Saúde? (interruptor por empresa; padrão: não)"""
    db.execute('CREATE TABLE IF NOT EXISTS saude_empresas_v3189 (company_id TEXT PRIMARY KEY, ativa INTEGER NOT NULL, em TEXT NOT NULL)')
    r = db.execute('SELECT ativa FROM saude_empresas_v3189 WHERE company_id=?', (cid,)).fetchone()
    return bool(r and r[0])


def saude_definir(db, cid, ativa):
    saude_ativa(db, cid)
    db.execute('INSERT INTO saude_empresas_v3189 VALUES (?,?,?) ON CONFLICT(company_id) DO UPDATE SET ativa=excluded.ativa, em=excluded.em',
               (cid, 1 if ativa else 0, datetime.now(timezone.utc).isoformat()))
    return {'ativa': bool(ativa)}


def _para_json(d):
    def conv(o):
        if isinstance(o, Decimal):
            return str(o)
        if isinstance(o, dict):
            return {k: conv(v) for k, v in o.items()}
        if isinstance(o, list):
            return [conv(v) for v in o]
        return o
    return json.dumps(conv(d), ensure_ascii=False, sort_keys=True)


def _de_json(s):
    d = json.loads(s)
    for k in _VALORES:
        d[k] = Decimal(d[k])
    for p in d['protocolos']:
        for k in ('informado', 'processado', 'liberado', 'glosa'):
            p[k] = Decimal(p[k])
    for a in d['ajustes']:
        a['valor'] = Decimal(a['valor'])
    return d


def importar(db, cid, conteudo, filename=''):
    """Lê, confere o fechamento e guarda. Devolve {'novos', 'repetidos', 'sha256', 'demonstrativos': [...]}.
    Levanta convenios_v3189.ArquivoRecusado (arquivo ruim) ou Conflito (mesmo número, valores diferentes)."""
    lidos = C.ler_demonstrativo(conteudo)
    _tabelas(db)
    sha = hashlib.sha256(bytes(conteudo)).hexdigest()
    agora = datetime.now(timezone.utc).isoformat()
    novos = repetidos = 0
    preparados = []
    for d in lidos:
        js = _para_json(d)
        r = db.execute('SELECT dados_json FROM conv_demonstrativos_v3189 WHERE company_id=? AND registro_ans=? AND numero=?',
                       (cid, d['operadora']['registro_ans'], d['numero'])).fetchone()
        if r and r[0] != js:
            raise Conflito(f'O demonstrativo {d["numero"]} da operadora {d["operadora"]["nome"] or d["operadora"]["registro_ans"]} '
                           'já foi importado com valores diferentes. Exclua o anterior antes de importar este. Nada foi gravado.')
        preparados.append((d, js, bool(r)))
    for d, js, existe in preparados:
        if existe:
            repetidos += 1
            continue
        db.execute('INSERT INTO conv_demonstrativos_v3189 VALUES (?,?,?,?,?,?,?,?,?,?)',
                   (cid, d['operadora']['registro_ans'], d['numero'], d['operadora']['nome'], d['data_pagamento'],
                    str(d['a_receber']), js, sha, str(filename or '')[:250], agora))
        novos += 1
    return {'novos': novos, 'repetidos': repetidos, 'sha256': sha,
            'demonstrativos': [{'operadora': d['operadora']['nome'] or d['operadora']['registro_ans'], 'numero': d['numero'],
                                'data_pagamento': d['data_pagamento'], 'a_receber': str(d['a_receber'])} for d, _, _ in preparados]}


def excluir(db, cid, registro_ans, numero):
    _tabelas(db)
    n = db.execute('DELETE FROM conv_demonstrativos_v3189 WHERE company_id=? AND registro_ans=? AND numero=?',
                   (cid, registro_ans, numero)).rowcount
    db.execute('DELETE FROM conv_decisoes_v3189 WHERE company_id=? AND registro_ans=? AND numero=?', (cid, registro_ans, numero))
    return n


def demonstrativos(db, cid, inicio, fim):
    _tabelas(db)
    rs = db.execute('''SELECT dados_json, filename, importado_em FROM conv_demonstrativos_v3189
        WHERE company_id=? AND data_pagamento BETWEEN ? AND ? ORDER BY data_pagamento, registro_ans, numero''', (cid, inicio, fim)).fetchall()
    out = []
    for js, fn, em in rs:
        d = _de_json(js)
        d['arquivo'], d['importado_em'] = fn, em
        out.append(d)
    return out


def _valor(v):
    s = str(v if v is not None else '').replace('R$', '').replace('\xa0', '').replace(' ', '').strip()
    if not s:
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return Decimal(s).quantize(CENT)
    except InvalidOperation:
        return None


def creditos_banco(db, cid, inicio, fim):
    """Créditos dos extratos importados da empresa entre inicio e fim. Devolve (creditos, cobertura).
    cobertura = (primeira data, última data) de todos os movimentos dos extratos, ou None se não há extrato."""
    try:
        ups = db.execute("SELECT id, filename FROM uploads WHERE company_id=? AND kind='bank'", (cid,)).fetchall()
    except sqlite3.OperationalError:
        return [], None
    creditos, datas = [], []
    for uid, fn in ups:
        try:
            r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
        except sqlite3.OperationalError:
            r = None
        for i, x in enumerate(json.loads(r[0]) if r else []):
            dt = str(x.get('data') or '')[:10]
            v = _valor(x.get('valor'))
            if len(dt) != 10 or v is None:
                continue
            datas.append(dt)
            if v > 0 and inicio <= dt <= fim:
                creditos.append({'id': f'{uid}:{i}', 'data': dt, 'valor': v,
                                 'historico': ' · '.join(t for t in (str(x.get('favorecido') or ''), str(x.get('descricao') or '')) if t)[:200],
                                 'arquivo': fn})
    return creditos, ((min(datas), max(datas)) if datas else None)


def credito_por_ref(db, cid, ref):
    """O crédito do extrato pelo identificador 'upload:linha' (o mesmo que creditos_banco devolve), ou None."""
    uid, _, i = str(ref or '').rpartition(':')
    if not uid or not i.isdigit():
        return None
    try:
        r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
    except sqlite3.OperationalError:
        return None
    linhas = json.loads(r[0]) if r else []
    if int(i) >= len(linhas):
        return None
    v = _valor(linhas[int(i)].get('valor'))
    return {'id': ref, 'valor': v, 'data': str(linhas[int(i)].get('data') or '')[:10]} if v is not None and v > 0 else None


def decidir(db, cid, registro_ans, numero, situacao, credito_ref='', obs='', por=''):
    """Confirmação humana. situacao: 'recebido' | 'cobrar' | '' (apaga a decisão e volta ao indício automático).
    credito_ref aponta o crédito do banco: em 'recebido', o que quitou; em 'cobrar', o que entrou a menor (cobra-se a diferença)."""
    _tabelas(db)
    if situacao not in ('recebido', 'cobrar', ''):
        raise ValueError('Situação inválida.')
    if len(obs or '') > 500:
        raise ValueError('A observação aceita até 500 caracteres.')
    if not db.execute('SELECT 1 FROM conv_demonstrativos_v3189 WHERE company_id=? AND registro_ans=? AND numero=?',
                      (cid, registro_ans, numero)).fetchone():
        raise LookupError('Demonstrativo não encontrado.')
    if not situacao:
        db.execute('DELETE FROM conv_decisoes_v3189 WHERE company_id=? AND registro_ans=? AND numero=?', (cid, registro_ans, numero))
        return {'situacao': ''}
    if credito_ref:
        outros = db.execute('''SELECT d.numero, d.registro_ans, d.situacao, m.a_receber FROM conv_decisoes_v3189 d
            JOIN conv_demonstrativos_v3189 m ON m.company_id=d.company_id AND m.registro_ans=d.registro_ans AND m.numero=d.numero
            WHERE d.company_id=? AND d.credito_ref=? AND NOT (d.registro_ans=? AND d.numero=?)''',
                            (cid, credito_ref, registro_ans, numero)).fetchall()
        if outros:
            # pagamento agrupado: o mesmo crédito pode quitar vários demonstrativos da mesma operadora, até o valor do crédito
            este = Decimal(db.execute('SELECT a_receber FROM conv_demonstrativos_v3189 WHERE company_id=? AND registro_ans=? AND numero=?',
                                      (cid, registro_ans, numero)).fetchone()[0])
            cred = credito_por_ref(db, cid, credito_ref)
            cabe = (situacao == 'recebido' and cred is not None and all(o[1] == registro_ans and o[2] == 'recebido' for o in outros)
                    and sum((Decimal(o[3]) for o in outros), este) <= cred['valor'])
            if not cabe:
                raise ValueError(f'Esse crédito do banco já foi apontado para o demonstrativo {outros[0][0]}.')
    db.execute('''INSERT INTO conv_decisoes_v3189 VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(company_id, registro_ans, numero) DO UPDATE SET
        situacao=excluded.situacao, credito_ref=excluded.credito_ref, obs=excluded.obs, por=excluded.por, em=excluded.em''',
               (cid, registro_ans, numero, situacao, credito_ref or '', obs or '', por or '',
                datetime.now(timezone.utc).isoformat()))
    return {'situacao': situacao}


def painel(db, cid, inicio, fim):
    """Tudo o que a tela mostra para o período (datas de pagamento entre inicio e fim, 'aaaa-mm-dd')."""
    dem = demonstrativos(db, cid, inicio, fim)
    ini_b = (date.fromisoformat(inicio) - timedelta(days=DIAS_ANTES)).isoformat()
    fim_b = (date.fromisoformat(fim) + timedelta(days=DIAS_DEPOIS)).isoformat()
    creditos, cobertura = creditos_banco(db, cid, ini_b, fim_b)
    decisoes = {(r[0], r[1]): {'situacao': r[2], 'credito_ref': r[3], 'obs': r[4], 'por': r[5], 'em': r[6]} for r in db.execute(
        'SELECT registro_ans, numero, situacao, credito_ref, obs, por, em FROM conv_decisoes_v3189 WHERE company_id=?', (cid,))}
    por_id = {c['id']: c for c in creditos}
    # crédito já apontado por uma pessoa não entra de novo como candidato de outro demonstrativo
    presos = {d['credito_ref'] for d in decisoes.values() if d['credito_ref']}
    livres = [c for c in creditos if c['id'] not in presos]
    decididos = [d for d in dem if (d['operadora']['registro_ans'], d['numero']) in decisoes]
    abertos = [d for d in dem if (d['operadora']['registro_ans'], d['numero']) not in decisoes]
    linhas = C.conferir(abertos, livres, DIAS_ANTES, DIAS_DEPOIS)
    for l in linhas:
        l['confirmado'] = False
        if l['situacao'] in ('nao_localizado', 'conferir'):
            dp = l['data_pagamento']
            if not cobertura or dp < cobertura[0] or dp > cobertura[1]:
                l['situacao'], l['candidatos'] = 'sem_extrato', []
    for d in decididos:
        k = (d['operadora']['registro_ans'], d['numero'])
        dec = decisoes[k]
        c = por_id.get(dec['credito_ref'])
        linhas.append({'operadora': d['operadora']['nome'] or k[0], 'registro_ans': k[0], 'numero': d['numero'],
                       'data_pagamento': d['data_pagamento'], 'a_receber': d['a_receber'], 'liberado': d['liberado'], 'glosa': d['glosa'],
                       'situacao': dec['situacao'], 'confirmado': True, 'candidatos': [], 'obs': dec['obs'], 'por': dec['por'],
                       'credito': {'id': c['id'], 'data': c['data'], 'historico': c['historico'], 'valor': c['valor']} if c else None})
    linhas.sort(key=lambda l: (l['data_pagamento'], l['registro_ans'], l['numero']))
    extra = {(d['operadora']['registro_ans'], d['numero']): d for d in dem}
    for l in linhas:
        d = extra[(l['registro_ans'], l['numero'])]
        l['debitos'], l['creditos_demo'], l['informado'] = d['debitos'], d['creditos'], d['informado']
        l['protocolos'] = len(d['protocolos'])
        l['ajustes'] = d['ajustes']
        l['arquivo'] = d.get('arquivo', '')

    grupos = {'recebido': Z, 'nao_localizado': Z, 'conferir': Z, 'valor_diferente': Z, 'sem_extrato': Z, 'cobrar': Z, 'sem_valor': Z}
    em_aberto = Z
    for l in linhas:
        grupos[l['situacao']] += l['a_receber'] if l['a_receber'] > 0 else Z
        # quanto deste demonstrativo ainda não entrou no banco
        entrou = l['credito']['valor'] if l.get('credito') else Z
        if l['situacao'] == 'nao_localizado':
            l['falta'] = l['a_receber']
        elif l['situacao'] in ('valor_diferente', 'cobrar'):
            l['falta'] = max(l['a_receber'] - entrou, Z)
        else:
            l['falta'] = Z
        em_aberto += l['falta']
    res = C.resumo(dem)
    por_op = {r['registro_ans']: r for r in res}
    for r in res:
        r.update(recebido=Z, nao_localizado=Z, conferir=Z, valor_diferente=Z, sem_extrato=Z, cobrar=Z, falta=Z)
    for l in linhas:
        if l['situacao'] != 'sem_valor':
            por_op[l['registro_ans']][l['situacao']] += l['a_receber']
            por_op[l['registro_ans']]['falta'] += l['falta']
    retencoes = {}
    for d in dem:
        for a in d['ajustes']:
            if a['lado'] == 'debito':
                nome = (a['descricao'] or 'Débito sem descrição').upper()
                retencoes[nome] = retencoes.get(nome, Z) + a['valor']
    tot = {k: sum((d[k] for d in dem), Z) for k in _VALORES}
    return _saida({'periodo': {'inicio': inicio, 'fim': fim}, 'extrato': {'tem': bool(cobertura), 'de': cobertura[0] if cobertura else '',
                                                                          'ate': cobertura[1] if cobertura else ''},
                   'totais': dict(tot, demonstrativos=len(dem), em_aberto=em_aberto, **grupos,
                                  glosa_pct=(tot['glosa'] * 100 / tot['informado']).quantize(CENT) if tot['informado'] else Z),
                   'operadoras': res, 'linhas': linhas,
                   'retencoes': [{'descricao': k, 'valor': v} for k, v in sorted(retencoes.items(), key=lambda x: -x[1])]})


def _saida(o):
    if isinstance(o, Decimal):
        return str(o.quantize(CENT))
    if isinstance(o, dict):
        return {k: _saida(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_saida(v) for v in o]
    return o
