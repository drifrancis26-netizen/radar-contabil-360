"""v3.0.1: valor em reais como os relatórios imprimem — milhar com ponto (9.494,11), com espaço (9 494,11) ou sem
separador (9494,11). O separador tem de ser o mesmo dentro do número.

Quando o separador é espaço, "10 980,00" pode ser 10.980,00 ou "10" (outra coluna) seguido de 980,00. Por isso
`estilo_milhar` decide pelo documento inteiro: se algum valor usa ponto, espaço não é aceito como milhar."""
from __future__ import annotations

import re

PONTO = r'\d{1,3}(?:\.\d{3})+,\d{2}'
ESPACO = r'\d{1,3}(?: \d{3})+,\d{2}'
SIMPLES = r'\d+,\d{2}'


def padrao(estilo: str = 'qualquer') -> str:
    """Expressão (sem sinal e sem âncoras) para o estilo: 'ponto', 'espaco' ou 'qualquer'.

    O número não pode começar no meio de outro: em "0922489343 677,00" (identidade + líquido) o valor é 677,00,
    não 343 677,00 — sem a trava, o fim da identidade virava o milhar do valor."""
    alts = {'ponto': (PONTO, SIMPLES), 'espaco': (ESPACO, SIMPLES), 'qualquer': (PONTO, ESPACO, SIMPLES)}[estilo]
    return r'(?<![\d.,])(?:' + '|'.join(alts) + ')'


def estilo_milhar(texto: str) -> str:
    return 'ponto' if re.search(r'(?<![\d.])' + PONTO, texto) else 'espaco'
