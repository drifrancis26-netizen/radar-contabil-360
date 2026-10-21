"""Perfil público da empresa (CNAE) para o painel: a consulta é simulada, sem internet."""
import urllib.error

import perfil_v15 as P
from test_radar_v2 import client  # noqa: F401

RESPOSTA = {
    'razao_social': 'EMPRESA TESTE LTDA', 'nome_fantasia': 'TESTE', 'cnae_fiscal': 4632001,
    'cnae_fiscal_descricao': 'Comércio atacadista de cereais e leguminosas beneficiados',
    'cnaes_secundarios': [{'codigo': 115600, 'descricao': 'Cultivo de soja'},
                          {'codigo': 4930202, 'descricao': 'Transporte rodoviário de carga, exceto produtos perigosos e mudanças, intermunicipal, interestadual e internacional'},
                          {'codigo': 0, 'descricao': ''}],
    'data_inicio_atividade': '1997-03-12', 'municipio': 'LUIS EDUARDO MAGALHAES', 'uf': 'BA',
    'porte': 'DEMAIS', 'descricao_situacao_cadastral': 'ATIVA', 'opcao_pelo_simples': False,
}


def test_resumo_formata_cnae_e_descarta_secundaria_vazia():
    r = P.resumir(RESPOSTA)
    assert r['cnae'] == '4632-0/01' and r['atividade'].startswith('Comércio atacadista')
    assert [s['codigo'] for s in r['secundarias']] == ['0115-6/00', '4930-2/02']
    assert r['municipio'] == 'LUIS EDUARDO MAGALHAES' and r['inicio_atividade'] == '1997-03-12'


def test_rota_consulta_uma_vez_e_guarda(client, monkeypatch):
    t, h = client
    assert t.get('/api/v15/company/a/perfil').json()['perfil'] is None
    chamadas = []
    monkeypatch.setattr(P, 'consultar', lambda cnpj: chamadas.append(cnpj) or RESPOSTA)
    assert t.post('/api/v15/company/a/perfil').status_code == 403          # sem CSRF
    r = t.post('/api/v15/company/a/perfil', headers=h)
    assert r.status_code == 200 and chamadas == ['11222333000181']
    g = t.get('/api/v15/company/a/perfil').json()
    assert g['perfil']['cnae'] == '4632-0/01' and g['consultado_em']
    assert len(chamadas) == 1                                                # leitura não consulta de novo


def test_sem_internet_nao_quebra(client, monkeypatch):
    t, h = client

    def falha(cnpj):
        raise urllib.error.URLError('offline')
    monkeypatch.setattr(P, 'consultar', falha)
    r = t.post('/api/v15/company/a/perfil', headers=h)
    assert r.status_code == 503 and 'internet' in r.json()['detail']
    assert t.get('/api/v15/company/a/perfil').json()['perfil'] is None
    assert t.get('/api/v15/company/zz/perfil').status_code == 404
