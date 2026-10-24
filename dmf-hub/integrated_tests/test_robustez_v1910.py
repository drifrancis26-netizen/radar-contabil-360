"""v1.9.10 — achados da bateria de testes da Conciliação."""
import asyncio
import inspect

from test_v109_motor import client, Q  # noqa: F401


def test_item_nao_objeto_e_json_quebrado_nao_viram_500(client):
    t, h = client
    r = t.post('/api/v11/company/a/motor/decision', headers=h, json={'action': 'APROVAR', 'items': [5], 'bank_upload_id': 'up', 'finance_source_id': 'fn'})
    assert r.status_code == 422
    r = t.post('/api/v11/company/a/motor/decision', headers={**h, 'content-type': 'application/json'}, content=b'{quebrado')
    assert r.status_code == 400 and 'JSON' in r.json()['detail']


def test_rotas_pesadas_nao_rodam_no_laco_do_servidor():
    """Aprovação e agentes de IA (rede, até 180 s) não podem travar as outras telas."""
    import hub_motor_v109, agentes_v196
    for f in (hub_motor_v109.decision, agentes_v196.classificar, agentes_v196.mensagem_cliente, agentes_v196.analista_gerar):
        assert 'run_in_threadpool' in inspect.getsource(f), f.__name__


def test_norm_com_cache_mantem_resultado():
    from classifier_v109 import norm
    assert norm('Pix Enviado  João-Ávila  S/A') == 'PIX ENVIADO JOAO AVILA S A'
    assert norm(None) == '' and norm(123) == '123'
