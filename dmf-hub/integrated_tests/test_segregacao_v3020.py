"""v3.0.20: segregação por empresa no modo com login — o que não é explicitamente liberado ao membro é negado.

Reproduz os vazamentos encontrados na v3.0.1 (v300):
- Controle de documentos (carteira inteira do escritório) aberto a qualquer membro, inclusive sem empresa liberada;
- biblioteca de arquivos /api/v2/library/<empresa> fora da checagem de empresa;
- configurações do escritório (dados/logo, IA, calendário, pessoas, layouts) alteráveis por membro.
"""
from fastapi.testclient import TestClient

from test_acesso_empresas_v301 import srv, entrar, A, B  # noqa: F401
import acesso_v301 as AC

COMP = '2026-09'


def _uid(adm, email):
    return next(u['id'] for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['email'] == email)


def _cenario(srv):
    adm, ha = entrar(srv, 'ana@dmf.com.br')
    assert adm.post('/api/v3/company', json={'company_id': A, 'cnpj': A[-14:], 'name': 'EMPRESA A LTDA'}, headers=ha).status_code == 200
    r = adm.post('/api/v20/controle/empresa', json={'nome': 'EMPRESA A LTDA', 'documento': A[-14:], 'responsavel': 'Ana'}, headers=ha)
    assert r.status_code == 200, r.text
    assert adm.get(f'/api/v20/controle?comp={COMP}').json()['total_carteira'] == 1
    bia, hb = entrar(srv, 'bia@dmf.com.br')
    return adm, ha, bia, hb


def test_membro_sem_empresa_nao_ve_a_carteira_do_escritorio(srv):
    adm, ha, bia, hb = _cenario(srv)
    for url in (f'/api/v20/controle?comp={COMP}', f'/api/v20/controle/painel?comp={COMP}', '/api/v20/controle/ano?ano=2026',
                '/api/v20/controle/equipes', '/api/v20/controle/modelo'):
        r = bia.get(url)
        assert r.status_code == 403, (url, r.status_code)
        assert 'EMPRESA A' not in r.text
    assert bia.post('/api/v20/controle/empresa', json={'nome': 'INTRUSA LTDA', 'documento': B[-14:]}, headers=hb).status_code == 403
    assert bia.post('/api/v20/controle/pessoa', json={'nome': 'Fulano'}, headers=hb).status_code == 403
    assert bia.get('/controle', follow_redirects=False).headers['location'] == '/?bloqueada=controle'
    # a ferramenta aparece desligada para o membro
    assert 'controle' in bia.get('/api/v21/minhas-ferramentas').json()['bloqueadas']


def test_administrador_libera_o_controle_de_documentos_explicitamente(srv):
    import ferramentas_v301 as FE
    adm, ha, bia, hb = _cenario(srv)
    uid = _uid(adm, 'bia@dmf.com.br')
    lista = {f['chave']: f['liberada'] for f in adm.get(f'/api/v21/usuarios/{uid}/ferramentas').json()['ferramentas']}
    assert lista['controle'] is False and lista['conciliar'] is True
    assert adm.post(f'/api/v21/usuarios/{uid}/ferramentas', json={'liberadas': FE.CHAVES}, headers=ha).status_code == 200
    r = bia.get(f'/api/v20/controle?comp={COMP}')
    assert r.status_code == 200 and r.json()['total_carteira'] == 1
    # configuração do controle continua do administrador
    assert bia.post('/api/v20/controle/config', json={}, headers=hb).status_code == 403
    # desligar de novo vale na hora
    assert adm.post(f'/api/v21/usuarios/{uid}/ferramentas', json={'liberadas': [k for k in FE.CHAVES if k != 'controle']},
                    headers=ha).status_code == 200
    assert bia.get(f'/api/v20/controle?comp={COMP}').status_code == 403


def test_biblioteca_de_arquivos_respeita_a_empresa(srv):
    adm, ha, bia, hb = _cenario(srv)
    assert adm.get(f'/api/v2/library/{A}').status_code == 200
    assert bia.get(f'/api/v2/library/{A}').status_code == 404
    assert bia.post('/api/v3/company', json={'company_id': B, 'cnpj': B[-14:], 'name': 'EMPRESA B LTDA'}, headers=hb).status_code == 200
    assert bia.get(f'/api/v2/library/{B}').status_code == 200


def test_configuracoes_do_escritorio_sao_do_administrador(srv):
    adm, ha, bia, hb = _cenario(srv)
    negadas = [
        ('post', '/api/v20/escritorio', {'nome': 'Outro escritório'}),
        ('post', '/api/v20/escritorio/logo/remover', {}),
        ('post', '/api/v19/ia/config', {'provedor': 'anthropic'}),
        ('post', '/api/v19/ia/teste', {}),
        ('get', '/api/v19/ia/chamadas', None),
        ('post', '/api/v20/calendario/proprias', {'nome': 'X', 'dia': 10}),
        ('post', '/api/v20/calendario/obrigacao/dctfweb', {'ativo': False}),
        ('delete', '/api/v19/agentes/layout/qualquer', None),
        ('get', '/api/v21/usuarios', None),
        ('get', '/api/v5/backup', None),
    ]
    for metodo, url, corpo in negadas:
        kw = {'headers': hb}
        if corpo is not None:
            kw['json'] = corpo
        r = getattr(bia, metodo)(url, **kw)
        assert r.status_code == 403, (metodo, url, r.status_code, r.text[:200])
    # o administrador continua podendo
    assert adm.post('/api/v20/escritorio', json={'nome': 'DMF Contabilidade'}, headers=ha).status_code == 200


def test_o_que_o_membro_continua_usando(srv):
    adm, ha, bia, hb = _cenario(srv)
    assert bia.post('/api/v3/company', json={'company_id': B, 'cnpj': B[-14:], 'name': 'EMPRESA B LTDA'}, headers=hb).status_code == 200
    for url in ('/api/auth/eu', '/api/bootstrap', '/api/v4/companies', '/api/v13/companies', '/api/v21/minhas-ferramentas',
                '/api/v20/escritorio', '/api/v19/layouts', '/api/v19/ia/config', '/api/v16/carteira', '/api/v20/calendario',
                '/api/v11/meu-usuario-dominio', '/api/v2/sieg/status', '/api/v20/ecd/lacunas', f'/api/v3/company/{B}'):
        r = bia.get(url)
        assert r.status_code == 200, (url, r.status_code, r.text[:200])
    assert {c['id'] for c in bia.get('/api/v4/companies').json()['companies']} == {B}


def test_rota_global_nova_e_negada_ao_membro_por_padrao():
    """Proteção para o futuro: rota global que ninguém classificou não abre para o membro."""
    assert AC.rota_global_do_membro('GET', '/api/v4/companies')
    assert AC.rota_global_do_membro('POST', '/api/v3/company')
    assert not AC.rota_global_do_membro('GET', '/api/v99/carteira-inteira')
    assert not AC.rota_global_do_membro('POST', '/api/v20/escritorio')
    assert AC.rota_global_do_membro('GET', '/api/v20/escritorio')
    assert AC._ids_do_caminho('/api/v2/library/empresa_x') == {'empresa_x'}
    assert AC._ids_do_caminho('/api/v3/company/empresa_y/plan') == {'empresa_y'}


def test_modo_local_continua_igual(tmp_path, monkeypatch):
    import hub_api, server
    monkeypatch.delenv('SALDOVERA_MODO', raising=False)
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data'); monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    (tmp_path / 'data').mkdir()
    t = TestClient(server.app, base_url='http://127.0.0.1:8501')
    h = {'x-dmf-csrf': t.get('/api/bootstrap').json()['csrf']}
    assert t.post('/api/v20/controle/empresa', json={'nome': 'EMPRESA A LTDA', 'documento': A[-14:]}, headers=h).status_code == 200
    assert t.get(f'/api/v20/controle?comp={COMP}').status_code == 200
    assert t.post('/api/v20/escritorio', json={'nome': 'DMF'}, headers=h).status_code == 200
