"""v3.0.131: sugestões de empresas do grupo / partes relacionadas (dados fictícios)."""
import json
import sqlite3

import partes_relacionadas_v3131 as P


def test_nome_da_conta_de_emprestimo():
    assert P.nome_da_conta('EMPRÉSTIMO RESTAURANTE TERRITÓRIO PNC') == 'RESTAURANTE TERRITORIO'
    assert P.nome_da_conta('MÚTUO - ALFA PARTICIPACOES E SERVICOS LTDA') == 'ALFA PARTICIPACOES SERVICOS'
    assert P.nome_da_conta('EMPRESTIMO SANTANDER') == ''           # banco não é parte relacionada
    assert P.nome_da_conta('EMPRÉSTIMO A EMPREGADOS') == ''
    assert P.nome_da_conta('EMPRESTIMOS X') == ''
    assert P.nome_da_conta('FORNECEDOR XYZ') == ''


def test_contas_do_plano_separam_entrada_e_saida():
    plan = {'812': {'description': 'EMPRESTIMO RESTAURANTE TERRITORIO', 'class_code': '2.1.6.01.001', 'analytical': True},
            '1056': {'description': 'EMPRESTIMO RESTAURANTE TERRITORIO PNC', 'class_code': '1.2.2.01.003', 'analytical': True},
            '1283': {'description': 'CONTRATO MUTUO - EMPRESA DO GRUPO', 'class_code': '1.2.2.01.002', 'analytical': True}}
    contas, sem_nome = P.contas_do_plano(plan)
    assert contas['RESTAURANTE TERRITORIO']['in'][0]['conta'] == '812'
    assert contas['RESTAURANTE TERRITORIO']['out'][0]['conta'] == '1056'
    assert [x['conta'] for x in sem_nome] == ['1283']


def test_marca_ignora_palavra_de_ramo_e_limpa_prefixo_do_banco():
    assert P._marca('RESTAURANTE RANCHO DO CUPIM LTDA') == 'RANCHO'
    assert P._marca('TERRITORIO HALL LTDA') == 'TERRITORIO'
    assert P._limpo('D CC HBANK DEST RESTAURANTE RANCHO D 02 02') == 'RESTAURANTE RANCHO D'
    assert P._limpo('REM: TERRITORIO EVENTHUS LTDA') == 'TERRITORIO EVENTHUS LTDA'
