"""v3.0.139 — busca de conta: sem nada com o texto inteiro, mostra as parecidas pelas palavras que distinguem o
nome (sem LTDA, COMERCIO, SISPAG…) e diz quando não há nenhuma, para a tela oferecer criar conta nova."""
import hub_setup as H
from test_v109_motor import client  # noqa: F401

PLANO = [('1346', '2.1.1.01.346', 'CIVIL PRE-FABRICADOS LTDA', 1), ('1500', '2.1.1.01.500', 'PRATICA KLIMAQUIP IND COM LTDA', 1),
         ('1600', '2.1.1.01.600', 'COBREMACK CONDUTORES', 1), ('20', '1.1.1', 'BANCO ITAU', 1)]


def test_parecidas_pelas_palavras_que_distinguem():
    r = H.parecidas('PRATICA KLIMAQUIP INDUSTRIA E COMERCIO S', PLANO)
    assert [c['code'] for c in r] == ['1500'] and r[0]['parecida'] and set(r[0]['casou']) == {'PRATICA', 'KLIMAQUIP'}
    assert [c['code'] for c in H.parecidas('civil pré fabricados', PLANO)] == ['1346']      # sem acento, minúsculas


def test_palavras_genericas_nao_casam():
    assert H.parecidas('SISPAG DIVERSOS PAG TIT BANCO', PLANO) == []
    assert H.parecidas('MOHAWK REVESTIMENTOS LTDA', PLANO) == []


def test_rota_diz_o_modo(client):
    t, h = client
    assert t.get('/api/v3/company/a/plan/search?q=FORNECEDORES').json()['modo'] == 'texto'
    r = t.get('/api/v3/company/a/plan/search?q=TARIFAS E DESPESAS BANCARIAS').json()
    assert r['modo'] == 'parecidas' and r['accounts'][0]['code'] == '880'
    assert t.get('/api/v3/company/a/plan/search?q=MOHAWK REVESTIMENTOS').json() == {'accounts': [], 'count': 0, 'modo': 'nenhuma'}
    assert t.get('/api/v3/company/a/plan/search?q=99999').json()['modo'] == 'texto'      # código: sem busca por parecidas
