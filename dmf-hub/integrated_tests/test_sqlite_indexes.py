"""Frente 3: índices aditivos para consultas quentes.

Verifica que tables() (hub_v1) cria os índices esperados, que as consultas
que antes faziam varredura completa passam a usar índice, e que a migração é
idempotente (rodar tables() repetidamente não falha nem duplica).

Puramente de desempenho/persistência: não toca em regra contábil, sinais,
Decimal ou aprovação humana.
"""
import sqlite3
import hub_v1


def _novo_banco():
    db = sqlite3.connect(':memory:')
    # tables() depende apenas de db.execute; cria schema_migrations/analysis/matches/allocations
    hub_v1.tables(db)
    db.commit()
    return db


def _plano(db, query):
    return ' | '.join(r[3] for r in db.execute('EXPLAIN QUERY PLAN ' + query).fetchall())


def test_indices_criados():
    db = _novo_banco()
    nomes = {r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'")}
    assert 'idx_matches_v1_company' in nomes
    assert 'idx_analysis_v1_latest' in nomes


def test_matches_v1_usa_indice():
    db = _novo_banco()
    plano = _plano(db, "SELECT id FROM matches_v1 WHERE company_id='c'")
    assert 'USING INDEX' in plano and 'SCAN matches_v1' not in plano, plano


def test_analysis_latest_sem_temp_btree():
    db = _novo_banco()
    plano = _plano(db,
        "SELECT result_json FROM analysis_v1 WHERE company_id='c' AND plan_version='v' "
        "AND kind='balancete' ORDER BY created_at DESC")
    assert 'TEMP B-TREE' not in plano, plano


def test_tables_idempotente():
    db = _novo_banco()
    # rodar de novo não deve lançar (CREATE ... IF NOT EXISTS / INSERT OR IGNORE)
    hub_v1.tables(db)
    hub_v1.tables(db)
    db.commit()
    versoes = [r[0] for r in db.execute('SELECT version FROM schema_migrations ORDER BY version')]
    assert versoes == [1, 2], versoes
