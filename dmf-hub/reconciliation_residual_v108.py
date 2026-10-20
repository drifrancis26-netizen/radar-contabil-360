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
"""
from __future__ import annotations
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


def sugerir_residuais(only_bank, only_fin, tolerancia=TOLERANCIA_CENTAVOS):
    """only_bank/only_fin: [{'row','date','amount',...}] (sem par exato)."""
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
    for (dia, _positivo), (banco, fin) in sorted(por_dia.items()):
        if not banco or not fin:
            continue
        usados_b, usados_f = set(), set()
        while True:
            livres_b = [x for x in banco if x[0] not in usados_b]
            livres_f = [x for x in fin if x[0] not in usados_f]
            if not livres_b or not livres_f:
                break
            somas_f = defaultdict(list)
            for combo in _subsets(livres_f, _kmax(len(livres_f))):
                somas_f[sum(c for _, c in combo)].append(combo)
            # todas as soluções com a melhor chave (menos linhas, menor diferença)
            melhor_chave, solucoes = None, []
            for combo_b in _subsets(livres_b, _kmax(len(livres_b))):
                sb = sum(c for _, c in combo_b)
                for alvo in range(sb - tolerancia, sb + tolerancia + 1):
                    for combo_f in somas_f.get(alvo, ()):
                        chave = (len(combo_b) + len(combo_f), abs(alvo - sb))
                        if melhor_chave is None or chave < melhor_chave:
                            melhor_chave, solucoes = chave, [(combo_b, combo_f)]
                        elif chave == melhor_chave:
                            solucoes.append((combo_b, combo_f))
            if not solucoes:
                break
            # soluções que disputam a mesma linha são empate: nenhuma delas é sugerida
            aceitas = []
            for i, (cb, cf) in enumerate(solucoes):
                linhas = {('b', r) for r, _ in cb} | {('f', r) for r, _ in cf}
                conflito = any(linhas & ({('b', r) for r, _ in ob} | {('f', r) for r, _ in of})
                               for j, (ob, of) in enumerate(solucoes) if j != i)
                if not conflito:
                    aceitas.append((cb, cf))
            if not aceitas:
                break
            for combo_b, combo_f in aceitas:
                usados_b.update(r for r, _ in combo_b)
                usados_f.update(r for r, _ in combo_f)
                sugestoes.append(_sugestao(dia, combo_b, combo_f))
    return sugestoes
