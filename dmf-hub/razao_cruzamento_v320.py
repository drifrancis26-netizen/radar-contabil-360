"""v3.0.20: cruzamento entre contas no Conciliador de Razão (ex.: Adiantamento a Fornecedores × Fornecedores).

Caso típico: o pagamento de uma nota foi lançado no Adiantamento (D adiantamento / C banco), mas a nota está
provisionada na conta do fornecedor (D despesa / C fornecedor). Dentro de cada conta, nenhum dos dois lançamentos
tem par, então o Adiantamento cresce e o fornecedor continua "em aberto". O cruzamento acha esses pares:

  * mesmo número de nota (ou título) nos dois históricos;
  * lados opostos (débito numa conta, crédito na outra) e mesma soma, ao centavo;
  * o mesmo fornecedor: o nome da conta do fornecedor (ou o histórico, em conta genérica) aparece no histórico;
  * só lançamentos em aberto nas duas contas.

Tudo é SUGESTÃO. Aceito pelo contador, vira uma conciliação "entre contas" em CADA conta, ligadas entre si
(razao_v320_cruzamentos). Desfazer de qualquer lado desfaz as duas. O par fica marcado como reclassificação a fazer
na Domínio (D fornecedor / C adiantamento); nada é lançado aqui.

Conferência de espelho (não concilia nada): lançamento de uma conta cuja contrapartida é outra conta importada
precisa aparecer no Razão da outra com o mesmo número, valor e lado oposto. São as duas pernas do MESMO lançamento,
por isso nunca são conciliadas uma com a outra.
"""
from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

import razao_v14 as RZ
from hub_api import _db, _local
from hub_setup import only

router = APIRouter(prefix='/api/v14')
Z = Decimal(0)
MAX_ITENS_GRUPO = 12

# número de nota/título no histórico: "NF 7043229", "NFPE 31688", "NFSE 1691", "NF-e 15", "CTE.174916", "FAT 47518",
# "PG. REF. <7043229/1>", "<9373 - 2/2>", "título 4211/1" (o título é outro número: não serve de nota)
_NOTA = re.compile(r'(?<![A-Z0-9])(?:NFPE|NFSE|NFS-?E|NF-?E|NFE|NF|N\.F\.?|NOTA\s+FISCAL|CT-?E|FAT(?:URA)?)\s*'
                   r'(?:N[º°O.]?\s*|:\s*|\.|-)?\s*(\d{2,20})(?!\d)')
_COLCHETE = re.compile(r'<\s*(?:[A-Z]{2,5}[.\s-]*)?(\d{2,20})\s*(?:[/-]\s*\d{1,3}(?:\s*/\s*\d{1,3})?)?\s*>')


def notas(historico: str) -> set:
    t = RZ._sem_acento(historico or '').upper()
    achados = {n.lstrip('0') for n in _NOTA.findall(t)} | {n.lstrip('0') for n in _COLCHETE.findall(t)}
    return {n for n in achados if n}


_PALAVRA = re.compile(r'[A-Z0-9]{3,}')
_VAZIAS = RZ._SUFIXOS | {'FORNECEDOR', 'FORNECEDORES', 'DIVERSOS', 'ADIANTAMENTO', 'PAGAMENTO', 'TITULO', 'REFERENTE',
                         'REF', 'VLR', 'NFPE', 'NFSE', 'NFE', 'PEDIDO', 'ADFV', 'PAGTO', 'ELETRON', 'COBRANCA', 'MATERIAIS',
                         'MATERIAL', 'CONSTRUCAO', 'BRASIL', 'BAHIA', 'SALVADOR', 'NORDESTE', 'ATRAVES', 'ABATIMENTO', 'ME'}


def _nome(t) -> set:
    return {w for w in _PALAVRA.findall(RZ._sem_acento(t or '').upper()) if w not in _VAZIAS and not w.isdigit()}


def _mesmo_fornecedor(nome_conta: set, historico_a: str, historico_b: str) -> bool:
    """A conta do fornecedor tem nome próprio: ele precisa aparecer no histórico do outro lado. Em conta genérica
    (FORNECEDORES DIVERSOS), compara o histórico dos dois lados."""
    alvo = nome_conta or _nome(historico_b)
    ha = _nome(historico_a)
    return bool(alvo) and RZ._comum(alvo, ha) >= min(2, len(alvo))


def sugerir(conta_a: dict, itens_a: list, ocup_a: set, outras: list) -> dict:
    """conta_a: {'conta','nome'}; outras: [{'conta','nome','itens','ocup'}]. Função pura (sem banco).
    Para cada nota em aberto na conta A, procura a mesma nota em aberto do lado oposto em outra conta, do mesmo
    fornecedor, com a mesma soma. Devolve sugestões (inequívocas) e a contagem de ambíguas."""
    abertos_a = [x for x in itens_a if x['k'] not in ocup_a and not x.get('anterior')]
    por_nota_a = defaultdict(list)
    for x in abertos_a:
        for n in notas(x['historico']):
            por_nota_a[n].append(x)
    indice_b = defaultdict(list)          # nota → [(conta, item)]
    lados_b = defaultdict(set)            # (conta, nota) → lados em aberto nessa conta
    nomes_b = {}
    for c in outras:
        if c['conta'] == conta_a['conta']:
            continue
        generica = bool(re.search(r'\bDIVERS', RZ._sem_acento(c['nome']).upper()))
        nomes_b[c['conta']] = (set() if generica else _nome(c['nome']), c['nome'])
        for x in c['itens']:
            if x['k'] in c['ocup'] or x.get('anterior'):
                continue
            for n in notas(x['historico']):
                indice_b[n].append((c['conta'], x)); lados_b[(c['conta'], n)].add(x['lado'])
    sugestoes, ambiguas, usados_a, usados_b = [], 0, set(), set()
    dentro = 0
    for n in sorted(por_nota_a):
        if n not in indice_b:
            continue
        # nota com os dois lados em aberto na própria conta A (ex.: adiantamento pago × abatimento): é conciliação
        # DENTRO da conta, não entre contas
        if {x['lado'] for x in por_nota_a[n]} == {'D', 'C'}:
            dentro += 1
            continue
        for lado_a in ('D', 'C'):
            ga = [x for x in por_nota_a[n] if x['lado'] == lado_a and x['k'] not in usados_a]
            if not ga:
                continue
            oposto = 'C' if lado_a == 'D' else 'D'
            numeros_a = {x['numero'] for x in ga if x['numero']}
            cand = defaultdict(list)
            for conta_b, x in indice_b[n]:
                if lados_b[(conta_b, n)] == {'D', 'C'}:
                    continue                          # a nota fecha dentro da conta B (ex.: NF × abatimento)
                if x['numero'] in numeros_a:
                    continue                          # espelho: a outra perna do MESMO lançamento
                if x['lado'] == oposto and (conta_b, x['k']) not in usados_b:
                    cand[conta_b].append(x)
            achados = []
            for conta_b, gb in cand.items():
                nome_b = nomes_b[conta_b][0]
                ga_f = [x for x in ga if any(_mesmo_fornecedor(nome_b, x['historico'], y['historico']) for y in gb)]
                if not ga_f or len(ga_f) + len(gb) > MAX_ITENS_GRUPO:
                    continue
                sa, sb = sum(Decimal(x['valor']) for x in ga_f), sum(Decimal(y['valor']) for y in gb)
                if sa == sb:
                    achados.append((conta_b, ga_f, gb))
                else:
                    # um lançamento de cada lado com o mesmo valor (ex.: uma das parcelas da nota)
                    um = [(x, y) for x in ga_f for y in gb if x['valor'] == y['valor']]
                    if len(um) == 1:
                        achados.append((conta_b, [um[0][0]], [um[0][1]]))
            if len(achados) == 1:
                conta_b, xa, xb = achados[0]
                usados_a.update(x['k'] for x in xa); usados_b.update((conta_b, y['k']) for y in xb)
                sugestoes.append({'nota': n, 'valor': str(sum(Decimal(x['valor']) for x in xa)), 'a': xa,
                                  'conta_b': conta_b, 'nome_b': nomes_b[conta_b][1], 'b': xb})
            elif len(achados) > 1:
                ambiguas += 1
    sugestoes.sort(key=lambda s: (min(x['data'] for x in s['a']), s['nota']))
    return {'sugestoes': sugestoes, 'ambiguas': ambiguas, 'dentro_da_conta': dentro}


def espelho(conta_a: dict, itens_a: list, outras: list) -> dict:
    """Lançamento da conta A com contrapartida numa conta importada precisa existir nela (mesmo nº, valor, lado oposto)."""
    contas = {c['conta']: c for c in outras if c['conta'] != conta_a['conta']}
    idx = {c: defaultdict(list) for c in contas}
    for c, d in contas.items():
        for x in d['itens']:
            if not x.get('anterior'):
                idx[c][(x['numero'], x['valor'], x['lado'])].append(x)
    conferidos, faltando = 0, []
    for x in itens_a:
        cp = str(x.get('contrapartida') or '')
        if x.get('anterior') or cp not in contas:
            continue
        if idx[cp].get((x['numero'], x['valor'], 'C' if x['lado'] == 'D' else 'D')):
            conferidos += 1
        else:
            faltando.append({'k': x['k'], 'data': x['data'], 'numero': x['numero'], 'valor': x['valor'], 'lado': x['lado'],
                             'historico': x['historico'], 'contrapartida': cp, 'nome_contrapartida': contas[cp]['nome']})
    return {'conferidos': conferidos, 'faltando': faltando[:200], 'faltando_total': len(faltando)}


# ------------------------------------------------------------------ banco

def _schema(db):
    RZ._schema(db)
    db.execute('''CREATE TABLE IF NOT EXISTS razao_v320_cruzamentos (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, conta_a TEXT NOT NULL, mid_a TEXT NOT NULL,
        conta_b TEXT NOT NULL, mid_b TEXT NOT NULL, nota TEXT NOT NULL, valor TEXT NOT NULL,
        criado_em TEXT NOT NULL, desfeito_em TEXT)''')
    db.execute('CREATE INDEX IF NOT EXISTS razao_v320_cruz_mid ON razao_v320_cruzamentos(company_id, mid_a, mid_b)')


def _todas(db, cid):
    """Todas as contas importadas da empresa, com os itens e as chaves já conciliadas (uma consulta por tabela)."""
    ativas = defaultdict(list)
    for conta, dj, cj in db.execute('SELECT conta,debitos_json,creditos_json FROM razao_v14_conciliacoes WHERE company_id=? AND desfeito_em IS NULL', (cid,)):
        ativas[conta].append(json.loads(dj) + json.loads(cj))
    out = []
    for conta, cl, nome, lj in db.execute('SELECT conta,classificacao,nome,lancamentos_json FROM razao_v14_contas WHERE company_id=?', (cid,)):
        itens = json.loads(lj); por_k = {x['k'] for x in itens}
        ocup = {k for ks in ativas[conta] if all(k in por_k for k in ks) for k in ks if not k.startswith('ANT|')}
        out.append({'conta': conta, 'classificacao': cl, 'nome': nome, 'itens': itens, 'ocup': ocup})
    return out


def _escolhidas(todas, conta, com):
    a = next((c for c in todas if c['conta'] == conta), None)
    if not a:
        raise HTTPException(404, 'Razão desta conta ainda não importado')
    if com:
        pedidas = {x for x in re.split(r'[,\s]+', com) if x}
        if any(not RZ.SAFE_CONTA.fullmatch(x) for x in pedidas):
            raise HTTPException(422, 'Conta inválida na lista')
        outras = [c for c in todas if c['conta'] in pedidas and c['conta'] != conta]
    else:
        outras = [c for c in todas if c['conta'] != conta]
    return a, outras


def _item(x):
    return {k: x[k] for k in ('k', 'data', 'numero', 'lado', 'valor', 'historico', 'contrapartida')}


@router.get('/company/{company_id}/razao/{conta}/cruzamento')
def ver_cruzamento(company_id: str, conta: str, req: Request, com: str = ''):
    """Sugestões entre a conta escolhida e as outras contas importadas (ou só as de `com`, separadas por vírgula)."""
    _local(req, False); cid = only(company_id)
    if not RZ.SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        _schema(db)
        todas = _todas(db, cid)
        a, outras = _escolhidas(todas, conta, com)
        cruz = [dict(zip(('id', 'conta_b', 'nota', 'valor', 'criado_em'), r)) for r in db.execute(
            'SELECT id,CASE WHEN conta_a=? THEN conta_b ELSE conta_a END,nota,valor,criado_em FROM razao_v320_cruzamentos '
            'WHERE company_id=? AND (conta_a=? OR conta_b=?) AND desfeito_em IS NULL ORDER BY criado_em DESC', (conta, cid, conta, conta))]
    s = sugerir(a, a['itens'], a['ocup'], outras)
    e = espelho(a, a['itens'], outras)
    nomes = {c['conta']: c['nome'] for c in todas}
    for x in cruz:
        x['nome_b'] = nomes.get(x['conta_b'], '')
    return {'conta': {'conta': a['conta'], 'nome': a['nome'], 'classificacao': a['classificacao']},
            'contas_cruzadas': len(outras),
            'sugestoes': [{**g, 'a': [_item(x) for x in g['a']], 'b': [_item(y) for y in g['b']]} for g in s['sugestoes']],
            'valor_sugerido': str(sum((Decimal(g['valor']) for g in s['sugestoes']), Z)),
            'ambiguas': s['ambiguas'], 'espelho': e, 'cruzamentos': cruz}


@router.post('/company/{company_id}/razao/{conta}/cruzamento')
async def aceitar_cruzamento(company_id: str, conta: str, req: Request):
    """Aceita pares entre contas: [{'a': [chaves desta conta], 'conta_b': '1630', 'b': [chaves da outra], 'nota': 'NF 123'}].
    Cada par é validado de novo: em aberto nas duas contas, lados opostos, mesma soma."""
    _local(req); cid = only(company_id)
    if not RZ.SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    body = await RZ._json(req)
    pares = body.get('pares') if isinstance(body, dict) else None
    if not isinstance(pares, list) or not pares or len(pares) > 2000:
        raise HTTPException(422, 'Lista de pares inválida')
    feitos, recusados = 0, []
    with _db() as db:
        _schema(db)
        todas = {c['conta']: c for c in _todas(db, cid)}
        if conta not in todas: raise HTTPException(404, 'Razão desta conta ainda não importado')
        a = todas[conta]; por_a = {x['k']: x for x in a['itens']}
        for i, p in enumerate(pares):
            conta_b = str(p.get('conta_b') or '')
            ka, kb = list(dict.fromkeys(p.get('a') or [])), list(dict.fromkeys(p.get('b') or []))
            b = todas.get(conta_b)
            if not b or conta_b == conta or not ka or not kb or len(ka) + len(kb) > MAX_ITENS_GRUPO:
                recusados.append(i); continue
            por_b = {x['k']: x for x in b['itens']}
            xa, xb = [por_a.get(k) for k in ka], [por_b.get(k) for k in kb]
            if (any(x is None or x.get('anterior') or x['k'] in a['ocup'] for x in xa)
                    or any(x is None or x.get('anterior') or x['k'] in b['ocup'] for x in xb)
                    or len({x['lado'] for x in xa}) != 1 or len({x['lado'] for x in xb}) != 1 or xa[0]['lado'] == xb[0]['lado']
                    or sum(Decimal(x['valor']) for x in xa) != sum(Decimal(x['valor']) for x in xb)):
                recusados.append(i); continue
            nota = re.sub(r'\s+', ' ', str(p.get('nota') or '')).strip()[:60]
            valor = sum((Decimal(x['valor']) for x in xa), Z)
            texto_a = f'Entre contas: {conta_b} {b["nome"]}' + (f' · {nota}' if nota else '') + ' · reclassificar na Domínio'
            texto_b = f'Entre contas: {conta} {a["nome"]}' + (f' · {nota}' if nota else '') + ' · reclassificar na Domínio'
            deb_a, cre_a = (ka, []) if xa[0]['lado'] == 'D' else ([], ka)
            deb_b, cre_b = (kb, []) if xb[0]['lado'] == 'D' else ([], kb)
            # diferença de cada lado = débitos − créditos daquela conta: o resumo da conta continua fechando
            mid_a = RZ._grava(db, cid, conta, 'entre_contas', deb_a, cre_a, valor if deb_a else -valor, texto_a)
            mid_b = RZ._grava(db, cid, conta_b, 'entre_contas', deb_b, cre_b, valor if deb_b else -valor, texto_b)
            xid = uuid.uuid4().hex[:16]
            db.execute('INSERT INTO razao_v320_cruzamentos VALUES (?,?,?,?,?,?,?,?,?,NULL)',
                       (xid, cid, conta, mid_a, conta_b, mid_b, nota, str(valor), RZ.agora()))
            for c1, c2, m in ((conta, conta_b, mid_a), (conta_b, conta, mid_b)):
                RZ._trilha(db, cid, c1, 'entre_contas', {'id': m, 'cruzamento': xid, 'com': c2, 'nota': nota, 'valor': str(valor)})
            a['ocup'].update(ka); b['ocup'].update(kb); feitos += 1
    return {'conciliados': feitos, 'recusados': recusados}


def desfazer_ligada(db, cid, conta, mid) -> bool:
    """Chamado ao desfazer uma conciliação: se ela é um cruzamento, desfaz também o outro lado."""
    _schema(db)
    r = db.execute('SELECT id,conta_a,mid_a,conta_b,mid_b FROM razao_v320_cruzamentos WHERE company_id=? AND desfeito_em IS NULL '
                   'AND ((conta_a=? AND mid_a=?) OR (conta_b=? AND mid_b=?))', (cid, conta, mid, conta, mid)).fetchone()
    if not r:
        return False
    xid, ca, ma, cb, mb = r
    em = RZ.agora()
    db.execute('UPDATE razao_v320_cruzamentos SET desfeito_em=? WHERE id=?', (em, xid))
    outra, mo = (cb, mb) if (ca, ma) == (conta, mid) else (ca, ma)
    if db.execute('UPDATE razao_v14_conciliacoes SET desfeito_em=? WHERE id=? AND company_id=? AND desfeito_em IS NULL', (em, mo, cid)).rowcount:
        RZ._trilha(db, cid, outra, 'desfeita', {'id': mo, 'cruzamento': xid, 'por': conta})
    return True
