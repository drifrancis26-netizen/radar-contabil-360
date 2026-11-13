"""v3.0.128: OFX sem remetente + PDF do mesmo extrato: nome/CNPJ vêm do movimento gêmeo (dados fictícios)."""
import json
import sqlite3

import extrato_gemeo_v3128 as G


def _db(pdf_rows, bank_id='b1'):
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE uploads (id, company_id, kind, metadata_json)')
    db.execute('CREATE TABLE extractions (upload_id, company_id, rows_json)')
    db.execute("INSERT INTO uploads VALUES ('pdf','c1','bank',?)", (json.dumps({'bank_id': bank_id, 'start': '2026-08-01', 'end': '2026-08-31'}),))
    db.execute("INSERT INTO extractions VALUES ('pdf','c1',?)", (json.dumps(pdf_rows),))
    return db


META = {'bank_id': 'b1', 'start': '2026-08-01', 'end': '2026-08-31'}


def test_remetente_e_cnpj_vem_do_pdf_sem_mudar_historico():
    pdf = [{'data': '2026-08-12', 'valor': '25.000,00', 'descricao': 'TRANSF.RECEBIDA - PIX SICOOB REM.: EMPRESA IRMA LTDA Transferência Pix EMPRESA IRMA'},
           {'data': '2026-08-13', 'valor': '-3.932,04', 'descricao': 'PIX EMITIDO OUTRA IF Pagamento Pix 11.222.333 0001-81 Solicitacao Pix',
            'cnpj_cpf': '11222333000181'}]
    ofx = [{'data': '2026-08-12', 'valor': '25000,00', 'descricao': 'TRANSF.RECEBIDA - PIX SICOOB', 'favorecido': '', 'cnpj_cpf': ''},
           {'data': '2026-08-13', 'valor': '-3932,04', 'descricao': 'PIX EMITIDO OUTRA IF', 'favorecido': '', 'cnpj_cpf': ''}]
    assert G.completar(_db(pdf), 'c1', 'ofx', META, ofx) == 2
    assert ofx[0]['favorecido'] == 'EMPRESA IRMA LTDA' and ofx[0]['descricao'] == 'TRANSF.RECEBIDA - PIX SICOOB'
    assert ofx[1]['favorecido'] == '' and ofx[1]['cnpj_cpf'] == '11222333000181'     # só o documento: nome não é inventado


def test_mesmo_dia_e_valor_desempata_pelo_historico_ou_nao_completa():
    pdf = [{'data': '2026-08-25', 'valor': '7.000,00', 'descricao': 'PIX RECEBIDO - OUTRA IF - MESMA TIT. Recebimento Pix EMPRESA PROPRIA LTDA 11.222.333 0001-81'},
           {'data': '2026-08-25', 'valor': '7.000,00', 'descricao': 'TRANSF.RECEBIDA - PIX SICOOB REM.: EMPRESA IRMA LTDA Transferência Pix'}]
    ofx = [{'data': '2026-08-25', 'valor': '7000,00', 'descricao': 'TRANSF.RECEBIDA - PIX SICOOB'},
           {'data': '2026-08-25', 'valor': '7000,00', 'descricao': 'PIX RECEBIDO - OUTRA IF - MESMA TIT.'},
           {'data': '2026-08-25', 'valor': '7000,00', 'descricao': 'CREDITO DIVERSO'}]
    G.completar(_db(pdf), 'c1', 'ofx', META, ofx)
    assert ofx[0]['favorecido'] == 'EMPRESA IRMA LTDA'
    assert ofx[1]['favorecido'] == 'EMPRESA PROPRIA LTDA'
    assert not ofx[2].get('favorecido')                          # dois candidatos com pessoas diferentes: sem chute


def test_outra_conta_bancaria_nao_serve_de_gemeo():
    pdf = [{'data': '2026-08-12', 'valor': '25.000,00', 'descricao': 'TRANSF.RECEBIDA - PIX SICOOB REM.: EMPRESA IRMA LTDA Transferência Pix'}]
    ofx = [{'data': '2026-08-12', 'valor': '25000,00', 'descricao': 'TRANSF.RECEBIDA - PIX SICOOB'}]
    assert G.completar(_db(pdf, bank_id='outra'), 'c1', 'ofx', META, ofx) == 0 and not ofx[0].get('favorecido')
