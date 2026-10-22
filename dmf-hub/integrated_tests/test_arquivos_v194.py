"""v1.9.4 — excluir extrato/financeiro importado; Comparativo com 9 meses e valores acima de R$ 100 mi."""
import json
import os
from pathlib import Path

import pytest

from test_v109_motor import client, PARAMS  # noqa: F401  (empresa 'a': extrato 'up', financeiro 'fn')
from hub_api import _db

A = '/api/v18/company/a/arquivos'


def test_excluir_extrato_mostra_impacto_exige_confirmacao_e_limpa_decisoes(client):
    t, h = client
    assert t.post('/api/v11/company/a/motor/params', json=PARAMS, headers=h).status_code == 200
    ok = {'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR', 'items': [{'bank_row': 0}, {'bank_row': 2, 'contra': '880'}]}
    assert t.post('/api/v11/company/a/motor/decision', json=ok, headers=h).status_code == 200
    imp = t.get(f'{A}/extrato/up/impacto').json()
    assert imp['movimentos'] == 3 and imp['aprovados'] == 2 and not imp['virtual']
    assert t.post(f'{A}/extrato/up/excluir', json={}, headers=h).status_code == 422          # sem confirmar
    assert t.post(f'{A}/extrato/up/excluir', json={'confirmado': True}).status_code == 403   # sem CSRF
    r = t.post(f'{A}/extrato/up/excluir', json={'confirmado': True}, headers=h)
    assert r.status_code == 200 and r.json()['deleted']
    with _db() as db:
        assert not db.execute("SELECT 1 FROM uploads WHERE id='up'").fetchone()
        assert not db.execute("SELECT 1 FROM motor_decisions_v109 WHERE bank_upload_id='up'").fetchone()
        assert db.execute("SELECT 1 FROM motor_audit_v109 WHERE action='EXCLUIR_EXTRATO'").fetchone()
    assert t.get(f'{A}/extrato/up/impacto').status_code == 404


def test_excluir_financeiro_leva_junto_o_modo_so_financeiro(client):
    t, h = client
    v = t.post('/api/v17/company/a/financeiro-unico', json={'finance_source_id': 'fn', 'saldo_final': {'valor': '10,00'}}, headers=h).json()['upload_id']
    imp = t.get(f'{A}/financeiro/fn/impacto').json()
    assert imp['movimentos'] == 1 and [x['id'] for x in imp['modo_so_financeiro']] == [v]
    assert t.post(f'{A}/financeiro/fn/excluir', json={'confirmado': True}, headers=h).status_code == 200
    with _db() as db:
        assert not db.execute("SELECT 1 FROM v08_sources WHERE id='fn'").fetchone()
        assert not db.execute('SELECT 1 FROM uploads WHERE id=?', (v,)).fetchone()
        assert db.execute("SELECT 1 FROM uploads WHERE id='up'").fetchone()                     # o extrato real fica


def test_excluir_de_outra_empresa_ou_tipo_errado_e_404(client):
    t, h = client
    assert t.post(f'{A}/extrato/fn/excluir', json={'confirmado': True}, headers=h).status_code == 404
    assert t.post(f'{A}/qualquer/up/excluir', json={'confirmado': True}, headers=h).status_code == 404


REF = Path(os.environ.get('DMF_TEST_DOCUMENTS', '/nonexistent'))


def test_comparativo_scagro_9_meses_e_valores_acima_de_100_milhoes():
    f = REF / 'Comparativo de Movimento_SCAGRO.pdf'
    if not f.exists():
        pytest.skip('PDF real da SC AGRO é externo; defina DMF_TEST_DOCUMENTS')
    import dominio_pdf as D
    p = D.parse_dominio_pdf(f.read_bytes(), f.name, 'contabil')
    assert sorted({e['competencia'] for e in p.entries}) == [f'2026-{m:02d}' for m in range(1, 10)]
    tot = lambda c: sum((e['valor'] if e['natureza'] != 'C' else -e['valor']) for e in p.entries if e['codigo'] == c)
    # bate com o Balancete do mesmo período (antes perdia o dígito das centenas de milhões)
    assert str(tot('402')) == '-1130525440.13' and str(tot('269')) == '911509043.91'
