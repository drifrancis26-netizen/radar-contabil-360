"""v3.0.102 (dados fictícios): extrato com CNPJ/CPF da contraparte (Itaú) reconhece o fornecedor das Provisões pelo
documento e sugere a conta de crédito da regra; nome parecido com CPF diferente não casa."""
from classifier_v109 import Partes, classificar

NOTAS = [{'parte_nome': 'ALFA MEDICAL COMERCIO DE MATERIAL LTDA', 'numero': '10', 'parte_doc': '11.222.333/0001-81', 'parte_conta': '323'},
         {'parte_nome': 'ROBERTO SANTOS TRANSPORTES', 'numero': '11', 'parte_doc': '', 'parte_conta': '400'}]
PARAMS = {'supplier_mode': 'analitica', 'client_mode': 'analitica'}


def _mov(fav, doc, valor='-100,00'):
    return {'data': '2026-09-01', 'valor': valor, 'descricao': f'SISPAG DIVERSOS - {fav}', 'favorecido': fav, 'cnpj_cpf': doc}


def test_cnpj_do_extrato_acha_o_fornecedor_e_a_conta():
    s = classificar([_mov('ALFA MED', '11.222.333/0001-81')], '504', {}, [], PARAMS, (), Partes([]), Partes(NOTAS))[0]
    assert (s['layer'], s['contra'], s['confidence']) == ('FORNECEDOR', '323', 'ALTA')


def test_cpf_com_primeiro_nome_igual_nao_casa():
    s = classificar([_mov('ROBERTO MOTA CRUZ', '034.141.935-40')], '504', {}, [], PARAMS, (), Partes([]), Partes(NOTAS))[0]
    assert s['layer'] == 'PENDENTE' and not s['contra']


def test_cnpj_diferente_do_conhecido_nao_casa_pelo_nome():
    s = classificar([_mov('ALFA MEDICAL COMERCIO DE MATERIAL LTDA', '99.888.777/0001-66')], '504', {}, [], PARAMS, (), Partes([]), Partes(NOTAS))[0]
    assert s['layer'] == 'PENDENTE'
