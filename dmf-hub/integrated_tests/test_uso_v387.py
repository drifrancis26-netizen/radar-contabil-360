"""v3.0.87: uso das telas — só contadores; mensagem de erro sem números longos nem e-mail."""
import sqlite3
from datetime import date

import pytest

import uso_v387 as U


def test_conta_aberturas_tempo_passos_e_erros():
    db = sqlite3.connect(':memory:'); d = date(2026, 11, 11)
    for ms in (800, 1200):
        U.registrar(db, 'conciliar', 'abrir', ms, hoje=d)
    U.registrar(db, 'conciliar', 'passo', hoje=d)
    U.registrar(db, 'razao', 'erro', msg="Cannot read properties of null (reading 'x') CNPJ 12.345.678/0001-95 joao@ex.com", hoje=d)
    U.registrar(db, 'razao', 'erro', msg="Cannot read properties of null (reading 'x') CNPJ 98.765.432/0001-10 maria@ex.com", hoje=d)
    r = U.resumo(db, 30, hoje=d)
    c = next(t for t in r['telas'] if t['tela'] == 'conciliar')
    assert (c['aberturas'], c['ms_medio'], c['passos']) == (2, 1000, 1)
    assert r['erros'][0]['n'] == 2                                    # mesma mensagem depois de limpar: agrupa
    assert '12.345' not in r['erros'][0]['msg'] and '@ex.com' not in r['erros'][0]['msg']
    assert r['dias_com_uso'] == 1


def test_recusa_tela_ou_evento_estranho_e_guarda_so_180_dias():
    db = sqlite3.connect(':memory:')
    for tela, ev in (('../x', 'abrir'), ('Conciliar', 'abrir'), ('razao', 'apagar'), ('', 'abrir')):
        with pytest.raises(ValueError):
            U.registrar(db, tela, ev)
    U.registrar(db, 'razao', 'abrir', 10, hoje=date(2026, 1, 1))
    U.registrar(db, 'razao', 'abrir', 10, hoje=date(2026, 11, 11))
    assert db.execute('SELECT COUNT(*) FROM uso_v387').fetchone()[0] == 1


def test_tempo_absurdo_e_limitado():
    db = sqlite3.connect(':memory:')
    U.registrar(db, 'radar', 'abrir', 10**9, hoje=date(2026, 11, 11))
    assert U.resumo(db, 30, hoje=date(2026, 11, 11))['telas'][0]['ms_medio'] == 120000
