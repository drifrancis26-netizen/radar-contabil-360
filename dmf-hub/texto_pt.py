"""Textos em português: plural de verdade no lugar de "conta(s)" (v1.9.12)."""
import re


def plur(n, um, varios):
    """plur(1, 'conta', 'contas') -> '1 conta'; plur(3, ...) -> '3 contas'. Aceita número em texto ('1')."""
    try:
        um_so = float(str(n).replace(',', '.')) == 1
    except (TypeError, ValueError):
        um_so = False
    return f'{n} {um if um_so else varios}'


def seguro(v):
    """v2.0.1: texto vindo de documentos (histórico, nome) que vai para CSV/Excel não pode virar fórmula
    (=, +, -, @ no começo: "injeção de fórmula"). Prefixa um apóstrofo; números e vazios passam iguais."""
    if not isinstance(v, str) or not v:
        return v
    if v[0] in '=+-@\t\r' and not re.fullmatch(r'[-+]?[\d.,\s]+', v):
        return "'" + v
    return v
