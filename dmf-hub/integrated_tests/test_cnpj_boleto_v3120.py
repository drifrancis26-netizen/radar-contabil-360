"""v3.0.120 (dados fictícios): CNPJ do extrato cruza com as notas pela raiz (outra filial do fornecedor), CNPJ escrito no
histórico, CNPJ no papel oposto e boleto sem nome achado pela nota de valor único nos 45 dias anteriores."""
from classifier_v109 import Partes, classificar, cnpj_valido, doc_do_historico

NOTAS = [{'parte_nome': 'ATACADO ALFA S A', 'parte_doc': '11.222.333/0019-30', 'numero': '10', 'data': '2026-05-20', 'valor': '1157.66'},
         {'parte_nome': 'ATACADO ALFA S A', 'parte_doc': '11.222.333/0019-30', 'numero': '11', 'data': '2026-05-21', 'valor': '500.00'},
         {'parte_nome': 'BETA ALIMENTOS LTDA', 'parte_doc': '', 'numero': '623651', 'data': '2026-05-22', 'valor': '2083.58'},
         {'parte_nome': 'BETA ALIMENTOS LTDA', 'parte_doc': '', 'numero': '623651', 'data': '2026-05-22', 'valor': '2083.58', 'origem': 'SPED'},
         {'parte_nome': 'GAMA LTDA', 'numero': '1', 'data': '2026-05-25', 'valor': '300.00'},
         {'parte_nome': 'DELTA LTDA', 'numero': '2', 'data': '2026-05-26', 'valor': '300.00'},
         {'parte_nome': 'RESTAURANTE EPSILON LTDA', 'parte_doc': '39.719.774/0001-02', 'numero': '9', 'data': '2026-05-01', 'valor': '10.00'}]
P = {'supplier_mode': 'sintetica', 'supplier_account': '210', 'client_mode': 'sintetica', 'client_account': '112'}


def _c(mov):
    return classificar([mov], '504', {}, [], P, (), Partes([]), Partes(NOTAS))[0]


def _m(valor, desc, doc='', data='2026-06-01'):
    return {'data': data, 'valor': valor, 'descricao': desc, 'cnpj_cpf': doc}


def test_cnpj_valido_e_doc_no_historico():
    assert cnpj_valido('11222333000181') and not cnpj_valido('11222333000182') and not cnpj_valido('11111111111111')
    assert doc_do_historico('PIX EMITIDO OUTRA IF Pagamento Pix 11.222.333 0001-81') == '11222333000181'
    assert doc_do_historico('Pix Recebido 11222333000181') == '11222333000181'
    assert doc_do_historico('DOC 12345678901234 X') == ''                      # 14 dígitos sem DV certo não é CNPJ
    assert doc_do_historico('TED 123.456.789-09 FULANO') == '12345678909'


def test_raiz_do_cnpj_acha_outra_filial_do_fornecedor():
    s = _c(_m('-750,00', 'PIX EMITIDO OUTRA IF', '11.222.333/0001-81'))
    assert s['layer'] == 'FORNECEDOR' and s['party'].startswith('ATACADO ALFA') and 'raiz do CNPJ' in s['reason']


def test_cnpj_so_no_historico():
    s = _c(_m('-750,00', 'PIX EMITIDO OUTRA IF Pagamento Pix 11.222.333 0001-81'))
    assert s['layer'] == 'FORNECEDOR' and 'raiz do CNPJ' in s['reason']


def test_recebimento_de_quem_e_fornecedor_fica_pendente_mas_nomeado():
    s = _c(_m('5.000,00', 'TRANSF.RECEBIDA - PIX REM.: RESTAURANTE', '39.719.774/0001-02'))
    assert s['layer'] == 'PENDENTE' and s['party'] == 'RESTAURANTE EPSILON LTDA' and 'FORNECEDOR' in s['reason'] and 'recebimento' in s['reason']


def test_boleto_sem_nome_pela_nota_de_valor_unico():
    s = _c(_m('-2.083,58', 'DÉB.TIT.COMPE EFETIVADO'))
    assert (s['layer'], s['confidence'], s['nota_ref']) == ('FORNECEDOR', 'BAIXA', '623651')       # Domínio + SPED = 1 nota
    assert s['history'].endswith('BETA ALIMENTOS LTDA - NF 623651') and 'confira o boleto' in s['reason']
    assert _c(_m('-300,00', 'DÉB.TIT.COMPE EFETIVADO'))['layer'] == 'PENDENTE'                     # dois fornecedores
    assert _c(_m('-2.083,58', 'DÉB.TIT.COMPE EFETIVADO', data='2026-08-30'))['layer'] == 'PENDENTE'   # nota velha demais
    assert _c(_m('-2.083,58', 'DÉB.TIT.COMPE EFETIVADO', data='2026-05-01'))['layer'] == 'PENDENTE'   # nota depois do pagamento
    assert _c(_m('-2.083,58', 'TARIFA PACOTE SERVICOS'))['layer'] == 'PENDENTE'                     # não é boleto
