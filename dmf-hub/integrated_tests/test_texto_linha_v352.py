"""v3.0.52: modo só financeiro mostra a Observação do lançamento, não o nome da própria empresa."""
from financeiro_unico_v19 import texto_da_linha

EMP = 'RESTAURANTE RANCHO DO CUPIM LAURO LTDA'


def test_observacao_e_sem_a_propria_empresa():
    r = {'descricao': 'RANCHO DO CUPIM LAURO DE FREITAS', 'favorecido': 'RANCHO DO CUPIM LAURO DE FREITAS', 'observacao_grupo': 'CEASA'}
    assert texto_da_linha(r, EMP) == 'CEASA'


def test_observacao_e_pessoa_de_terceiro():
    r = {'descricao': 'JOAO DA SILVA', 'favorecido': 'JOAO DA SILVA', 'observacao_grupo': 'TRANSPORTE'}
    assert texto_da_linha(r, EMP) == 'TRANSPORTE - JOAO DA SILVA'


def test_sem_observacao_mantem_o_que_havia():
    assert texto_da_linha({'pessoa': 'ACME', 'descricao': 'BOLETO'}, EMP) == 'BOLETO - ACME'
