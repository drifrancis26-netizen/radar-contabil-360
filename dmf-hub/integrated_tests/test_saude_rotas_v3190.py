"""v3.0.190: Saldovera Saúde — rotas de glosas, sem retorno, caixa e relatório (token da tela, recusas com motivo, páginas).
Precisa do FastAPI; a regra está coberta em test_saude_v3190.py."""
import pytest

pytest.importorskip('fastapi')

import tiss_sintetico as T                      # noqa: E402
from test_sieg_v3164 import cli, CID            # noqa: E402,F401

B = f'/api/v3190/company/{CID}'
Q = '?inicio=2026-10-01&fim=2026-10-31'


def test_glosas_importar_exige_token_e_recusa_o_que_nao_fecha(cli):
    c, h, _ = cli
    raw = T.mensagem_analise(T.analise())
    assert c.post(B + '/glosas/importar', files={'file': ('a.xml', raw, 'text/xml')}).status_code == 403
    assert c.post(B + '/glosas/importar', files={'file': ('a.xml', raw, 'text/xml')}, headers=h).json()['novos'] == 1
    ruim = T.mensagem_analise(T.analise('X2', geral_liberado='1.00'))
    r = c.post(B + '/glosas/importar', files={'file': ('b.xml', ruim, 'text/xml')}, headers=h)
    assert r.status_code == 422 and 'não fecha' in r.json()['detail']
    p = c.get(B + '/glosas' + Q).json()
    assert p['totais']['glosa'] == '50.00' and p['motivos'][0]['codigo'] == '1705'
    assert c.delete(B + '/glosas/999991/A0001').status_code == 403
    assert c.delete(B + '/glosas/999991/A0001', headers=h).status_code == 200


def test_retorno_enviado_e_planilha(cli):
    c, h, _ = cli
    corpo = {'registro_ans': '999991', 'operadora': 'OPERADORA X', 'lote': 'L1', 'data_envio': '2026-09-01', 'valor': '1.000,00'}
    assert c.post(B + '/retorno/enviado', json=corpo).status_code == 403
    r = c.post(B + '/retorno/enviado', json=corpo, headers=h)
    assert r.status_code == 200
    assert c.post(B + '/retorno/enviado', json=corpo, headers=h).status_code == 422          # repetido
    assert c.post(B + '/retorno/planilha', json={'texto': '999991;L2;;31/02/2026;10'}, headers=h).status_code == 422
    p = c.get(B + '/retorno').json()
    assert p['totais']['sem_retorno'] == '1000.00' and p['enviados'][0]['situacao'] == 'sem_retorno'
    assert c.delete(B + f"/retorno/enviado/{r.json()['id']}", headers=h).status_code == 200


def test_caixa_e_relatorio_respondem_e_validam_premissas(cli):
    c, h, _ = cli
    assert c.get(B + '/caixa').status_code == 200
    assert c.get(B + '/caixa?saida=abc').status_code == 422 and c.get(B + '/caixa?prazo=0').status_code == 422
    assert c.get(B + '/caixa?saida=1000&outras=0&prazo=30').json()['premissas']['prazo_padrao'] == 30
    assert c.get(B + '/relatorio' + Q).status_code == 200 and c.get(B + '/relatorio').status_code == 422


def test_paginas_da_saude_abrem(cli):
    c, h, _ = cli
    for pag, ativo in (('/saude/glosas', 'saude-glosas'), ('/saude/retorno', 'saude-retorno'), ('/saude/caixa', 'saude-caixa'), ('/saude/relatorio', 'saude-relatorio')):
        r = c.get(pag)
        assert r.status_code == 200 and f'data-active="{ativo}"' in r.text and '/assets/saude_comum.js' in r.text


def test_pagina_nao_aceita_arquivo_pelo_endereco(cli):
    c, h, _ = cli
    r = c.get('/saude/glosas?a=server.py&arq=server.py')
    assert r.status_code == 200 and 'saude-glosas' in r.text and 'import ' not in r.text
