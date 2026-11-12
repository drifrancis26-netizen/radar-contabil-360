"""v3.0.109 (dados fictícios): Gerente MAX com saldo final NEGATIVO no resumo (-0,08) e conta "BANCO DO BRASIL C.C. 457-X"."""
import re

import pytest

pytest.importorskip('fastapi')
import finance_gerente_max as G  # noqa: E402


def test_conta_cc_com_digito_x():
    c = G.conta_da_capa('BANCO DO BRASIL C.C. 457-X', 'BANCO DO BRASIL C.C. 457-X')
    assert c['bank_printed'] == 'BANCO DO BRASIL' and c['account_printed'] == '457-X' and c['account_full'] == '457'
    assert not c.get('conta_nao_identificada')


def test_totais_impressos_negativos_sao_lidos():
    fonte = open(G.__file__, encoding='utf-8').read()
    for rot in ('Total Cr[eé]ditos', 'Total D[eé]bitos', 'Saldo Atual'):
        rx = re.search(rot.replace('[', r'\[').replace(']', r'\]') + r":\\s\*\((-\?)?", fonte)
        assert rx and rx.group(1) == '-?', rot
    m = re.search(r'Saldo Atual:\s*(-?[\d.]+,\d{2})', 'Saldo Anterior: -0,01 Total Créditos: 1.181.769,74 Total Débitos: 1.181.769,81 Saldo Atual: -0,08')
    assert G.money(m.group(1)) == G.money('-0,08')
