"""v1.9.6 — agentes. A IA é substituída por um transporte falso (sem rede); dados sintéticos da fixture do motor."""
import json

import pytest

import ia_nucleo as IA
import agentes_v196 as AG
from test_v109_motor import client as _client, Q  # noqa: F401


@pytest.fixture
def client(_client, tmp_path, monkeypatch):
    monkeypatch.setattr(IA, 'PASTA', tmp_path / 'ia')
    monkeypatch.delenv('DMF_IA_CHAVE', raising=False)
    monkeypatch.setattr(IA, '_transporte', None)
    return _client


def _ligar(t, h, mascarar=True):
    assert t.post('/api/v19/ia/config', headers=h, json={'provedor': 'anthropic', 'chave': 'sk-ant-teste-0123456789abcdef'}).status_code == 200
    assert t.post('/api/v19/company/a/ia', headers=h, json={'ativo': True, 'mascarar': mascarar}).status_code == 200


def test_ia_desligada_por_padrao_e_chave_nunca_volta(client):
    t, h = client
    c = t.get('/api/v19/ia/config').json()
    assert c['provedor'] == 'desligado' and not c['pronta']
    c = t.post('/api/v19/ia/config', headers=h, json={'provedor': 'anthropic', 'chave': 'sk-ant-teste-0123456789abcdef'}).json()
    assert c['pronta'] and c['chave_final'] == '…cdef' and 'sk-ant' not in json.dumps(c)
    # empresa ainda não autorizou: classificador recusa
    r = t.post('/api/v19/company/a/agentes/classificar', headers=h, json={'bank_upload_id': 'up', 'finance_source_id': 'fn'})
    assert r.status_code == 409 and 'autorizada' in r.json()['detail']


def test_classificador_sugere_so_contas_do_plano_e_nao_aprova(client, monkeypatch):
    t, h = client
    _ligar(t, h)
    enviados = []

    def falso(sistema, usuario, cfg):
        enviados.append(usuario)
        grupos = [l for l in usuario.split('Grupos a classificar:\n')[1].splitlines() if l.strip()]
        out = []
        for l in grupos:
            i = int(l.split('.')[0])
            out.append({'id': i, 'conta': '880' if 'TARIFA' in l.upper() else 'XYZ', 'confianca': 'alta', 'motivo': 'tarifa bancária'})
        return json.dumps({'grupos': out}), {'entrada': 100, 'saida': 20}
    monkeypatch.setattr(IA, '_transporte', falso)
    r = t.post('/api/v19/company/a/agentes/classificar', headers=h, json={'bank_upload_id': 'up', 'finance_source_id': 'fn'}).json()
    assert r['sugeridos'] == 1                                   # "XYZ" não existe no plano: descartado
    assert 'Plano de contas' in enviados[0] and '880 |' in enviados[0]
    j = t.get('/api/v11/company/a/motor/lancamentos?' + Q).json()
    tar = next(x for x in j['items'] if 'Tarifa' in x['description'])
    assert tar['layer'] == 'IA' and tar['contra'] == '880' and tar['decision']['status'] == 'PENDENTE'
    assert tar['lines'][0]['debit'] == '880' and tar['lines'][0]['credit'] == '9'
    chamadas = t.get('/api/v19/company/a/ia').json()['chamadas']
    assert chamadas[0]['ferramenta'] == 'classificar' and chamadas[0]['ok'] == 1


def test_mascaramento_esconde_cnpj_cpf_e_conta():
    t = IA.mascarar('PIX 11.222.333/0001-81 e 123.456.789-09 C/C 99786-9 ok')
    assert '11.222' not in t and '123.456' not in t and '99786' not in t and t.count('[documento]') == 2


def test_json_da_resposta_tolera_texto_em_volta():
    assert IA.json_da_resposta('Claro! ```json\n{"a": [1, 2]}\n``` pronto') == {'a': [1, 2]}
    with pytest.raises(IA.IAIndisponivel):
        IA.json_da_resposta('sem json')


def test_revisor_aponta_entrada_contra_despesa_e_pagamento_em_clientes():
    plan = {'880': {'class_code': '4.2.2.08.009', 'description': 'DESPESAS BANCARIAS'}, '504': {'class_code': '1.1.2.01.001', 'description': 'CLIENTES'}}
    base = {'history': 'X', 'decision': {'status': 'APROVADO'}}
    itens = [{**base, 'bank_row': 0, 'date': '2026-07-01', 'amount': '50', 'lines': [{'debit': '9', 'credit': '880'}]},
             {**base, 'bank_row': 1, 'date': '2026-07-02', 'amount': '-70', 'lines': [{'debit': '504', 'credit': '9'}]}]
    a = AG.revisar_itens(itens, plan, {'client_account': '504'}, '9')
    assert {x['tipo'] for x in a} == {'natureza', 'papel'}


def test_duplicidade_so_quando_nao_conferido_pelo_banco():
    plan = {'880': {'class_code': '4.2', 'description': 'D'}}
    s = lambda r: {'bank_row': r, 'date': '2026-07-01', 'amount': '-150', 'history': 'H', 'decision': {'status': 'APROVADO'}, 'lines': [{'debit': '880', 'credit': '9'}]}
    assert not [x for x in AG.revisar_itens([s(0), s(1)], plan, {}, '9', True) if x['tipo'] == 'duplicidade']
    assert [x for x in AG.revisar_itens([s(0), s(1)], plan, {}, '9', False) if x['tipo'] == 'duplicidade']


def test_hipoteses_de_diferenca():
    faltam = [{'data': '2026-08-07', 'valor': '1250.00', 'descricao': 'PIX'},       # data trocada
              {'data': '2026-08-10', 'valor': '-300.00', 'descricao': 'TED'},       # sinal invertido
              {'data': '2026-08-12', 'valor': '-1520.00', 'descricao': 'BOLETO'},   # algarismos trocados
              {'data': '2026-08-15', 'valor': '-40.00', 'descricao': 'A'}, {'data': '2026-08-15', 'valor': '-60.00', 'descricao': 'B'},
              {'data': '2026-08-20', 'valor': '0.05', 'descricao': 'RENTAB.INVEST'}]
    sobram = [{'data': '2026-08-05', 'valor': '1250.00', 'descricao': 'VENDA'}, {'data': '2026-08-10', 'valor': '300.00', 'descricao': 'X'},
              {'data': '2026-08-12', 'valor': '-1250.00', 'descricao': 'Y'}, {'data': '2026-08-15', 'valor': '-100.00', 'descricao': 'LOTE'}]
    tipos = [h['tipo'] for h in AG.hipoteses_diferenca(faltam, sobram)]
    assert tipos[:4] == ['data', 'sinal', 'digitacao', 'soma'] and 'banco' in tipos


def test_leitura_automatica_aponta_ir_baixo_e_lucro_real():
    resumo = {'indicadores': [{'indicador': 'Liquidez corrente', 'inicio': '1.5', 'atual': '0.8'}],
              'dre_acumulada': {'receita_bruta': '100000000', 'deducoes': '9000000', 'ir_csll': '1000', 'resultado_antes': '5000000'},
              'estrutura_inicio': {}, 'estrutura_atual': {}, 'dre_mensal': {}, 'alertas_por_tipo': {}}
    titulos = [p['titulo'] for p in AG.leitura_automatica(resumo)]
    assert 'IRPJ/CSLL muito abaixo do esperado para o lucro' in titulos
    assert 'Receita acima do limite do Lucro Presumido' in titulos and 'Liquidez corrente abaixo de 1' in titulos


def test_mensagem_ao_cliente_funciona_sem_ia(client):
    t, h = client
    r = t.post('/api/v19/company/a/agentes/mensagem-cliente', headers=h, json={'bank_upload_id': 'up', 'finance_source_id': 'fn', 'canal': 'email'}).json()
    assert r['ia'] is False and 'Pix Enviado DESCONHECIDO' in r['texto'] and r['pendentes'] == 2


def test_analista_sem_balancete_explica(client):
    t, h = client
    r = t.get('/api/v19/company/a/agentes/analista').json()
    assert r['leitura'] == [] and 'Balancete' in r['mensagem']


def test_analista_gera_e_guarda_parecer(client, monkeypatch):
    import radar_v2
    t, h = client
    _ligar(t, h)
    radar = {'company': {'name': 'EMPRESA TESTE LTDA'}, 'check': {'status': 'OK'},
             'balancete': {'start': '01/01/2026', 'end': '30/09/2026', 'structure': {'prev': {}, 'curr': {}},
                           'dre_ytd': {'receita_bruta': '100000000', 'deducoes': '9000000', 'ir_csll': '1000', 'resultado_antes': '5000000'},
                           'indicators': [{'label': 'Liquidez corrente', 'start': '1.5', 'value': '0.8', 'better': 'maior', 'formula': 'AC/PC'}], 'alerts': []},
             'comparativo': {'periods': ['2026-08', '2026-09'], 'dre': [], 'lines': []}}
    monkeypatch.setattr(radar_v2, 'radar', lambda cid, req: radar)
    visto = {}

    def falso(sistema, usuario, cfg):
        visto['u'] = usuario
        return '```json\n' + json.dumps({'resumo': 'Empresa lucrativa, caixa apertado.', 'situacao': 'atencao',
                                          'pontos': [{'titulo': 'IR baixo', 'tipo': 'tributario', 'gravidade': 'alta', 'texto': '0,02%'}],
                                          'perguntas_ao_cliente': ['Qual o regime?'], 'proximos_passos': ['Conferir provisão']}) + '\n```', {}
    monkeypatch.setattr(IA, '_transporte', falso)
    r = t.post('/api/v19/company/a/agentes/analista', headers=h, json={}).json()
    assert r['parecer']['conteudo']['situacao'] == 'atencao' and 'IRPJ/CSLL muito abaixo' in visto['u']
    g = t.get('/api/v19/company/a/agentes/analista').json()
    assert g['parecer']['conteudo']['resumo'].startswith('Empresa lucrativa') and g['parecer']['desatualizado'] is False
