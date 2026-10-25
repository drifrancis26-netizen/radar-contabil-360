"""Textos em português: plural de verdade no lugar de "conta(s)" (v1.9.12)."""


def plur(n, um, varios):
    """plur(1, 'conta', 'contas') -> '1 conta'; plur(3, ...) -> '3 contas'. Aceita número em texto ('1')."""
    try:
        um_so = float(str(n).replace(',', '.')) == 1
    except (TypeError, ValueError):
        um_so = False
    return f'{n} {um if um_so else varios}'
