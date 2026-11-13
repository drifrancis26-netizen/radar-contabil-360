"""v3.0.1: o administrador escolhe as ferramentas que cada pessoa da equipe vê; vale no servidor."""
from test_acesso_empresas_v301 import srv, entrar, B  # noqa: F401
import ferramentas_v301 as FE


def _uid(adm, email):
    return next(u['id'] for u in adm.get('/api/v21/usuarios').json()['usuarios'] if u['email'] == email)


def test_caminhos_das_ferramentas():
    assert FE.ferramenta_do_caminho('/razao') == 'razao'
    assert FE.ferramenta_do_caminho('/api/v14/company/x/razao/504') == 'razao'
    assert FE.ferramenta_do_caminho('/api/v19/company/x/agentes/perguntar') == 'vero'
    assert FE.ferramenta_do_caminho('/api/v19/company/x/agentes/classificar') == ''   # usado dentro da Conciliação
    assert FE.ferramenta_do_caminho('/empresa') == '' and FE.ferramenta_do_caminho('/api/v4/companies') == ''


def test_admin_desliga_razao_e_vero_para_um_membro(srv):
    adm, ha = entrar(srv, 'ana@dmf.com.br')
    bia, hb = entrar(srv, 'bia@dmf.com.br')
    assert bia.post('/api/v3/company', json={'company_id': B, 'cnpj': B[-14:], 'name': 'EMPRESA B LTDA'}, headers=hb).status_code == 200
    uid = _uid(adm, 'bia@dmf.com.br')
    lista = adm.get(f'/api/v21/usuarios/{uid}/ferramentas').json()['ferramentas']
    # v3.0.20: tudo liberado, menos o Controle de documentos (carteira do escritório), que vem desligado para membro
    # v3.0.106: a Carteira da equipe também vem desligada para membro
    assert all(f['liberada'] for f in lista if f['chave'] not in ('controle', 'carteira')) and {f['chave'] for f in lista} >= {'conciliar', 'razao', 'vero', 'controle'}
    assert next(f for f in lista if f['chave'] == 'controle')['liberada'] is False
    assert bia.get('/api/v21/minhas-ferramentas').json() == {'bloqueadas': ['carteira', 'controle']}
    # membro não mexe nas próprias ferramentas
    assert bia.post(f'/api/v21/usuarios/{uid}/ferramentas', json={'liberadas': FE.CHAVES}, headers=hb).status_code == 403
    todas = [k for k in FE.CHAVES if k not in ('razao', 'vero')]
    r = adm.post(f'/api/v21/usuarios/{uid}/ferramentas', json={'liberadas': todas}, headers=ha)
    assert r.status_code == 200 and r.json()['desligadas'] == ['razao', 'vero']
    assert bia.get('/api/v21/minhas-ferramentas').json() == {'bloqueadas': ['razao', 'vero']}
    assert bia.get(f'/razao?c={B}', follow_redirects=False).headers['location'] == '/?bloqueada=razao'
    assert bia.get(f'/api/v14/company/{B}/razao').status_code == 403
    assert bia.get(f'/api/v19/company/{B}/agentes/perguntar?q=oi').status_code == 403
    assert bia.get(f'/conciliar?c={B}', follow_redirects=False).status_code == 200      # o resto continua
    # administrador sempre vê tudo
    assert adm.get(f'/api/v14/company/{B}/razao').status_code == 200
    assert adm.get('/api/v21/minhas-ferramentas').json() == {'bloqueadas': []}
    # religar
    assert adm.post(f'/api/v21/usuarios/{uid}/ferramentas', json={'liberadas': FE.CHAVES}, headers=ha).json()['desligadas'] == []
    assert bia.get(f'/api/v14/company/{B}/razao').status_code == 200
    assert adm.post(f'/api/v21/usuarios/{uid}/ferramentas', json={'liberadas': ['xyz']}, headers=ha).status_code == 422
