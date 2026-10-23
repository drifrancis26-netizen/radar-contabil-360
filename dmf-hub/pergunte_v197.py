"""v1.9.7 — Pergunte ao Saldovera ("Vero").

Perguntas em português sobre os dados da empresa, SOMENTE LEITURA. A resposta sempre sai de consultas locais
(lançamentos do mês, contas, notas da Domínio, indicadores, busca geral); a IA, quando ligada, só escolhe quais
consultas fazer e escreve a resposta a partir dos números que elas devolveram. Sem IA, um interpretador por
regras atende as perguntas mais comuns ("quanto pagamos de frete em agosto?", "maiores fornecedores",
"quais contas não fecham?", "notas do fornecedor X", "como está a liquidez?").
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

import ia_nucleo as IA
from hub_api import _db, _local
from hub_setup import only, company_record, make_tables

router = APIRouter(prefix='/api/v19')
Z = Decimal('0')
MESES = ['janeiro', 'fevereiro', 'marco', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower()).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 /,.-]', ' ', s)).strip()


def _brl(v):
    s = f'{Decimal(v):,.2f}'
    return 'R$ ' + s.replace(',', 'X').replace('.', ',').replace('X', '.')


def _mes_txt(m):
    try:
        return f'{MESES[int(m[5:7]) - 1].replace("marco", "março")}/{m[:4]}'
    except Exception:
        return m


# ------------------------------------------------------------------ dados (com cache por pergunta)

class Dados:
    def __init__(self, db, cid, req):
        self.db, self.cid, self.req = db, cid, req
        self._lanc, self._contas = {}, None

    def meses(self):
        from contas_v195 import _fontes
        f = _fontes(self.db, self.cid)
        return sorted({x['inicio'][:7] for v in f.values() for k in ('extratos', 'financeiros') for x in v[k] if x['inicio']}, reverse=True)

    def mes_padrao(self):
        m = self.meses()
        return m[0] if m else ''

    def contas_bancarias(self):
        return [dict(zip(('id', 'nome', 'conta', 'codigo'), r)) for r in self.db.execute(
            'SELECT id,name,account_number,dominio_code FROM bank_accounts WHERE company_id=? ORDER BY name', (self.cid,))]

    def lancamentos(self, mes):
        """Todos os lançamentos do mês, de todas as contas (o mesmo que a Conciliação mostra)."""
        if mes in self._lanc:
            return self._lanc[mes]
        from contas_v195 import _fontes, _do_mes
        from hub_motor_v109 import _compute
        out = []
        fontes = _fontes(self.db, self.cid)
        for b in self.contas_bancarias():
            v = fontes.get(b['id'], {'extratos': [], 'virtuais': [], 'financeiros': []})
            fin, ext = _do_mes(v['financeiros'], mes), _do_mes(v['extratos'], mes)
            virt = next((x for x in v['virtuais'] if fin and x.get('financeiro') == fin['id']), None)
            ids = (virt['id'], fin['id']) if virt else (ext['id'], fin['id']) if (ext and fin) else None
            if not ids:
                continue
            try:
                m, plan = _compute(self.db, self.cid, *ids)
            except HTTPException:
                continue
            for s in m['items']:
                ln = (s.get('lines') or [{}])[0]
                entrada = Decimal(s['amount']) > 0
                contra = (ln.get('credit') if entrada else ln.get('debit')) or s.get('contra') or ''
                out.append({'data': s['date'], 'valor': Decimal(s['amount']), 'historico': s['history'], 'pessoa': s.get('party') or '',
                            'conta_bancaria': b['nome'], 'contra': contra, 'contra_nome': (plan.get(contra) or {}).get('description', ''),
                            'camada': s['layer'], 'aprovado': s['decision']['status'] == 'APROVADO'})
        self._lanc[mes] = out
        return out


# ------------------------------------------------------------------ consultas (as "ferramentas" do Vero)

def _sentido_ok(v, sentido):
    return sentido not in ('entrada', 'saida') or ((v > 0) if sentido == 'entrada' else (v < 0))


def _bate(texto, palavras):
    t = _norm(texto)
    return all(p in t for p in palavras)


def c_lancamentos(d, texto='', mes='', sentido='', conta_bancaria='', **_):
    mes = mes or d.mes_padrao()
    pal = [w for w in _norm(texto).split() if len(w) >= 3]
    cb = _norm(conta_bancaria)
    it = [x for x in d.lancamentos(mes) if _sentido_ok(x['valor'], sentido) and (not pal or _bate(x['historico'] + ' ' + x['pessoa'] + ' ' + x['contra_nome'], pal))
          and (not cb or cb in _norm(x['conta_bancaria']))]
    tot = sum((x['valor'] for x in it), Z)
    top = sorted(it, key=lambda x: -abs(x['valor']))[:15]
    return {'consulta': 'lancamentos', 'mes': mes, 'filtro': {'texto': texto, 'sentido': sentido, 'conta_bancaria': conta_bancaria},
            'quantidade': len(it), 'total': str(tot), 'entradas': str(sum((x['valor'] for x in it if x['valor'] > 0), Z)),
            'saidas': str(sum((x['valor'] for x in it if x['valor'] < 0), Z)),
            'itens': [{'data': x['data'], 'valor': str(x['valor']), 'historico': x['historico'][:120], 'conta_bancaria': x['conta_bancaria'],
                       'conta_contabil': (x['contra'] + ' ' + x['contra_nome']).strip()} for x in top]}


def c_maiores(d, mes='', sentido='saida', agrupar='pessoa', n=10, incluir_transferencias='', **_):
    mes = mes or d.mes_padrao()
    g = defaultdict(lambda: [Z, 0])
    for x in d.lancamentos(mes):
        if not _sentido_ok(x['valor'], sentido):
            continue
        # transferência entre contas da própria empresa não é fornecedor nem cliente
        if not incluir_transferencias and (x['camada'] in ('TRANSFERENCIA', 'GRUPO') or 'TRANSFERENCIA ENTRE CONTAS' in _norm(x['pessoa']).upper()):
            continue
        k = {'conta': (x['contra'] + ' ' + x['contra_nome']).strip() or 'Sem conta', 'conta_bancaria': x['conta_bancaria'],
             'historico': ' '.join(_norm(x['historico']).split()[:3]).upper()}.get(agrupar) or (x['pessoa'] or 'Sem nome')
        g[k][0] += abs(x['valor']); g[k][1] += 1
    top = sorted(g.items(), key=lambda kv: -kv[1][0])[:max(1, min(int(n or 10), 30))]
    return {'consulta': 'maiores', 'mes': mes, 'sentido': sentido, 'agrupar': agrupar,
            'itens': [{'nome': k, 'total': str(v[0]), 'quantidade': v[1]} for k, v in top]}


def c_contas(d, mes='', **_):
    from contas_v195 import contas as rota_contas, resumo as rota_resumo
    mes = mes or d.mes_padrao()
    lista = rota_contas(d.cid, d.req, mes)
    out = []
    for c in lista['contas']:
        try:
            r = rota_resumo(d.cid, c['bank_id'], d.req, mes)
        except HTTPException:
            continue
        conf, prova, L = r.get('conferencia') or {}, r.get('prova') or {}, r.get('lancamentos') or {}
        fecha = prova.get('diferenca_com_tudo_aprovado') not in (None, '') and abs(Decimal(prova['diferenca_com_tudo_aprovado'])) < Decimal('0.005')
        out.append({'conta': c['nome'], 'modo': r['modo'], 'fecha_com_banco': fecha, 'diferenca': conf.get('diferenca'),
                    'lancamentos': L.get('total'), 'reconhecidos': L.get('reconhecidos'), 'aprovados': L.get('aprovados'), 'situacao': r.get('situacao')})
    return {'consulta': 'contas', 'mes': mes, 'itens': out}


def c_notas(d, pessoa='', tipo='', mes='', **_):
    pal = [w for w in _norm(pessoa).split() if len(w) >= 3]
    it = []
    for t, blob in d.db.execute('SELECT tipo,notes_json FROM motor_fiscal_v109 WHERE company_id=?', (d.cid,)):
        if tipo in ('entradas', 'saidas') and t != tipo:
            continue
        for x in json.loads(blob or '[]'):
            if mes and str(x.get('data', ''))[:7] != mes:
                continue
            if pal and not _bate(x.get('parte_nome', ''), pal):
                continue
            it.append((t, x))
    tot = sum((Decimal(str(x.get('valor') or 0)) for _, x in it), Z)
    por_mes = defaultdict(lambda: Z)
    for _, x in it:
        por_mes[str(x.get('data', ''))[:7]] += Decimal(str(x.get('valor') or 0))
    top = sorted(it, key=lambda tx: -Decimal(str(tx[1].get('valor') or 0)))[:10]
    return {'consulta': 'notas', 'filtro': {'pessoa': pessoa, 'tipo': tipo, 'mes': mes}, 'quantidade': len(it), 'total': str(tot),
            'por_mes': {k: str(v) for k, v in sorted(por_mes.items())},
            'itens': [{'tipo': t, 'data': x.get('data'), 'numero': x.get('numero'), 'pessoa': x.get('parte_nome'), 'valor': x.get('valor'), 'cfop': x.get('cfop')} for t, x in top]}


def c_indicadores(d, **_):
    from radar_v2 import radar as radar_dados
    from agentes_v196 import resumo_para_analista, leitura_automatica
    try:
        r = radar_dados(d.cid, d.req)
    except HTTPException:
        return {'consulta': 'indicadores', 'erro': 'Plano de contas não importado'}
    if not r.get('balancete'):
        return {'consulta': 'indicadores', 'erro': 'Importe o Balancete para ver os indicadores'}
    res = resumo_para_analista(r)
    return {'consulta': 'indicadores', 'periodo': res['balancete_periodo'], 'indicadores': res['indicadores'], 'dre_acumulada': res['dre_acumulada'],
            'pontos': leitura_automatica(res)[:8]}


def c_buscar(d, q='', **_):
    from fechamento_v19 import buscar
    r = buscar(d.db, d.cid, str(q)[:120], limite=20)
    return {'consulta': 'buscar', 'q': q, 'total': r.get('total'), 'por_fonte': r.get('por_fonte'), 'itens': r.get('resultados', [])[:20]}


CONSULTAS = {'lancamentos': c_lancamentos, 'maiores': c_maiores, 'contas': c_contas, 'notas': c_notas, 'indicadores': c_indicadores, 'buscar': c_buscar}
DESCRICAO = """Consultas disponíveis (use só estas):
- lancamentos {texto?, mes?: "AAAA-MM", sentido?: "entrada"|"saida", conta_bancaria?} → total e maiores lançamentos do mês (histórico, pessoa ou conta contábil contém o texto)
- maiores {mes?, sentido: "entrada"|"saida", agrupar: "pessoa"|"conta"|"conta_bancaria"|"historico", n?} → ranking do mês
- contas {mes?} → cada conta bancária: fecha com o banco?, diferença, lançamentos, reconhecidos, aprovados
- notas {pessoa?, tipo?: "entradas"|"saidas", mes?} → notas fiscais da Domínio (entradas = compras de fornecedores, saídas = vendas a clientes)
- indicadores {} → liquidez, endividamento, margens, DRE acumulada e pontos de atenção (Balancete)
- buscar {q} → procura um valor (ex.: 4.725,00) ou texto em extratos, financeiros, notas, razão e balancete"""


def executar(d, consultas):
    out = []
    for c in consultas[:4]:
        nome = str((c or {}).get('ferramenta') or (c or {}).get('consulta') or '')
        f = CONSULTAS.get(nome)
        if not f:
            continue
        args = {k: v for k, v in ((c or {}).get('args') or {}).items() if isinstance(v, (str, int)) and len(str(v)) <= 120}
        if args.get('mes') and not re.fullmatch(r'\d{4}-\d{2}', str(args['mes'])):
            args.pop('mes')
        try:
            out.append(f(d, **args))
        except Exception as e:                 # uma consulta ruim não derruba a resposta
            out.append({'consulta': nome, 'erro': str(e)[:200]})
    return out


# ------------------------------------------------------------------ interpretador por regras (sem IA)

def _mes_da_pergunta(p, meses):
    n = _norm(p)
    for i, nome in enumerate(MESES):
        if re.search(r'\b' + nome + r'\b', n):
            ano = re.search(r'\b(20\d\d)\b', n)
            mm = f'{i + 1:02d}'
            if ano:
                return f'{ano.group(1)}-{mm}'
            cand = [m for m in meses if m.endswith('-' + mm)]
            return cand[0] if cand else ''
    m = re.search(r'\b(\d{1,2})/(20\d\d)\b', n)
    if m:
        return f'{m.group(2)}-{int(m.group(1)):02d}'
    return ''


PARADAS = set('quanto quanta quantos quais qual que como o a os as de do da dos das em no na nos nas para pra com por foi foram tem teve '
              'pagamos pagou pago paguei gastamos gastou gasto recebemos recebeu recebido entrou saiu entrada entradas saida saidas '
              'empresa mes este esse neste nesse total valor valores ao aos e me mostre mostra liste lista ver quero saber sobre '
              'lancamentos lancamento movimentos movimento banco bancos conta contas'.split())


def interpretar(p, meses):
    n = _norm(p)
    mes = _mes_da_pergunta(p, meses)
    sentido = 'saida' if re.search(r'\b(pag|gast|saiu|saida|despes|compr)', n) else 'entrada' if re.search(r'\b(receb|entrou|entrada|vend|fatur)', n) else ''
    if re.search(r'\b(liquidez|endividamento|margem|margens|indicador|indice|lucro|situacao|ir |irpj|csll|tribut|imposto)', n + ' '):
        return [{'ferramenta': 'indicadores', 'args': {}}]
    if re.search(r'\b(fecha|fecham|diferenca|conferencia|bate|batem)\b', n) and re.search(r'\bconta', n):
        return [{'ferramenta': 'contas', 'args': {'mes': mes}}]
    if re.search(r'\b(maior|maiores|principais|top|ranking)\b', n):
        agrupar = 'conta' if re.search(r'\b(despesa|conta contabil|natureza)', n) else 'pessoa'
        if re.search(r'\bfornecedor', n):
            sentido = 'saida'
        if re.search(r'\bcliente', n):
            sentido = 'entrada'
        return [{'ferramenta': 'maiores', 'args': {'mes': mes, 'sentido': sentido or 'saida', 'agrupar': agrupar}}]
    if re.search(r'\b(nota|notas|nf|nfe|compramos|vendemos|faturamos)\b', n):
        tipo = 'saidas' if re.search(r'\b(vend|cliente|saida|fatur)', n) else 'entradas' if re.search(r'\b(compr|fornecedor|entrada)', n) else ''
        pal = [w for w in n.split() if w not in PARADAS and len(w) >= 3 and not re.fullmatch(r'[\d/,.-]+', w)
               and w not in MESES and w not in ('nota', 'notas', 'fiscal', 'fiscais', 'fornecedor', 'cliente', 'compramos', 'vendemos', 'faturamos', 'nfe')]
        return [{'ferramenta': 'notas', 'args': {'pessoa': ' '.join(pal), 'tipo': tipo, 'mes': mes}}]
    if re.fullmatch(r'(r\$\s*)?[\d.]+(,\d{1,2})?', n.strip()) or re.search(r'\bonde\b', n):
        alvo = re.search(r'[\d.]+,\d{2}|\d+', n)
        return [{'ferramenta': 'buscar', 'args': {'q': alvo.group(0) if alvo else p[:60]}}]
    pal = [w for w in n.split() if w not in PARADAS and len(w) >= 3 and w not in MESES and not re.fullmatch(r'[\d/,.-]+', w)]
    return [{'ferramenta': 'lancamentos', 'args': {'texto': ' '.join(pal[:3]), 'mes': mes, 'sentido': sentido}}]


def responder_sem_ia(resultados):
    """Texto curto a partir dos resultados (sem IA)."""
    frases = []
    for r in resultados:
        c = r.get('consulta')
        if r.get('erro'):
            frases.append(r['erro']); continue
        if c == 'lancamentos':
            f = r['filtro']; alvo = f'"{f["texto"]}"' if f.get('texto') else 'todos os lançamentos'
            sent = {'saida': 'saídas', 'entrada': 'entradas'}.get(f.get('sentido'), 'movimentos')
            if not r['quantidade']:
                frases.append(f'Não achei {sent} com {alvo} em {_mes_txt(r["mes"])}.')
            else:
                tot = Decimal(r['saidas']) if f.get('sentido') == 'saida' else Decimal(r['entradas']) if f.get('sentido') == 'entrada' else Decimal(r['total'])
                frases.append(f'Em {_mes_txt(r["mes"])}, {r["quantidade"]} {sent} com {alvo} somam {_brl(abs(tot))}.')
        elif c == 'maiores':
            if r['itens']:
                top = '; '.join(f'{x["nome"]} ({_brl(x["total"])})' for x in r['itens'][:5])
                frases.append(f'Maiores {"pagamentos" if r["sentido"] == "saida" else "recebimentos"} de {_mes_txt(r["mes"])} por {r["agrupar"].replace("_", " ")} (sem transferências entre contas próprias): {top}.')
            else:
                frases.append(f'Sem lançamentos em {_mes_txt(r["mes"])}.')
        elif c == 'contas':
            it = r['itens']; ok = [x for x in it if x['fecha_com_banco']]; nao = [x for x in it if not x['fecha_com_banco'] and x['lancamentos']]
            frases.append(f'Em {_mes_txt(r["mes"])}, {len(ok)} de {len(it)} contas fecham com o banco.' +
                          (' Não fecham: ' + ', '.join(f'{x["conta"]} (diferença {_brl(x["diferenca"]) if x["diferenca"] not in (None, "") else "sem saldo do banco"})' for x in nao[:8]) + '.' if nao else ''))
        elif c == 'notas':
            f = r['filtro']
            if not r['quantidade']:
                frases.append('Não achei notas com esse filtro.')
            else:
                quem = (f' {"para" if f.get("tipo") == "saidas" else "de"} {f["pessoa"].upper()}') if f.get('pessoa') else ''
                rot = {'saidas': ' de saída', 'entradas': ' de entrada'}.get(f.get('tipo'), '')
                frases.append(f'{r["quantidade"]} nota(s){rot}{quem}{" no mês " + _mes_txt(f["mes"]) if f.get("mes") else ""}, total {_brl(r["total"])}.')
        elif c == 'indicadores':
            ind = {i['indicador']: i for i in r['indicadores']}
            partes = [f'{k} {Decimal(str(v["atual"])):.2f}'.replace('.', ',') for k, v in ind.items() if v.get('atual') not in (None, '')][:5]
            frases.append(f'Indicadores ({r["periodo"]}): ' + '; '.join(partes) + '.')
            if r['pontos']:
                frases.append('Atenção: ' + '; '.join(p['titulo'] for p in r['pontos'] if p['gravidade'] == 'alta') + '.' if any(p['gravidade'] == 'alta' for p in r['pontos']) else '')
        elif c == 'buscar':
            frases.append(f'Achei {r["total"]} ocorrência(s) de "{r["q"]}"' + (': ' + ', '.join(f'{k} {v}' for k, v in (r.get('por_fonte') or {}).items()) if r['total'] else '') + '.')
    return ' '.join(x for x in frases if x)


# ------------------------------------------------------------------ rota

SISTEMA_PLANO = ('Você é Vero, o assistente do Saldovera (software de contabilidade de um escritório brasileiro). Escolha de 1 a 4 '
                 'consultas para responder à pergunta do contador. Responda SOMENTE com JSON: {"consultas":[{"ferramenta":"...","args":{...}}]}.')
SISTEMA_RESPOSTA = ('Você é Vero, o assistente do Saldovera. Responda à pergunta do contador em português, de forma curta e direta '
                    '(até 6 frases), usando SOMENTE os números dos resultados das consultas (cite valores em R$ e meses). '
                    'Não invente dados. Se os resultados não bastarem, diga o que falta importar ou perguntar. Não use markdown pesado: '
                    'no máximo listas com "-".')


@router.get('/company/{company_id}/agentes/perguntar')
def perguntar(company_id: str, req: Request, q: str = '', anterior: str = ''):
    _local(req, False); cid = only(company_id)
    q = q.strip()
    if not q:
        raise HTTPException(422, 'Escreva a pergunta')
    if len(q) > 400:
        raise HTTPException(422, 'Pergunta muito longa (até 400 caracteres)')
    with _db() as db:
        make_tables(db); cnpj, nome = company_record(db, cid)
        d = Dados(db, cid, req)
        meses = d.meses()
        ok, motivo = IA.disponivel(db, cid)
        usou_ia, plano = False, None
        if ok:
            contexto = (f'Empresa: {nome}. Meses com dados: {", ".join(meses[:12]) or "nenhum"}. Contas bancárias: '
                        + ', '.join(b['nome'] for b in d.contas_bancarias()) + '.\n' + DESCRICAO
                        + (f'\nPergunta anterior (contexto): {anterior[:300]}' if anterior else '') + f'\n\nPergunta: {q}')
            try:
                plano = IA.json_da_resposta(IA.perguntar(db, cid, 'pergunte_plano', SISTEMA_PLANO, contexto, max_tokens=600)).get('consultas')
                usou_ia = bool(plano)
            except (IA.IAIndisponivel, AttributeError):
                plano = None
        if not plano:
            plano = interpretar(q, meses)
        resultados = executar(d, plano)
        texto = ''
        if usou_ia:
            try:
                texto = IA.perguntar(db, cid, 'pergunte_resposta', SISTEMA_RESPOSTA,
                                     f'Pergunta: {q}\n\nResultados das consultas (JSON):\n' + json.dumps(resultados, ensure_ascii=False, default=str)[:24000],
                                     max_tokens=900).strip()
            except IA.IAIndisponivel:
                usou_ia = False
        if not texto:
            texto = responder_sem_ia(resultados) or 'Não achei dados para responder. Tente citar o mês, a pessoa ou o histórico.'
    return {'pergunta': q, 'resposta': texto, 'ia': usou_ia, 'ia_motivo': '' if ok else motivo, 'consultas': plano, 'resultados': resultados,
            'sugestoes': ['Quanto pagamos de frete em ' + (_mes_txt(meses[0]).split('/')[0] if meses else 'agosto') + '?', 'Quais contas não fecham com o banco?',
                          'Maiores fornecedores do mês', 'Como está a liquidez?']}
