"""v3.0.63: o bootstrap reaproveita a sessão local válida. Antes, cada script da tela (e cada aba) criava uma sessão nova,
trocava o cookie e o token CSRF guardado pelos outros scripts deixava de valer: "Validação da sessão rejeitada" ao salvar."""
from fastapi.testclient import TestClient

from server import app

BASE = 'http://127.0.0.1:8501'
ROTA = '/api/v22/company/sessao_v363/notas-xml/data'          # rota que grava (exige o token CSRF)


def test_varios_bootstraps_na_mesma_tela_mantem_o_token():
    with TestClient(app, base_url=BASE) as t:
        tokens = [t.get('/api/bootstrap').json()['csrf'] for _ in range(3)]       # SPED, MV/XML e Contas novas
        assert len(set(tokens)) == 1
        r = t.post(ROTA, headers={'x-dmf-csrf': tokens[0]}, json={'data': 'emissao'})
        assert r.status_code == 200, r.text                                        # o token do 1º script continua valendo


def test_token_errado_continua_recusado_e_outro_navegador_tem_outra_sessao():
    with TestClient(app, base_url=BASE) as a, TestClient(app, base_url=BASE) as b:
        ta, tb = a.get('/api/bootstrap').json()['csrf'], b.get('/api/bootstrap').json()['csrf']
        assert ta != tb
        r = a.post(ROTA, headers={'x-dmf-csrf': tb}, json={'data': 'emissao'})
        assert r.status_code == 403 and 'Validação da sessão' in r.json()['detail']
