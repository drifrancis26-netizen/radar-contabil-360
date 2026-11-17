"""v3.0.155: o Razão por centro de custo importado pela Controladoria também vira o Razão do período (antes só alimentava o
filtro de centro de custo, e o mês novo não aparecia na Controladoria). Dados fictícios."""
from test_radar_v2 import client  # noqa: F401
from test_razao_cc_v3141 import _razao_cc, _cadastro


def _envia(t, h, nome, raw):
    return t.post('/api/v13/company/a/dre-cc/importar', files={'file': (nome, raw, 'application/pdf')}, headers=h)


def test_razao_importado_na_controladoria_tambem_guarda_o_razao(client):
    t, h = client
    assert _envia(t, h, 'centros.pdf', _cadastro()).json()['tipo'] == 'cadastro'
    r = _envia(t, h, 'Razao_CC.pdf', _razao_cc())
    assert r.status_code == 200, r.text
    r = r.json()
    assert r['tipo'] == 'razao' and r['razao_contas'] == 4          # banco, arquitetura, obra (dois centros = uma conta) e medicamentos
    arqs = t.get('/api/v14/company/a/razao-arquivos').json()['arquivos']
    assert [a['nome'] for a in arqs] == ['Razao_CC.pdf'] and arqs[0]['contas'] == 4
    base = t.get('/api/v22/company/a/controladoria/dominio').json()
    assert base['meses'] == ['2026-09']
    obra = [x for x in base['razao']['lanc'] if x[1] == '1099']
    assert sorted(x[3] for x in obra) == [50000, 100000]             # os dois centros da conta, em centavos


def test_razao_recusado_por_falta_de_cadastro_nao_guarda_nada(client):
    t, h = client
    r = _envia(t, h, 'Razao_CC.pdf', _razao_cc())
    assert r.status_code == 422 and 'Nada foi gravado' in r.text
    assert t.get('/api/v14/company/a/razao-arquivos').json()['arquivos'] == []
