"""v1.9.7 — Pergunte ao Saldovera ("Vero"). v1.9.10: interpretador bem mais esperto.

Perguntas em português sobre os dados da empresa, SOMENTE LEITURA. A resposta sempre sai de consultas locais
(lançamentos do mês, pendências, saldos, contas, notas do sistema contábil, indicadores, busca geral, comparação entre meses);
a IA, quando ligada, só escolhe quais consultas fazer e escreve a resposta a partir dos números que elas devolveram.

Sem IA (o padrão), o interpretador por regras entende:
- assuntos por sinônimos: "tarifas", "impostos", "folha", "juros", "empréstimos", "energia", "combustível"...;
- mês por nome, "08/2026", "este mês", "mês passado"; conta bancária pelo nome ("no itaú", "bradesco mtz");
- faixa de valor ("acima de 100 mil", "entre 1.000 e 5.000"); valor exato ("onde aparece 4.725,00");
- pendências ("o que falta conciliar"), saldos, resumo do mês, comparação entre meses, ranking;
- continuação ("e em julho?", "e de entrada?", "só no itaú") usando a consulta anterior;
- perguntas de uso do Saldovera ("como exporto para o sistema contábil?", "como ligo a IA?").
"""
from __future__ import annotations

from texto_pt import plur
import json
import os
import re
import threading
import time
import unicodedata
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request

import hub_api
import ia_nucleo as IA
from hub_api import _db, _local
from hub_setup import only, company_record, make_tables

router = APIRouter(prefix='/api/v19')
Z = Decimal('0')
MESES = ['janeiro', 'fevereiro', 'marco', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
MESES_CURTOS = {m[:3]: i for i, m in enumerate(MESES)}


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower()).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 /,.-]', ' ', s)).strip()


def _brl(v):
    v = Decimal(v)
    s = f'{abs(v):,.2f}'
    return ('−' if v < 0 else '') + 'R$ ' + s.replace(',', 'X').replace('.', ',').replace('X', '.')


def _mes_txt(m):
    try:
        return f'{MESES[int(m[5:7]) - 1].replace("marco", "março")}/{m[:4]}'
    except Exception:
        return m


def _mes_ant(m):
    a, n = int(m[:4]), int(m[5:7]) - 1
    return f'{a - (n == 0):04d}-{(n or 12):02d}'


def _pct(a, b):
    """Variação de b para a, em texto ('+12%')."""
    if not b:
        return ''
    v = (abs(a) - abs(b)) / abs(b) * 100
    return f'{"+" if v >= 0 else "−"}{abs(v):.0f}%'


def _ddmm(s):
    s = str(s or '')
    return f'{s[8:10]}/{s[5:7]}' if re.match(r'\d{4}-\d{2}-\d{2}', s) else s


# ------------------------------------------------------------------ dados (cache entre perguntas)

_CACHE = {}
_CACHE_LOCK = threading.Lock()


def _assinatura():
    """Muda a cada gravação no banco (aprovação, importação, regra): o cache nunca devolve dado velho."""
    try:
        st = os.stat(hub_api.DB)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return (time.time(),)


class Dados:
    def __init__(self, db, cid, req):
        self.db, self.cid, self.req = db, cid, req
        self._lanc, self._meses = {}, None

    def meses(self):
        if self._meses is None:
            from contas_v195 import _fontes
            f = _fontes(self.db, self.cid)
            self._meses = sorted({x['inicio'][:7] for v in f.values() for k in ('extratos', 'financeiros') for x in v[k] if x['inicio']}, reverse=True)
        return self._meses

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
        chave, sig = (self.cid, mes), _assinatura()
        with _CACHE_LOCK:
            hit = _CACHE.get(chave)
        if hit and hit[0] == sig:
            self._lanc[mes] = hit[1]
            return hit[1]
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
                out.append({'data': s['date'], 'valor': Decimal(s['amount']), 'historico': s['history'], 'descricao': s.get('description') or '',
                            'pessoa': s.get('party') or '', 'conta_bancaria': b['nome'], 'contra': contra,
                            'contra_nome': (plan.get(contra) or {}).get('description', ''), 'camada': s['layer'],
                            'status': s['decision']['status'], 'aprovado': s['decision']['status'] == 'APROVADO',
                            'fora_do_banco': bool(s.get('fora_do_banco'))})
        self._lanc[mes] = out
        with _CACHE_LOCK:
            if len(_CACHE) > 48:
                _CACHE.clear()
            _CACHE[chave] = (sig, out)
        return out


# ------------------------------------------------------------------ assuntos (sinônimos)

# gatilho na pergunta → padrões procurados no histórico/pessoa/conta contábil do lançamento
TEMAS = {
    'tarifas bancárias': (r'tarifa|tarifas|taxa bancaria|taxas bancarias|cesta de servic|pacote de servic',
                          r'\btar\b|tarifa(s)? banc|cesta|pacote (de )?serv|manut.? (de )?conta|taxa (de )?manut|tx bancaria|tarifa (pix|ted|doc|boleto|cobranca|avulsa|mensal|emissao|saque|extrato|envio)'
                          r'|(itau|bradesco|btg|santander|caixa|banco|sicoob|sicredi|inter|safra)[a-z0-9 .]{0,40}- ?tarifa'),
    'impostos e guias': (r'imposto|impostos|tributo|tributos|\bguia|\bguias|\bdarf|\bdas\b|\bgps\b|\bfgts|\binss|\bicms|\biss\b|\bpis\b|cofins|irrf|irpj|csll|\bgare|\bdae\b',
                         r'\bdarf|\bdas (simples|mei|sn)|pagto das|pag das|guia (de )?das|\bgps\b|fgts|\binss|\bicms|\biss\b|\bpis\b|cofins|irrf|irpj|csll|\bgare|\bdae\b|tribut|imposto|receita federal|sefaz|secretaria (de estado )?da faz|simples nac|guia (de )?recolh'),
    'folha de pagamento': (r'folha|salario|salarios|ferias|rescis|funcionari|empregad|pro.?labore|13o|decimo terceiro|adiantamento salarial',
                           r'salari|folha|ferias|rescis|pro.?labore|pagto func|pag func|adiant sal|13 sal|decimo|\bsal\b'),
    'juros e encargos': (r'juros|encargo|encargos|multa|multas|mora|\biof\b',
                         r'juros|encarg|multa|\bmora\b|\biof\b'),
    'empréstimos e financiamentos': (r'emprestimo|financiamento|parcela do|parcelas do|bndes|pronampe|consorcio|leasing|capital de giro',
                                     r'emprest|financiament|\bfinanc\b|finame|bndes|pronampe|capital de giro|cap giro|consorcio|leasing|amortiz|contrato de credito|\bcdc\b|\bccb\b'),
    'energia elétrica': (r'energia|\bluz\b|eletric',
                         r'energia|companhia de eletr|cia eletr|cemig|enel|coelba|celpe|cosern|equatorial|energisa|copel|celesc|cpfl|\blight\b|neoenergia|elektro'),
    'água e saneamento': (r'\bagua\b|saneamento',
                          r'\bagua\b|saneamento|sabesp|copasa|embasa|sanepar|cagece|caesb|corsan|compesa|\bdeso\b|saneago|caern'),
    'telefone e internet': (r'telefone|internet|celular|telefonia',
                            r'\bvivo\b|\bclaro\b|\btim\b|\boi\b|telefon|internet|algar|telecom'),
    'combustível': (r'combustivel|combustiveis|gasolina|diesel|\bposto|abastec',
                    r'combust|gasolina|diesel|\bposto|abastec|ipiranga|\bshell\b'),
    'frete e transporte': (r'frete|fretes|transporte|transportadora|\bcte\b|logistica',
                           r'frete|\bcte\b|conhecimento de transp'),
    'aluguel': (r'aluguel|alugueis|locacao',
                r'alugue|locacao|imobiliaria'),
    'aplicações e resgates': (r'aplicacao|aplicacoes|resgate|resgates|investimento|rendimento|\bcdb\b|poupanca',
                              r'aplic|resgat|invest|rentab|rendim|\bcdb\b|poupanca|facilcred'),
    'cartão de crédito': (r'cartao|fatura do cartao',
                          r'cartao|fatura|\bvisa\b|mastercard|\belo\b|\bamex\b'),
}


def _tema_da_pergunta(n):
    for nome, (gat, _) in TEMAS.items():
        if re.search(gat, n):
            return nome
    return ''


def _casa_tema(x, tema):
    pad = TEMAS.get(tema, ('', ''))[1]
    if not pad:
        return False
    if tema == 'folha de pagamento' and x.get('camada') == 'FOLHA':
        return True
    return bool(re.search(pad, _norm(x['historico'] + ' ' + x.get('descricao', '') + ' ' + x['pessoa'] + ' ' + x['contra_nome'])))


# ------------------------------------------------------------------ consultas (as "ferramentas" do Vero)

def _sentido_ok(v, sentido):
    return sentido not in ('entrada', 'saida') or ((v > 0) if sentido == 'entrada' else (v < 0))


def _bate(texto, palavras):
    t = _norm(texto)
    return all(p in t for p in palavras)


def _conta_ok(nome_conta, filtro):
    """Filtro por tokens: 'itau' pega todas do Itaú; 'bradesco mtz' só a matriz do Bradesco."""
    if not filtro:
        return True
    tk = set(_norm(nome_conta).replace('-', ' ').split())
    return all(t in tk for t in _norm(filtro).replace('-', ' ').split())


def _dec(v):
    try:
        return Decimal(str(v)) if v not in (None, '') else None
    except InvalidOperation:
        return None


def _eh_transf(x):
    return x['camada'] in ('TRANSFERENCIA', 'GRUPO') or 'transferencia entre contas' in _norm(x['pessoa'])


def _filtrar(d, mes, texto='', sentido='', conta_bancaria='', tema='', valor_min='', valor_max='', so_pendentes=''):
    pal = [w for w in _norm(texto).split() if len(w) >= 3]
    vmin, vmax = _dec(valor_min), _dec(valor_max)
    out = []
    for x in d.lancamentos(mes):
        if not _sentido_ok(x['valor'], sentido) or not _conta_ok(x['conta_bancaria'], conta_bancaria):
            continue
        if vmin is not None and abs(x['valor']) < vmin or vmax is not None and abs(x['valor']) > vmax:
            continue
        if tema and not _casa_tema(x, tema):
            continue
        if pal and not _bate(x['historico'] + ' ' + x.get('descricao', '') + ' ' + x['pessoa'] + ' ' + x['contra_nome'], pal):
            continue
        if so_pendentes and x['aprovado']:
            continue
        out.append(x)
    return out


def c_lancamentos(d, texto='', mes='', sentido='', conta_bancaria='', tema='', valor_min='', valor_max='', incluir_transferencias='', **_):
    mes = mes or d.mes_padrao()
    it = _filtrar(d, mes, texto, sentido, conta_bancaria, tema, valor_min, valor_max)
    # "quanto pagamos/recebemos": transferência entre contas da própria empresa não é pagamento nem recebimento
    transf = []
    if sentido and not incluir_transferencias and 'transf' not in _norm(texto) and tema != 'aplicações e resgates':
        transf = [x for x in it if _eh_transf(x)]
        it = [x for x in it if not _eh_transf(x)]
    tot = sum((x['valor'] for x in it), Z)
    top = sorted(it, key=lambda x: -abs(x['valor']))[:15]
    por_conta = defaultdict(lambda: Z)
    for x in it:
        por_conta[x['conta_bancaria']] += x['valor']
    r = {'consulta': 'lancamentos', 'mes': mes,
         'filtro': {'texto': texto, 'sentido': sentido, 'conta_bancaria': conta_bancaria, 'tema': tema, 'valor_min': valor_min, 'valor_max': valor_max},
         'quantidade': len(it), 'total': str(tot), 'entradas': str(sum((x['valor'] for x in it if x['valor'] > 0), Z)),
         'saidas': str(sum((x['valor'] for x in it if x['valor'] < 0), Z)),
         'por_conta': {k: str(v) for k, v in sorted(por_conta.items(), key=lambda kv: -abs(kv[1]))[:8]},
         'sem_dados': mes not in d.meses(),
         'transferencias_excluidas': {'quantidade': len(transf), 'valor': str(sum((abs(x['valor']) for x in transf), Z))},
         'itens': [{'data': x['data'], 'valor': str(x['valor']), 'historico': x['historico'][:120], 'conta_bancaria': x['conta_bancaria'],
                    'conta_contabil': (x['contra'] + ' ' + x['contra_nome']).strip(), 'aprovado': x['aprovado']} for x in top]}
    ant = _mes_ant(mes)
    if (texto or tema) and ant in d.meses():                 # o mês anterior dá noção de grandeza
        ia = _filtrar(d, ant, texto, sentido, conta_bancaria, tema, valor_min, valor_max)
        r['mes_anterior'] = {'mes': ant, 'quantidade': len(ia), 'total': str(sum((x['valor'] for x in ia), Z))}
    return r


def c_maiores(d, mes='', sentido='saida', agrupar='pessoa', n=10, incluir_transferencias='', conta_bancaria='', tema='', **_):
    mes = mes or d.mes_padrao()
    g = defaultdict(lambda: [Z, 0])
    for x in _filtrar(d, mes, '', sentido, conta_bancaria, tema):
        # transferência entre contas da própria empresa não é fornecedor nem cliente
        if not incluir_transferencias and _eh_transf(x):
            continue
        k = {'conta': (x['contra'] + ' ' + x['contra_nome']).strip() or 'Sem conta contábil', 'conta_bancaria': x['conta_bancaria'],
             'historico': ' '.join(_norm(x['historico']).split()[:3]).upper()}.get(agrupar) or (x['pessoa'] or _nome_do_historico(x) or 'Sem nome')
        g[k][0] += abs(x['valor']); g[k][1] += 1
    try:
        n = max(1, min(int(n or 10), 30))
    except ValueError:
        n = 10
    top = sorted(g.items(), key=lambda kv: -kv[1][0])[:n]
    total = sum((v[0] for v in g.values()), Z)
    return {'consulta': 'maiores', 'mes': mes, 'sentido': sentido, 'agrupar': agrupar, 'total': str(total), 'grupos': len(g),
            'filtro': {'conta_bancaria': conta_bancaria, 'tema': tema},
            'itens': [{'nome': k, 'total': str(v[0]), 'quantidade': v[1], 'participacao': f'{(v[0] / total * 100):.0f}%' if total else ''} for k, v in top]}


def _nome_do_historico(x):
    from classifier_v109 import nome_do_extrato
    n = nome_do_extrato(x.get('descricao') or x['historico'])
    return ' '.join(n.split()[:5])


def c_pendencias(d, mes='', conta_bancaria='', **_):
    mes = mes or d.mes_padrao()
    it = [x for x in d.lancamentos(mes) if _conta_ok(x['conta_bancaria'], conta_bancaria)]
    sem = [x for x in it if not x['aprovado'] and x['camada'] == 'PENDENTE' and not x['fora_do_banco']]
    sug = [x for x in it if not x['aprovado'] and x['camada'] != 'PENDENTE' and not x['fora_do_banco'] and x['status'] != 'REJEITADO']
    fora = [x for x in it if x['fora_do_banco'] and not x['aprovado']]
    por = defaultdict(lambda: [0, Z, 0, 0])
    ids_sem, ids_sug = {id(x) for x in sem}, {id(x) for x in sug}
    for x in it:
        p = por[x['conta_bancaria']]
        p[3] += 1
        if id(x) in ids_sem:
            p[0] += 1; p[1] += abs(x['valor'])
        elif id(x) in ids_sug:
            p[2] += 1
    contas = sorted(([k, v] for k, v in por.items()), key=lambda kv: (-kv[1][0], -kv[1][1]))
    return {'consulta': 'pendencias', 'mes': mes, 'filtro': {'conta_bancaria': conta_bancaria},
            'total': len(it), 'aprovados': sum(1 for x in it if x['aprovado']),
            'sem_contrapartida': len(sem), 'valor_sem_contrapartida': str(sum((abs(x['valor']) for x in sem), Z)),
            'sugeridos_a_aprovar': len(sug), 'fora_do_banco': len(fora),
            'por_conta': [{'conta': k, 'sem_contrapartida': v[0], 'valor': str(v[1]), 'sugeridos': v[2], 'total': v[3]} for k, v in contas[:16]],
            'itens': [{'data': x['data'], 'valor': str(x['valor']), 'historico': x['historico'][:120], 'conta_bancaria': x['conta_bancaria']}
                      for x in sorted(sem, key=lambda x: -abs(x['valor']))[:12]]}


def c_saldos(d, mes='', conta_bancaria='', **_):
    from contas_v195 import contas as rota_contas, resumo as rota_resumo
    mes = mes or d.mes_padrao()
    out, total = [], Z
    for c in rota_contas(d.cid, d.req, mes)['contas']:
        if not _conta_ok(c['nome'], conta_bancaria):
            continue
        try:
            r = rota_resumo(d.cid, c['bank_id'], d.req, mes)
        except HTTPException:
            continue
        conf = r.get('conferencia') or {}
        s = conf.get('saldo_banco')
        if s not in (None, ''):
            total += Decimal(s)
        out.append({'conta': c['nome'], 'saldo': s, 'fonte': 'extrato' if conf.get('extrato_real') or r.get('modo') == 'extrato' else 'financeiro',
                    'fecha': conf.get('status') == 'ok'})
    return {'consulta': 'saldos', 'mes': mes, 'filtro': {'conta_bancaria': conta_bancaria}, 'total': str(total), 'itens': out}


def c_resumo(d, mes='', conta_bancaria='', **_):
    mes = mes or d.mes_padrao()
    it = [x for x in d.lancamentos(mes) if _conta_ok(x['conta_bancaria'], conta_bancaria)]
    transf = [x for x in it if _eh_transf(x)]
    resto = [x for x in it if not _eh_transf(x)]
    ent = sum((x['valor'] for x in resto if x['valor'] > 0), Z)
    sai = sum((x['valor'] for x in resto if x['valor'] < 0), Z)
    por = defaultdict(lambda: [Z, Z])
    for x in resto:
        por[x['conta_bancaria']][0 if x['valor'] > 0 else 1] += x['valor']
    return {'consulta': 'resumo', 'mes': mes, 'filtro': {'conta_bancaria': conta_bancaria}, 'quantidade': len(it),
            'entradas': str(ent), 'saidas': str(sai), 'liquido': str(ent + sai),
            'transferencias_entre_contas': {'quantidade': len(transf), 'valor': str(sum((abs(x['valor']) for x in transf), Z) / 2)},
            'por_conta': [{'conta': k, 'entradas': str(v[0]), 'saidas': str(v[1]), 'liquido': str(v[0] + v[1])}
                          for k, v in sorted(por.items(), key=lambda kv: -(abs(kv[1][0]) + abs(kv[1][1])))[:16]]}


def c_comparar(d, meses='', texto='', sentido='', conta_bancaria='', tema='', **_):
    ms = [m for m in re.findall(r'\d{4}-\d{2}', str(meses or ''))][:6]
    if not ms:
        m = d.mes_padrao()
        ms = [m, _mes_ant(m)] if m else []
    ms = sorted(set(ms))
    linhas = []
    for m in ms:
        it = _filtrar(d, m, texto, sentido, conta_bancaria, tema)
        tem = m in d.meses()
        linhas.append({'mes': m, 'com_dados': tem, 'quantidade': len(it), 'entradas': str(sum((x['valor'] for x in it if x['valor'] > 0), Z)),
                       'saidas': str(sum((x['valor'] for x in it if x['valor'] < 0), Z)), 'total': str(sum((x['valor'] for x in it), Z))})
    return {'consulta': 'comparar', 'filtro': {'texto': texto, 'sentido': sentido, 'conta_bancaria': conta_bancaria, 'tema': tema}, 'itens': linhas}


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
        return {'consulta': 'indicadores', 'erro': 'O plano de contas ainda não foi importado.'}
    if not r.get('balancete'):
        return {'consulta': 'indicadores', 'erro': 'Os indicadores (liquidez, margens, lucro) vêm do Balancete do sistema contábil. Importe-o no Radar 360 e pergunte de novo.'}
    res = resumo_para_analista(r)
    return {'consulta': 'indicadores', 'periodo': res['balancete_periodo'], 'indicadores': res['indicadores'], 'dre_acumulada': res['dre_acumulada'],
            'pontos': leitura_automatica(res)[:8]}


def c_buscar(d, q='', **_):
    from fechamento_v19 import buscar
    r = buscar(d.db, d.cid, str(q)[:120], limite=20)
    return {'consulta': 'buscar', 'q': q, 'total': r.get('total'), 'por_fonte': r.get('por_fonte'), 'itens': r.get('resultados', [])[:20]}


AJUDA = {
    'capacidades': ('O que eu sei responder',
        'Pergunte em português sobre os dados desta empresa. Exemplos:\n'
        '- "quanto pagamos de tarifas em agosto?" (entendo assuntos: impostos, folha, juros, empréstimos, energia, combustível, frete, aluguel…)\n'
        '- "maiores fornecedores do mês" · "quem mais recebeu da empresa?"\n'
        '- "o que falta conciliar?" · "saldo do itaú" · "resumo do mês"\n'
        '- "compare agosto com julho" · "pagamentos acima de 100 mil"\n'
        '- "onde aparece 4.725,00?" · "notas do fornecedor X" · "como está a liquidez?"\n'
        'Depois, continue: "e em julho?", "e de entrada?", "só no bradesco". Eu só leio: não aprovo nem altero nada.'),
    'exportar': ('Gerar o arquivo do sistema contábil',
        'Na Conciliação, aprove os lançamentos (individualmente, "Aprovar todos com conta" ou pela tecla A). Depois clique em '
        '"Arquivo contábil": sai o TXT no leiaute de importação de lançamentos, só com o que foi aprovado. Antes, informe o código '
        'da empresa no sistema contábil no passo 1 da configuração. A "Prova do arquivo" mostra se o saldo da conta no sistema contábil vai bater com o banco.'),
    'ia': ('Ligar a IA (opcional)',
        'A IA vem desligada. Para ligar: abra a tela Agentes (no menu de cima da empresa; em tela pequena, dentro de "Mais"), escolha '
        'Claude (Anthropic) e cole a chave da API, ou um modelo local, salve e clique em Testar conexão (a chave fica só neste computador). '
        'Depois marque "Autorizar a IA para esta empresa" (deixe CNPJ, CPF e contas escondidos). Com a IA ligada: na Conciliação, '
        '"Sugerir contas (IA)" propõe contrapartidas para o que ficou sem conta (você aprova); "Mensagem ao cliente" redige a pergunta '
        'sobre os movimentos sem explicação; no Radar 360 o Analista escreve o parecer; e eu passo a entender perguntas livres.'),
    'importar': ('Importar extrato e financeiro',
        'Na Conciliação, solte os arquivos do mês (extrato do banco em PDF/OFX/CSV e o relatório financeiro do sistema contábil) na área de '
        'importação ou use "Importar vários": o Saldovera identifica o banco, a conta e o período, mostra a prévia e só grava depois '
        'que você confere. Pelo Controle de documentos, os arquivos que chegam do cliente também já entram na base da empresa.'),
    'aprovar': ('Aprovar lançamentos',
        'Cada movimento recebe uma sugestão (cliente, fornecedor, regra, memória, transferência, folha ou IA). Nada é aprovado sozinho: '
        'selecione e aprove (A), troque a conta (C) ou desfaça (Ctrl+Z). "Aprovar todos com conta" aprova de uma vez só o que já tem '
        'contrapartida. O que fica sem conta pode ir para a planilha de pendências do cliente.'),
    'folha': ('Relatório de líquidos da folha',
        'Na configuração da Conciliação, passo 6 "Documentos adicionais", importe o relatório de líquidos do sistema de folha (PDF, CSV ou '
        'XLSX) e informe a conta da folha. Saídas iguais ao líquido de um funcionário, ou ao total da folha paga em lote, recebem a '
        'sugestão "Folha". Pode excluir o relatório quando quiser.'),
    'controle': ('Controle de documentos',
        'O Controle mostra, por mês, quem mandou extratos, aplicações e financeiro, o que falta e quem cobrar. Abra uma empresa para '
        'marcar itens, anexar arquivos (extratos e financeiros entram direto na Conciliação) e ver o histórico. Na aba Equipes, o '
        'supervisor atribui responsáveis.'),
    'regras': ('Regras e memória',
        'Quando você aprova um movimento com uma conta, o Saldovera lembra (camada Memória) e sugere a mesma conta para o mesmo histórico '
        'nos próximos meses. Para padrões fixos (ex.: toda "TARIFA" vai para a conta 880), crie uma regra na configuração.'),
}


def c_normas(d, q='', em='', **_):
    """v3.0.152: procura na base interna de normas (tela Normas). Só textos oficiais importados; sem resultado = lacuna."""
    import normas_v3150 as N
    em = em if re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(em or '')) else ''
    r = N.buscar(d.db, str(q or '')[:300], em, 5)
    docs = d.db.execute('SELECT COUNT(DISTINCT chave) FROM normas_doc_v3150').fetchone()[0]
    return {'consulta': 'normas', 'q': q, 'vigente_em': r.get('vigente_em', em), 'documentos_na_base': docs, 'correcoes': r.get('correcoes') or {},
            'lacuna': r.get('lacuna', ''), 'itens': [{'id': x['id'], 'ref': x['ref'], 'situacao': x['situacao'], 'trecho': x['trecho'],
            'documento': x['doc']['titulo'], 'versao': x['doc']['versao'], 'vigencia_inicio': x['doc']['vigencia_inicio'], 'fonte': x['doc']['fonte']} for x in r['resultados']]}


def c_ajuda(d, tema='capacidades', **_):
    t = tema if tema in AJUDA else 'capacidades'
    return {'consulta': 'ajuda', 'tema': t, 'titulo': AJUDA[t][0], 'texto': AJUDA[t][1]}


CONSULTAS = {'lancamentos': c_lancamentos, 'maiores': c_maiores, 'pendencias': c_pendencias, 'saldos': c_saldos, 'resumo': c_resumo,
             'comparar': c_comparar, 'contas': c_contas, 'notas': c_notas, 'indicadores': c_indicadores, 'buscar': c_buscar, 'ajuda': c_ajuda, 'normas': c_normas}
DESCRICAO = """Consultas disponíveis (use só estas; mes sempre "AAAA-MM"):
- lancamentos {texto?, tema?, mes?, sentido?: "entrada"|"saida", conta_bancaria?, valor_min?, valor_max?} → total, maiores lançamentos e total do mês anterior. tema é um destes: """ + ', '.join(TEMAS) + """
- maiores {mes?, sentido: "entrada"|"saida", agrupar: "pessoa"|"conta"|"conta_bancaria"|"historico", n?, conta_bancaria?, tema?} → ranking do mês
- pendencias {mes?, conta_bancaria?} → quanto falta conciliar: sem contrapartida, sugeridos a aprovar, por conta e maiores pendentes
- saldos {mes?, conta_bancaria?} → saldo final de cada conta bancária no mês
- resumo {mes?, conta_bancaria?} → entradas, saídas e líquido do mês (sem transferências entre contas próprias)
- comparar {meses: "AAAA-MM,AAAA-MM", texto?, tema?, sentido?, conta_bancaria?} → mesmos filtros em vários meses
- contas {mes?} → cada conta bancária: fecha com o banco?, diferença, lançamentos, aprovados
- notas {pessoa?, tipo?: "entradas"|"saidas", mes?} → notas fiscais do sistema contábil (entradas = compras, saídas = vendas)
- indicadores {} → liquidez, endividamento, margens, DRE acumulada e pontos de atenção (Balancete)
- buscar {q} → procura um valor (ex.: 4.725,00) ou texto em extratos, financeiros, notas, razão e balancete
- normas {q, em?: "AAAA-MM-DD"} → trechos de normas (leis, LC 214/2025 da Reforma Tributária, CPC, convenções) importados na base interna, na versão vigente na data; use para perguntas sobre o que a norma diz, crédito, alíquota, incidência, vigência
- ajuda {tema: """ + '|'.join(AJUDA) + """} → como usar o Saldovera"""


def executar(d, consultas):
    out = []
    for c in (consultas or [])[:4]:
        if not isinstance(c, dict):
            continue
        nome = str(c.get('ferramenta') or c.get('consulta') or '')
        f = CONSULTAS.get(nome)
        if not f:
            continue
        args = {k: v for k, v in (c.get('args') or {}).items() if isinstance(k, str) and isinstance(v, (str, int)) and len(str(v)) <= 120}
        if args.get('mes') and not re.fullmatch(r'\d{4}-\d{2}', str(args['mes'])):
            args.pop('mes')
        for k in ('valor_min', 'valor_max'):
            if k in args and _dec(args[k]) is None:
                args.pop(k)
        try:
            out.append(f(d, **args))
        except Exception as e:                 # uma consulta ruim não derruba a resposta
            out.append({'consulta': nome, 'erro': str(e)[:200]})
    return out


# ------------------------------------------------------------------ interpretador por regras (sem IA)

def _meses_da_pergunta(p, meses):
    """Todos os meses citados, em ordem: nomes ('agosto', 'ago'), '08/2026', 'este mês', 'mês passado'."""
    n = _norm(p)
    base = meses[0] if meses else ''
    achados = []
    for m in re.finditer(r'\b(janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro|jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\b(?:\s*(?:de|/)?\s*(20\d\d))?', n):
        nome, ano = m.group(1), m.group(2)
        if nome in ('mar', 'set') and not ano:            # "mar" e "set" também são palavras comuns
            if not re.search(r'\b(em|de|e|com|x|vs)\s+' + nome + r'\b', n):
                continue
        i = MESES.index(nome) if nome in MESES else MESES_CURTOS[nome]
        mm = f'{i + 1:02d}'
        if ano:
            achados.append((m.start(), f'{ano}-{mm}'))
        else:
            cand = [x for x in meses if x.endswith('-' + mm)]
            achados.append((m.start(), cand[0] if cand else (f'{base[:4]}-{mm}' if base else '')))
    for m in re.finditer(r'\b(\d{1,2})/(20\d\d)\b', n):
        if 1 <= int(m.group(1)) <= 12:
            achados.append((m.start(), f'{m.group(2)}-{int(m.group(1)):02d}'))
    if base:
        for m in re.finditer(r'\b(este|esse|neste|nesse|ultimo|atual)\s+mes\b|\b(do|no) mes\b(?! (passado|anterior))', n):
            achados.append((m.start(), base))
        for m in re.finditer(r'\bmes (passado|anterior)\b', n):
            achados.append((m.start(), _mes_ant(base)))
    out = []
    for _, mm in sorted(achados):
        if mm and mm not in out:
            out.append(mm)
    return out


def _mes_da_pergunta(p, meses):
    ms = _meses_da_pergunta(p, meses)
    return ms[0] if ms else ''


def _numero(txt, mult=''):
    t = txt.strip()
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'\d{1,3}(\.\d{3})+', t):
        t = t.replace('.', '')
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    mult = (mult or '').strip()
    if mult in ('mil', 'k'):
        v *= 1000
    elif mult.startswith(('milhao', 'milhoes', 'mi')):
        v *= 1000000
    return v


_NUM = r'(\d[\d.]*(?:,\d{1,2})?)\s*(mil\b|k\b|milhao\b|milhoes\b|mi\b)?'


def _faixa_de_valor(n):
    m = re.search(r'\bentre\s+(?:r\$\s*)?' + _NUM + r'\s+e\s+(?:r\$\s*)?' + _NUM, n)
    if m:
        a, b = _numero(m.group(1), m.group(2) or m.group(4)), _numero(m.group(3), m.group(4))
        if a is not None and b is not None:
            return str(min(a, b)), str(max(a, b)), m.group(0)
    m = re.search(r'\b(acima de|maior(?:es)? que|mais de|superior(?:es)? a|a partir de|maior(?:es)? de|>=?)\s*(?:r\$\s*)?' + _NUM, n)
    if m:
        v = _numero(m.group(2), m.group(3))
        if v is not None:
            return str(v), '', m.group(0)
    m = re.search(r'\b(abaixo de|menor(?:es)? que|menos de|inferior(?:es)? a|ate|<=?)\s*(?:r\$\s*)?' + _NUM, n)
    if m and not re.search(r'\bate\s+(o|a|dia)\b', m.group(0)):
        v = _numero(m.group(2), m.group(3))
        if v is not None:
            return '', str(v), m.group(0)
    return '', '', ''


BANCOS = r'itau|bradesco|btg|santander|caixa|cef|sicoob|sicredi|inter|nubank|safra|banrisul|bb|banco do brasil|unicred|cresol|c6|original|mercado pago|pagbank|stone|asaas'


def _conta_da_pergunta(n, contas):
    """'no itaú' → 'itau'; 'bradesco mtz' → 'bradesco mtz' (só se a conta existir)."""
    tk = n.replace('-', ' ').split()
    melhor = ''
    for c in contas:
        nt = _norm(c['nome']).replace('-', ' ').split()
        if not nt:
            continue
        marca = nt[0]
        if marca == 'banco' and len(nt) > 1:
            marca = nt[1]
        for i, w in enumerate(tk):
            if w == marca or (marca == 'bb' and ' '.join(tk[i:i + 3]) == 'banco do brasil'):
                sel = [marca]
                j = i + 1
                while j < len(tk) and tk[j] in nt and tk[j] != marca:   # 'bradesco mtz', 'itau pi'
                    sel.append(tk[j]); j += 1
                if len(' '.join(sel)) > len(melhor):
                    melhor = ' '.join(sel)
    if not melhor:                                            # só o complemento: 'na mtz', 'conta 99786'
        for c in contas:
            nt = _norm(c['nome']).replace('-', ' ').split()
            for w in tk:
                if len(w) >= 4 and w in nt[1:] and not w.isalpha() or (w in nt[1:] and w in ('mtz', 'matriz')):
                    return w
    return melhor


PARADAS = set('quanto quanta quantos quantas quais qual que como o a os as de do da dos das em no na nos nas para pra pro com por foi foram tem teve '
              'pagamos pagou pago paguei pagar pagamento pagamentos gastamos gastou gasto gastos recebemos recebeu recebido recebimento recebimentos '
              'entrou saiu entrada entradas saida saidas sairam entraram empresa mes este esse neste nesse total valor valores ao aos e me mostre mostra '
              'liste lista listar ver quero saber sobre lancamentos lancamento movimentos movimento banco bancos conta contas bancaria bancarias '
              'teve houve ha tivemos qual quais quem mais menos todo todos toda todas so apenas somente tambem agora ainda ja dinheiro '
              'acima abaixo entre ate maior maiores menor menores mil reais real passado anterior ultimo atual vez vezes dia dias semana '
              'sao estao esta estava valor_min favor por gentileza voce me diga diz'.split())


def _sentido(n):
    if re.search(r'\b(quem mais recebeu|recebeu da empresa|recebeu de nos|pagamos|pagou|paguei|pago|pagamento|pagamentos|gast|saiu|sairam|saida|saidas|despes|compr|debito|debitos)', n):
        return 'saida'
    if re.search(r'\b(quem mais pagou|receb|entrou|entraram|entrada|entradas|vend|fatur|credito|creditos|deposit)', n):
        return 'entrada'
    return ''


def _ajuda_tema(n):
    if re.search(r'\b(o que (voce|vc) (sabe|faz|consegue)|ajuda|help|exemplos? de pergunta|que perguntas|como (voce|vc) funciona)\b', n):
        return 'capacidades'
    if not re.search(r'^(como|onde|o que e|o que sao|pra que serve|para que serve|qual o passo|me ensina|ensina)\b|\bcomo (eu|faco|faz|uso|usar|ligo|ligar|ativo|ativar|importo|importar|exporto|exportar|gero|gerar|aprovo|aprovar|configuro|configurar|cadastro|cadastrar)\b', n):
        return ''
    for tema, rx in (('ia', r'\b(ia|inteligencia artificial|agente|agentes|chave|provedor|claude|openai|gpt)\b'),
                     ('exportar', r'\b(export|arquivo da dominio|arquivo dominio|txt|gerar o arquivo|gero o arquivo|mandar para a dominio|lancar na dominio)'),
                     ('folha', r'\b(folha|liquidos|salario)'),
                     ('importar', r'\b(import|subir|carregar|extrato|financeiro|ofx)'),
                     ('aprovar', r'\b(aprov|contrapartida|desfaz|atalho)'),
                     ('controle', r'\b(controle|cobrar|equipe|responsavel|documentos do cliente)'),
                     ('regras', r'\b(regra|memoria|aprend|lembr)')):
        if re.search(rx, n):
            return tema
    return 'capacidades' if re.search(r'\b(saldovera|vero|sistema|programa|aplicacao)\b', n) else ''


def _texto_livre(n, extra=()):
    pal = []
    for w in n.split():
        if w in PARADAS or len(w) < 3 or w in MESES or w in MESES_CURTOS or re.fullmatch(r'[\d/,.$r-]+', w) or w in extra:
            continue
        pal.append(w)
    return ' '.join(pal[:4])


def interpretar(p, meses, contas=(), anterior=None):
    """Pergunta → lista de consultas. `anterior` é o plano da pergunta anterior (para "e em julho?")."""
    n = _norm(p)
    ms = _meses_da_pergunta(p, meses)
    mes = ms[0] if ms else ''
    conta = _conta_da_pergunta(n, contas)
    vmin, vmax, trecho_valor = _faixa_de_valor(n)
    tema = _tema_da_pergunta(n)
    sentido = _sentido(n)

    # 1) continuação: "e em julho?", "e de entrada?", "só no itaú", "agora acima de 50 mil"
    curta = len(n.split()) <= 7
    if anterior and curta and re.match(r'^(e|e no|e na|e em|e de|e do|e da|e o|e a|e os|e as|so|somente|apenas|agora|tambem|mas|e se)\b', n):
        prev = next((c for c in anterior if isinstance(c, dict) and c.get('ferramenta') in CONSULTAS), None)
        if prev and prev['ferramenta'] not in ('ajuda', 'buscar', 'indicadores'):
            a = dict(prev.get('args') or {})
            if len(ms) >= 2 and prev['ferramenta'] == 'comparar':
                a['meses'] = ','.join(ms)
            elif mes:
                if prev['ferramenta'] == 'comparar':
                    a['meses'] = ','.join(sorted({*re.findall(r'\d{4}-\d{2}', a.get('meses', '')), mes}))
                else:
                    a['mes'] = mes
            if sentido:
                a['sentido'] = sentido
            if conta:
                a['conta_bancaria'] = conta
            elif re.search(r'\b(todas as contas|todos os bancos|geral)\b', n):
                a['conta_bancaria'] = ''
            if vmin or vmax:
                a['valor_min'], a['valor_max'] = vmin, vmax
            if tema:
                a['tema'], a['texto'] = tema, ''
            else:
                livre = _texto_livre(n, set(re.sub(r'[^a-z ]', ' ', (conta + ' ' + trecho_valor)).split()))
                if livre and prev['ferramenta'] in ('lancamentos', 'comparar'):
                    a['texto'], a['tema'] = livre, ''
                elif livre and prev['ferramenta'] == 'notas':
                    a['pessoa'] = livre
            return [{'ferramenta': prev['ferramenta'], 'args': a}]

    # 1b) v3.0.152: pergunta sobre o que a norma diz → base interna de normas
    if re.search(r'\b(reforma tributaria|ibs|cbs|imposto seletivo|lc 214|lei complementar|lei|artigo|art|norma|normas|legislacao|cpc|nbc|convencao coletiva|'
                 r'da credito|dar credito|gera credito|direito a credito|creditar|creditamento|aliquota|aliquotas|incide|incidencia|isencao|isento|imunidade|'
                 r'split payment|cashback|transicao|vigencia|fato gerador|base de calculo|nao cumulatividade|regime especifico|reducao de aliquota)\b', n) \
            and not re.search(r'\b(pagamos|pagou|lancamento|lancamentos|extrato|quanto (foi|deu|pagamos)|saldo)\b', n):
        dt = re.search(r'\b(\d{2})/(\d{2})/(\d{4})\b', p)
        return [{'ferramenta': 'normas', 'args': {'q': p[:300], 'em': f'{dt.group(3)}-{dt.group(2)}-{dt.group(1)}' if dt else ''}}]
    # 2) como usar o Saldovera
    t = _ajuda_tema(n)
    if t:
        return [{'ferramenta': 'ajuda', 'args': {'tema': t}}]
    # 3) indicadores do Balancete
    if re.search(r'\b(liquidez|endividamento|margem|margens|indicador|indicadores|indice|indices|lucro|prejuizo|resultado do (exercicio|periodo|ano)|ebitda|rentabilidade|dre|situacao financeira|saude financeira|capital de giro liquido)\b', n):
        return [{'ferramenta': 'indicadores', 'args': {}}]
    # 4) pendências da conciliação
    if re.search(r'\b(falta|faltam|pendent\w*|pendencia\w*|sem contrapartida|sem conta\b|nao aprovad\w*|aprovar|a conciliar|conciliad\w*|em aberto|o que ainda)', n) \
            and not re.search(r'\bnota', n):
        return [{'ferramenta': 'pendencias', 'args': {'mes': mes, 'conta_bancaria': conta}}]
    # 5) contas que fecham / diferença com o banco
    if re.search(r'\b(fecha|fecham|fechou|fechando|diferenca|diferencas|conferencia|bate|batem|batendo)\b', n):
        return [{'ferramenta': 'contas', 'args': {'mes': mes}}]
    # 6) saldo
    if re.search(r'\bsaldo', n):
        return [{'ferramenta': 'saldos', 'args': {'mes': mes, 'conta_bancaria': conta}}]
    # 7) comparação entre meses
    if re.search(r'\b(compar\w*|versus|vs|x|em relacao|evolucao|variacao|cresceu|crescimento|aumentou|diminuiu|caiu|subiu)\b', n) and (len(ms) >= 2 or re.search(r'\b(compar|evolucao|variacao|em relacao)', n)):
        livre = '' if tema else _texto_livre(n, {'compare', 'comparar', 'comparando', 'comparacao', 'versus', 'evolucao', 'variacao', 'relacao', 'cresceu', 'aumentou', 'diminuiu', 'caiu', 'subiu', 'crescimento'} | set(conta.split()))
        alvo = ms if len(ms) >= 2 else ([mes, _mes_ant(mes)] if mes else [])
        return [{'ferramenta': 'comparar', 'args': {'meses': ','.join(alvo), 'tema': tema, 'texto': livre, 'sentido': sentido, 'conta_bancaria': conta}}]
    # 8) ranking
    if re.search(r'\b(maior|maiores|principais|top|ranking|quem mais|para quem mais|de quem mais)\b', n) and not (vmin or vmax):
        agrupar = 'conta' if re.search(r'\b(despesa|despesas|conta contabil|contas contabeis|natureza|categoria|categorias)\b', n) else \
            'conta_bancaria' if re.search(r'\b(qual banco|quais bancos|por banco|por conta bancaria)\b', n) else 'pessoa'
        if re.search(r'\bfornecedor', n):
            sentido = 'saida'
        if re.search(r'\bcliente', n):
            sentido = 'entrada'
        m = re.search(r'\b(\d{1,2})\s+(maiores|principais)\b|\btop\s*(\d{1,2})\b', n)
        qtd = int(m.group(1) or m.group(3)) if m else 10
        return [{'ferramenta': 'maiores', 'args': {'mes': mes, 'sentido': sentido or 'saida', 'agrupar': agrupar, 'n': qtd, 'conta_bancaria': conta, 'tema': tema}}]
    # 9) notas fiscais (compras/vendas)
    if re.search(r'\b(nota|notas|nf|nfe|nfs|compramos|vendemos|faturamos|faturamento|vendas|venda para|vendas para|compras de|compras do|compras da)\b', n):
        tipo = 'saidas' if re.search(r'\b(vend|cliente|saida|fatur)', n) else 'entradas' if re.search(r'\b(compr|fornecedor|entrada)', n) else ''
        pal = _texto_livre(n, {'nota', 'notas', 'fiscal', 'fiscais', 'fornecedor', 'fornecedores', 'cliente', 'clientes', 'compramos', 'vendemos', 'faturamos',
                                'faturamento', 'nfe', 'nfs', 'vendas', 'venda', 'compras', 'compra', 'emitidas', 'recebidas'})
        return [{'ferramenta': 'notas', 'args': {'pessoa': pal, 'tipo': tipo, 'mes': mes}}]
    # 10) valor exato
    alvo = re.search(r'\d{1,3}(?:\.\d{3})*,\d{2}\b', n)
    if alvo and not (vmin or vmax):
        return [{'ferramenta': 'buscar', 'args': {'q': alvo.group(0)}}]
    if re.search(r'\bonde\b', n):
        return [{'ferramenta': 'buscar', 'args': {'q': _texto_livre(n, {'onde', 'aparece', 'aparecem', 'esta', 'encontro', 'achar', 'acho'}) or p[:60]}}]
    # 11) resumo do mês (entradas e saídas sem assunto)
    livre = '' if tema else _texto_livre(n, set(conta.split()) | set(re.sub(r'[^a-z ]', ' ', trecho_valor).split()) | {'resumo', 'fluxo', 'caixa', 'movimentacao', 'geral', 'saldo'})
    if not tema and not livre and not (vmin or vmax) and (re.search(r'\b(entrou e saiu|entradas e saidas|resumo|fluxo de caixa|movimentacao|como foi o mes|como foi)\b', n) or not sentido):
        return [{'ferramenta': 'resumo', 'args': {'mes': mes, 'conta_bancaria': conta}}]
    # 12) lançamentos com filtros
    return [{'ferramenta': 'lancamentos', 'args': {'texto': livre, 'tema': tema, 'mes': mes, 'sentido': sentido, 'conta_bancaria': conta,
                                                   'valor_min': vmin, 'valor_max': vmax}}]


# ------------------------------------------------------------------ resposta sem IA

def _filtro_txt(f):
    partes = []
    if f.get('tema'):
        partes.append(f['tema'])
    if f.get('texto'):
        partes.append(f'"{f["texto"]}"')
    if f.get('valor_min') and f.get('valor_max'):
        partes.append(f'entre {_brl(f["valor_min"])} e {_brl(f["valor_max"])}')
    elif f.get('valor_min'):
        partes.append(f'acima de {_brl(f["valor_min"])}')
    elif f.get('valor_max'):
        partes.append(f'até {_brl(f["valor_max"])}')
    onde = f' na conta {f["conta_bancaria"].upper()}' if f.get('conta_bancaria') else ''
    return (' de ' + ', '.join(partes) if partes else '') + onde


def responder_sem_ia(resultados):
    """Texto a partir dos resultados (sem IA): resposta direta primeiro, detalhes depois."""
    frases = []
    for r in resultados:
        c = r.get('consulta')
        if r.get('erro'):
            frases.append(r['erro']); continue
        if c == 'lancamentos':
            f = r['filtro']
            sent = {'saida': 'saídas', 'entrada': 'entradas'}.get(f.get('sentido'), 'movimentos')
            alvo = _filtro_txt(f)
            if r.get('sem_dados'):
                frases.append(f'Não há extrato nem financeiro de {_mes_txt(r["mes"])} importado: não tenho como responder sobre esse mês.')
                continue
            if not r['quantidade']:
                frases.append(f'Não achei {sent}{alvo} em {_mes_txt(r["mes"])}.' +
                              (' Tente outra palavra do histórico ou outro mês.' if f.get('texto') else ''))
                continue
            tot = Decimal(r['saidas']) if f.get('sentido') == 'saida' else Decimal(r['entradas']) if f.get('sentido') == 'entrada' else Decimal(r['total'])
            rotulo = 'somam' if f.get('sentido') else 'dão saldo líquido de'
            txt = f'Em {_mes_txt(r["mes"])}, {r["quantidade"]} {sent}{alvo} {rotulo} {_brl(abs(tot) if f.get("sentido") else tot)}.'
            if not f.get('sentido') and Decimal(r['entradas']) and Decimal(r['saidas']):
                txt += f' (entradas {_brl(r["entradas"])}, saídas {_brl(abs(Decimal(r["saidas"])))}).'
            te = r.get('transferencias_excluidas') or {}
            if te.get('quantidade'):
                txt += f' Não somei {plur(te["quantidade"], "transferência", "transferências")} entre contas da própria empresa ({_brl(te["valor"])}).'
            ma = r.get('mes_anterior')
            if ma and ma['quantidade']:
                txt += f' Em {_mes_txt(ma["mes"])} foram {_brl(abs(Decimal(ma["total"])))} ({_pct(tot if f.get("sentido") else Decimal(r["total"]), Decimal(ma["total"]))}).'
            elif ma:
                txt += f' Em {_mes_txt(ma["mes"])} não houve.'
            if len(r['por_conta']) > 1 and not f.get('conta_bancaria'):
                txt += ' Por conta: ' + '; '.join(f'{k} {_brl(abs(Decimal(v)) if f.get("sentido") else Decimal(v))}' for k, v in list(r['por_conta'].items())[:4]) + '.'
            top = r['itens'][:3]
            if top:
                txt += '\nMaiores: ' + '; '.join(f'{_ddmm(x["data"])} {_brl(abs(Decimal(x["valor"])))} {x["historico"][:50]}' for x in top) + '.'
            frases.append(txt)
        elif c == 'maiores':
            if r['itens']:
                quem = {'pessoa': 'quem', 'conta': 'conta contábil', 'conta_bancaria': 'conta bancária', 'historico': 'histórico'}[r['agrupar']].replace('quem', 'pessoa')
                tit = ('Maiores pagamentos' if r['sentido'] == 'saida' else 'Maiores recebimentos') + f' de {_mes_txt(r["mes"])} por {quem}' + _filtro_txt(r.get('filtro') or {})
                linhas = '\n'.join(f'{i}. {x["nome"]}: {_brl(x["total"])} ({x["quantidade"]} lanç.{", " + x["participacao"] if x["participacao"] else ""})'
                                   for i, x in enumerate(r['itens'][:5], 1))
                frases.append(f'{tit} (sem transferências entre contas próprias):\n{linhas}')
            else:
                frases.append(f'Sem lançamentos em {_mes_txt(r["mes"])}.')
        elif c == 'pendencias':
            onde = f' na conta {r["filtro"]["conta_bancaria"].upper()}' if r['filtro'].get('conta_bancaria') else ''
            if not r['total']:
                frases.append(f'Não há lançamentos de {_mes_txt(r["mes"])}{onde}.'); continue
            if not r['sem_contrapartida'] and not r['sugeridos_a_aprovar']:
                frases.append(f'Em {_mes_txt(r["mes"])}{onde} está tudo conciliado: {r["aprovados"]} de {r["total"]} lançamentos aprovados.'); continue
            txt = (f'Em {_mes_txt(r["mes"])}{onde}: {r["aprovados"]} de {r["total"]} lançamentos aprovados. '
                   f'Faltam {r["sem_contrapartida"]} sem contrapartida ({_brl(r["valor_sem_contrapartida"])}) e {r["sugeridos_a_aprovar"]} com sugestão esperando sua aprovação.')
            if r['fora_do_banco']:
                txt += f' {plur(r["fora_do_banco"], "lançamento", "lançamentos")} do financeiro não aparecem no extrato.'
            pc = [x for x in r['por_conta'] if x['sem_contrapartida']][:4]
            if pc and not onde:
                txt += '\nMais pendentes: ' + '; '.join(f'{x["conta"]} ({x["sem_contrapartida"]})' for x in pc) + '.'
            if r['itens']:
                txt += '\nMaiores sem conta: ' + '; '.join(f'{_ddmm(x["data"])} {_brl(abs(Decimal(x["valor"])))} {x["historico"][:40]}' for x in r['itens'][:3]) + '.'
            frases.append(txt)
        elif c == 'saldos':
            it = [x for x in r['itens'] if x['saldo'] not in (None, '')]
            if not it:
                frases.append(f'Não tenho saldo de {_mes_txt(r["mes"])} para essa conta.'); continue
            if len(it) == 1:
                x = it[0]
                frases.append(f'Saldo de {x["conta"]} no fim de {_mes_txt(r["mes"])}: {_brl(x["saldo"])} (do {x["fonte"]}).')
            else:
                frases.append(f'Saldo no fim de {_mes_txt(r["mes"])}: {_brl(r["total"])} em {len(it)} contas.\n' +
                              '\n'.join(f'- {x["conta"]}: {_brl(x["saldo"])}' for x in sorted(it, key=lambda x: -Decimal(x['saldo']))[:8]))
        elif c == 'resumo':
            onde = f' na conta {r["filtro"]["conta_bancaria"].upper()}' if r['filtro'].get('conta_bancaria') else ''
            if not r['quantidade']:
                frases.append(f'Não há lançamentos de {_mes_txt(r["mes"])}{onde}.'); continue
            t = r['transferencias_entre_contas']
            txt = (f'Em {_mes_txt(r["mes"])}{onde}: entraram {_brl(r["entradas"])} e saíram {_brl(abs(Decimal(r["saidas"])))}, '
                   f'líquido {_brl(r["liquido"])}.')
            if t['quantidade']:
                txt += f' Fora isso, {_brl(t["valor"])} circularam entre as contas da própria empresa.'
            if len(r['por_conta']) > 1 and not onde:
                txt += '\nPor conta (líquido): ' + '; '.join(f'{x["conta"]} {_brl(x["liquido"])}' for x in r['por_conta'][:5]) + '.'
            frases.append(txt)
        elif c == 'comparar':
            it = r['itens']
            if not it:
                frases.append('Não há meses com dados para comparar.'); continue
            alvo = _filtro_txt(r['filtro'])
            sent = r['filtro'].get('sentido')
            campo = 'saidas' if sent == 'saida' else 'entradas' if sent == 'entrada' else None

            def val(x):
                return abs(Decimal(x[campo])) if campo else Decimal(x['total'])
            partes = []
            for i, x in enumerate(it):
                if not x['com_dados']:
                    partes.append(f'{_mes_txt(x["mes"])}: sem dados importados'); continue
                s = f'{_mes_txt(x["mes"])}: {_brl(val(x))} ({x["quantidade"]} lanç.)'
                if i and it[i - 1]['com_dados']:
                    s += f' {_pct(val(x), val(it[i - 1]))}'
                partes.append(s)
            frases.append(f'Comparação{alvo}{" (saídas)" if sent == "saida" else " (entradas)" if sent == "entrada" else " (líquido)"}:\n' + '\n'.join('- ' + p for p in partes))
        elif c == 'contas':
            it = r['itens']; ok = [x for x in it if x['fecha_com_banco']]; nao = [x for x in it if not x['fecha_com_banco'] and x['lancamentos']]
            frases.append(f'Em {_mes_txt(r["mes"])}, {len(ok)} de {len(it)} contas fecham com o banco (considerando tudo aprovado).' +
                          (' Não fecham: ' + ', '.join(f'{x["conta"]} (diferença {_brl(x["diferenca"]) if x["diferenca"] not in (None, "") else "sem saldo do banco"})' for x in nao[:8]) + '.' if nao else ''))
        elif c == 'notas':
            f = r['filtro']
            if not r['quantidade']:
                frases.append('Não achei notas com esse filtro.' + (f' Confira se as notas de {_mes_txt(f["mes"])} foram importadas.' if f.get('mes') else '')); continue
            quem = (f' {"para" if f.get("tipo") == "saidas" else "de"} {f["pessoa"].upper()}') if f.get('pessoa') else ''
            rot = {'saidas': ' de saída (vendas)', 'entradas': ' de entrada (compras)'}.get(f.get('tipo'), '')
            txt = f'{plur(r["quantidade"], "nota", "notas")}{rot}{quem}{" em " + _mes_txt(f["mes"]) if f.get("mes") else ""}, total {_brl(r["total"])}.'
            if len(r['por_mes']) > 1 and not f.get('mes'):
                txt += ' Por mês: ' + '; '.join(f'{_mes_txt(k)} {_brl(v)}' for k, v in list(r['por_mes'].items())[-4:]) + '.'
            frases.append(txt)
        elif c == 'indicadores':
            ind = {i['indicador']: i for i in r['indicadores']}
            partes = [f'{k} {Decimal(str(v["atual"])):.2f}'.replace('.', ',') for k, v in ind.items() if v.get('atual') not in (None, '')][:6]
            frases.append(f'Indicadores ({r["periodo"]}): ' + '; '.join(partes) + '.')
            altas = [p['titulo'] for p in r['pontos'] if p['gravidade'] == 'alta']
            if altas:
                frases.append('Atenção: ' + '; '.join(altas) + '.')
        elif c == 'buscar':
            if r['total']:
                fontes = ', '.join(f'{k} {v}' for k, v in (r.get('por_fonte') or {}).items())
                it = r['itens'][:3]
                frases.append(f'Achei {plur(r["total"], "ocorrência", "ocorrências")} de "{r["q"]}" ({fontes}).' +
                              ('\n' + '\n'.join(f'- {x.get("fonte_nome", "")} {_ddmm(x.get("data"))}: {str(x.get("descricao", ""))[:60]}' for x in it) if it else ''))
            else:
                frases.append(f'Não achei "{r["q"]}" em extratos, financeiros, notas, razão nem balancete.')
        elif c == 'ajuda':
            frases.append(r['texto'])
        elif c == 'normas':
            if not r.get('documentos_na_base'):
                frases.append('A base de normas ainda está vazia. Importe o texto oficial na tela Normas (por exemplo, a LC 214/2025 salva da página do Planalto) e pergunte de novo.')
            elif r['itens']:
                frases.append('Na base de normas (versão vigente em ' + _ddmm(r['vigente_em']) + '/' + r['vigente_em'][:4] + '), os trechos mais próximos da pergunta são:')
                for x in r['itens'][:3]:
                    frases.append(f'- {x["ref"]} — {x["documento"]}' + (' (revogado)' if x['situacao'] == 'revogado' else ' (com trecho alterado)' if x['situacao'] == 'alterado' else '') +
                                  f': {x["trecho"][:260]}')
                frases.append('Leia o artigo inteiro antes de concluir: sem IA ligada, eu só localizo o texto, não interpreto o caso.')
            else:
                frases.append(r.get('lacuna') or 'Não achei esse assunto na base de normas.')
    return '\n'.join(x for x in frases if x)


def sugestoes_para(plano, resultados, meses):
    """Próximas perguntas que fazem sentido depois desta resposta."""
    padrao = ['O que falta conciliar?', 'Resumo do mês', 'Maiores fornecedores do mês', 'Quanto pagamos de tarifas?']
    if not plano or not resultados:
        return padrao
    c = plano[0]; a = c.get('args') or {}; r = resultados[0]
    base = r.get('mes') or (meses[0] if meses else '')
    ant = _mes_txt(_mes_ant(base)).split('/')[0] if base and _mes_ant(base) in meses else ''   # só meses com dados
    f = c.get('ferramenta')
    if f == 'lancamentos':
        s = [f'E em {ant}?'] if ant else []
        s.append('E de entrada?' if a.get('sentido') == 'saida' else 'E de saída?')
        cb = list((r.get('por_conta') or {}).keys())
        if cb and not a.get('conta_bancaria'):
            s.append(f'Só no {cb[0].split()[0].lower()}')
        s.append('Agora acima de 10 mil' if not a.get('valor_min') else 'O que falta conciliar?')
        return s[:4]
    if f == 'maiores':
        return [f'E em {ant}?' if ant else 'Resumo do mês', 'E os maiores clientes?' if a.get('sentido') == 'saida' else 'E os maiores fornecedores?',
                'Maiores por conta contábil', 'O que falta conciliar?']
    if f == 'pendencias':
        cb = [x['conta'] for x in r.get('por_conta', []) if x['sem_contrapartida']]
        return ([f'Pendências do {cb[0].lower()}'] if cb else []) + ['Quais contas não fecham com o banco?', 'Resumo do mês', f'E em {ant}?' if ant else 'Saldo das contas']
    if f in ('resumo', 'saldos', 'contas'):
        return [f'E em {ant}?' if ant else 'O que falta conciliar?', 'Compare com o mês anterior', 'O que falta conciliar?', 'Maiores fornecedores do mês']
    if f == 'normas':
        return ['Essa nota dá crédito de IBS?', 'Quando começa a CBS?', 'Serviços de saúde têm redução?', 'O que falta conciliar?']
    if f == 'ajuda':
        return ['O que você sabe fazer?', 'Como ligo a IA?', 'Como exporto para o sistema contábil?', 'O que falta conciliar?']
    return padrao


# ------------------------------------------------------------------ rota

SISTEMA_PLANO = ('Você é Vero, o assistente do Saldovera (software de contabilidade de um escritório brasileiro). Escolha de 1 a 4 '
                 'consultas para responder à pergunta do contador. Use o plano anterior para perguntas de continuação ("e em julho?"). '
                 'Responda SOMENTE com JSON: {"consultas":[{"ferramenta":"...","args":{...}}]}.')
SISTEMA_RESPOSTA = ('Você é Vero, o assistente do Saldovera. Responda à pergunta do contador em português, de forma curta e direta '
                    '(até 6 frases), usando SOMENTE os números dos resultados das consultas (cite valores em R$ e meses). '
                    'Comece pela resposta direta. Não invente dados. Se os resultados não bastarem, diga o que falta importar ou perguntar. '
                    'Lembre que sugestões não são prova: o contador aprova. Não use markdown pesado: no máximo listas com "-". '
                    'Para normas: fundamente SOMENTE nos trechos da consulta normas, citando artigo, documento e versão (ex.: "Art. 47 da LC 214/2025, v1"); '
                    'nunca cite artigo, alíquota ou prazo que não esteja nos trechos; se faltar, diga que a base não cobre e o que importar; '
                    'separe o que o texto diz da aplicação ao caso e termine com o que falta saber para concluir.')


def _plano_anterior(txt):
    try:
        p = json.loads(txt or '[]')
    except ValueError:
        return None
    if not isinstance(p, list):
        return None
    return [c for c in p[:4] if isinstance(c, dict) and c.get('ferramenta') in CONSULTAS and isinstance(c.get('args', {}), dict)] or None


@router.get('/company/{company_id}/agentes/perguntar')
def perguntar(company_id: str, req: Request, q: str = '', anterior: str = '', plano_anterior: str = ''):
    _local(req, False); cid = only(company_id)
    q = q.strip()
    if not q:
        raise HTTPException(422, 'Escreva a pergunta')
    if len(q) > 400:
        raise HTTPException(422, 'Pergunta muito longa (até 400 caracteres)')
    if len(plano_anterior) > 4000:
        plano_anterior = ''
    with _db() as db:
        make_tables(db); cnpj, nome = company_record(db, cid)
        d = Dados(db, cid, req)
        meses = d.meses()
        contas = d.contas_bancarias()
        prev = _plano_anterior(plano_anterior)
        ok, motivo = IA.disponivel(db, cid)
        usou_ia, plano = False, None
        if ok:
            contexto = (f'Empresa: {nome}. Meses com dados: {", ".join(meses[:12]) or "nenhum"}. Contas bancárias: '
                        + ', '.join(b['nome'] for b in contas) + '.\n' + DESCRICAO
                        + (f'\nPergunta anterior: {anterior[:300]}' if anterior else '')
                        + (f'\nPlano anterior: {json.dumps(prev, ensure_ascii=False)[:1200]}' if prev else '') + f'\n\nPergunta: {q}')
            try:
                plano = IA.json_da_resposta(IA.perguntar(db, cid, 'pergunte_plano', SISTEMA_PLANO, contexto, max_tokens=600)).get('consultas')
                usou_ia = bool(plano)
            except (IA.IAIndisponivel, AttributeError, ValueError):
                plano = None
        if not plano:
            plano = interpretar(q, meses, contas, prev)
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
            texto = responder_sem_ia(resultados) or 'Não achei dados para responder. Tente citar o mês, a pessoa, a conta ou o histórico (ou pergunte "o que você sabe fazer?").'
    return {'pergunta': q, 'resposta': texto, 'ia': usou_ia, 'ia_motivo': '' if ok else motivo, 'consultas': plano, 'resultados': resultados,
            'sugestoes': sugestoes_para(plano, resultados, meses)}
