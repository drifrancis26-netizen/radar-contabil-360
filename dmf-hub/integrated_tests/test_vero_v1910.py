"""v1.9.10 — Vero mais esperto (interpretador sem IA)."""
import json

import pergunte_v197 as P
from test_v109_motor import client, Q  # noqa: F401

MESES = ['2026-08', '2026-07']
CONTAS = [{'nome': 'ITAU MTZ 99786-9'}, {'nome': 'ITAU PI'}, {'nome': 'BRADESCO MTZ 45-0'}, {'nome': 'BTG PACTUAL'}]


def I(q, anterior=None):
    c = P.interpretar(q, MESES, CONTAS, anterior)[0]
    return c['ferramenta'], c['args']


def test_assuntos_por_sinonimo():
    for q, tema in [('quanto gastamos com tarifas bancárias?', 'tarifas bancárias'), ('quanto pagamos de impostos?', 'impostos e guias'),
                    ('quanto foi o DARF?', 'impostos e guias'), ('quanto foi a folha?', 'folha de pagamento'), ('salários de julho', 'folha de pagamento'),
                    ('juros pagos', 'juros e encargos'), ('empréstimos e financiamentos', 'empréstimos e financiamentos'),
                    ('conta de luz', 'energia elétrica'), ('quanto de diesel?', 'combustível')]:
        f, a = I(q)
        assert f == 'lancamentos' and a['tema'] == tema, q


def test_mes_conta_e_valor():
    f, a = I('pagamentos acima de 100 mil no itaú em julho')
    assert (f, a['valor_min'], a['conta_bancaria'], a['mes'], a['sentido']) == ('lancamentos', '100000', 'itau', '2026-07', 'saida')
    f, a = I('saídas entre 1.000 e 5.000,50 do bradesco mtz')
    assert (a['valor_min'], a['valor_max'], a['conta_bancaria']) == ('1000', '5000.50', 'bradesco mtz')
    assert I('quanto entrou no mês passado?')[1]['mes'] == '2026-07'
    assert I('tarifas de 08/2026')[1]['mes'] == '2026-08'
    assert P._meses_da_pergunta('vou set a meta', MESES) == []          # "set" sozinho não é setembro


def test_intencoes_novas():
    assert I('o que falta conciliar?')[0] == 'pendencias'
    assert I('lançamentos pendentes do itaú pi') == ('pendencias', {'mes': '', 'conta_bancaria': 'itau pi'})
    assert I('qual o saldo do btg?') == ('saldos', {'mes': '', 'conta_bancaria': 'btg'})
    assert I('quanto entrou e saiu no mês?')[0] == 'resumo'
    f, a = I('compare agosto com julho')
    assert f == 'comparar' and a['meses'] == '2026-08,2026-07'
    assert I('quem mais recebeu dinheiro da empresa?')[1]['sentido'] == 'saida'
    assert I('top 5 clientes')[1]['n'] == 5
    assert I('vendas para TRES CORACOES') == ('notas', {'pessoa': 'tres coracoes', 'tipo': 'saidas', 'mes': ''})
    assert I('onde aparece 441.880,12?') == ('buscar', {'q': '441.880,12'})


def test_ajuda_sobre_o_sistema():
    assert I('o que você sabe fazer?') == ('ajuda', {'tema': 'capacidades'})
    assert I('como ligo a IA?') == ('ajuda', {'tema': 'ia'})
    assert I('como eu exporto para a Domínio?') == ('ajuda', {'tema': 'exportar'})
    assert I('como importo o extrato?') == ('ajuda', {'tema': 'importar'})


def test_continuacao_usa_a_consulta_anterior():
    ant = P.interpretar('quanto pagamos de frete em agosto?', MESES, CONTAS)
    f, a = I('e em julho?', ant)
    assert f == 'lancamentos' and a['tema'] == 'frete e transporte' and a['mes'] == '2026-07' and a['sentido'] == 'saida'
    f, a = I('e de entrada?', ant)
    assert a['sentido'] == 'entrada' and a['tema'] == 'frete e transporte'
    f, a = I('só no itaú', ant)
    assert a['conta_bancaria'] == 'itau'
    f, a = I('e juros?', ant)
    assert a['tema'] == 'juros e encargos'
    # plano anterior adulterado não executa nada fora da lista
    assert P._plano_anterior(json.dumps([{'ferramenta': 'os.system', 'args': {}}])) is None
    assert P._plano_anterior('{nao json') is None


def test_resposta_completa_pela_rota(client):
    t, h = client
    j = t.get('/api/v19/company/a/agentes/perguntar', params={'q': 'o que falta conciliar?'}).json()
    assert j['consultas'][0]['ferramenta'] == 'pendencias' and 'julho/2026' in j['resposta'] and j['sugestoes']
    j2 = t.get('/api/v19/company/a/agentes/perguntar', params={'q': 'e no banco?', 'plano_anterior': json.dumps(j['consultas'])}).json()
    assert j2['resposta']
    j = t.get('/api/v19/company/a/agentes/perguntar', params={'q': 'como ligo a IA?'}).json()
    assert 'Agentes' in j['resposta'] and not j['ia']
