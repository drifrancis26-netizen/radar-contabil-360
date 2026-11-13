"""v3.0.90: financeiro emitido por outra empresa do mesmo grupo (outro CNPJ, outra raiz) — caso Feira Grãos × Grãos da Terra.
Confirmado uma vez na prévia, o CNPJ fica aceito nesta empresa; sem confirmação continua recusado."""
import sqlite3

import pytest

import grupo_cnpj_v3090 as G


def test_modulo_aceita_lembra_e_ignora_filial():
    db = sqlite3.connect(':memory:')
    emp = '12345678000195'
    assert G.situacao(db, 'a', emp, {'cnpj': '12.345.678/0001-95'}) is None          # a própria empresa
    assert G.situacao(db, 'a', emp, {'cnpj': '12.345.678/0002-76'}) is None          # filial: regra antiga (mesma raiz)
    assert G.situacao(db, 'a', emp, {}) is None
    s = G.situacao(db, 'a', emp, {'cnpj': '96.701.123/0001-29', 'company_detected': 'GRAOS DA TERRA LTDA'})
    assert s == {'cnpj': '96.701.123/0001-29', 'nome': 'GRAOS DA TERRA LTDA', 'aceito': False, 'aceito_por': '', 'aceito_em': '', 'outra_empresa': ''}
    G.aceitar(db, 'a', '96.701.123/0001-29', 'GRAOS DA TERRA LTDA', 'admin@escritorio.test')
    assert G.situacao(db, 'a', emp, {'cnpj': '96701123000129'})['aceito']
    assert not G.situacao(db, 'b', emp, {'cnpj': '96701123000129'})['aceito']        # vale só para a empresa que aceitou
    with pytest.raises(ValueError):
        G.aceitar(db, 'a', '123')
    G.remover(db, 'a', '96701123000129')
    assert not G.aceitos(db, 'a')


def test_tela_pede_confirmacao_e_rota_exige():
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    js = (raiz / 'assets' / 'conciliar.js').read_text(encoding='utf-8')
    assert 'data-role="grupo"' in js and "'aceitar_cnpj_grupo', outraEmp ? 'true' : go.cnpj" in js and "f.append('aceitar_cnpj_grupo', m[1])" in js
    rota = (raiz / 'hub_v08.py').read_text(encoding='utf-8')
    assert 'max_fields=10' in rota and "form.get('aceitar_cnpj_grupo')" in rota and "kind=='finance' and result['metadata'].get('bank_id')" in rota


def test_fluxo_completo(tmp_path, monkeypatch):
    pytest.importorskip('httpx')
    from fastapi.testclient import TestClient
    import hub_api, hub_setup, hub_imports
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'data')
    monkeypatch.setattr(hub_api, 'DB', tmp_path / 'data' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    orig = hub_imports.process

    def falso(raw, name, kind, *a, **k):
        r = orig(raw, name, kind, *a, **k)
        if str(name).startswith('GRUPO_'):
            r['metadata'].update(cnpj='96.701.123/0001-29', company_detected='GRAOS DA TERRA LTDA')
        return r
    monkeypatch.setattr(hub_imports, 'process', falso)
    import hub_quality_v103
    monkeypatch.setattr(hub_quality_v103, 'process', falso, raising=False)
    from server import app
    c = TestClient(app, base_url='http://127.0.0.1:8501')
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    assert c.post('/api/v3/company', json={'company_id': 'a', 'cnpj': '12345678000195', 'name': 'FEIRA GRAOS LTDA'}, headers=h).status_code == 200
    plan = 'Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n9;1.1.1.02.002;SANTANDER;Analítica\n'
    assert c.post('/api/v3/company/a/plan/save', files={'file': ('plan.csv', plan.encode())}, data={'confirm_all': 'true'}, headers=h).status_code == 200
    b = c.post('/api/v3/company/a/banks', json={'name': 'Santander', 'compe': '033', 'branch': '0001', 'account_number': '130048750', 'dominio_code': '9'}, headers=h)
    bid = c.get('/api/v3/company/a').json()['banks'][0]['id']
    csv = b'Data Pagamento;Documento;Valor Pago;Descricao\n01/10/2026;ABC1;2.000,00;Recebimento\n'
    p = c.post('/api/v7/company/a/finance/inspect', files={'file': ('GRUPO_out.csv', csv)}, headers=h).json()
    assert p['metadata']['cnpj_outro']['aceito'] is False
    campos = {'confirm_company': 'true', 'bank_id': bid, 'confirm_bank_link': 'true'}
    r = c.post('/api/v4/company/a/sources/finance', files={'file': ('GRUPO_out.csv', csv)}, data=campos, headers=h)
    assert r.status_code == 409 and '96.701.123/0001-29' in r.json()['detail']
    r = c.post('/api/v4/company/a/sources/finance', files={'file': ('GRUPO_out.csv', csv)}, data={**campos, 'aceitar_cnpj_grupo': '96.701.123/0001-29'}, headers=h)
    assert r.status_code == 200 and any('mesmo grupo' in w for w in r.json()['metadata']['warnings'])
    csv2 = csv.replace(b'ABC1', b'ABC2')
    r = c.post('/api/v4/company/a/sources/finance', files={'file': ('GRUPO_nov.csv', csv2)}, data=campos, headers=h)
    assert r.status_code == 200 and r.json()['metadata']['cnpj'] == '12345678000195'
