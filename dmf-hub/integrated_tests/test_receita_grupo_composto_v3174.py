"""v3.0.174 — receita de serviço dentro de um grupo "… E OUTRAS RECEITAS" é receita bruta (antes virava "outras receitas"
e a receita líquida do Radar ficava negativa, só com as deduções)."""
from demonstrativos_v1 import linha_padrao

RAIZ = ['RECEITAS', 'RECEITAS OPERACIONAIS', 'RECEITAS OPERACIONAIS', 'RECEITAS DE SERVIÇOS E OUTRAS RECEITAS']


def test_grupo_composto_nao_rebaixa_a_receita_de_servico():
    assert linha_padrao('3.1.1.01.01.002', 'RECEITA DE CONVÊNIO – PLANO X', RAIZ + ['RECEITAS DE CONVÊNIOS']) == 'receita_bruta'
    assert linha_padrao('3.1.1.01.01.001', 'SERVIÇOS MÉDICOS HOSPITALARES', RAIZ + ['RECEITAS DE CONVÊNIOS']) == 'receita_bruta'


def test_as_outras_classificacoes_do_mesmo_grupo_continuam():
    assert linha_padrao('3.1.1.01.99.001', 'OUTRAS RECEITAS OBTIDAS', RAIZ + ['OUTRAS RECEITAS OBTIDAS']) == 'outras_receitas'
    assert linha_padrao('3.1.1.01.03.001', 'RENDIMENTO DE APLICAÇAO FINANCEIRA', RAIZ + ['RECEITAS FINANCEIRAS']) == 'rec_fin'
    assert linha_padrao('3.1.2.01.01.001', 'VENDA DE SUCATA', ['RECEITAS', 'OUTRAS RECEITAS OPERACIONAIS']) == 'outras_receitas'
    assert linha_padrao('3.2.1.01.02.001', '(-) ISS', ['RECEITAS', 'DEDUÇÕES DA RECEITA']) == 'impostos_vendas'
