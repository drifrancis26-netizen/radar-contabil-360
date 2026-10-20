"""Transporte SIEG (Camada 2) — comportamento sem rede.

Valida o que dá para garantir sem chamar a API real: a integração fica
desativada sem credenciais, o status nunca revela valores, a validação de
entrada funciona, e a extração de XMLs do ZIP/Base64 da resposta é correta.

Não há teste de rede aqui (exigiria credenciais reais, que nunca são
versionadas). O download real é exercitado manualmente quando o operador
configura o ambiente.
"""
import base64
import io
import os
import zipfile

import pytest

import sieg_client as C


@pytest.fixture(autouse=True)
def _sem_credenciais():
    salvos = {k: os.environ.pop(k, None) for k in
              ('DMF_SIEG_API_KEY', 'DMF_SIEG_JWT', 'DMF_SIEG_OAUTH_TOKEN')}
    yield
    for k, v in salvos.items():
        if v is not None:
            os.environ[k] = v


def test_status_nao_vaza_valores():
    st = C.credentials_status()
    # todos os campos são booleanos — nunca a chave/token em si
    assert set(st) == {'api_key', 'jwt', 'oauth_token', 'ready'}
    assert all(isinstance(v, bool) for v in st.values())
    assert st['ready'] is False


def test_baixar_sem_credenciais_recusa():
    with pytest.raises(C.SiegNotConfigured):
        C.baixar_xmls('12345678000190', '2026-07-01', '2026-07-31')


def test_cnpj_invalido_recusa():
    os.environ['DMF_SIEG_API_KEY'] = 'x'
    os.environ['DMF_SIEG_JWT'] = 'y'
    os.environ['DMF_SIEG_OAUTH_TOKEN'] = 'z'
    with pytest.raises(C.SiegError):
        C.baixar_xmls('123', '2026-07-01', '2026-07-31')


def test_tipo_invalido_recusa():
    os.environ['DMF_SIEG_API_KEY'] = 'x'
    os.environ['DMF_SIEG_JWT'] = 'y'
    os.environ['DMF_SIEG_OAUTH_TOKEN'] = 'z'
    with pytest.raises(C.SiegError):
        C.baixar_xmls('12345678000190', '2026-07-01', '2026-07-31', tipo='boleto')


def test_extrai_xmls_de_zip_base64():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('n1.xml', '<NFe>um</NFe>')
        z.writestr('n2.xml', '<NFe>dois</NFe>')
        z.writestr('leia.txt', 'ignorar')
    b64 = base64.b64encode(buf.getvalue()).decode()
    xmls = C._xmls_from_response({'zip': b64})
    assert xmls == ['<NFe>um</NFe>', '<NFe>dois</NFe>']  # .txt ignorado


def test_extrai_de_lista_base64_e_xml_direto():
    b1 = base64.b64encode('<NFSe>servico</NFSe>'.encode()).decode()
    assert C._xmls_from_response({'xmls': [b1]}) == ['<NFSe>servico</NFSe>']
    assert C._xmls_from_response(['<NFe>direto</NFe>']) == ['<NFe>direto</NFe>']
