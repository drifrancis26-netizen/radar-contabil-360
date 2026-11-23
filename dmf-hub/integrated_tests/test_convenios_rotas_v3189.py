"""v3.0.189: Convênios — rotas (token da tela, original guardado, recusas com motivo, confirmação humana, exclusão).
Precisa do FastAPI; a regra em si está coberta em test_convenios_v3189.py e test_convenios_dados_v3189.py."""
import json

import pytest

pytest.importorskip('fastapi')

import tiss_sintetico as T                      # noqa: E402
from test_sieg_v3164 import cli, CID            # noqa: E402,F401

BASE = f'/api/v3189/company/{CID}/convenios'
Q = '?inicio=2026-10-01&fim=2026-10-31'


def _envia(c, h, raw, nome='demo.xml'):
    return c.post(BASE + '/importar', files={'file': (nome, raw, 'text/xml')}, headers=h)


def test_importar_exige_token_guarda_original_e_nao_duplica(cli):
    c, h, _ = cli
    raw = T.mensagem(T.demonstrativo('A1'))
    assert c.post(BASE + '/importar', files={'file': ('a.xml', raw, 'text/xml')}).status_code == 403
    r = _envia(c, h, raw)
    assert r.status_code == 200 and r.json()['novos'] == 1
    import hub_api
    assert (hub_api.STORE / 'convenios' / CID / (r.json()['sha256'] + '.xml')).read_bytes() == raw      # original sem alteração
    assert _envia(c, h, raw).json() == dict(r.json(), novos=0, repetidos=1)
    p = c.get(BASE + Q).json()
    assert p['totais']['demonstrativos'] == 1 and p['totais']['a_receber'] == '1380.00' and p['linhas'][0]['situacao'] == 'sem_extrato'


def test_recusas_com_motivo(cli):
    c, h, _ = cli
    assert _envia(c, h, T.mensagem(T.demonstrativo('A1', final='1.00'))).status_code == 422
    assert 'não fecha' in _envia(c, h, T.mensagem(T.demonstrativo('A1', final='1.00'))).json()['detail']
    assert _envia(c, h, b'nao e xml').status_code == 422
    assert _envia(c, h, T.mensagem(T.demonstrativo('A1'))).status_code == 200
    r = _envia(c, h, T.mensagem(T.demonstrativo('A1', protocolos=[('P9', 'L9', '10.00', '10.00', '10.00')])))
    assert r.status_code == 409 and 'valores diferentes' in r.json()['detail']
    assert c.get(BASE).status_code == 422 and c.get(BASE + '?inicio=2026-10-31&fim=2026-10-01').status_code == 422
    assert c.get(BASE + '?inicio=2026-01-01&fim=2027-06-01').status_code == 422
    assert c.get('/api/v3189/company/outra_empresa/convenios' + Q).json()['totais']['demonstrativos'] == 0


def test_decisao_humana_e_exclusao(cli):
    c, h, _ = cli
    _envia(c, h, T.mensagem(T.demonstrativo('A1')))
    corpo = {'registro_ans': '999991', 'numero': 'A1', 'situacao': 'cobrar', 'obs': 'ligar para a operadora'}
    assert c.post(BASE + '/decisao', json=corpo).status_code == 403
    assert c.post(BASE + '/decisao', json=corpo, headers=h).status_code == 200
    l = c.get(BASE + Q).json()['linhas'][0]
    assert l['situacao'] == 'cobrar' and l['confirmado'] is True and l['obs'] == 'ligar para a operadora'
    assert c.post(BASE + '/decisao', json=dict(corpo, situacao='pago'), headers=h).status_code == 422
    assert c.post(BASE + '/decisao', json=dict(corpo, numero='NAOEXISTE'), headers=h).status_code == 404
    assert c.post(BASE + '/decisao', content=b'[1]', headers=dict(h, **{'content-type': 'application/json'})).status_code == 422
    assert c.delete(BASE + '/999991/A1').status_code == 403
    assert c.delete(BASE + '/999991/A1', headers=h).status_code == 200
    assert c.delete(BASE + '/999991/A1', headers=h).status_code == 404
    assert c.get(BASE + Q).json()['totais']['demonstrativos'] == 0


def test_pagina_abre_e_resposta_e_json_puro(cli):
    c, h, _ = cli
    r = c.get('/convenios')
    assert r.status_code == 200 and 'data-active="convenios"' in r.text and '/assets/convenios.js' in r.text
    r = c.get('/saude')                                                        # entrada da esfera Saúde, separada da contabilidade
    assert r.status_code == 200 and 'data-active="saude"' in r.text and '/assets/saude.js' in r.text
    _envia(c, h, T.mensagem(T.demonstrativo('A1')))
    assert json.loads(c.get(BASE + Q).text)['periodo'] == {'inicio': '2026-10-01', 'fim': '2026-10-31'}


def test_menu_da_saude_nao_se_mistura_com_o_da_contabilidade():
    nav = open('assets/nav.js', encoding='utf-8').read()
    assert "TOOLS.splice(0, TOOLS.length, ...SAUDE)" in nav                    # nas telas da Saúde, só a Saúde
    base = nav[nav.index('const TOOLS = ['):nav.index('const SECAO')]
    assert 'convenios' not in base and 'saude' not in base                     # a lista da contabilidade não ganhou aba da Saúde


def test_interruptor_da_empresa_exige_token_e_valor_booleano(cli):
    c, h, _ = cli
    u = f'/api/v3189/company/{CID}/saude'
    assert c.get(u).json() == {'ativa': False}
    assert c.post(u, json={'ativa': True}).status_code == 403
    assert c.post(u, json={'ativa': 'sim'}, headers=h).status_code == 422
    assert c.post(u, json={'ativa': True}, headers=h).json() == {'ativa': True} and c.get(u).json() == {'ativa': True}
    assert c.post(u, json={'ativa': False}, headers=h).status_code == 200 and c.get(u).json() == {'ativa': False}
    assert "'/saude' : '/empresa'" in open('assets/empresas.js', encoding='utf-8').read()      # a lista de empresas respeita o interruptor
