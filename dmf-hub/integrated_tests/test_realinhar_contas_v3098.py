"""v3.0.98: conta nova do Saldovera cujo código a Domínio deu a outra conta → realinha (dados fictícios)."""
import sqlite3

import pytest

pytest.importorskip('fastapi')

import realinhar_contas_v3098 as R  # noqa: E402

CID = 'company_teste'


def _db():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE plan_versions (id TEXT PRIMARY KEY, company_id TEXT, hash TEXT, filename TEXT, created_at TEXT, count INTEGER, scope TEXT)')
    db.execute('CREATE TABLE plan_accounts (version_id TEXT, company_id TEXT, code TEXT, class_code TEXT, description TEXT, analytical INTEGER, PRIMARY KEY(version_id,code))')
    db.execute('CREATE TABLE notas_mv_regras_v353 (company_id TEXT, fornecedor_cod TEXT, debito TEXT, credito TEXT, em TEXT, PRIMARY KEY(company_id, fornecedor_cod))')
    db.execute('CREATE TABLE notas_xml_ncm_v363 (company_id TEXT, chave TEXT, debito TEXT, tipo TEXT, em TEXT)')
    db.execute('CREATE TABLE notas_sem_cc_v3097 (company_id TEXT PRIMARY KEY, contas TEXT, em TEXT)')
    db.execute("INSERT INTO plan_versions VALUES ('v1',?,'h1','a.pdf','2026-11-01',0,'x')", (CID,))
    plano = [('1', '2', 'PASSIVO', 0), ('2', '2.1', 'CIRCULANTE', 0), ('3', '2.1.1', 'FORNECEDORES', 0),
             ('10', '2.1.1.01', 'FORNECEDOR ALFA LTDA', 1), ('20', '4', 'DESPESAS', 0), ('21', '4.1', 'OPERACIONAIS', 0),
             ('22', '4.1.01', 'ENERGIA', 1)]
    db.executemany('INSERT INTO plan_accounts VALUES (?,?,?,?,?,?)', [('v1', CID, *p) for p in plano])
    return db


def _nova(db, code, cls, desc):
    import contas_novas_v358 as CN
    CN._tabelas(db)
    db.execute('INSERT INTO contas_novas_v358 VALUES (?,?,?,?,?,?,?)', (CID, code, cls, 'A', desc, '2026-11-02', '2026-11-03'))


def _reimporta(db, extra):
    db.execute("INSERT INTO plan_versions VALUES ('v2',?,'h2','b.pdf','2026-11-10',0,'x')", (CID,))
    db.execute("INSERT INTO plan_accounts SELECT 'v2',company_id,code,class_code,description,analytical FROM plan_accounts WHERE version_id='v1'")
    db.executemany('INSERT INTO plan_accounts VALUES (?,?,?,?,?,?)', [('v2', CID, *e) for e in extra])


def test_codigo_tomado_cria_novo_e_troca_regras():
    db = _db()
    _nova(db, '30', '2.1.1.02', 'FORNECEDOR BETA LTDA')
    _nova(db, '31', '4.1.02', 'LIMPEZA E CONSERVACAO HOSPITALAR')
    db.execute("INSERT INTO notas_mv_regras_v353 VALUES (?,'111','31','30','x')", (CID,))
    db.execute("INSERT INTO notas_sem_cc_v3097 VALUES (?,'31,22','x')", (CID,))
    # na Domínio, 30 e 31 viraram outras contas; a de limpeza foi criada lá à mão como 40
    _reimporta(db, [('30', '2.1.1.03', 'GAMA COMERCIO LTDA', 1), ('31', '2.1.1.04', 'DELTA SERVICOS LTDA', 1),
                    ('40', '4.1.03', 'LIMPEZA E CONSERVACAO', 1)])
    r = R.analisar(db, CID)
    por = {a['de']: a for a in r['acoes']}
    assert r['conflitos'] == 2
    assert por['30']['acao'] == 'criar' and por['30']['para'] == '41' and por['30']['classe_para'] == '2.1.1.02'
    assert (por['31']['acao'], por['31']['para']) == ('usar', '40')   # criada à mão na Domínio com o nome mais curto
    r = R.aplicar(db, CID, None, 'teste')
    assert db.execute('SELECT debito,credito FROM notas_mv_regras_v353').fetchone() == ('40', '41')
    assert db.execute('SELECT contas FROM notas_sem_cc_v3097').fetchone()[0] == '22'
    novas = {c: (k, e) for c, k, e in db.execute('SELECT code,class_code,exportada_em FROM contas_novas_v358')}
    assert novas == {'41': ('2.1.1.02', None)}     # volta para "a enviar" no TXT
    assert db.execute("SELECT 1 FROM plan_accounts WHERE version_id='v2' AND code='41'").fetchone()
    assert R.analisar(db, CID)['conflitos'] == 0
    assert {h['de'] for h in R.historico(db, CID)} == {'30', '31'}


def test_mesma_conta_na_domínio_so_sincroniza_classificacao():
    db = _db()
    _nova(db, '30', '2.1.1.02', 'SERVICOS DE BORDADOS')
    _reimporta(db, [('30', '4.1.04', 'SERVIÇOS DE BORDADOS', 1)])
    r = R.analisar(db, CID)
    assert r['conflitos'] == 0 and r['acoes'][0]['acao'] == 'confirmada'
    R.aplicar(db, CID, None, 't')
    assert db.execute('SELECT class_code FROM contas_novas_v358').fetchone()[0] == '4.1.04'


def test_nome_igual_em_grupo_existente_usa_a_conta_da_dominio():
    db = _db()
    _nova(db, '30', '4.1.02', 'ALIMENTACAO E NUTRICAO HOSPITALAR')
    _reimporta(db, [('30', '2.1.1.05', 'OUTRO FORNECEDOR', 1), ('45', '4.1.05', 'ALIMENTAÇÃO E NUTRIÇÃO HOSPITALAR', 1)])
    a = R.analisar(db, CID)['acoes'][0]
    assert (a['acao'], a['para']) == ('usar', '45')


def test_classificacao_tomada_sem_codigo_reclassifica():
    db = _db()
    db.execute('CREATE TABLE IF NOT EXISTS contas_novas_v358 (company_id TEXT, code TEXT, class_code TEXT, tipo TEXT, descricao TEXT, criada_em TEXT, exportada_em TEXT, PRIMARY KEY(company_id, code))')
    db.execute("INSERT INTO contas_novas_v358 VALUES (?,'50','4.1.02','A','AGUA','x',NULL)", (CID,))
    _reimporta(db, [('47', '4.1.02', 'TELEFONE', 1)])
    a = R.analisar(db, CID)['acoes'][0]
    assert (a['acao'], a['para'], a['classe_para']) == ('reclassificar', '50', '4.1.03')


def test_plano_pdf_nome_longo_com_grau_grudado():
    import re
    from hub_v08 import parse_pdf_plan  # noqa: F401  (o leitor é coberto pelo teste abaixo com texto fictício)
    linhas = ['Empresa: TESTE FICTICIO LTDA', 'C.N.P.J.: 11.222.333/0001-81', 'PLANO DE CONTAS', '1 S 2 PASSIVO 1', '2 S 2.1 CIRCULANTE 2', '3 S 2.1.3 FORNECEDORES 3']
    linhas += [f'{10 + i} 2.1.3.{i:02d} FORNECEDOR {i} LTDA 4' for i in range(1, 60)]
    linhas += ['900 2.1.3.90 COOPERATIVA DE PROFISSIONAIS DA SAUDE - HOME4COOP',
               '901 2.1.3.91 SERVICOS DE LIMPEZA DE ESTOFADOS 4LTDA']
    import hub_v08
    orig = hub_v08._pdf_text
    hub_v08._pdf_text = lambda raw: ['\n'.join(linhas)]
    try:
        p = hub_v08.parse_pdf_plan(b'x')
    finally:
        hub_v08._pdf_text = orig
    rows = {r['code']: r['description'] for r in p['rows']}
    assert rows['900'] == 'COOPERATIVA DE PROFISSIONAIS DA SAUDE - HOMECOOP'
    assert rows['901'] == 'SERVICOS DE LIMPEZA DE ESTOFADOS LTDA'
    assert rows['12'] == 'FORNECEDOR 2 LTDA'
