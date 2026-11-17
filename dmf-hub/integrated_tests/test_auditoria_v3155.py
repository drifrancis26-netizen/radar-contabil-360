"""v3.0.155 — correções da auditoria: pedidos inválidos viram 4xx com mensagem clara (nunca 500), CSRF nas importações de
normas no modo local e confirmação no servidor para excluir todo o Razão. Sondagem completa das rotas em /tmp/aud (fora do Git)."""
import pytest
from fastapi.testclient import TestClient

CID = 'empresa_auditoria'


@pytest.fixture
def cli(tmp_path, monkeypatch):
    import hub_api, hub_setup, server
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data')
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    (tmp_path / 'data').mkdir()
    server._SESSIONS.clear()
    c = TestClient(server.app, base_url='http://127.0.0.1', raise_server_exceptions=False)
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    r = c.post('/api/v4/company/upsert', json={'company_id': CID, 'cnpj': '11.222.333/0001-81', 'name': 'EMPRESA AUDITORIA LTDA',
                                               'tax_regime': 'Lucro Real'}, headers=h)
    assert r.status_code == 200
    yield c, h
    server._SESSIONS.clear()


@pytest.mark.parametrize('rota', [f'/api/v22/company/{CID}/notas-xml/ajuste', f'/api/v22/company/{CID}/notas-mv/regra',
                                  '/api/v31/carteira/config', f'/api/v22/company/{CID}/controladoria/visoes'])
def test_corpo_json_que_nao_e_objeto_vira_422(cli, rota):
    c, h = cli
    r = c.post(rota, json=[], headers=h)
    assert r.status_code == 422 and 'objeto JSON' in r.json()['detail']
    assert c.post(rota, content=b'{quebrado', headers={**h, 'content-type': 'application/json'}).status_code == 400


@pytest.mark.parametrize('rota,nome,dados', [
    (f'/api/v22/company/{CID}/notas-mv/ler', 'relatorio.pdf', b'%PDF-1.4 corrompido'),
    (f'/api/v339/company/{CID}/diario-titulos', 'diario.pdf', b'%PDF-1.4 corrompido'),
    (f'/api/v22/company/{CID}/notas-mv/ler', 'pacote.zip', b'PK\x03\x04 quebrado'),
    (f'/api/v5/company/{CID}/audit', 'balancete.pdf', b'%PDF-1.4 corrompido')])
def test_arquivo_danificado_vira_422_com_mensagem(cli, rota, nome, dados):
    c, h = cli
    r = c.post(rota, files={'file': (nome, dados)}, headers=h)
    assert r.status_code == 422, r.text
    assert 'danificado' in r.json()['detail'] or 'corrompido' in r.json()['detail']


def test_normas_importar_exige_csrf_no_modo_local(cli):
    c, h = cli
    r = c.post('/api/v3150/normas/importar', files={'file': ('lc.txt', b'Art. 1o Teste.')}, data={'chave': 'x', 'titulo': 'X'})
    assert r.status_code == 403
    r = c.post('/api/v3150/normas/importar-url', json={'url': 'https://www.planalto.gov.br/x.htm', 'titulo': 't'})
    assert r.status_code == 403


def test_excluir_todo_razao_exige_confirmacao_no_servidor(cli):
    c, h = cli
    r = c.delete(f'/api/v14/company/{CID}/razao-arquivos', headers=h)
    assert r.status_code == 422 and 'Confirme' in r.json()['detail']
    r = c.delete(f'/api/v14/company/{CID}/razao-arquivos?confirmar=tudo', headers=h)
    assert r.status_code == 200 and r.json()['contas'] == 0


def test_layout_testar_sem_arquivo(cli):
    c, h = cli
    r = c.post(f'/api/v19/company/{CID}/agentes/layout/testar', data={'receita': '{}'}, headers=h)
    assert r.status_code == 422


def test_auditor_conceder_no_modo_local_sem_tabela_de_usuarios(cli):
    c, h = cli
    r = c.post('/api/auditor/acessos/inexistente', json={'conceder': True}, headers=h)
    assert r.status_code == 404


@pytest.mark.parametrize('rota', [f'/api/v22/company/{CID}/notas-xml/dominio.txt?inicio=2026-10-01&fim=2026-10-31',
                                  f'/api/v22/company/{CID}/contas-novas/dominio.txt',
                                  f'/api/v22/company/{CID}/notas-mv/{"a" * 64}/dominio.xlsx?inicio=2026-10-01&fim=2026-10-31',
                                  f'/api/v11/company/{CID}/motor/export', f'/api/v11/company/{CID}/motor/export-consolidado'])
def test_arquivo_que_marca_exportado_exige_csrf(cli, rota):
    """v3.0.158: gerar o arquivo da Domínio marca o que foi exportado; sem o token da tela, nada é marcado."""
    c, h = cli
    assert c.get(rota).status_code == 403
    assert c.get(rota, headers=h).status_code != 403
