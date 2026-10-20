"""v1.0.8 — sugestões residuais (centavos e soma no mesmo dia) e tela /conciliar.

Valores sintéticos inspirados no padrão real do mês de teste: tarifa Pix lançada com
centavos diferentes, TED que paga várias notas, e 4 recebimentos = 2 títulos.
Somente leitura: nada é confirmado, baixado ou lançado.
"""
import json

import pytest
from fastapi.testclient import TestClient

from reconciliation_residual_v108 import sugerir_residuais


def B(row, date, amount, desc='MOV'):
    return {'row': row, 'date': date, 'amount': amount, 'description': desc}


def test_tarifa_com_diferenca_de_centavos():
    s = sugerir_residuais([B(1, '2026-07-13', '-13.32', 'Tarifa Pix')], [B(9, '2026-07-13', '-13.33', 'TARIFA PIX')])
    assert len(s) == 1 and s[0]['tipo'] == 'DIFERENCA_CENTAVOS'
    assert s[0]['diferenca'] == '0.01' and s[0]['status'] == 'SUGESTAO_REVISAR'


def test_ted_paga_varias_notas_com_um_centavo():
    fin = [B(10 + i, '2026-07-27', v) for i, v in enumerate(('69718.33', '59934.17', '63444.67', '63710.17', '60081.68'))]
    s = sugerir_residuais([B(1, '2026-07-27', '316889.01')], fin)
    assert len(s) == 1 and s[0]['tipo'] == 'SOMA_NO_DIA'
    assert sorted(s[0]['finance_rows']) == [10, 11, 12, 13, 14] and s[0]['diferenca'] == '-0.01'


def test_quatro_recebimentos_dois_titulos():
    banco = [B(1, '2026-07-13', '19733.33'), B(2, '2026-07-13', '61173.33'),
             B(3, '2026-07-13', '21953.33'), B(4, '2026-07-13', '46250.00')]
    fin = [B(7, '2026-07-13', '80906.66'), B(8, '2026-07-13', '68203.33')]
    s = sugerir_residuais(banco, fin)
    pares = {tuple(sorted(x['bank_rows'])): x['finance_rows'] for x in s}
    assert pares == {(1, 2): [7], (3, 4): [8]}
    assert all(x['diferenca'] == '0' for x in s)


def test_nunca_cruza_dia_nem_sinal():
    assert sugerir_residuais([B(1, '2026-07-13', '-13.32')], [B(2, '2026-07-14', '-13.33')]) == []
    assert sugerir_residuais([B(1, '2026-07-13', '-13.32')], [B(2, '2026-07-13', '13.32')]) == []


def test_fora_da_tolerancia_nao_sugere():
    assert sugerir_residuais([B(1, '2026-07-13', '-100.00')], [B(2, '2026-07-13', '-100.11')]) == []


def test_empate_na_mesma_linha_nao_sugere():
    # dois lançamentos igualmente próximos do mesmo movimento: não escolhe sozinho
    s = sugerir_residuais([B(1, '2026-07-13', '-10.00')], [B(2, '2026-07-13', '-10.01'), B(3, '2026-07-13', '-9.99')])
    assert s == []


def test_cada_linha_em_uma_unica_sugestao():
    banco = [B(i, '2026-07-10', '-5.00') for i in (1, 2)]
    fin = [B(i, '2026-07-10', '-5.01') for i in (8, 9)]
    s = sugerir_residuais(banco, fin)
    usados_b = [r for x in s for r in x['bank_rows']]
    usados_f = [r for x in s for r in x['finance_rows']]
    assert len(usados_b) == len(set(usados_b)) and len(usados_f) == len(set(usados_f))


@pytest.fixture
def client(tmp_path, monkeypatch):
    import hub_api, hub_setup
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data')
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    from server import app
    t = TestClient(app, base_url='http://127.0.0.1:8501')
    h = {'x-dmf-csrf': t.get('/api/bootstrap').json()['csrf']}
    assert t.post('/api/v3/company', json={'company_id': 'a', 'cnpj': '96701123000129', 'name': 'GRAOS DA TERRA LTDA'}, headers=h).status_code == 200
    plan = 'Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;SANTANDER;Analítica\n'
    assert t.post('/api/v3/company/a/plan/save', files={'file': ('plan.csv', plan.encode())}, data={'confirm_all': 'true'}, headers=h).status_code == 200
    from hub_api import _db
    from hub_setup import make_tables
    from hub_v08 import source_tables
    bank = [{'data': '2026-07-13', 'valor': '-13,32', 'descricao': 'Tarifa Avulsa Envio Pix'},
            {'data': '2026-07-13', 'valor': '-100,00', 'descricao': 'PIX FORNECEDOR'},
            {'data': '2026-07-14', 'valor': '-0,01', 'descricao': 'PIX TESTE'}]
    fin = [{'data': '2026-07-13', 'valor': '-13,33', 'descricao': 'TARIFA PIX'},
           {'data': '2026-07-13', 'valor': '-100,00', 'descricao': 'PAGAMENTO'}]
    with _db() as db:
        make_tables(db); source_tables(db)
        db.execute('INSERT INTO bank_accounts VALUES (?,?,?,?,?,?,?,?,?)', ('bank_a', 'a', 'SANTANDER', '033', '1788', '130024260', '9', 'corrente', '2026-01-01'))
        db.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?)', ('up_a', 'a', 'bank', 'a' * 64, 'banco.pdf', 1, '2026-07-31', json.dumps({'bank_id': 'bank_a', 'start': '2026-07-01', 'end': '2026-07-31'})))
        db.execute('INSERT INTO extractions VALUES (?,?,?)', ('up_a', 'a', json.dumps(bank)))
        db.execute('INSERT INTO v08_sources VALUES (?,?,?,?,?,?,?,?)', ('fin_a', 'a', 'finance', 'b' * 64, 'fin.pdf', json.dumps({'bank_id': 'bank_a', 'start': '2026-07-01', 'end': '2026-07-31'}), json.dumps(fin), '2026-07-31'))
    return t


def test_review_traz_residual_sem_alterar_listas(client):
    r = client.get('/api/v10/company/a/review?bank_upload_id=up_a&finance_source_id=fin_a')
    assert r.status_code == 200, r.text
    j = r.json()
    assert len(j['strong']) == 1                      # o par exato continua igual
    assert [x['row'] for x in j['only_bank']] == [0, 2]  # listas originais preservadas
    assert len(j['residual']) == 1 and j['residual'][0]['tipo'] == 'DIFERENCA_CENTAVOS'
    assert j['confirmed_count'] == 0                 # nada confirmado automaticamente


def test_tela_conciliar_servida(client):
    r = client.get('/conciliar')
    assert r.status_code == 200 and '/assets/conciliar.js' in r.text
    js = client.get('/assets/conciliar.js')
    assert js.status_code == 200 and "'/decision'" in js.text and 'data-acct' in js.text
