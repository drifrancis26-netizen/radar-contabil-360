"""v2.0.0 — sócios do QSA e a sugestão "Sócio" na Conciliação (só sugere; nada é aprovado sozinho)."""
import json

import perfil_v15 as P
import socios_v200 as S
from test_v109_motor import client, Q  # noqa: F401

RESPOSTA = {
    'razao_social': 'EMPRESA TESTE LTDA', 'cnae_fiscal': 4632001, 'cnae_fiscal_descricao': 'Comércio atacadista',
    'qsa': [
        {'nome_socio': 'JOÃO CARLOS DE PEREIRA', 'cnpj_cpf_do_socio': '***456789**', 'qualificacao_socio': 'Sócio-Administrador',
         'identificador_de_socio': 2, 'data_entrada_sociedade': '2010-05-01'},
        {'nome_socio': 'HOLDING PEREIRA PARTICIPACOES LTDA', 'cnpj_cpf_do_socio': '44555666000177', 'qualificacao_socio': 'Sócio',
         'identificador_de_socio': 1},
        {'nome_socio': '', 'cnpj_cpf_do_socio': '***000000**'},
    ],
}
SOC = [{'id': 'j', 'nome': 'JOÃO CARLOS DE PEREIRA', 'documento': '***456789**'},
       {'id': 'h', 'nome': 'HOLDING PEREIRA PARTICIPACOES LTDA', 'documento': '44555666000177'},
       {'id': 'm', 'nome': 'MARIA SOUZA', 'documento': ''}]


def _r(desc):
    r = S.reconhecer(SOC, desc)
    return r and (r[0]['id'], r[1], r[2])


def test_qsa_recorta_sem_nome_vazio_e_tipo():
    q = S.do_qsa(RESPOSTA)
    assert [(x['nome'], x['tipo'], x['documento']) for x in q] == [
        ('JOÃO CARLOS DE PEREIRA', 'PF', '***456789**'), ('HOLDING PEREIRA PARTICIPACOES LTDA', 'PJ', '44555666000177')]
    assert P.resumir(RESPOSTA)['socios'] == q


def test_reconhece_por_nome_documento_e_nao_confunde():
    assert _r('Pix Recebido JOAO CARLOS PEREIRA') == ('j', 'ALTA', 'nome')          # sem acento e sem "DE"
    assert _r('PIX ENVIADO JOAO PEREIRA') == ('j', 'MEDIA', 'nome')
    assert _r('TED 123.456.789-01 TRANSF') == ('j', 'ALTA', 'documento')            # CPF mascarado: 6 do meio
    assert _r('TED 44.555.666/0001-77 HOLDING') == ('h', 'ALTA', 'documento')
    assert _r('Pix Enviado JOAO DA SILVA') is None                                   # só o primeiro nome
    assert _r('Pix Recebido MARIA SOUZA') == ('m', 'MEDIA', 'nome')
    assert _r('Pix Enviado CARLOS PEREIRA') is None
    assert S.reconhecer(SOC + [{'id': 'x', 'nome': 'MARIA DE SOUZA', 'documento': ''}], 'Pix MARIA SOUZA') is None   # dois sócios: não chuta
    assert S.reconhecer(SOC + [{'id': 'x', 'nome': 'MARIA SOUZA LIMA', 'documento': ''}], 'Pix MARIA SOUZA LIMA')[0]['id'] == 'x'   # o mais completo


def _extrato(t, linhas):
    from hub_api import _db
    with _db() as db:
        rows = json.loads(db.execute("SELECT rows_json FROM extractions WHERE upload_id='up'").fetchone()[0])
        db.execute("UPDATE extractions SET rows_json=? WHERE upload_id='up'", (json.dumps(rows + linhas),))


def _item(t, trecho):
    return next(x for x in t.get('/api/v11/company/a/motor/lancamentos?' + Q).json()['items'] if trecho in x['description'].upper())


def test_fluxo_receita_sugestao_conta_e_saida_do_qsa(client, monkeypatch):
    t, h = client
    _extrato(t, [{'data': '2026-07-15', 'valor': '5.000,00', 'descricao': 'Pix Recebido JOAO CARLOS PEREIRA'},
                 {'data': '2026-07-20', 'valor': '-1.200,00', 'descricao': 'Pix Enviado JOAO C DE PEREIRA'}])
    assert _item(t, 'JOAO CARLOS')['layer'] == 'PENDENTE'                            # sem sócios ainda
    monkeypatch.setattr(P, 'consultar', lambda cnpj: RESPOSTA)
    assert t.post('/api/v15/company/a/perfil', headers=h).status_code == 200
    soc = t.get('/api/v20/company/a/socios').json()['socios']
    assert {s['nome'] for s in soc} == {'JOÃO CARLOS DE PEREIRA', 'HOLDING PEREIRA PARTICIPACOES LTDA'}
    s = _item(t, 'JOAO CARLOS')
    assert s['layer'] == 'SOCIO' and s['socio']['sentido'] == 'entrada' and s['lines'] == []
    assert 'Defina a conta do sócio' in s['reason'] and 'comprovante' in s['reason']
    assert s['decision']['status'] != 'APROVADO'
    j = next(x for x in soc if x['tipo'] == 'PF')
    assert t.post(f'/api/v20/company/a/socios/{j["id"]}', json={'conta_entrada': '12'}, headers=h).status_code == 422   # sintética
    assert t.post(f'/api/v20/company/a/socios/{j["id"]}', json={'conta_entrada': '2237', 'conta_saida': '506'}).status_code == 403
    assert t.post(f'/api/v20/company/a/socios/{j["id"]}', json={'conta_entrada': '2237', 'conta_saida': '506'}, headers=h).status_code == 200
    e, sai = _item(t, 'JOAO CARLOS'), _item(t, 'JOAO C DE')
    assert e['contra'] == '2237' and e['lines'][0]['debit'] == '9' and e['lines'][0]['credit'] == '2237'
    assert sai['contra'] == '506' and sai['lines'][0]['debit'] == '506' and sai['socio']['sentido'] == 'saida'
    assert e['history'].startswith('MOVIMENTACAO DE SOCIO - JOAO CARLOS DE PEREIRA')
    assert e['decision']['status'] != 'APROVADO' and sai['decision']['status'] != 'APROVADO'
    # desligar o reconhecimento
    assert t.post(f'/api/v20/company/a/socios/{j["id"]}', json={'ativo': False}, headers=h).status_code == 200
    assert _item(t, 'JOAO CARLOS')['layer'] == 'PENDENTE'
    t.post(f'/api/v20/company/a/socios/{j["id"]}', json={'ativo': True, 'conta_entrada': '2237'}, headers=h)
    # saiu do QSA: deixa de ser reconhecido, mas a conta definida não some
    monkeypatch.setattr(P, 'consultar', lambda cnpj: dict(RESPOSTA, qsa=RESPOSTA['qsa'][1:]))
    t.post('/api/v15/company/a/perfil', headers=h)
    soc = {x['id']: x for x in t.get('/api/v20/company/a/socios').json()['socios']}
    assert soc[j['id']]['na_receita'] == 0 and soc[j['id']]['conta_entrada'] == '2237'
    assert _item(t, 'JOAO CARLOS')['layer'] == 'PENDENTE'


def test_socio_manual_validacao_e_exclusao(client, monkeypatch):
    t, h = client
    _extrato(t, [{'data': '2026-07-15', 'valor': '-300,00', 'descricao': 'Pix Enviado ANA PAULA LIMA'}])
    assert t.post('/api/v20/company/a/socios', json={'nome': 'ANA'}, headers=h).status_code == 422
    assert t.post('/api/v20/company/a/socios', json={'nome': 'ANA PAULA LIMA', 'documento': '123'}, headers=h).status_code == 422
    r = t.post('/api/v20/company/a/socios', json={'nome': 'Ana Paula Lima', 'documento': '111.222.333-44', 'conta_saida': '506'}, headers=h).json()
    s = _item(t, 'ANA PAULA')
    assert s['layer'] == 'SOCIO' and s['contra'] == '506' and 'cadastrado no Saldovera' in s['reason']
    assert t.post(f'/api/v20/company/a/socios/{r["id"]}/excluir', headers=h).status_code == 200
    assert _item(t, 'ANA PAULA')['layer'] == 'PENDENTE'
    monkeypatch.setattr(P, 'consultar', lambda cnpj: RESPOSTA)
    t.post('/api/v15/company/a/perfil', headers=h)
    rec = t.get('/api/v20/company/a/socios').json()['socios'][0]
    assert t.post(f'/api/v20/company/a/socios/{rec["id"]}/excluir', headers=h).status_code == 409


def test_regra_ja_decidida_nao_e_sobrescrita(client, monkeypatch):
    t, h = client
    _extrato(t, [{'data': '2026-07-15', 'valor': '-50,00', 'descricao': 'Tarifa JOAO CARLOS PEREIRA'}])
    assert t.post('/api/v11/company/a/motor/rules', json={'pattern': 'TARIFA', 'sign': '-', 'account': '880'}, headers=h).status_code == 200
    monkeypatch.setattr(P, 'consultar', lambda cnpj: RESPOSTA)
    t.post('/api/v15/company/a/perfil', headers=h)
    s = _item(t, 'TARIFA JOAO')
    assert s['layer'] == 'REGRA' and s['contra'] == '880'
