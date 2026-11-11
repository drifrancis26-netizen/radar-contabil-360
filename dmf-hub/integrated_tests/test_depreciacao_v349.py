"""v3.0.49: Analista lembra a depreciação/amortização do imobilizado e intangível (sugestão da Emile)."""
from agentes_v196 import _depreciacao, leitura_automatica


def _bal(cred_depr='1500.00', cred_amort='200.00'):
    L = lambda cls, desc, curr, credit='0', leaf=True: {'cls': cls, 'desc': desc, 'curr': curr, 'credit': credit, 'leaf': leaf}
    return [L('1.2.3', 'IMOBILIZADO', '0', leaf=False), L('1.2.3.01', 'MÁQUINAS E EQUIPAMENTOS', '90000.00'),
            L('1.2.3.02', 'MÓVEIS E UTENSÍLIOS', '10000.00'), L('1.2.3.90', '(-) DEPRECIAÇÃO ACUMULADA', '-30000.00', cred_depr),
            L('1.2.4', 'INTANGÍVEL', '0', leaf=False), L('1.2.4.01', 'SOFTWARES', '12000.00'),
            L('1.2.4.90', '(-) AMORTIZAÇÃO ACUMULADA', '-4000.00', cred_amort)]


def _pontos(rows):
    return [p for p in leitura_automatica({'indicadores': [], 'depreciacao': _depreciacao(rows)}) if 'eprecia' in p['titulo']]


def test_lancada():
    d = _depreciacao(_bal())
    assert d['custo'] == '112000.00' and d['no_periodo'] == '1700.00' and not d['sem_movimento']
    assert _pontos(_bal())[0]['gravidade'] == 'info'


def test_nao_lancada_alerta():
    p = _pontos(_bal('0', '0'))[0]
    assert p['gravidade'] == 'alta' and 'não lançadas' in p['titulo']


def test_so_amortizacao_faltando():
    p = _pontos(_bal(cred_amort='0'))[0]
    assert p['gravidade'] == 'media' and 'AMORTIZAÇÃO' in p['texto']


def test_sem_imobilizado_nada():
    assert _depreciacao([{'cls': '1.1.1', 'desc': 'CAIXA', 'curr': '10', 'leaf': True}]) is None
