"""v3.0.127: prévia do balancete antes de gerar o arquivo da Domínio (dados fictícios)."""
import json
import sqlite3

import previa_balancete_v3127 as P

PLANO = {
    '1': {'description': 'ATIVO', 'class_code': '1'}, '10': {'description': 'BANCOS', 'class_code': '1.1.1.02'},
    '9': {'description': 'BANCO ALFA C/C', 'class_code': '1.1.1.02.001'},
    '12': {'description': 'BANCO BETA C/C', 'class_code': '1.1.1.02.002'},
    '20': {'description': 'FORNECEDORES', 'class_code': '2.1.3.01'},
    '501': {'description': 'FORNECEDOR XYZ LTDA', 'class_code': '2.1.3.01.001'},
    '300': {'description': 'TARIFAS BANCARIAS', 'class_code': '4.2.2.01.001'},
    '450': {'description': 'IMPOSTOS A RECOLHER', 'class_code': '2.1.4.01.001'},
    '909': {'description': 'PENDENCIAS', 'class_code': '1.1.2.04.001'},
    '1279': {'description': 'TRANSITORIA ENTRE CONTAS', 'class_code': '1.1.1.99.001'},
}


def _db():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE analysis_v1 (id TEXT, company_id TEXT, kind TEXT, sha256 TEXT, plan_version TEXT, filename TEXT, result_json TEXT)')
    db.execute('CREATE TABLE uploads (id TEXT, company_id TEXT, kind TEXT, sha256 TEXT, filename TEXT, bytes INT, imported_at TEXT, metadata_json TEXT)')
    db.execute('CREATE TABLE motor_decisions_v109 (company_id TEXT, bank_upload_id TEXT, bank_row INT, status TEXT, lines_json TEXT, rationale TEXT, reviewed_at TEXT)')
    db.execute('CREATE TABLE extractions (upload_id TEXT, company_id TEXT, rows_json TEXT)')
    db.execute('CREATE TABLE bank_accounts (id TEXT, company_id TEXT, name TEXT, compe TEXT, branch TEXT, account_number TEXT, dominio_code TEXT, account_type TEXT, created_at TEXT)')
    rows = [{'codigo': c, 'classificacao': PLANO[c]['class_code'], 'descricao': PLANO[c]['description'], 'saldo_atual': v,
             'analitica': 'SIM', 'natureza_esperada': n, 'redutora': 'NAO'}
            for c, v, n in (('9', '1000.00', 'D'), ('12', '200.00', 'D'), ('501', '-300.00', 'C'), ('450', '-50.00', 'C'))]
    for fim, fn in (('31/05/2026', 'Balancete maio.pdf'), ('30/06/2026', 'Balancete junho.pdf')):
        db.execute("INSERT INTO analysis_v1 VALUES ('a','c1','balancete','','','" + fn + "',?)",
                   (json.dumps({'metadata': {'start': '01/01/2026', 'end': fim}, 'rows': rows, 'saved_at': fim}),))
    db.execute("INSERT INTO bank_accounts VALUES ('bB','c1','BETA','','','','12','','')")
    # outra conta (BETA): extrato de junho com um aprovado em 20/06 (já está no balancete de junho? não: base é maio)
    db.execute("INSERT INTO uploads VALUES ('upB','c1','bank','','beta.ofx',1,'2026-07-01',?)",
               (json.dumps({'bank_id': 'bB', 'start': '2026-06-01', 'end': '2026-06-30'}),))
    db.execute("INSERT INTO extractions VALUES ('upB','c1',?)",
               (json.dumps([{'data': '2026-06-20', 'valor': '-40,00', 'descricao': 'TARIFA'}]),))
    db.execute("INSERT INTO motor_decisions_v109 VALUES ('c1','upB',0,'APROVADO',?,'','')",
               (json.dumps([{'debit': '300', 'credit': '12', 'value': '40.00', 'history': 'TARIFA'}]),))
    # mesmo extrato importado de novo (mesmo movimento) não pode contar duas vezes
    db.execute("INSERT INTO uploads VALUES ('upB2','c1','bank','','beta2.ofx',1,'2026-07-02',?)",
               (json.dumps({'bank_id': 'bB', 'start': '2026-06-01', 'end': '2026-06-30'}),))
    db.execute("INSERT INTO extractions VALUES ('upB2','c1',?)",
               (json.dumps([{'data': '2026-06-20', 'valor': '-40,00', 'descricao': 'TARIFA'}]),))
    db.execute("INSERT INTO motor_decisions_v109 VALUES ('c1','upB2',0,'APROVADO',?,'','')",
               (json.dumps([{'debit': '300', 'credit': '12', 'value': '40.00', 'history': 'TARIFA'}]),))
    db.execute("INSERT INTO extractions VALUES ('upA','c1',?)", (json.dumps([
        {'data': '2026-06-10', 'valor': '-500,00', 'descricao': 'PAGTO BOLETO XYZ'},
        {'data': '2026-06-15', 'valor': '-100,00', 'descricao': 'PIX'},
        {'data': '2026-06-18', 'valor': '-60,00', 'descricao': 'DARF'}]),))
    return db


def _out(saldo_banco='340.00'):
    it = lambda r, d, a, desc, lines, st='APROVADO': {'bank_row': r, 'date': d, 'amount': a, 'description': desc,
                                                       'lines': lines, 'decision': {'status': st}}
    return {'bank_upload_id': 'upA', 'bank_code': '9', 'params': {'transit_account': '1279'},
            'fechamento': {'saldo_banco': saldo_banco},
            'items': [it(0, '2026-06-10', '-500.00', 'PAGTO BOLETO XYZ', [{'debit': '501', 'credit': '9', 'value': '500.00'}]),
                      it(1, '2026-06-15', '-100.00', 'PIX', [{'debit': '909', 'credit': '9', 'value': '100.00'}]),
                      it(2, '2026-06-18', '-60.00', 'DARF', [{'debit': '450', 'credit': '9', 'value': '60.00'}], 'PENDENTE')]}


def test_previa_soma_base_aprovados_e_outras_contas_sem_duplicar():
    r = P.calcular(_db(), 'c1', _out(), PLANO, '2026-06-01', '2026-06-30')
    assert r['base']['fim'] == '2026-05-31'               # o de junho cobre o período: fica de fora
    c = {x['conta']: x for x in r['contas']}
    assert c['9']['saldo_depois'] == '400.00'               # 1000 - 500 - 100 (o DARF pendente não entra)
    assert c['12']['saldo_depois'] == '160.00' and r['lancamentos_outras_contas'] == 1   # reimportado conta uma vez
    assert c['501']['situacao'] == 'participante_invertido' and c['501']['saldo_depois'] == '200.00'
    assert c['909']['situacao'] == 'deveria_zerar'
    assert r['banco'] == {'conta': '9', 'projetado': '400.00', 'extrato': '340.00', 'diferenca': '-60.00', 'valido': True}
    assert r['alertas'][0]['tipo'] == 'banco' and '450' not in c


def test_sem_balancete_anterior_mostra_so_o_movimento():
    db = _db()
    db.execute('DELETE FROM analysis_v1')
    r = P.calcular(db, 'c1', _out(), PLANO, '2026-06-01', '2026-06-30')
    assert r['base'] is None and r['aviso'] and r['banco'] is None
    c = {x['conta']: x for x in r['contas']}
    assert c['9']['saldo_depois'] is None and c['9']['movimento'] == '-600.00'


def test_natureza_pelo_plano_quando_a_conta_nao_esta_no_balancete():
    assert P.natureza('300', {}, PLANO) == 'D'
    assert P.natureza('501', {}, PLANO) == 'C'
    assert P.eh_participante('501', PLANO, {p['class_code']: p['description'] for p in PLANO.values()})
    assert not P.eh_participante('450', PLANO, {p['class_code']: p['description'] for p in PLANO.values()})


def test_balancete_antigo_avisa_a_lacuna_e_nao_compara_o_banco():
    r = P.calcular(_db(), 'c1', _out(), PLANO, '2026-07-01', '2026-07-31')
    assert r['base']['fim'] == '2026-06-30' and r['lacuna_dias'] == 0
    r = P.calcular(_db(), 'c1', _out(), PLANO, '2026-08-01', '2026-08-31')
    assert r['lacuna_dias'] == 31 and r['aviso'] and r['banco']['valido'] is False
