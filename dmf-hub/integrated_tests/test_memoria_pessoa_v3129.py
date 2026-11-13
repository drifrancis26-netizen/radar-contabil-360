"""v3.0.129: memória de aprovações também pela pessoa do movimento (CPF/CNPJ ou favorecido)."""
from classifier_v109 import chave_pessoa, chave_memoria


def test_historico_generico_tem_chave_pela_pessoa():
    a = {'descricao': 'TRANSF.RECEBIDA - PIX SICOOB', 'cnpj_cpf': '11.222.333/0001-81'}
    b = {'descricao': 'TRANSF.RECEBIDA - PIX SICOOB', 'favorecido': 'Empresa Irmã Ltda'}
    assert chave_memoria(a['descricao'], True) == chave_memoria(b['descricao'], True)      # a chave antiga não separa
    assert chave_pessoa(a, True) == 'P+11222333000181'
    assert chave_pessoa(a, False) == 'P-11222333000181'                                   # sentido separa
    assert chave_pessoa(b, True) == 'N+EMPRESA IRMA LTDA'
    assert chave_pessoa({'descricao': 'TARIFA'}, False) == ''
    assert chave_pessoa({'descricao': 'PIX RECEBIDO CNPJ 11.222.333/0001-81'}, True) == 'P+11222333000181'
