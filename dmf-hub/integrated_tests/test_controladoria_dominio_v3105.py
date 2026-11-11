"""v3.0.105 (dados fictícios): Controladoria só com Balancete + Razão; conferência aponta o lado sem centro de custo."""
import json
import sqlite3

import pytest

pytest.importorskip('fastapi')

import controladoria_dominio_v3105 as D  # noqa: E402

CID = 'company_teste'


def _db():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE uploads (id TEXT, company_id TEXT, kind TEXT, sha256 TEXT, filename TEXT, bytes INT, imported_at TEXT, metadata_json TEXT)')
    db.execute('CREATE TABLE analysis_v1 (id TEXT PRIMARY KEY, company_id TEXT, kind TEXT, sha256 TEXT, plan_version TEXT, filename TEXT, result_json TEXT, created_at TEXT)')
    db.execute('CREATE TABLE plan_versions (id TEXT, company_id TEXT, created_at TEXT)')
    db.execute('CREATE TABLE plan_accounts (version_id TEXT, company_id TEXT, code TEXT, class_code TEXT, description TEXT, analytical INTEGER)')
    db.execute("INSERT INTO plan_versions VALUES ('v',?,'x')", (CID,))
    db.executemany('INSERT INTO plan_accounts VALUES (?,?,?,?,?,?)', [('v', CID, *p) for p in (
        ('1', '1', 'ATIVO', 0), ('3', '1.1', 'DISPONIVEL', 0), ('504', '1.1.1', 'BANCO', 1), ('20', '2', 'PASSIVO', 0), ('21', '2.1', 'FORNECEDORES', 0),
        ('900', '2.1.1', 'FORNECEDOR ALFA', 1), ('901', '2.9.9.01', 'FORNECEDOR SOLTO', 1), ('40', '4', 'DESPESAS', 0), ('41', '4.1', 'GERAIS', 0),
        ('405', '4.1.1', 'LIMPEZA', 1))])
    rows = [{'codigo': '405', 'classificacao': '4.1.1', 'descricao': 'LIMPEZA', 'analitica': 'SIM', 'saldo_anterior_relatorio': '0', 'debito': '100.00', 'credito': '0', 'saldo_atual': '100.00'},
            {'codigo': '900', 'classificacao': '2.1.1', 'descricao': 'FORNECEDOR ALFA', 'analitica': 'SIM', 'saldo_anterior_relatorio': '0', 'debito': '0', 'credito': '150.00', 'saldo_atual': '-150.00'}]
    db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', ('b1', CID, 'balancete', 'h', 'v', 'b.pdf', json.dumps({'rows': rows, 'metadata': {'start': '01/08/2026', 'end': '31/08/2026', 'count': 2}}), 'x'))
    db.execute('CREATE TABLE razao_v14_contas (company_id TEXT, conta TEXT, classificacao TEXT, nome TEXT, inicio TEXT, fim TEXT, sha256 TEXT, filename TEXT, '
               'saldo_anterior TEXT, total_debito TEXT, total_credito TEXT, saldo_final TEXT, lancamentos_json TEXT, imported_at TEXT)')
    lan = {'900': [{'data': '2026-08-10', 'lado': 'C', 'valor': '100.00', 'historico': 'NFS-e 1 ALFA', 'contrapartida': '405'},
                   {'data': '2026-08-12', 'lado': 'C', 'valor': '50.00', 'historico': 'NFS-e 2 ALFA', 'contrapartida': '405'}],
           '405': [{'data': '2026-08-10', 'lado': 'D', 'valor': '100.00', 'historico': 'NFS-e 1 ALFA', 'contrapartida': '900'}]}
    for c, ls in lan.items():
        db.execute('INSERT INTO razao_v14_contas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (CID, c, '', '', '01/08/2026', '31/08/2026', 'h', 'r.pdf', '0', '0', '0', '0', json.dumps(ls), 'x'))
    return db


def test_base_so_dominio_e_conferencia():
    b = D.base(_db(), CID)
    assert b['ativo'] and b['meses'] == ['2026-08'] and len(b['razao']['lanc']) == 3
    m = b['conferencia']['meses']['2026-08']
    assert m['sem_outro_lado']['quantidade'] == 1 and m['sem_outro_lado']['itens'][0]['falta_lado'] == 'D' and m['sem_outro_lado']['itens'][0]['valor'] == 5000
    assert m['razao_x_balancete']['quantidade'] == 0 or all(i['conta'] in ('900', '405') for i in m['razao_x_balancete']['itens'])
    assert b['contas']['900'].get('f') and b['contas']['504'].get('d')


def test_folha_junta_rubricas_num_lote():
    assert D.FOLHA.match('CONF. FOLHA MES 08/2026 DIAS NORMAIS') and D.raiz_historico('IRRF RETIDO - NFS-e 9 X') == 'NFS-E 9 X'
