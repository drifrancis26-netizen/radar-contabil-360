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
no sistema contábil (D fornecedor / C adiantamento); nada é lançado aqui.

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
_COLCHETE = re.compile(r'<\s*(?:[A-Z]{2,5}[.\s-]*)?(\d{2,20})\s*(?:[/-]\s*\d{1,3}){0,2}\s*>')
# "<ADFV.PEDIDO 774 - 190602>", "<PEDIDO 1911 - NF 213607>": o número depois do traço é a nota do pedido
_PEDIDO_NOTA = re.compile(r'<[^>]*?PEDIDO\s*\d+\s*-\s*(?:NF\.?\s*)?(\d{4,20})\s*>')


def notas(historico: str) -> set:
    t = RZ._sem_acento(historico or '').upper()
    achados = ({n.lstrip('0') for n in _NOTA.findall(t)} | {n.lstrip('0') for n in _COLCHETE.findall(t)}
               | {n.lstrip('0') for n in _PEDIDO_NOTA.findall(t)})
    return {n for n in achados if n}


_PALAVRA = re.compile(r'[A-Z0-9]{3,}')
_VAZIAS = RZ._SUFIXOS | {'FORNECEDOR', 'FORNECEDORES', 'DIVERSOS', 'ADIANTAMENTO', 'PAGAMENTO', 'TITULO', 'REFERENTE',
                         'REF', 'VLR', 'NFPE', 'NFSE', 'NFE', 'PEDIDO', 'ADFV', 'PAGTO', 'ELETRON', 'COBRANCA', 'MATERIAIS',
                         'MATERIAL', 'CONSTRUCAO', 'BRASIL', 'BAHIA', 'SALVADOR', 'NORDESTE', 'ATRAVES', 'ABATIMENTO', 'ME'}


from functools import lru_cache


@lru_cache(maxsize=200_000)
def _nome_cache(t: str) -> frozenset:
    return frozenset(w for w in _PALAVRA.findall(RZ._sem_acento(t).upper()) if w not in _VAZIAS and not w.isdigit())


def _nome(t) -> frozenset:
    return _nome_cache(t or '')


@lru_cache(maxsize=500_000)
def _parecida(a: str, b: str) -> bool:
    """Mesma palavra ou abreviação dela (MAD × MADEIRAS, FERR × FERRAGENS, AGROINDUSTRIA × AGROINDUSTRIAL)."""
    if a == b:
        return True
    curto, longo = sorted((a, b), key=len)
    return len(curto) >= 3 and longo.startswith(curto) and not curto.isdigit()


def _comum(ra, rb) -> set:
    rb = rb if isinstance(rb, frozenset) else frozenset(rb)
    return {a for a in ra if a in rb or any(_parecida(a, b) for b in rb)}


RARAS: set = set()          # palavras longas que aparecem no nome de no máximo 2 contas (preenchido em sugerir)


def _mesmo_fornecedor(nome_conta: set, historico_a: str, historico_b: str) -> bool:
    """A conta do fornecedor tem nome próprio: ele precisa aparecer no histórico do outro lado (duas palavras em
    comum, aceitando abreviação, ou uma palavra longa e rara, como INCOMAF ou POLIDIESEL). Em conta genérica
    (FORNECEDORES DIVERSOS), compara o histórico dos dois lados."""
    alvo = nome_conta or _nome(historico_b)
    if not alvo:
        return False
    em_comum = _comum(alvo, _nome(historico_a))
    return len(em_comum) >= min(2, len(alvo)) or any(len(w) >= 6 and w in RARAS for w in em_comum)


def sugerir(conta_a: dict, itens_a: list, ocup_a: set, outras: list, nomes_conhecidos: dict | None = None) -> dict:
    """conta_a: {'conta','nome'}; outras: [{'conta','nome','itens','ocup'}]. Função pura (sem banco).

    1. Para cada nota em aberto na conta A e cada conta B onde a mesma nota está em aberto do lado oposto, junta os
       lançamentos de A do MESMO fornecedor de B. Um lançamento de A que serve a mais de um fornecedor é ambíguo.
       Grupo com a mesma soma (ou um par de mesmo valor dentro dele) vira sugestão "forte".
    2. O que sobrar: nota e valor iguais a UM só lançamento em aberto de outra conta, mas com nome diferente
       (ex.: pagamento por marketplace) → sugestão "nome_diferente", que vem desmarcada para conferir.
    3. Pagamento de nota que já está conciliada na conta do fornecedor (mesma nota, valor e nome) → aviso de
       possível duplicidade (não concilia nada).
    """
    abertos_a = [x for x in itens_a if x['k'] not in ocup_a and not x.get('anterior')]
    notas_de = {x['k']: notas(x['historico']) for x in abertos_a}
    por_nota_a = defaultdict(list)
    for x in abertos_a:
        for n in notas_de[x['k']]:
            por_nota_a[n].append(x)
    contas_b = {c['conta']: c for c in outras if c['conta'] != conta_a['conta']}
    freq = defaultdict(int)
    for c in contas_b.values():
        for w in _nome(c['nome']):
            freq[w] += 1
    RARAS.clear(); RARAS.update(w for w, f in freq.items() if f <= 2 and len(w) >= 6)
    nomes_b, indice_b, fechados_b, lados_b = {}, defaultdict(list), defaultdict(list), defaultdict(set)
    for cb, c in contas_b.items():
        generica = bool(re.search(r'\bDIVERS', RZ._sem_acento(c['nome']).upper()))
        nomes_b[cb] = (set() if generica else _nome(c['nome']), c['nome'])
        for x in c['itens']:
            if x.get('anterior'):
                continue
            for n in notas(x['historico']):
                if x['k'] in c['ocup']:
                    fechados_b[n].append((cb, x))
                else:
                    indice_b[n].append((cb, x)); lados_b[(cb, n)].add(x['lado'])
    # número que aparece SOLTO no histórico (ex.: "Abatimento de adiantamento 196517 de ...", sem "NF"), por conta e lado
    def numeros(itens, ocup):
        out = defaultdict(set)
        for x in itens:
            if x['k'] in ocup or x.get('anterior'):
                continue
            for m in re.findall(r'(?<!\d)\d{3,20}(?!\d)', x['historico'] or ''):
                out[x['lado']].add(m.lstrip('0'))
        return out
    soltos_a = numeros(itens_a, ocup_a)
    soltos_b = {cb: numeros(c['itens'], c['ocup']) for cb, c in contas_b.items()}
    # nota com os dois lados em aberto na própria conta A (ex.: adiantamento pago × abatimento): é conciliação DENTRO
    dentro = {n for n, xs in por_nota_a.items() if {x['lado'] for x in xs} == {'D', 'C'}
              or any(n in soltos_a['C' if x['lado'] == 'D' else 'D'] for x in xs)}

    def candidatos(x, n):
        oposto = 'C' if x['lado'] == 'D' else 'D'
        return [(cb, y) for cb, y in indice_b.get(n, ()) if y['lado'] == oposto and lados_b[(cb, n)] != {'D', 'C'}
                and n not in soltos_b[cb][x['lado']]          # a nota também fecha dentro da conta B (abatimento sem "NF")
                and not (x['numero'] and y['numero'] == x['numero'])]

    # 1) grupos (nota, conta B, lado) com os lançamentos de A do mesmo fornecedor
    serve = defaultdict(set)                       # k de A → {(nota, conta B)} onde o nome bate
    grupos_b = defaultdict(list)
    for n, xs in por_nota_a.items():
        if n in dentro:
            continue
        for x in xs:
            for cb, y in candidatos(x, n):
                if _mesmo_fornecedor(nomes_b[cb][0], x['historico'], y['historico']):
                    serve[x['k']].add((n, cb))
                    if y not in grupos_b[(n, cb, x['lado'])]:
                        grupos_b[(n, cb, x['lado'])].append(y)
    sugestoes, usados_a, usados_b, ambiguas = [], set(), set(), 0
    por_grupo = defaultdict(list)
    for x in abertos_a:
        alvos = serve.get(x['k'])
        if not alvos:
            continue
        if len(alvos) > 1:
            ambiguas += 1; continue
        n, cb = next(iter(alvos)); por_grupo[(n, cb, x['lado'])].append(x)
    for (n, cb, lado), xa in sorted(por_grupo.items()):
        xb = grupos_b[(n, cb, lado)]
        if len(xa) + len(xb) > MAX_ITENS_GRUPO:
            continue
        if sum(Decimal(x['valor']) for x in xa) != sum(Decimal(y['valor']) for y in xb):
            um = [(x, y) for x in xa for y in xb if x['valor'] == y['valor']]
            if len(um) != 1:
                continue
            xa, xb = [um[0][0]], [um[0][1]]
        if any(x['k'] in usados_a for x in xa) or any((cb, y['k']) in usados_b for y in xb):
            continue
        usados_a.update(x['k'] for x in xa); usados_b.update((cb, y['k']) for y in xb)
        sugestoes.append({'nota': n, 'valor': str(sum(Decimal(x['valor']) for x in xa)), 'a': xa, 'conta_b': cb,
                          'nome_b': nomes_b[cb][1], 'b': xb, 'confianca': 'forte'})
    # 2) nome diferente: nota + valor iguais a um único lançamento em aberto, sem outro candidato. Se o histórico cita
    #    outro fornecedor com conta na empresa (mesmo fora desta busca), não é sugerido.
    conhecidos = [(cb, _nome(nm)) for cb, nm in (nomes_conhecidos or {cb: c['nome'] for cb, c in contas_b.items()}).items()
                  if cb != conta_a['conta'] and not re.search(r'\bDIVERS', RZ._sem_acento(nm).upper())]
    fracas = 0
    for x in abertos_a:
        if x['k'] in usados_a or x['k'] in serve:
            continue
        cands = [(n, cb, y) for n in notas_de[x['k']] if n not in dentro for cb, y in candidatos(x, n)
                 if y['valor'] == x['valor'] and (cb, y['k']) not in usados_b]
        if len({(cb, y['k']) for _, cb, y in cands}) != 1:
            continue
        if any(tn and _mesmo_fornecedor(tn, x['historico'], '') for _, tn in conhecidos):
            continue                                     # o histórico nomeia um fornecedor conhecido
        n, cb, y = cands[0]
        usados_a.add(x['k']); usados_b.add((cb, y['k'])); fracas += 1
        sugestoes.append({'nota': n, 'valor': x['valor'], 'a': [x], 'conta_b': cb, 'nome_b': nomes_b[cb][1], 'b': [y],
                          'confianca': 'nome_diferente'})
    # 3) possível duplicidade: a nota já está baixada no fornecedor
    duplicidade = []
    for x in abertos_a:
        # adiantamento de pedido segue o fluxo normal (pago antes, abatido depois): não é duplicidade
        if x['k'] in usados_a or re.search(r'ADIANT|ADFV', RZ._sem_acento(x['historico']).upper()):
            continue
        for n in notas_de[x['k']]:
            hit = [(cb, y) for cb, y in fechados_b.get(n, ()) if y['valor'] == x['valor'] and y['lado'] != x['lado']
                   and not (x['numero'] and y['numero'] == x['numero'])
                   and _mesmo_fornecedor(nomes_b[cb][0], x['historico'], y['historico'])]
            if hit:
                cb, y = hit[0]
                duplicidade.append({'k': x['k'], 'data': x['data'], 'valor': x['valor'], 'historico': x['historico'], 'nota': n,
                                    'conta_b': cb, 'nome_b': nomes_b[cb][1], 'data_b': y['data'], 'historico_b': y['historico']})
                break
    sugestoes.sort(key=lambda s: (s['confianca'] != 'forte', min(x['data'] for x in s['a']), s['nota']))
    return {'sugestoes': sugestoes, 'ambiguas': ambiguas, 'dentro_da_conta': len(dentro & set(indice_b)),
            'nome_diferente': fracas, 'duplicidade': duplicidade}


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
    s = sugerir(a, a['itens'], a['ocup'], outras, {c['conta']: c['nome'] for c in todas})
    e = espelho(a, a['itens'], outras)
    nomes = {c['conta']: c['nome'] for c in todas}
    for x in cruz:
        x['nome_b'] = nomes.get(x['conta_b'], '')
    return {'conta': {'conta': a['conta'], 'nome': a['nome'], 'classificacao': a['classificacao']},
            'contas_cruzadas': len(outras),
            'sugestoes': [{**g, 'a': [_item(x) for x in g['a']], 'b': [_item(y) for y in g['b']]} for g in s['sugestoes']],
            'valor_sugerido': str(sum((Decimal(g['valor']) for g in s['sugestoes']), Z)),
            'valor_forte': str(sum((Decimal(g['valor']) for g in s['sugestoes'] if g['confianca'] == 'forte'), Z)),
            'ambiguas': s['ambiguas'], 'nome_diferente': s['nome_diferente'], 'duplicidade': s['duplicidade'][:200],
            'espelho': e, 'cruzamentos': cruz}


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
            texto_a = f'Entre contas: {conta_b} {b["nome"]}' + (f' · {nota}' if nota else '') + ' · reclassificar no sistema contábil'
            texto_b = f'Entre contas: {conta} {a["nome"]}' + (f' · {nota}' if nota else '') + ' · reclassificar no sistema contábil'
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


# ------------------------------------------------------------------ relatório Excel: tudo o que foi conciliado entre contas

@router.get('/company/{company_id}/razao-entre-contas.xlsx')
def excel_entre_contas(company_id: str, req: Request, conta: str = ''):
    """Uma linha por par aceito (empresa inteira, ou só os que envolvem `conta`), com a reclassificação a fazer na
    Domínio, mais a aba com cada lançamento. Somente leitura."""
    _local(req, False); cid = only(company_id)
    if conta and not RZ.SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo
    from texto_pt import seguro
    from hub_setup import company_record
    with _db() as db:
        _schema(db)
        cnpj, nome_emp = company_record(db, cid)
        contas = {c: (cl, nm, {x['k']: x for x in json.loads(lj)}) for c, cl, nm, lj in
                  db.execute('SELECT conta,classificacao,nome,lancamentos_json FROM razao_v14_contas WHERE company_id=?', (cid,))}
        conc = {i: (json.loads(dj), json.loads(cj)) for i, dj, cj in
                db.execute('SELECT id,debitos_json,creditos_json FROM razao_v14_conciliacoes WHERE company_id=? AND tipo=?', (cid, 'entre_contas'))}
        q = ('SELECT id,conta_a,mid_a,conta_b,mid_b,nota,valor,criado_em FROM razao_v320_cruzamentos WHERE company_id=? AND desfeito_em IS NULL'
             + (' AND (conta_a=? OR conta_b=?)' if conta else '') + ' ORDER BY criado_em, id')
        pares = db.execute(q, (cid, conta, conta) if conta else (cid,)).fetchall()
    wb = Workbook(); ws = wb.active; ws.title = 'Entre contas'
    det = wb.create_sheet('Lançamentos')
    tit = Font(name='Arial', bold=True, size=13); neg = Font(name='Arial', bold=True); base = Font(name='Arial', size=10)
    ws['A1'] = seguro(f'Conciliações entre contas · {nome_emp}'); ws['A1'].font = tit
    ws['A2'] = f'CNPJ {cnpj} · {len(pares)} pares · reclassificar no sistema contábil (nada foi lançado pelo Saldovera)'; ws['A2'].font = base
    cab = ['Nº', 'Nota', 'Valor', 'Conta (lançamentos)', 'Nome da conta', 'Data(s)', 'Histórico', 'Outra conta', 'Nome da outra conta',
           'Data(s) na outra', 'Histórico na outra', 'Reclassificar: débito', 'Reclassificar: crédito', 'Aceito em (UTC)']
    ws.append([]); ws.append(cab)
    det.append(['Nº do par', 'Conta', 'Nome da conta', 'Data', 'Número', 'Lado', 'Valor', 'Histórico', 'Contrapartida'])
    def lanc(c, mid):
        cl, nm, por_k = contas.get(c, ('', '', {}))
        d, cr = conc.get(mid, ([], []))
        return [por_k[k] for k in d + cr if k in por_k]
    total = Decimal(0)
    for n, (xid, ca, ma, cb, mb, nota, valor, em) in enumerate(pares, 1):
        xa, xb = lanc(ca, ma), lanc(cb, mb)
        lado_a = xa[0]['lado'] if xa else 'D'
        debito, credito = (cb, ca) if lado_a == 'D' else (ca, cb)
        v = Decimal(valor); total += v
        nome = lambda c: contas.get(c, ('', '', {}))[1]
        ws.append([n, nota, float(v), ca, seguro(nome(ca)), ', '.join(sorted({x['data'] for x in xa})), seguro(' | '.join(x['historico'] for x in xa)),
                   cb, seguro(nome(cb)), ', '.join(sorted({x['data'] for x in xb})), seguro(' | '.join(x['historico'] for x in xb)),
                   f'{debito} {nome(debito)}', f'{credito} {nome(credito)}', em])
        for c, xs in ((ca, xa), (cb, xb)):
            for x in xs:
                det.append([n, c, seguro(nome(c)), x['data'], x['numero'], 'Débito' if x['lado'] == 'D' else 'Crédito', float(Decimal(x['valor'])),
                            seguro(x['historico']), x.get('contrapartida') or ''])
    fim = ws.max_row
    ws.append([]); ws.append(['', 'Total', float(total)]); ws.cell(ws.max_row, 2).font = neg; ws.cell(ws.max_row, 3).font = neg
    for sh, ini, ult, larg in ((ws, 4, fim, [6, 12, 14, 10, 34, 14, 60, 10, 34, 14, 60, 34, 34, 20]),
                               (det, 1, det.max_row, [9, 10, 34, 12, 10, 9, 14, 70, 13])):
        for i, w in enumerate(larg, 1):
            sh.column_dimensions[get_column_letter(i)].width = w
        for row in sh.iter_rows(min_row=ini, max_row=sh.max_row):
            for c in row:
                if not c.font.bold:
                    c.font = base
                if isinstance(c.value, float):
                    c.number_format = '#,##0.00'
        for c in sh[ini]:
            c.font = Font(name='Arial', bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor='2F4BD8')
        sh.freeze_panes = sh.cell(ini + 1, 1)
        if ult > ini:
            t = Table(displayName=f'T{"Pares" if sh is ws else "Lanc"}', ref=f'A{ini}:{get_column_letter(len(larg))}{ult}')
            t.tableStyleInfo = TableStyleInfo(name='TableStyleLight9', showRowStripes=True); sh.add_table(t)
    for row in ws.iter_rows(min_row=5, max_row=fim):
        for c in (row[6], row[10]):
            c.alignment = Alignment(wrap_text=True, vertical='top')
    buf = io.BytesIO(); wb.save(buf)
    from fastapi.responses import Response
    nome_arq = f'entre_contas{"_" + conta if conta else ""}.xlsx'
    return Response(buf.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nome_arq}"'})
