"""v3.0.104 (dados fictícios): conta de resultado pede centro de custo e o arquivo sai no leiaute de lote com CC."""
import sqlite3

import pytest

pytest.importorskip('fastapi')

import centro_custo_conc_v3104 as C  # noqa: E402

PLAN = {'504': {'class_code': '1.1.1.02.01.001'}, '405': {'class_code': '4.5.1.01.01.003'}, '129': {'class_code': '2.1.1.03.10.001'},
        '3001': {'class_code': '3.1.1.01.001'}}


def test_cc_vai_so_no_lado_de_resultado_e_falta_e_detectada():
    ls = [{'debit': '405', 'credit': '504', 'value': '87', 'history': 'TARIFA'}, {'debit': '129', 'credit': '504', 'value': '10', 'history': 'INSS'}]
    assert C.faltam(ls, PLAN) == [0]
    C.aplicar(ls, {'0': '31'}, PLAN)
    assert ls[0]['cc_debit'] == '31' and 'cc_credit' not in ls[0] and C.faltam(ls, PLAN) == []
    entrada = [{'debit': '504', 'credit': '3001', 'value': '5', 'history': 'RECEITA'}]
    C.aplicar(entrada, {'*': '7'}, PLAN)
    assert entrada[0]['cc_credit'] == '7'
    with pytest.raises(Exception):
        C.aplicar([{'debit': '405', 'credit': '504', 'value': '1'}], {'*': 'ABC'}, PLAN)


def test_arquivo_leiaute_lote_cc():
    body = C.arquivo_lote_cc([{'date': '2026-09-02', 'debit': '405', 'credit': '504', 'value': '16.5', 'history': 'TAR; PIX', 'cc_debit': '31'},
                              {'date': '2026-09-03', 'debit': '504', 'credit': '3001', 'value': '100', 'history': 'X', 'cc_credit': '7'}]).decode('cp1252')
    assert body.splitlines() == ['02/09/2026;405;504;16,50;;TAR PIX;1;;31;', '03/09/2026;504;3001;100,00;;X;1;;;7']


def test_modo_segue_provisoes():
    db = sqlite3.connect(':memory:')
    assert C.modo(db, 'c') is False
    db.execute('CREATE TABLE notas_cc_cfg_v363 (company_id TEXT PRIMARY KEY, modo TEXT, em TEXT)')
    db.execute("INSERT INTO notas_cc_cfg_v363 VALUES ('c','resultado','x')")
    assert C.modo(db, 'c') is True
