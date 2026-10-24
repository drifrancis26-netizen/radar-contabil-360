"""v1.9.10 — OFX sem titular (conta sem número ou número curto) e modo só extrato (empresa sem financeiro)."""
import json

import pytest

import bank_adapters as B
from test_v109_motor import client, Q  # noqa: F401

OFX = {'bank': 'OFX', 'account': '45821', 'compe': '902', 'cnpj': '', 'company_detected': '', 'branch': ''}


def test_ofx_conta_sem_numero_vai_para_confirmacao_na_previa():
    assert B.validate_identity(OFX, ('Banco', '902', '', ''), '12345678000195', 'X', allow_unlinked=True)['holder'] == 'VINCULO_A_CONFIRMAR'
    with pytest.raises(ValueError, match='Cadastro bancário incompleto'):
        B.validate_identity(OFX, ('Banco', '902', '', ''), '12345678000195', 'X', allow_unlinked=False)


def test_ofx_numero_curto_igual_ao_cadastro_identifica_e_outro_numero_nao():
    assert B.validate_identity(OFX, ('Banco', '902', '', '45821'), '12345678000195', 'X')['holder'] == 'CONTA_CADASTRADA'
    with pytest.raises(ValueError, match='Conta diferente: o extrato'):
        B.validate_identity(dict(OFX, account='99999'), ('Banco', '902', '', '45821'), '12345678000195', 'X')
    with pytest.raises(ValueError, match='Titular não identificado'):
        B.validate_identity(dict(OFX, account='999'), ('Banco', '902', '', '999'), '12345678000195', 'X')


def test_so_extrato_cria_financeiro_derivado_e_o_motor_sugere(client):
    t, h = client
    r = t.post('/api/v17/company/a/so-extrato', headers=h, json={'bank_upload_id': 'up'})
    assert r.status_code == 200 and r.json()['criado'] and r.json()['linhas'] == 3
    fid = r.json()['finance_source_id']
    assert t.post('/api/v17/company/a/so-extrato', headers=h, json={'bank_upload_id': 'up'}).json() == {'finance_source_id': fid, 'criado': False, 'linhas': 3}
    j = t.get(f'/api/v11/company/a/motor/lancamentos?bank_upload_id=up&finance_source_id={fid}').json()
    assert len(j['items']) == 3 and not any(x.get('fora_do_banco') for x in j['items'])
    assert all(x['decision']['status'] != 'APROVADO' for x in j['items'])          # nada aprovado sozinho
    tar = next(x for x in j['items'] if 'Tarifa' in x['description'])
    assert tar['layer'] in ('REGRA', 'PENDENTE', 'MEMORIA')
    imp = t.get('/api/v9/company/a/imports').json()['sources']['finance']
    assert any(x['origem'] == 'extrato' and x['bank_upload_id'] == 'up' for x in imp)
    assert t.post('/api/v17/company/a/so-extrato', headers=h, json={'bank_upload_id': 'nao-existe'}).status_code == 404
    assert t.post('/api/v17/company/a/so-extrato', json={'bank_upload_id': 'up'}).status_code in (401, 403)


def test_relatorio_fiscal_com_milhar_com_ponto():
    """Domínio imprime '9.494,11' em alguns relatórios (antes só '9 494,11'): o Total Geral era lido como 0,00."""
    import fiscal_dominio as F
    from decimal import Decimal
    tk = lambda *pares: [{'text': t, 'x0': x} for t, x in pares]
    assert F._dinheiro_da_linha(tk(('9.494,11', 340), ('ICMS', 363), ('0,00', 420), ('9.494,11', 543)))[0] == Decimal('9494.11')
    assert F._dinheiro_da_linha(tk(('9', 340), ('494,11', 346), ('0,00', 420)))[0] == Decimal('9494.11')
    assert F._dinheiro_da_linha(tk(('1.234.567,89', 340)))[0] == Decimal('1234567.89')
