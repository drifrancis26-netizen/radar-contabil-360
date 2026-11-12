"""v3.0.122 (dados fictícios): relação de Lançamentos da Domínio como fonte de natureza; o extrato manda no valor."""
from decimal import Decimal

import pytest

import lanc_anteriores_v3122 as L

PG1 = '''C.N.P.J.:
1/2
12/11/2026
Hora: 11:48:06
Emissão:
Página:
Período: 01/06/2026 - 30/06/2026
11.222.333/0001-81
EMPRESA TESTE LTDA
LANÇAMENTOS
Data Débito Crédito Valor Débito-Crédito Histórico Usuário
01/06/2026 953 0 683,65 683,65 MERCADO ALFA - USUARIO.UM
01/06/2026 880 9 358,00 683,65 TARIFA MENSALIDADE PACOTE GERENTE
SERVICOS MAIO 2026
01/06/2026 372 0 55,04 738,69 MERCADO ALFA - USUARIO.UM
01/06/2026 0 890 738,69 0,00 MERCADO ALFA - USUARIO.UM
Sistema licenciado para ESCRITORIO TESTE
'''
PG2 = '''C.N.P.J.:
2/2
12/11/2026
Período: 01/06/2026 - 30/06/2026
11.222.333/0001-81
EMPRESA TESTE LTDA
02/06/2026 863 890 1 500,00 0,00 FORNECEDOR BETA - USUARIO.UM
02/06/2026 863 890 1 500,00 0,00 FORNECEDOR BETA - USUARIO.UM
03/06/2026 9 890 10 000,00 0,00 TRANSF SICOOB P SANTANDER USUARIO.DOIS
05/06/2026 9 504 4 995,00 0,00 Recebimento cfe. NF 55 CLIENTE GAMA GERENTE
05/06/2026 9 504 7 437,00 0,00 Recebimento cfe. NF 62 CLIENTE DELTA GERENTE
Total de débitos: 26 528,69
Total de créditos: 26 528,69
Número de lançamentos: 9
Sistema licenciado para ESCRITORIO TESTE
'''


@pytest.fixture
def lido(monkeypatch):
    import bancos_v3031
    monkeypatch.setattr(bancos_v3031, 'texto_paginas', lambda raw, n=None: [PG1, PG2][:n] if n else [PG1, PG2])
    return L.ler(b'%PDF')


def test_le_lotes_e_confere_totais(lido, monkeypatch):
    m = lido['metadata']
    assert (m['count'], m['total_debitos'], m['start'], m['end']) == (9, '26528.69', '2026-06-01', '2026-06-30')
    lt = lido['lotes']
    assert lt[0]['p'] == [['880', 'D', '358.00'], ['9', 'C', '358.00']] and lt[0]['h'] == 'TARIFA MENSALIDADE PACOTE SERVICOS MAIO 2026'
    assert lt[1]['p'] == [['953', 'D', '683.65'], ['372', 'D', '55.04'], ['890', 'C', '738.69']] and lt[1]['h'] == 'MERCADO ALFA'
    import bancos_v3031
    monkeypatch.setattr(bancos_v3031, 'texto_paginas', lambda raw, n=None: [PG1, PG2.replace('Número de lançamentos: 9', 'Número de lançamentos: 10')])
    with pytest.raises(ValueError, match='imprime 10'):
        L.ler(b'%PDF')


def _s(data, valor, layer='PENDENTE'):
    return {'date': data, 'amount': valor, 'layer': layer, 'history': 'EXTRATO', 'lines': [], 'contra': '', 'confidence': ''}


def test_sicoob_herda_natureza_duplicado_nao_repete_e_lote_desmembra(lido):
    sugs = [_s('2026-06-01', '-738.69'), _s('2026-06-02', '-1500.00'), _s('2026-06-03', '-10000.00')]
    n = L.aplicar(sugs, '890', lido['lotes'], ['890', '9'], '999')
    assert n == 3
    a, b, t = sugs
    assert a['layer'] == 'ANTERIOR' and [(x['debit'], x['credit'], x['value']) for x in a['lines']] == [('953', '890', '683.65'), ('372', '890', '55.04')]
    assert a['partes'] == [{'conta': '953', 'valor': '683.65', 'historico': 'MERCADO ALFA'}, {'conta': '372', 'valor': '55.04', 'historico': 'MERCADO ALFA'}]
    assert b['layer'] == 'ANTERIOR' and b['confidence'] == 'MEDIA' and 'partes' not in b and 'Havia 2 lançamentos antigos iguais' in b['reason']
    assert t['layer'] == 'TRANSFERENCIA' and t['lines'] == [{'debit': '999', 'credit': '890', 'value': '10000.00', 'history': 'TRANSF SICOOB P SANTANDER'}]
    # só um movimento de 1.500 no extrato: o lançamento antigo duplicado sobra (não vira lançamento)
    assert sum(1 for s in sugs if s['amount'] == '-1500.00') == 1


def test_santander_soma_de_varios_e_transferencia_do_outro_lado(lido):
    sugs = [_s('2026-06-05', '12432.00'), _s('2026-06-03', '10000.00'), _s('2026-06-01', '-358.00', 'REGRA')]
    L.aplicar(sugs, '9', lido['lotes'], ['890', '9'], '999')
    soma, tr, regra = sugs
    assert soma['layer'] == 'ANTERIOR' and len(soma['lines']) == 2 and sum(Decimal(x['value']) for x in soma['lines']) == Decimal('12432.00')
    assert [p['conta'] for p in soma['partes']] == ['504', '504']
    assert all(x['debit'] == '9' and x['credit'] == '504' for x in soma['lines']) and 'única combinação' in soma['reason']
    assert tr['layer'] == 'TRANSFERENCIA' and tr['lines'][0] == {'debit': '9', 'credit': '999', 'value': '10000.00', 'history': 'TRANSF SICOOB P SANTANDER'}
    assert regra['layer'] == 'REGRA'                          # regra do usuário prevalece


def test_valor_ou_data_diferente_nao_herda(lido):
    sugs = [_s('2026-06-10', '-738.69'), _s('2026-06-01', '-738.70')]
    assert L.aplicar(sugs, '890', lido['lotes'], ['890', '9'], '999') == 0
