"""v3.0.100 (dados fictícios): balancete importado no Radar 360 aparece na Controladoria; com Razão importado a composição é
só Domínio; lançamento repetido no Razão é marcado; a nota citada no histórico traz os produtos do XML."""
import json
import sqlite3

import pytest

pytest.importorskip('fastapi')

import controladoria_balancete_v372 as B  # noqa: E402
import controladoria_natureza_v3099 as N  # noqa: E402

CID = 'company_teste'


def _db():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE uploads (id TEXT, company_id TEXT, kind TEXT, sha256 TEXT, filename TEXT, bytes INT, imported_at TEXT, metadata_json TEXT)')
    db.execute('CREATE TABLE analysis_v1 (id TEXT PRIMARY KEY, company_id TEXT, kind TEXT, sha256 TEXT, plan_version TEXT, filename TEXT, result_json TEXT, created_at TEXT)')
    rows = [{'codigo': '71', 'classificacao': '1.3', 'descricao': 'ATIVO NÃO CIRCULANTE', 'analitica': 'NAO', 'saldo_anterior_relatorio': '0.00', 'debito': '100.00', 'credito': '0.00', 'saldo_atual': '100.00'},
            {'codigo': '75', 'classificacao': '1.3.1', 'descricao': 'MÓVEIS E UTENSÍLIOS', 'analitica': 'SIM', 'saldo_anterior_relatorio': '0.00', 'debito': '100.00', 'credito': '0.00', 'saldo_atual': '100.00'}]
    for i, (fim, em) in enumerate((('30/09/2026', '2026-11-10'), ('30/09/2026', '2026-11-11'), ('31/08/2026', '2026-11-09'))):
        db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', (f'b{i}', CID, 'balancete', f'h{i}', 'p', f'bal{i}.pdf',
                   json.dumps({'rows': rows, 'metadata': {'start': '01/' + fim[3:], 'end': fim, 'count': 2}}), em))
    return db


def test_balancete_do_radar_aparece_e_o_mais_recente_do_periodo_vale():
    bs = B.balancetes(_db(), CID)
    assert [b['id'] for b in bs] == ['a:b1', 'a:b2']
    assert B._linhas(_db(), CID, 'a:b1')[1]['codigo'] == '75'


def test_fonte_automatica_e_repetidos_e_nota():
    assert N.usa_saldovera({}, True) is False and N.usa_saldovera({}, False) is True and N.usa_saldovera({'saldovera': True}, True) is True
    db = _db()
    db.execute('CREATE TABLE razao_v14_contas (company_id TEXT, conta TEXT, classificacao TEXT, nome TEXT, inicio TEXT, fim TEXT, sha256 TEXT, filename TEXT, '
               'saldo_anterior TEXT, total_debito TEXT, total_credito TEXT, saldo_final TEXT, lancamentos_json TEXT, imported_at TEXT)')
    l = {'data': '2026-09-16', 'lado': 'D', 'valor': '50.00', 'historico': 'VALOR REF. NF 136 - MOVEIS FICTICIOS LTDA', 'contrapartida': '9'}
    db.execute('INSERT INTO razao_v14_contas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (CID, '75', '1.3.1', 'MOVEIS', '01/09/2026', '30/09/2026', 'x', 'r.pdf',
               '0', '100', '0', '100', json.dumps([l, l]), 'x'))
    rz = N.razao_da_conta(db, CID, ['75'], '2026-09-01', '2026-09-30')
    assert rz['repetidos'] == 1 and rz['repetidos_valor'] == '50.00' and all(x['repetido'] for x in rz['lancamentos'])
    db.execute('CREATE TABLE notas_xml_v356 (company_id TEXT, chave TEXT, modelo TEXT, emissao TEXT, fornecedor_cod TEXT, dados TEXT, arquivo TEXT, em TEXT)')
    for forn, prod in (('MOVEIS FICTICIOS LTDA', 'SOFA DE TESTE'), ('OUTRA EMPRESA SA', 'CANETA')):
        db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, forn, 'NF-e', '2026-09-16', '1', json.dumps(
            {'numero': '000136', 'fornecedor': forn, 'emissao': '2026-09-16', 'total': '50.00', 'modelo': 'NF-e',
             'itens': [{'n': '1', 'produto': prod, 'ncm': '94016100', 'quantidade': '1', 'unitario': '50.00', 'valor': '50.00'}]}), 'a', 'x'))
    n = N.nota_do_lancamento(db, CID, l['historico'], '50.00', '2026-09-16')
    assert n['achada'] and n['itens'][0]['produto'] == 'SOFA DE TESTE'
    assert N.nota_do_lancamento(db, CID, 'TARIFA BANCARIA') is None
