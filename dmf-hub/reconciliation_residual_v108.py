"""Sugestões residuais do confronto extrato × financeiro (v1.0.8). SOMENTE LEITURA.

Atua apenas sobre o que sobrou sem par depois das regras exatas (1:1 e N:1):
- DIFERENCA_CENTAVOS: um movimento do banco e um lançamento do financeiro no mesmo
  dia, mesmo sinal, com diferença de até alguns centavos (ex.: tarifa Pix lançada
  como 13,33 no financeiro e debitada 13,32 no banco).
- SOMA_NO_DIA: vários movimentos de um lado batem com vários do outro no mesmo dia
  (ex.: 4 TEDs recebidas = 2 títulos do financeiro), dentro da mesma tolerância.

Regras de segurança:
- Mesma data e mesmo sinal, sempre. Nunca cruza dias nem entrada com saída.
- Grupos menores e diferenças menores primeiro; cada linha entra em uma única sugestão.
- Empate (duas combinações igualmente boas disputando a mesma linha) => nenhuma é sugerida.
- Diferença nunca é ajustada: é exibida para o operador decidir.
- Nada aqui confirma, baixa título ou gera lançamento.
- LOTE_DO_DIA (v1.9.3): sobra do dia inteira, no mesmo sentido, com a mesma soma nos dois lados.
"""
from __future__ import annotations
from texto_pt import plur
from collections import defaultdict
from decimal import Decimal
from itertools import combinations

TOLERANCIA_CENTAVOS = 10        # R$ 0,10
MAX_ITENS_POR_LADO = 4
MAX_LINHAS_DIA = 18             # acima disso, limita o tamanho das combinações (desempenho)


def _cents(v):
    s = str(v).strip().replace(' ', '')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    return int((Decimal(s) * 100).to_integral_value())


def _subsets(items, kmax):
    for k in range(1, kmax + 1):
        for combo in combinations(items, k):
            yield combo


def _kmax(n):
    """Tamanho máximo das combinações conforme o volume do dia (desempenho)."""
    return 6 if n <= 12 else MAX_ITENS_POR_LADO if n <= MAX_LINHAS_DIA else 2


def _sugestao(dia, combo_b, combo_f):
    tb = sum(c for _, c in combo_b)
    tf = sum(c for _, c in combo_f)
    um_a_um = len(combo_b) == 1 and len(combo_f) == 1
    return {
        'tipo': 'DIFERENCA_CENTAVOS' if um_a_um else 'SOMA_NO_DIA',
        'date': dia,
        'bank_rows': [r for r, _ in combo_b],
        'finance_rows': [r for r, _ in combo_f],
        'bank_total': str(Decimal(tb) / 100),
        'finance_total': str(Decimal(tf) / 100),
        'diferenca': str(Decimal(tb - tf) / 100),
        'status': 'SUGESTAO_REVISAR',
        'note': ('Mesmo dia e sinal; valores diferem em centavos. Conferir o comprovante; a diferença não é ajustada.'
                 if um_a_um else
                 'Soma de movimentos do mesmo dia bate com a soma de lançamentos do financeiro'
                 + (' com diferença de centavos.' if tb != tf else '.')
                 + ' Conferir títulos e comprovantes antes de aceitar.'),
    }


def sugerir_residuais(only_bank, only_fin, tolerancia=TOLERANCIA_CENTAVOS, ambiguos=()):
    """only_bank/only_fin: [{'row','date','amount',...}] (sem par exato).
    ambiguos: grupos do confronto com mesmo valor e data repetidos ({'date','amount','bank_rows','finance_rows'});
    não entram nas combinações, só no fechamento do lote do dia (ex.: 10 pedágios de 200 no banco
    e 1 de 200 no financeiro, com o resto do dia lançado junto)."""
    extra = defaultdict(lambda: ([], []))
    for a in ambiguos:
        c = _cents(a['amount'])
        if c:
            extra[(a['date'], c > 0)][0].extend((r, c) for r in a['bank_rows'])
            extra[(a['date'], c > 0)][1].extend((r, c) for r in a['finance_rows'])
    por_dia = defaultdict(lambda: ([], []))
    for b in only_bank:
        c = _cents(b['amount'])
        if c:
            por_dia[(b['date'], c > 0)][0].append((b['row'], c))
    for f in only_fin:
        c = _cents(f['amount'])
        if c:
            por_dia[(f['date'], c > 0)][1].append((f['row'], c))

    sugestoes = []
    sobras = defaultdict(lambda: ([], []))
    for chave in extra:
        por_dia[chave]          # garante o dia/sentido mesmo sem sobra fora dos ambíguos
    for (dia, _positivo), (banco, fin) in sorted(por_dia.items()):
        xb, xf = extra.get((dia, _positivo), ([], []))
        if not banco or not fin:
            if not _lote(dia, banco + xb, fin + xf, tolerancia, sugestoes):
                sobras[dia][0].extend(banco + xb); sobras[dia][1].extend(fin + xf)
            continue
        usados_b, usados_f = set(), set()
        while True:
            livres_b = [x for x in banco if x[0] not in usados_b]
            livres_f = [x for x in fin if x[0] not in usados_f]
            if not livres_b or not livres_f:
                break
            # busca por tamanho total crescente (1+1, 1+2, 2+1, ...): o primeiro tamanho com
            # solução é o melhor pela regra "menos linhas"; tamanhos maiores nem são gerados
            kb_max, kf_max = _kmax(len(livres_b)), _kmax(len(livres_f))
            por_k_f = {}
            def somas(k):
                if k not in por_k_f:
                    d = defaultdict(list)
                    for combo in combinations(livres_f, k):
                        d[sum(c for _, c in combo)].append(combo)
                    por_k_f[k] = d
                return por_k_f[k]
            melhor_chave, solucoes = None, []
            for total in range(2, kb_max + kf_max + 1):
                for kb in range(1, min(kb_max, total - 1) + 1):
                    kf = total - kb
                    if kf > kf_max:
                        continue
                    sf = somas(kf)
                    for combo_b in combinations(livres_b, kb):
                        sb = sum(c for _, c in combo_b)
                        for alvo in range(sb - tolerancia, sb + tolerancia + 1):
                            for combo_f in sf.get(alvo, ()):
                                chave = (total, abs(alvo - sb))
                                if melhor_chave is None or chave < melhor_chave:
                                    melhor_chave, solucoes = chave, [(combo_b, combo_f)]
                                elif chave == melhor_chave:
                                    solucoes.append((combo_b, combo_f))
                if solucoes:
                    break
            if not solucoes:
                break
            # soluções que disputam a mesma linha são empate: nenhuma delas é sugerida
            # contagem por linha (linear): antes era cada solução contra todas as outras,
            # o que travava dias com muitos valores repetidos
            uso = defaultdict(int)
            for cb, cf in solucoes:
                for r, _ in cb:
                    uso[('b', r)] += 1
                for r, _ in cf:
                    uso[('f', r)] += 1
            aceitas = [(cb, cf) for cb, cf in solucoes
                       if all(uso[('b', r)] == 1 for r, _ in cb) and all(uso[('f', r)] == 1 for r, _ in cf)]
            if not aceitas:
                break
            for combo_b, combo_f in aceitas:
                usados_b.update(r for r, _ in combo_b)
                usados_f.update(r for r, _ in combo_f)
                sugestoes.append(_sugestao(dia, combo_b, combo_f))
        # v1.9.3 — LOTE_DO_DIA: pagamentos em lote (ex.: SISPAG do Itaú) juntam dezenas de títulos num
        # só débito. Se TUDO o que sobrou no dia, no mesmo sentido, soma igual nos dois lados (até a
        # tolerância), o dia fecha como um lote. Não escolhe combinação: usa todas as linhas que sobraram.
        resto_b = [x for x in banco if x[0] not in usados_b] + xb
        resto_f = [x for x in fin if x[0] not in usados_f] + xf
        if _lote(dia, resto_b, resto_f, tolerancia, sugestoes):
            continue
        sobras[dia][0].extend(resto_b); sobras[dia][1].extend(resto_f)
    # 2ª tentativa: entradas e saídas do dia juntas (um estorno/devolução lançado no outro sentido)
    for dia, (resto_b, resto_f) in sorted(sobras.items()):
        _lote(dia, resto_b, resto_f, tolerancia, sugestoes, misto=True)
    return sugestoes


def _lote(dia, resto_b, resto_f, tolerancia, sugestoes, misto=False):
    if not resto_b or not resto_f or len(resto_b) + len(resto_f) <= 2:
        return False
    tb, tf = sum(c for _, c in resto_b), sum(c for _, c in resto_f)
    if abs(tb - tf) > tolerancia:
        return False
    s = _sugestao(dia, resto_b, resto_f)
    s['tipo'] = 'LOTE_DO_DIA'
    s['note'] = (f'Tudo o que sobrou no dia fecha no total: {plur(len(resto_b), "movimento", "movimentos")} do banco = {plur(len(resto_f), "lançamento", "lançamentos")} do financeiro'
                 + (', somando entradas e saídas' if misto else '')
                 + (', com diferença de centavos.' if tb != tf else '.')
                 + ' Típico de pagamento em lote (SISPAG, folha, cobrança). Conferir o relatório do lote no banco.')
    sugestoes.append(s)
    return True
