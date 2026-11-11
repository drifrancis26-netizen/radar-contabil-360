"""v3.0.103 (dados fictícios): busca de conta mostra a conta em uso e as contas de mesma descrição."""
import json
import sqlite3

import uso_contas_v3103 as U

CID = 'company_teste'


def test_gemeas_e_a_usada_primeiro():
    assert U.chave_descricao('TELEFONIA/ INTERNET') == U.chave_descricao('Telefonia e Internet') == 'TELEFONIA INTERNET'
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE plan_accounts (version_id TEXT, company_id TEXT, code TEXT, class_code TEXT, description TEXT, analytical INTEGER)')
    db.executemany('INSERT INTO plan_accounts VALUES (?,?,?,?,?,?)', [('v', CID, '383', '4.2.1', 'TELEFONIA/ INTERNET', 1), ('v', CID, '472', '4.4.1', 'TELEFONIA E INTERNET', 1),
                                                                    ('v', CID, '500', '4.4.2', 'ENERGIA', 1)])
    db.execute('CREATE TABLE motor_decisions_v109 (company_id TEXT, bank_upload_id TEXT, bank_row INT, status TEXT, lines_json TEXT, rationale TEXT, reviewed_at TEXT)')
    db.execute("INSERT INTO motor_decisions_v109 VALUES (?,?,?,?,?,?,?)", (CID, 'u', 1, 'APROVADO', json.dumps([{'debit': '472', 'credit': '504', 'value': '10'}]), '', 'x'))
    cs = [{'code': c, 'class_code': k, 'description': d, 'analytical': 1} for c, k, d in (('383', '4.2.1', 'TELEFONIA/ INTERNET'), ('472', '4.4.1', 'TELEFONIA E INTERNET'), ('500', '4.4.2', 'ENERGIA'))]
    out = U.anotar(db, CID, 'v', cs)
    assert [a['code'] for a in out] == ['472', '383', '500']
    assert out[0]['em_uso'] and out[0]['uso']['aprovados'] == 1 and out[1]['gemeas'] == [{'code': '472', 'description': 'TELEFONIA E INTERNET', 'em_uso': True}]
    assert out[2]['gemeas'] == [] and not out[2]['em_uso']
