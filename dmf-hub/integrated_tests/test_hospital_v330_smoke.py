"""v3.0.30 (hospital) integrado à v3.0.36: o módulo sobe junto e só libera na empresa do hospital."""
from test_v109_motor import client  # noqa: F401


def test_hospital_rotas(client):
    t, h = client
    assert t.get('/hospital').status_code in (200, 302, 303, 307)
    r = t.get('/api/v330/hospital/ativo?c=a')
    assert r.status_code == 200 and not r.json().get('ativo')      # empresa de teste não é o hospital
    assert t.get('/assets/hospital.js').status_code == 200
    assert t.get('/api/v330/company/a/hospital').status_code in (403, 404)
