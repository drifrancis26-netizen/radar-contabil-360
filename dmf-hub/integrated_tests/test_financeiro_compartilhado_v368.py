"""v3.0.68: um relatório financeiro (sem banco) usado em várias contas."""
import json
import sqlite3

import financeiro_compartilhado_v368 as FC
from hub_review_v107 import _build_memo


def _db():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE bank_accounts (id TEXT, company_id TEXT, name TEXT, account_number TEXT)')
    db.execute('CREATE TABLE uploads (id TEXT, company_id TEXT, kind TEXT, metadata_json TEXT, imported_at TEXT)')
    db.execute('CREATE TABLE extractions (upload_id TEXT, company_id TEXT, rows_json TEXT)')
    db.execute('''CREATE TABLE review_decisions_v107 (company_id TEXT, bank_upload_id TEXT, finance_source_id TEXT,
                  bank_row INTEGER, finance_row INTEGER, status TEXT)''')
    for i, n in (('itau', 'ITAU'), ('bb', 'BANCO DO BRASIL'), ('caixa', 'SANTANDER')):
        db.execute('INSERT INTO bank_accounts VALUES (?,?,?,?)', (i, 'c1', n, '123'))
    return db


def _extrato(db, uid, banco, rows, ini='2026-08-01', fim='2026-08-31'):
    db.execute('INSERT INTO uploads VALUES (?,?,?,?,?)', (uid, 'c1', 'bank', json.dumps({'bank_id': banco, 'start': ini, 'end': fim}), '2026-09-01'))
    db.execute('INSERT INTO extractions VALUES (?,?,?)', (uid, 'c1', json.dumps(rows)))
    return rows


def _m(d, v, desc='PAGAMENTO'):
    return {'data': d, 'valor': v, 'descricao': desc}


FIN = [_m('2026-08-03', '-100,00', 'PEIXARIA'), _m('2026-08-05', '-250,00', 'MERCADO'), _m('2026-08-07', '-80,00', 'GAS'),
       _m('2026-08-10', '-45,00', 'CARTAO'), _m('2026-08-12', '-60,00', 'DUPLO')]
FM = {'bank_id': 'itau', 'bank_ids': ['itau', 'bb'], 'start': '2026-08-01', 'end': '2026-08-31'}


def _confronto(db, banco, braw, fm=FM):
    fjson = json.dumps(FIN)
    fraw, fj, info = FC.aplicar(db, 'c1', {'bank_id': banco}, 'f1', fm, FIN, fjson, braw)
    r = _build_memo(json.dumps(braw), fj, braw, fraw)
    return FC.finalizar(r, info, {x['row'] for x in (info or {}).get('outra_conta', [])})


def test_cada_lancamento_fica_na_conta_cujo_extrato_o_tem():
    db = _db()
    itau = _extrato(db, 'u1', 'itau', [_m('2026-08-03', '-100,00'), _m('2026-08-05', '-250,00'), _m('2026-08-12', '-60,00')])
    _extrato(db, 'u2', 'bb', [_m('2026-08-07', '-80,00'), _m('2026-08-12', '-60,00')])
    r = _confronto(db, 'itau', itau)
    c = r['compartilhado']
    assert [x['row'] for x in c['outra_conta']] == [2] and c['outra_conta'][0]['conta'].startswith('BANCO DO BRASIL')
    assert [x['row'] for x in r['only_finance']] == [3]                 # cartão: sem par em nenhuma conta
    assert c['em_duvida'] == 1 and c['nenhum_banco'] == 1               # 60,00 em 12/08 nas duas contas: fica nas duas
    assert {x['finance_row'] for x in r['strong']} == {0, 1, 4}
    assert c['faltam_extratos'] == [] and len(c['contas']) == 2
    rb = _confronto(db, 'bb', [_m('2026-08-07', '-80,00'), _m('2026-08-12', '-60,00')])
    assert {x['row'] for x in rb['compartilhado']['outra_conta']} == {0, 1} and [x['row'] for x in rb['only_finance']] == [3]


def test_sem_extrato_da_outra_conta_avisa_e_nao_tira_nada():
    db = _db()
    itau = _extrato(db, 'u1', 'itau', [_m('2026-08-03', '-100,00')])
    _extrato(db, 'u9', 'bb', [_m('2026-07-07', '-80,00')], '2026-07-01', '2026-07-31')      # extrato de outro mês
    r = _confronto(db, 'itau', itau)
    assert r['compartilhado']['faltam_extratos'] == ['BANCO DO BRASIL · 123'] and r['compartilhado']['outra_conta'] == []
    assert len(r['only_finance']) == 4


def test_par_rejeitado_na_outra_conta_nao_tira_e_confirmado_tira():
    db = _db()
    itau = _extrato(db, 'u1', 'itau', [_m('2026-08-03', '-100,00')])
    _extrato(db, 'u2', 'bb', [_m('2026-08-07', '-80,00'), _m('2026-08-20', '-45,00')])
    db.execute("INSERT INTO review_decisions_v107 VALUES ('c1','u2','f1',0,2,'REJEITADO')")
    db.execute("INSERT INTO review_decisions_v107 VALUES ('c1','u2','f1',1,3,'CONFIRMADO')")
    r = _confronto(db, 'itau', itau)
    assert [x['row'] for x in r['compartilhado']['outra_conta']] == [3]


def test_financeiro_de_uma_conta_continua_igual():
    db = _db()
    itau = _extrato(db, 'u1', 'itau', [_m('2026-08-03', '-100,00')])
    r = _confronto(db, 'itau', itau, {'bank_id': 'itau', 'start': '2026-08-01', 'end': '2026-08-31'})
    assert 'compartilhado' not in r and len(r['only_finance']) == 4
    assert FC.aceita_conta({'bank_id': 'itau'}, 'itau') and not FC.aceita_conta({'bank_id': 'itau'}, 'bb')
    assert FC.aceita_conta(FM, 'bb') and not FC.aceita_conta(FM, 'caixa')


def test_linhas_neutralizadas_mantem_as_posicoes():
    n = FC.neutralizar(FIN, {2: 'BB'})
    assert len(n) == len(FIN) and n[2]['valor'] == '0' and n[2]['_outra_conta'] == 'BB' and n[1] == FIN[1]
