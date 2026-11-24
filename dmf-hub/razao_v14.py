"""Conciliador de Razão — confronta débitos e créditos de uma conta a partir do Razão do sistema contábil.

Fluxo: o contador importa o Razão (PDF ou, desde a v3.0.20, Excel .xls/.xlsx) de uma conta (ex.: Clientes, Fornecedores, Adiantamentos);
os débitos ficam de um lado e os créditos do outro. O sistema:

  * concilia sozinho apenas o que é inequívoco: mesma data e mesmo valor, um para um, sem
    outro candidato possível em nenhum dos lados;
  * sugere pares de mesmo valor em datas próximas (o contador aceita ou ignora);
  * procura combinações (vários de um lado somando um do outro) quando pedido;
  * aceita conciliação manual N×M: diferença zero, ou diferença com justificativa obrigatória.

Nada é lançado nem baixado no sistema contábil. Cada conciliação guarda os lançamentos pela chave
(data|número|lado|valor|ocorrência), então reimportar um Razão maior (mais meses) mantém o que já
foi conciliado. Desfazer não apaga: marca a conciliação como desfeita, com data, na trilha.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import threading
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

import hub_api
from hub_api import _db, _local
from hub_setup import only, company_record

router = APIRouter(prefix='/api/v14')
Z = Decimal(0)
JANELA_SUGESTAO = 120          # dias entre lançamentos de mesmo valor para virar sugestão
JANELA_COMBINACAO = 180
MAX_BYTES = 80 * 1024 * 1024     # v3.0.137: era 25 MB; Razão da rede inteira em PDF passa disso
SAFE_CONTA = re.compile(r'^\d{1,10}$')


def agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS razao_v14_contas (
        company_id TEXT NOT NULL, conta TEXT NOT NULL, classificacao TEXT NOT NULL, nome TEXT NOT NULL,
        inicio TEXT NOT NULL, fim TEXT NOT NULL, sha256 TEXT NOT NULL, filename TEXT NOT NULL,
        saldo_anterior TEXT NOT NULL, total_debito TEXT NOT NULL, total_credito TEXT NOT NULL,
        saldo_final TEXT NOT NULL, lancamentos_json TEXT NOT NULL, imported_at TEXT NOT NULL,
        PRIMARY KEY(company_id, conta))''')
    db.execute('''CREATE TABLE IF NOT EXISTS razao_v14_conciliacoes (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, conta TEXT NOT NULL, tipo TEXT NOT NULL,
        debitos_json TEXT NOT NULL, creditos_json TEXT NOT NULL, diferenca TEXT NOT NULL,
        nota TEXT NOT NULL, criado_em TEXT NOT NULL, desfeito_em TEXT)''')
    db.execute('CREATE INDEX IF NOT EXISTS razao_v14_conc_idx ON razao_v14_conciliacoes(company_id, conta, desfeito_em)')
    # v1.8: anotação de cada lançamento em aberto (situação + texto) e revisão da conta
    db.execute('''CREATE TABLE IF NOT EXISTS razao_v18_notas (
        company_id TEXT NOT NULL, conta TEXT NOT NULL, k TEXT NOT NULL, status TEXT NOT NULL, nota TEXT NOT NULL,
        em TEXT NOT NULL, PRIMARY KEY(company_id, conta, k))''')
    db.execute('''CREATE TABLE IF NOT EXISTS razao_v18_revisao (
        company_id TEXT NOT NULL, conta TEXT NOT NULL, revisor TEXT NOT NULL, em TEXT NOT NULL,
        saldo_aberto TEXT NOT NULL, itens_abertos INTEGER NOT NULL, conciliacoes INTEGER NOT NULL, nota TEXT NOT NULL,
        PRIMARY KEY(company_id, conta))''')
    db.execute('''CREATE TABLE IF NOT EXISTS razao_v14_trilha (
        id INTEGER PRIMARY KEY AUTOINCREMENT, company_id TEXT NOT NULL, conta TEXT NOT NULL,
        acao TEXT NOT NULL, detalhe_json TEXT NOT NULL, em TEXT NOT NULL)''')


def _trilha(db, cid, conta, acao, detalhe):
    db.execute('INSERT INTO razao_v14_trilha(company_id,conta,acao,detalhe_json,em) VALUES (?,?,?,?,?)', (cid, conta, acao, json.dumps(detalhe, ensure_ascii=False), agora()))


def _iso(d):
    dd, mm, aa = d.split('/'); return f'{aa}-{mm}-{dd}'


def _dias(a, b):
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def chaves(lancamentos):
    """Lançamentos do parser → itens com chave estável e valor positivo por lado."""
    vistos, itens = defaultdict(int), []
    for i, e in enumerate(lancamentos):
        lado = 'D' if e['debito'] != Z else 'C'
        v = e['debito'] if lado == 'D' else e['credito']
        base = f"{_iso(e['data'])}|{e['numero']}|{lado}|{v}"
        vistos[base] += 1
        itens.append({'k': f'{base}|{vistos[base]}', 'i': i, 'data': _iso(e['data']), 'numero': e['numero'], 'lado': lado,
                      'valor': str(v), 'historico': e['historico'], 'contrapartida': e['contrapartida'], 'filial': e['filial']})
    return itens


def item_anterior(saldo_anterior, inicio):
    """O saldo anterior não vem detalhado no Razão; entra como um item do seu lado que pode ser
    abatido aos poucos (ex.: recebimentos de janeiro de vendas do ano anterior)."""
    v = Decimal(saldo_anterior)
    if v == Z: return None
    return {'k': f'ANT|{_iso(inicio)}', 'i': -1, 'data': _iso(inicio), 'numero': '', 'lado': 'D' if v > 0 else 'C', 'valor': str(abs(v)),
            'historico': 'SALDO ANTERIOR (não detalhado neste Razão)', 'contrapartida': '', 'filial': '', 'anterior': True}


# ---------------------------------------------------------------- motor de conciliação (puro)

def _tokens(h):
    return {t for t in re.findall(r'[A-Z0-9]{4,}', (h or '').upper()) if not t.isdigit() or len(t) >= 11}


def _raras(itens):
    """Palavras raras do histórico (nome do cliente/fornecedor, CNPJ/CPF, número da nota): as que
    aparecem em até 10% dos lançamentos (palavras como VENDAS, PIX, LTDA ficam de fora)."""
    freq = defaultdict(int)
    for x in itens:
        for t in _tokens(x['historico']): freq[t] += 1
    teto = max(12, len(itens) * 0.10)   # em Razão pequeno o nome do cliente se repete bastante
    return {x['k']: {t for t in _tokens(x['historico']) if freq[t] <= teto and not t.isdigit()} for x in itens}


def _comum(ra, rb):
    """Palavras em comum, aceitando variação de final (AGROINDUSTRIA × AGROINDUSTRIAL)."""
    return sum(1 for a in ra if any(a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a))) for b in rb))


def afinidade(itens):
    """Quantas palavras raras dois lançamentos têm em comum. Serve para ordenar candidatos."""
    raras = _raras(itens)
    return lambda a, b: _comum(raras.get(a, set()), raras.get(b, set()))

def automaticas(itens, ocupadas):
    """Pares mesma data + mesmo valor, somente quando únicos nos dois lados e sem nomes diferentes
    nos históricos (ex.: venda para A e devolução de B no mesmo dia e valor ficam como sugestão)."""
    raras = _raras(itens)
    abertos = [x for x in itens if x['k'] not in ocupadas and not x.get('anterior')]
    grupo = defaultdict(lambda: {'D': [], 'C': []})
    for x in abertos: grupo[(x['data'], x['valor'])][x['lado']].append(x)
    def conflito(a, b):
        ra, rb = raras.get(a, set()), raras.get(b, set())
        return bool(ra) and bool(rb) and not _comum(ra, rb)
    return [(g['D'][0]['k'], g['C'][0]['k']) for g in grupo.values() if len(g['D']) == 1 and len(g['C']) == 1 and not conflito(g['D'][0]['k'], g['C'][0]['k'])]


# v3.0.1: número da nota no histórico ("cfe. nf 202400000000015", "NF-e 1520", "nota fiscal nº 33", "NFS-e 12")
_NF = re.compile(r'(?<![A-Z0-9])(?:NFS?-?E?|NOTA\s+FISCAL(?:\s+DE\s+SERVI[CÇ]OS?)?|N\.\s*F\.?)\s*(?:N[º°O.]?\s*|NUM(?:ERO)?\.?\s*|:\s*)?(\d{2,20})(?!\d)')


_SUFIXOS = {'LTDA', 'EIRELI', 'EPP', 'SA', 'CIA', 'COMERCIO', 'SERVICOS', 'SERVICO', 'INDUSTRIA', 'DE', 'DA', 'DO', 'DOS', 'DAS', 'EM'}


def numero_nota(historico):
    """Números de nota citados no histórico, sem zeros à esquerda. Mais de um número = ambíguo (devolve vazio)."""
    achados = {n.lstrip('0') for n in _NF.findall(_sem_acento(historico or '').upper()) if n.strip('0')}
    return next(iter(achados)) if len(achados) == 1 else ''


def por_nota(itens, ocupadas, max_itens=8):
    """Mesma nota dos dois lados (ex.: "Prestação de serviço cfe. nf 15" × "Baixa de receitas cfe. nf 15"):
    concilia quando a soma dos débitos da nota é igual à soma dos créditos da mesma nota, ao centavo.
    Nota parcialmente baixada (somas diferentes) fica em aberto. Nomes diferentes nos históricos
    (fornecedores diferentes com o mesmo número de nota) não conciliam."""
    grupo = defaultdict(lambda: {'D': [], 'C': []})
    for x in itens:
        if x['k'] in ocupadas or x.get('anterior'): continue
        n = numero_nota(x['historico'])
        if n: grupo[n][x['lado']].append(x)
    out = []
    for n, g in grupo.items():
        if not g['D'] or not g['C'] or len(g['D']) + len(g['C']) > max_itens: continue
        if sum(Decimal(x['valor']) for x in g['D']) != sum(Decimal(x['valor']) for x in g['C']): continue
        # nome da pessoa no histórico (quando há): todos da nota precisam ser a mesma pessoa
        nomes = [{w for w in re.findall(r'[A-Z0-9]{3,}', p) if w not in _SUFIXOS} for p in (pessoa_do_historico(x['historico']) for x in g['D'] + g['C']) if p]
        if any(not _comum(a, b) for i, a in enumerate(nomes) for b in nomes[i + 1:]): continue
        out.append({'nota': n, 'debitos': [x['k'] for x in g['D']], 'creditos': [x['k'] for x in g['C']]})
    return out


def sugestoes(itens, ocupadas, janela=JANELA_SUGESTAO):
    """Mesmo valor em datas diferentes (até `janela` dias), pareados pelo menor intervalo; cada
    lançamento entra em no máximo uma sugestão."""
    abertos = [x for x in itens if x['k'] not in ocupadas and not x.get('anterior')]
    por_valor = defaultdict(lambda: {'D': [], 'C': []})
    for x in abertos: por_valor[x['valor']][x['lado']].append(x)
    af = afinidade(itens)
    cand = []
    for g in por_valor.values():
        for d in g['D']:
            for c in g['C']:
                dias = _dias(d['data'], c['data'])
                if dias <= janela: cand.append((-af(d['k'], c['k']), dias, d['data'], d['k'], c['k']))
    usados, out = set(), []
    for naf, dias, _, dk, ck in sorted(cand):
        if dk in usados or ck in usados: continue
        usados.update((dk, ck)); out.append({'debito': dk, 'credito': ck, 'dias': dias, 'afinidade': -naf})
    return out


def combinacoes(alvo_itens, outros, max_itens=5, limite=6, janela=JANELA_COMBINACAO, max_cand=32, af=None):
    """Subconjuntos de `outros` (lado oposto, em aberto) cuja soma é exatamente a soma de `alvo_itens`.
    Busca por tamanho crescente; desempate pela distância de datas."""
    alvo = sum(int(Decimal(x['valor']) * 100) for x in alvo_itens)
    ref = min(x['data'] for x in alvo_itens)
    cand = [x for x in outros if _dias(x['data'], ref) <= janela and 0 < int(Decimal(x['valor']) * 100) <= alvo]
    perto = (lambda x: -max(af(a['k'], x['k']) for a in alvo_itens)) if af else (lambda x: 0)
    cand.sort(key=lambda x: (perto(x), _dias(x['data'], ref)))
    cand = cand[:max_cand]
    vals = [int(Decimal(x['valor']) * 100) for x in cand]
    ordem = sorted(range(len(cand)), key=lambda i: -vals[i])
    sufixo = [0] * (len(ordem) + 1)
    for j in range(len(ordem) - 1, -1, -1): sufixo[j] = sufixo[j + 1] + vals[ordem[j]]
    achados = []

    def busca(j, resto, escolha, n):
        if len(achados) >= 200: return
        if resto == 0 and len(escolha) == n:
            achados.append(list(escolha)); return
        if len(escolha) >= n or j >= len(ordem) or resto < 0 or sufixo[j] < resto: return
        i = ordem[j]
        if vals[i] <= resto:
            escolha.append(i); busca(j + 1, resto - vals[i], escolha, n); escolha.pop()
        busca(j + 1, resto, escolha, n)

    for n in range(1, max_itens + 1):
        busca(0, alvo, [], n)
        if achados: break
    achados.sort(key=lambda s: (sum(perto(cand[i]) for i in s), sum(_dias(cand[i]['data'], ref) for i in s)))
    return [[cand[i]['k'] for i in sorted(s, key=lambda i: cand[i]['data'])] for s in achados[:limite]]


# ---------------------------------------------------------------- persistência

def _conta(db, cid, conta):
    r = db.execute('SELECT classificacao,nome,inicio,fim,sha256,filename,saldo_anterior,total_debito,total_credito,saldo_final,lancamentos_json,imported_at FROM razao_v14_contas WHERE company_id=? AND conta=?', (cid, conta)).fetchone()
    if not r: raise HTTPException(404, 'Razão desta conta ainda não importado')
    k = ('classificacao', 'nome', 'inicio', 'fim', 'sha256', 'filename', 'saldo_anterior', 'total_debito', 'total_credito', 'saldo_final', 'itens', 'imported_at')
    d = dict(zip(k, r)); d['itens'] = json.loads(d['itens']); d['conta'] = conta
    return d


def _ativas(db, cid, conta):
    out = []
    for i, t, dj, cj, dif, nota, em in db.execute('SELECT id,tipo,debitos_json,creditos_json,diferenca,nota,criado_em FROM razao_v14_conciliacoes WHERE company_id=? AND conta=? AND desfeito_em IS NULL ORDER BY criado_em', (cid, conta)):
        out.append({'id': i, 'tipo': t, 'debitos': json.loads(dj), 'creditos': json.loads(cj), 'diferenca': dif, 'nota': nota, 'criado_em': em})
    return out


def _grava(db, cid, conta, tipo, debitos, creditos, diferenca=Z, nota=''):
    mid = uuid.uuid4().hex[:16]
    db.execute('INSERT INTO razao_v14_conciliacoes VALUES (?,?,?,?,?,?,?,?,?,NULL)', (mid, cid, conta, tipo, json.dumps(debitos), json.dumps(creditos), str(diferenca), nota, agora()))
    return mid


def _ocupadas(itens_por_k, ativas):
    """Chaves já conciliadas e conciliações cujos lançamentos não existem no Razão atual."""
    ocup, orfas = {}, []
    for m in ativas:
        ks = m['debitos'] + m['creditos']
        if all(k in itens_por_k for k in ks):
            for k in ks:
                if not k.startswith('ANT|'): ocup[k] = m['id']
        else: orfas.append(m)
    return ocup, orfas


def _auto(db, cid, conta, itens):
    por_k = {x['k']: x for x in itens}
    ocup, _ = _ocupadas(por_k, _ativas(db, cid, conta))
    # v3.0.1: primeiro pela nota (mesmo número dos dois lados, somas iguais), depois mesma data e valor
    notas = por_nota(itens, ocup)
    for g in notas:
        _grava(db, cid, conta, 'nota', g['debitos'], g['creditos'], nota=f'NF {g["nota"]}')
        for k in g['debitos'] + g['creditos']: ocup[k] = 'nota'
    pares = automaticas(itens, ocup)
    for d, c in pares: _grava(db, cid, conta, 'automatica', [d], [c])
    if pares or notas: _trilha(db, cid, conta, 'automatica', {'pares': len(pares), 'notas': len(notas)})
    return len(pares) + len(notas)


async def _receber(req):
    form = await req.form(max_files=1, max_fields=2)
    try:
        up = form.get('file')
        ext = str(getattr(up, 'filename', '') or '').lower().rsplit('.', 1)[-1] if up else ''
        if not up or ext not in ('pdf', 'xls', 'xlsx'):
            raise HTTPException(422, 'Envie o Razão exportado do sistema contábil em PDF ou Excel (.xls/.xlsx)')
        raw = await up.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES: raise HTTPException(413, f'Arquivo acima de {MAX_BYTES // (1024 * 1024)} MB')
        filename = str(up.filename)[:200]
    finally:
        await form.close()
    # v3.0.20: Razão em Excel (.xls/.xlsx) da Domínio, com a mesma prova de saldo do PDF; o tipo vem do conteúdo
    planilha = raw[:8] == b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1' or raw[:2] == b'PK'
    if ext == 'pdf' and not raw.startswith(b'%PDF-') or ext != 'pdf' and not planilha:
        raise HTTPException(422, 'O conteúdo do arquivo não corresponde à extensão (.pdf, .xls ou .xlsx).')
    return raw, ext, filename, planilha


def gravar_contas(db, cid, lido, raw, ext, filename, sha, avisar=None):
    """Grava o Razão já lido e conferido (uma conta por código) e guarda o original. Usado pela tela do Razão e, desde a
    v3.0.155, pela importação do Razão por centro de custo feita na Controladoria (o mesmo arquivo serve às duas)."""
    avisar = avisar or (lambda **k: None)
    _schema(db)
    pasta = hub_api.STORE / 'razao_files' / cid; pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f'{sha}.{ext}').write_bytes(raw)                 # original guardado como veio
    contas = []
    for n, c in enumerate(lido['contas'], 1):
        itens = chaves(c['lancamentos'])
        db.execute('INSERT OR REPLACE INTO razao_v14_contas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
            cid, c['codigo'], c['classificacao'], c['nome'], lido['metadata']['inicio'], lido['metadata']['fim'], sha, filename,
            str(c['saldo_anterior']), str(c['total_debito']), str(c['total_credito']), str(c['saldo_final']), json.dumps(itens, ensure_ascii=False), agora()))
        _trilha(db, cid, c['codigo'], 'importacao', {'arquivo': filename, 'sha256': sha, 'lancamentos': len(itens), 'periodo': [lido['metadata']['inicio'], lido['metadata']['fim']]})
        auto = _auto(db, cid, c['codigo'], itens)
        contas.append({'conta': c['codigo'], 'classificacao': c['classificacao'], 'nome': c['nome'], 'lancamentos': len(itens), 'automaticas': auto})
        if n % 25 == 0: avisar(etapa='gravando', contas=len(lido['contas']), contas_gravadas=n)
    return contas


def _processar(cid, raw, ext, filename, planilha, progresso=None):
    """Leitura, conferência e gravação (bloqueante: roda fora do laço de eventos)."""
    avisar = progresso or (lambda **k: None)
    try:
        if planilha:
            import razao_planilha
            avisar(etapa='lendo')
            lido = razao_planilha.ler(raw, filename)
        else:
            import razao_dominio
            lido = razao_dominio.ler(raw, lambda lidas, total: avisar(etapa='lendo', paginas_lidas=lidas, paginas=total))
    except Exception:
        raise HTTPException(422, 'Não foi possível ler o arquivo como Razão do sistema contábil. Confira se é o relatório Razão (não o Balancete nem o Comparativo), salvo em PDF ou Excel pelo próprio sistema contábil.')
    # v3.0.141: Razão com quebra por centro de custo: a conta vira uma só aqui; os lançamentos com centro de custo das
    # contas de resultado vão também para a Controladoria (mesma base do arquivo de lote 11758)
    blocos = lido['contas']
    if lido['metadata'].get('por_centro'):
        import razao_dominio as RD
        lido = {**lido, 'contas': RD.juntar_por_conta(blocos)}
    avisar(etapa='gravando', contas=len(lido['contas']))
    with _db() as db:
        cnpj, _ = company_record(db, cid)
        if lido['metadata']['cnpj'] and lido['metadata']['cnpj'] != cnpj:
            raise HTTPException(409, 'O Razão é de outro CNPJ. Confira a empresa antes de importar.')
        if not lido['conferido']:
            raise HTTPException(422, {'mensagem': 'A leitura não fechou com os saldos do relatório; nada foi gravado.', 'avisos': lido['avisos'][:20]})
        sha = hashlib.sha256(raw).hexdigest()
        contas = gravar_contas(db, cid, lido, raw, ext, filename, sha, avisar)
        cc = None
        if lido['metadata'].get('por_centro'):
            import dre_cc_v3114 as DCC
            try:
                cc = DCC.gravar_razao(db, cid, {**lido, 'contas': blocos}, filename, sha)
            except ValueError as e:
                cc = {'erro': str(e)}
    return {'contas': contas, 'periodo': [lido['metadata']['inicio'], lido['metadata']['fim']], **({'centro_custo': cc} if cc else {})}


@router.post('/company/{company_id}/razao')
async def importar(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    raw, ext, filename, planilha = await _receber(req)
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_processar, cid, raw, ext, filename, planilha)   # leitura longa não trava as outras telas


# v3.0.137: importação em segundo plano. Razão de centenas de páginas passa do tempo limite de uma requisição
# (o acesso pelo link do Cloudflare corta em 100 s). A tela envia o arquivo, recebe um número de importação e
# acompanha o andamento (página X de Y). O resultado e os erros são os mesmos da importação direta.
_IMPORTACOES: dict = {}
_IMP_LOCK = threading.Lock()


def _imp_atualiza(jid, **k):
    with _IMP_LOCK:
        if jid in _IMPORTACOES: _IMPORTACOES[jid].update(k)


def _imp_rodar(jid, cid, raw, ext, filename, planilha):
    try:
        r = _processar(cid, raw, ext, filename, planilha, lambda **k: _imp_atualiza(jid, **k))
        _imp_atualiza(jid, etapa='concluida', resultado=r)
    except HTTPException as e:
        _imp_atualiza(jid, etapa='erro', status=e.status_code, detail=e.detail)
    except Exception:
        _imp_atualiza(jid, etapa='erro', status=500, detail='Falha inesperada ao importar o Razão; nada foi gravado.')
    finally:
        _imp_atualiza(jid, fim=agora())


@router.post('/company/{company_id}/razao/importacoes')
async def importar_em_segundo_plano(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    raw, ext, filename, planilha = await _receber(req)
    jid = uuid.uuid4().hex
    with _IMP_LOCK:
        antigas = [k for k, v in _IMPORTACOES.items() if v.get('fim')]
        for k in antigas[:-50]: _IMPORTACOES.pop(k, None)      # guarda só as últimas concluídas
        _IMPORTACOES[jid] = {'id': jid, 'company_id': cid, 'arquivo': filename, 'etapa': 'na_fila', 'inicio': agora()}
    threading.Thread(target=_imp_rodar, args=(jid, cid, raw, ext, filename, planilha), daemon=True, name='razao-importacao').start()
    return {'id': jid, 'etapa': 'na_fila'}


@router.get('/company/{company_id}/razao/importacoes/{jid}')
def importacao_andamento(company_id: str, jid: str, req: Request):
    _local(req, False); cid = only(company_id)
    with _IMP_LOCK:
        j = dict(_IMPORTACOES.get(jid) or {})
    if not j or j.get('company_id') != cid: raise HTTPException(404, 'Importação não encontrada (o Saldovera pode ter sido reiniciado). Importe o arquivo de novo.')
    return j


@router.get('/company/{company_id}/razao')
def listar(company_id: str, req: Request):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        _schema(db)
        rows = db.execute('SELECT conta,classificacao,nome,inicio,fim,filename,imported_at,lancamentos_json FROM razao_v14_contas WHERE company_id=? ORDER BY classificacao', (cid,)).fetchall()
        out = []
        for conta, cl, nome, ini, fim, fn, em, lj in rows:
            itens = json.loads(lj); por_k = {x['k']: x for x in itens}
            ocup, _ = _ocupadas(por_k, _ativas(db, cid, conta))
            out.append({'conta': conta, 'classificacao': cl, 'nome': nome, 'inicio': ini, 'fim': fim, 'arquivo': fn, 'importado_em': em,
                        'lancamentos': len(itens), 'conciliados': len(ocup)})
    return {'contas': out}


def _visao(db, cid, conta):
    c = _conta(db, cid, conta); itens = c['itens']
    ant = item_anterior(c['saldo_anterior'], c['inicio'])
    if ant: itens = [ant] + itens
    por_k = {x['k']: x for x in itens}
    ativas = _ativas(db, cid, conta); ocup, orfas = _ocupadas(por_k, ativas)
    for x in itens: x['conciliacao'] = ocup.get(x['k'])
    if ant:
        validas = set(ocup.values())
        usos = [m for m in ativas if ant['k'] in m['debitos'] + m['creditos'] and m['id'] in validas]
        abatido = sum((Decimal(por_k[k]['valor']) for m in usos for k in (m['creditos'] if ant['lado'] == 'D' else m['debitos'])), Z)
        ant['abatido'] = str(abatido); ant['restante'] = str(Decimal(ant['valor']) - abatido)
        ant['usos'] = [m['id'] for m in usos]
        if Decimal(ant['restante']) == Z and usos: ant['conciliacao'] = usos[-1]['id']
    def aberto(x): return Decimal(x['restante']) if x.get('anterior') else (Decimal(x['valor']) if x['conciliacao'] is None else Z)
    soma = lambda lado, ab: sum(((aberto(x) if ab else Decimal(x['valor']) - aberto(x)) for x in itens if x['lado'] == lado), Z)
    reais = [x for x in itens if not x.get('anterior')]
    resumo = {'saldo_anterior': c['saldo_anterior'], 'total_debito': c['total_debito'], 'total_credito': c['total_credito'], 'saldo_final': c['saldo_final'],
              'debito_aberto': str(soma('D', True)), 'credito_aberto': str(soma('C', True)),
              'debito_conciliado': str(soma('D', False)), 'credito_conciliado': str(soma('C', False)),
              'anterior_restante': ant['restante'] if ant else '0',
              'itens_abertos': sum(1 for x in reais if x['conciliacao'] is None), 'itens': len(reais)}
    resumo['diferenca_aberta'] = str(Decimal(resumo['debito_aberto']) - Decimal(resumo['credito_aberto']))
    # saldo final = saldo anterior + (abertos D − abertos C) + (conciliados D − conciliados C); o último termo
    # é a soma das diferenças justificadas
    validas = set(ocup.values())
    resumo['diferencas_justificadas'] = str(sum((Decimal(m['diferenca']) for m in ativas if m['id'] in validas and m['tipo'] != 'entre_contas'), Z))
    # v3.0.20: o que foi conciliado com outra conta (o outro lado está lá) não é diferença justificada
    resumo['entre_contas'] = str(sum((Decimal(m['diferenca']) for m in ativas if m['id'] in validas and m['tipo'] == 'entre_contas'), Z))
    return c, itens, ativas, ocup, orfas, resumo


@router.get('/company/{company_id}/razao/{conta}')
def ver(company_id: str, conta: str, req: Request):
    _local(req, False); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        _schema(db)
        nome_emp = company_record(db, cid)[1]
        c, itens, ativas, ocup, orfas, resumo = _visao(db, cid, conta)
        sug = sugestoes(itens, ocup)
        historico = [dict(zip(('acao', 'detalhe', 'em'), (a, json.loads(d), em))) for a, d, em in db.execute('SELECT acao,detalhe_json,em FROM razao_v14_trilha WHERE company_id=? AND conta=? ORDER BY id DESC LIMIT 30', (cid, conta))]
        notas, revisao = notas_e_revisao(db, cid, conta, resumo, len(ativas))
    usadas = set(ocup.values())
    return {'empresa': nome_emp, 'conta': {k: c[k] for k in ('conta', 'classificacao', 'nome', 'inicio', 'fim', 'filename', 'imported_at')},
            'itens': itens, 'conciliacoes': [m for m in ativas if m['id'] in usadas], 'orfas': orfas,
            'sugestoes': sug, 'resumo': resumo, 'trilha': historico, 'notas': notas, 'revisao': revisao}


# ---------------------------------------------------------------- v1.9: saldo em aberto por pessoa

_NF_NOME = re.compile(r'\bNF\.?\s*/?\s*\d+\s+([A-Z][A-Z0-9 .&/-]{2,})$')
_TRACO = re.compile(r'^[A-Z]+(?:\s+[A-Z]+)?\s*-\s*(?:(?:RECEBID[OA]|ENVIAD[OA])\s*-?\s*)?(.{3,})$')
_OPER = re.compile(r'^(?:PIX|TED|DOC)\s*-?\s*(?:RECEBID[OA]|ENVIAD[OA])\s*-?\s*([A-Z].{2,})$')
_CREDITO = re.compile(r'CREDITO EM CONTA\s+([A-Z].{2,})$')
_DOCNUM = re.compile(r'(?:CNPJ|CPF)?\s*(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}|\d{3}\.?\d{3}\.?\d{3}-?\d{2})\b')
_RESTO = re.compile(r'\s*(?:-\s*)?(?:CNPJ|CPF|NF|REF|CARGA)\b.*$')
_GENERICO = re.compile(r'^(?:PIX|TED|DOC|VLR|VALOR|TRANSF|RECEBIMENTO|PAGAMENTO|PGTO|DEPOSITO|VENDAS?|DEVOLUCAO|ESTORNO|SALDO|LANCAMENTO|AJUSTE)\b')


def _sem_acento(t):
    import unicodedata
    return unicodedata.normalize('NFKD', str(t or '').upper()).encode('ascii', 'ignore').decode()


def _doc(t):
    m = _DOCNUM.search(t)
    if not m:
        return ''
    d = re.sub(r'\D', '', m.group(1))
    if len(d) == 14:
        return f'CNPJ {d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}'
    if len(d) == 11:
        return f'CPF {d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}'
    return ''


def _limpa(n):
    n = _RESTO.sub('', n).strip(' .-')
    n = re.sub(r'\s+(?:DE|DA|DO|E)$', '', n).strip(' .-')
    return n if re.search(r'[A-Z]{3}', n) else ''


def pessoa_do_historico(h):
    """Nome (ou CPF/CNPJ) da pessoa no histórico do Razão do sistema contábil:
    'VENDAS ... NF 11424 NUTRANE NUTRICAO ANIMAL LTDA' -> 'NUTRANE NUTRICAO ANIMAL LTDA';
    'RECEBIMENTO - NUTRANE NUTRICAO ANIMAL - NF 12061' -> 'NUTRANE NUTRICAO ANIMAL';
    'PIX RECEBIDO 45555840000159' -> 'CNPJ 45.555.840/0001-59'. Sem padrão conhecido: ''."""
    t = re.sub(r'\s+', ' ', _sem_acento(h)).strip()
    m = _NF_NOME.search(t)
    if m and _limpa(m.group(1)):
        return _limpa(m.group(1))
    for rx in (_OPER, _CREDITO, _TRACO):
        m = rx.search(t)
        if m:
            seg = m.group(1).split(' - ')[0]
            nome = _limpa(seg)
            if nome and not _GENERICO.match(nome):
                return nome
            d = _doc(m.group(1))
            if d:
                return d
    if re.search(r'\b(?:PIX|TED|DOC|TRANSF\w*)\b', t):
        d = _doc(t)
        if d:
            return d
    if not re.search(r'\d', t) and not _GENERICO.match(t) and 2 <= len(t.split()) <= 7:
        return t                                   # histórico que é só o nome ("NUTRANE NUTRICAO ANIMAL")
    return ''


def por_pessoa(c, itens):
    """Agrupa o que está EM ABERTO por pessoa lida do histórico, com a idade do saldo (dias até o fim
    do Razão) no lado natural da conta (débito para o ativo, crédito para o passivo)."""
    from classifier_v109 import mesmo_nome
    fim = _iso(c['fim']); natural = 'C' if str(c.get('classificacao') or '').startswith('2') else 'D'
    try:
        dfim = date.fromisoformat(fim)
    except ValueError:
        dfim = None
    grupos = []
    def grupo(nome):
        if not nome:
            nome = 'Sem nome no histórico'
        for g in grupos:
            nomes = (not nome.startswith(('CNPJ', 'CPF', 'Sem ')) and not g['nome'].startswith(('CNPJ', 'CPF', 'Sem ')))
            curto, longo = sorted((nome, g['nome']), key=len)
            um = nomes and ' ' not in curto and len(curto) >= 5 and longo.split()[0] == curto     # 'GUJAO' × 'GUJAO ALIMENTOS S/A'
            if g['nome'] == nome or um or (nomes and mesmo_nome(g['nome'], nome)):
                if len(nome) > len(g['nome']):
                    g['nome'] = nome
                return g
        g = {'nome': nome, 'D': Z, 'C': Z, 'itens': 0, 'mais_antigo': '', 'faixas': {'ate30': Z, 'd31_60': Z, 'd61_90': Z, 'mais90': Z}}
        grupos.append(g); return g
    for x in itens:
        if x.get('anterior'):
            aberto = Decimal(x.get('restante', x['valor']))
            if aberto == Z:
                continue
            g = grupo('Saldo anterior ao período'); g['anterior'] = True
        else:
            if x.get('conciliacao') is not None:
                continue
            aberto = Decimal(x['valor'])
            g = grupo(pessoa_do_historico(x.get('historico')))
        g[x['lado']] += aberto; g['itens'] += 1
        if x['lado'] == natural:
            if not g['mais_antigo'] or x['data'] < g['mais_antigo']:
                g['mais_antigo'] = x['data']
            dias = (dfim - date.fromisoformat(x['data'])).days if dfim and re.fullmatch(r'\d{4}-\d{2}-\d{2}', x['data'] or '') else 0
            g['faixas']['ate30' if dias <= 30 else 'd31_60' if dias <= 60 else 'd61_90' if dias <= 90 else 'mais90'] += aberto
    out = []
    for g in grupos:
        saldo = (g['D'] - g['C']) if natural == 'D' else (g['C'] - g['D'])
        out.append({'nome': g['nome'], 'anterior': bool(g.get('anterior')), 'itens': g['itens'], 'debito_aberto': str(g['D']), 'credito_aberto': str(g['C']),
                    'saldo': str(saldo), 'mais_antigo': g['mais_antigo'], 'faixas': {k: str(v) for k, v in g['faixas'].items()},
                    'busca': '' if g.get('anterior') or g['nome'].startswith('Sem ') else (g['nome'].split(' ', 1)[1].replace('.', '').replace('/', '').replace('-', '') if g['nome'].startswith(('CNPJ', 'CPF')) else ' '.join([w for w in g['nome'].split() if len(w) > 2][:2] or g['nome'].split()[:1]))})
    out.sort(key=lambda g: (g['anterior'], -abs(Decimal(g['saldo']))))
    return {'lado_natural': natural, 'fim': fim, 'pessoas': out}


@router.get('/company/{company_id}/razao/{conta}/pessoas')
def pessoas(company_id: str, conta: str, req: Request):
    _local(req, False); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        _schema(db)
        c, itens, ativas, ocup, orfas, resumo = _visao(db, cid, conta)
    return por_pessoa(c, itens)


SITUACOES = {'cliente': 'Aguardando o cliente', 'analise': 'Em análise', 'ajuste': 'Ajustar no sistema contábil', 'justificado': 'Justificado, permanece'}


def notas_e_revisao(db, cid, conta, resumo, n_conc):
    notas = {k: {'status': st, 'nota': nt, 'em': em} for k, st, nt, em in
             db.execute('SELECT k,status,nota,em FROM razao_v18_notas WHERE company_id=? AND conta=?', (cid, conta))}
    r = db.execute('SELECT revisor,em,saldo_aberto,itens_abertos,conciliacoes,nota FROM razao_v18_revisao WHERE company_id=? AND conta=?', (cid, conta)).fetchone()
    revisao = None
    if r:
        revisao = dict(zip(('revisor', 'em', 'saldo_aberto', 'itens_abertos', 'conciliacoes', 'nota'), r))
        # mudou depois da revisão: outro saldo em aberto ou outra quantidade de itens em aberto
        revisao['mudou'] = revisao['saldo_aberto'] != resumo['diferenca_aberta'] or revisao['itens_abertos'] != resumo['itens_abertos']
    return notas, revisao


@router.post('/company/{company_id}/razao/{conta}/nota')
async def anotar(company_id: str, conta: str, req: Request):
    """Situação e anotação de um lançamento (ex.: aguardando o cliente). Vazio apaga."""
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    obj = await _json(req)
    k = str(obj.get('k') or '')[:200]; st = str(obj.get('status') or ''); nt = re.sub(r'\s+', ' ', str(obj.get('nota') or '')).strip()[:500]
    if st and st not in SITUACOES: raise HTTPException(422, 'Situação desconhecida')
    with _db() as db:
        _schema(db); c = _conta(db, cid, conta)
        validos = {x['k'] for x in c['itens']} | ({item_anterior(c['saldo_anterior'], c['inicio'])['k']} if item_anterior(c['saldo_anterior'], c['inicio']) else set())
        if k not in validos: raise HTTPException(404, 'Lançamento não encontrado nesta conta')
        if not st and not nt:
            db.execute('DELETE FROM razao_v18_notas WHERE company_id=? AND conta=? AND k=?', (cid, conta, k))
        else:
            db.execute('INSERT OR REPLACE INTO razao_v18_notas VALUES (?,?,?,?,?,?)', (cid, conta, k, st, nt, agora()))
        _trilha(db, cid, conta, 'anotacao', {'k': k, 'status': st, 'nota': nt[:80]})
    return {'salvo': True}


@router.post('/company/{company_id}/razao/{conta}/revisao')
async def revisar(company_id: str, conta: str, req: Request):
    """Marca a conta como revisada (quem, quando e com que saldo em aberto). Uma revisão por conta."""
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    obj = await _json(req)
    revisor = re.sub(r'\s+', ' ', str(obj.get('revisor') or '')).strip()[:80]
    if len(revisor) < 2: raise HTTPException(422, 'Informe quem revisou')
    nota = re.sub(r'\s+', ' ', str(obj.get('nota') or '')).strip()[:300]
    with _db() as db:
        _schema(db)
        c, itens, ativas, ocup, orfas, resumo = _visao(db, cid, conta)
        db.execute('INSERT OR REPLACE INTO razao_v18_revisao VALUES (?,?,?,?,?,?,?,?)',
                   (cid, conta, revisor, agora(), resumo['diferenca_aberta'], resumo['itens_abertos'], len(set(ocup.values())), nota))
        _trilha(db, cid, conta, 'revisada', {'revisor': revisor, 'saldo_aberto': resumo['diferenca_aberta']})
    return {'revisada': True}


@router.delete('/company/{company_id}/razao/{conta}/revisao')
def desfazer_revisao(company_id: str, conta: str, req: Request):
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        _schema(db)
        n = db.execute('DELETE FROM razao_v18_revisao WHERE company_id=? AND conta=?', (cid, conta)).rowcount
        if n: _trilha(db, cid, conta, 'revisao_desfeita', {})
    return {'desfeita': bool(n)}


async def _json(req):
    try: return await req.json()
    except Exception: raise HTTPException(422, 'Corpo inválido')


@router.post('/company/{company_id}/razao/{conta}/conciliar')
async def conciliar(company_id: str, conta: str, req: Request):
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    body = await _json(req)
    deb, cre = list(dict.fromkeys(body.get('debitos') or [])), list(dict.fromkeys(body.get('creditos') or []))
    nota = str(body.get('nota') or '').strip()[:500]
    if not deb or not cre: raise HTTPException(422, 'Selecione ao menos um débito e um crédito')
    if len(deb) + len(cre) > 400: raise HTTPException(422, 'Seleção grande demais')
    with _db() as db:
        _schema(db)
        c, itens, ativas, ocup, orfas, _ = _visao(db, cid, conta)
        por_k = {x['k']: x for x in itens}
        for k, lado in [(k, 'D') for k in deb] + [(k, 'C') for k in cre]:
            x = por_k.get(k)
            if not x or x['lado'] != lado: raise HTTPException(422, 'Lançamento não encontrado no Razão atual')
            if k in ocup: raise HTTPException(409, 'Algum lançamento selecionado já está conciliado')
        ant = next((por_k[k] for k in deb + cre if por_k[k].get('anterior')), None)
        if ant:
            mesmo, outro = (deb, cre) if ant['lado'] == 'D' else (cre, deb)
            if len(mesmo) != 1: raise HTTPException(422, 'O saldo anterior é abatido sozinho: selecione só ele do seu lado')
            t = sum((Decimal(por_k[k]['valor']) for k in outro), Z)
            if t > Decimal(ant['restante']): raise HTTPException(422, f"Os lançamentos somam mais que o saldo anterior restante ({ant['restante']})")
            dif, tipo = Z, 'saldo_anterior'
        else:
            dif = sum((Decimal(por_k[k]['valor']) for k in deb), Z) - sum((Decimal(por_k[k]['valor']) for k in cre), Z)
            if dif != Z and len(nota) < 5: raise HTTPException(422, 'Há diferença entre débitos e créditos: escreva a justificativa (ex.: desconto concedido, juros)')
            tipo = 'manual' if body.get('origem') not in ('sugestao', 'combinacao') else body['origem']
        mid = _grava(db, cid, conta, tipo, deb, cre, dif, nota)
        _trilha(db, cid, conta, 'conciliacao', {'id': mid, 'tipo': tipo, 'debitos': len(deb), 'creditos': len(cre), 'diferenca': str(dif), 'nota': nota})
    return {'id': mid, 'diferenca': str(dif)}


@router.post('/company/{company_id}/razao/{conta}/sugestoes')
async def aceitar_sugestoes(company_id: str, conta: str, req: Request):
    """Aceita sugestões em lote: [{debito, credito}] — cada par é validado (mesmo valor, em aberto)."""
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    pares = (await _json(req)).get('pares') or []
    if not isinstance(pares, list) or len(pares) > 2000: raise HTTPException(422, 'Lista inválida')
    with _db() as db:
        _schema(db)
        c, itens, ativas, ocup, orfas, _ = _visao(db, cid, conta)
        por_k = {x['k']: x for x in itens}; usados = set(ocup); feitos = 0
        for p in pares:
            d, cc = por_k.get(str(p.get('debito'))), por_k.get(str(p.get('credito')))
            if not d or not cc or d['lado'] != 'D' or cc['lado'] != 'C' or d['valor'] != cc['valor'] or d['k'] in usados or cc['k'] in usados: continue
            _grava(db, cid, conta, 'sugestao', [d['k']], [cc['k']]); usados.update((d['k'], cc['k'])); feitos += 1
        _trilha(db, cid, conta, 'sugestoes_aceitas', {'pares': feitos, 'enviados': len(pares)})
    return {'conciliados': feitos}


@router.post('/company/{company_id}/razao/{conta}/automatica')
def rodar_automatica(company_id: str, conta: str, req: Request):
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        _schema(db); c = _conta(db, cid, conta)
        n = _auto(db, cid, conta, c['itens'])
    return {'conciliados': n}


@router.post('/company/{company_id}/razao/{conta}/combinar')
async def combinar(company_id: str, conta: str, req: Request):
    """Para os lançamentos escolhidos (um lado), procura no outro lado conjuntos em aberto com a mesma soma."""
    _local(req, False); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    ks = (await _json(req)).get('chaves') or []
    with _db() as db:
        _schema(db)
        c, itens, ativas, ocup, orfas, _ = _visao(db, cid, conta)
    por_k = {x['k']: x for x in itens}
    alvo = [por_k[k] for k in ks if k in por_k and k not in ocup and not por_k[k].get('anterior')]
    if not alvo or len({x['lado'] for x in alvo}) != 1: raise HTTPException(422, 'Escolha lançamentos em aberto de um só lado')
    lado = alvo[0]['lado']
    outros = [x for x in itens if x['lado'] != lado and x['k'] not in ocup and not x.get('anterior')]
    return {'lado_alvo': lado, 'combinacoes': combinacoes(alvo, outros, af=afinidade(itens))}


@router.delete('/company/{company_id}/razao/{conta}/conciliacao/{mid}')
def desfazer(company_id: str, conta: str, mid: str, req: Request):
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta) or not re.fullmatch(r'[0-9a-f]{16}', mid): raise HTTPException(422, 'Identificador inválido')
    with _db() as db:
        _schema(db)
        n = db.execute('UPDATE razao_v14_conciliacoes SET desfeito_em=? WHERE id=? AND company_id=? AND conta=? AND desfeito_em IS NULL', (agora(), mid, cid, conta)).rowcount
        if not n: raise HTTPException(404, 'Conciliação não encontrada')
        _trilha(db, cid, conta, 'desfeita', {'id': mid})
        import razao_cruzamento_v320                    # v3.0.20: conciliação entre contas desfaz os dois lados
        razao_cruzamento_v320.desfazer_ligada(db, cid, conta, mid)
    return {'desfeita': True}


@router.post('/company/{company_id}/razao/{conta}/desfazer-automaticas')
def desfazer_automaticas(company_id: str, conta: str, req: Request):
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        _schema(db)
        n = db.execute("UPDATE razao_v14_conciliacoes SET desfeito_em=? WHERE company_id=? AND conta=? AND tipo IN ('automatica','nota') AND desfeito_em IS NULL", (agora(), cid, conta)).rowcount
        _trilha(db, cid, conta, 'automaticas_desfeitas', {'quantidade': n})
    return {'desfeitas': n}


@router.delete('/company/{company_id}/razao/{conta}')
def excluir(company_id: str, conta: str, req: Request):
    """Remove o Razão importado. As conciliações ficam guardadas e voltam se o Razão for reimportado."""
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        _schema(db)
        if not db.execute('DELETE FROM razao_v14_contas WHERE company_id=? AND conta=?', (cid, conta)).rowcount: raise HTTPException(404, 'Razão não encontrado')
        _trilha(db, cid, conta, 'razao_excluido', {})
    return {'excluido': True}


@router.get('/company/{company_id}/razao/{conta}/abertos.xlsx')
def abertos_xlsx(company_id: str, conta: str, req: Request):
    """Composição do saldo: lançamentos em aberto, para conferir ou mandar ao cliente."""
    _local(req, False); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    import razao_excel
    with _db() as db:
        _schema(db)
        cnpj, nome_emp = company_record(db, cid)
        c, itens, ativas, ocup, orfas, resumo = _visao(db, cid, conta)
        notas, revisao = notas_e_revisao(db, cid, conta, resumo, len(ativas))
    validas = set(ocup.values())
    conteudo = razao_excel.gerar(nome_emp, re.sub(r'\D', '', str(cnpj)), c, itens, [m for m in ativas if m['id'] in validas], resumo, notas, revisao,
                                 por_pessoa(c, itens))
    nome = f"razao_{c['conta']}_em_aberto.xlsx"
    return Response(conteudo, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers={'Content-Disposition': f'attachment; filename="{nome}"'})


# ------------------------------------------------------------------ v3.0.114: excluir o Razão importado por arquivo ou inteiro
@router.get('/company/{company_id}/razao-arquivos')
def arquivos(company_id: str, req: Request):
    """Arquivos de Razão importados (cada conta guarda o arquivo de onde veio por último)."""
    _local(req, False); cid = only(company_id)
    with _db() as db:
        _schema(db)
        rows = db.execute('SELECT sha256,filename,MIN(inicio),MAX(fim),COUNT(*),MAX(imported_at) FROM razao_v14_contas '
                          'WHERE company_id=? GROUP BY sha256,filename ORDER BY MAX(imported_at) DESC', (cid,)).fetchall()
    return {'arquivos': [{'sha': s, 'nome': n, 'inicio': i, 'fim': f, 'contas': c, 'importado_em': em} for s, n, i, f, c, em in rows]}


def _excluir_onde(db, cid, sha=None):
    q, p = 'SELECT conta FROM razao_v14_contas WHERE company_id=?', [cid]
    if sha:
        q += ' AND sha256=?'; p.append(sha)
    contas = [r[0] for r in db.execute(q, p).fetchall()]
    db.execute(q.replace('SELECT conta', 'DELETE'), p)
    for c in contas:
        _trilha(db, cid, c, 'razao_excluido', {'arquivo': sha or 'todos'})
    return len(contas)


@router.delete('/company/{company_id}/razao-arquivos/{sha}')
def excluir_arquivo(company_id: str, sha: str, req: Request):
    """Exclui todas as contas que vieram deste arquivo. As conciliações ficam guardadas e voltam se o Razão for reimportado."""
    _local(req); cid = only(company_id)
    if not re.fullmatch(r'[0-9a-f]{64}', sha): raise HTTPException(422, 'Arquivo inválido')
    with _db() as db:
        _schema(db)
        n = _excluir_onde(db, cid, sha)
    if not n: raise HTTPException(404, 'Arquivo de Razão não encontrado')
    return {'excluido': True, 'contas': n}


@router.delete('/company/{company_id}/razao-arquivos')
def excluir_tudo(company_id: str, req: Request, confirmar: str = ''):
    """Exclui todo o Razão importado da empresa (para importar outro do zero). Conciliações ficam guardadas.
    v3.0.155: exige ?confirmar=tudo — a confirmação não fica só na tela (padrão das outras exclusões em lote)."""
    _local(req); cid = only(company_id)
    if confirmar != 'tudo':
        raise HTTPException(422, 'Confirme a exclusão de todo o Razão da empresa')
    with _db() as db:
        _schema(db)
        n = _excluir_onde(db, cid)
    return {'excluido': True, 'contas': n}
