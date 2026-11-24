"""v3.0.58: contas criadas no Saldovera → TXT do plano para a Domínio. Banco SQLite em memória, plano sintético."""
import asyncio
import sqlite3
import sys
import types

import pytest
from fastapi import HTTPException

import contas_novas_v358 as C

CID = 'emp1'
PLANO = [  # code, classificação, analítica, descrição
    ('1', '1', 0, 'ATIVO'), ('2', '1.1', 0, 'CIRCULANTE'), ('3', '1.1.1', 0, 'DISPONIVEL'),
    ('10', '1.1.1.01', 1, 'CAIXA GERAL'), ('11', '1.1.1.02', 1, 'BANCO DO BRASIL'),
    ('4', '2', 0, 'PASSIVO'), ('5', '2.1', 0, 'CIRCULANTE'), ('6', '2.1.1', 0, 'FORNECEDORES'),
    ('500', '2.1.1.001', 1, 'FORNECEDOR ALFA'), ('501', '2.1.1.002', 1, 'FORNECEDOR BETA'),
    ('502', '2.1.1.004', 1, 'FORNECEDOR DELTA'),
]


class _Req:
    def __init__(self, corpo=None):
        self._corpo = corpo or {}

    async def json(self):
        return self._corpo


@pytest.fixture
def db(monkeypatch):
    c = sqlite3.connect(':memory:')
    c.execute('CREATE TABLE plan_versions (id TEXT PRIMARY KEY, company_id TEXT, hash TEXT, filename TEXT, created_at TEXT, count INTEGER, scope TEXT)')
    c.execute('CREATE TABLE plan_accounts (version_id TEXT, company_id TEXT, code TEXT, class_code TEXT, description TEXT, analytical INTEGER, '
              'PRIMARY KEY(version_id, code))')
    c.execute("INSERT INTO plan_versions VALUES ('v1', ?, 'h', 'plano.txt', '2026-11-01', 11, 'empresa')", (CID,))
    c.executemany("INSERT INTO plan_accounts VALUES ('v1', ?, ?, ?, ?, ?)", [(CID, code, cls, d, a) for code, cls, a, d in PLANO])

    def _schema(db):
        db.execute('CREATE TABLE IF NOT EXISTS motor_plan_extra_v109 (company_id TEXT, code TEXT, class_code TEXT, description TEXT, '
                   'created_at TEXT, PRIMARY KEY(company_id, code))')
    _schema(c)
    monkeypatch.setitem(sys.modules, 'hub_motor_v109', types.SimpleNamespace(_schema=_schema))
    monkeypatch.setattr(C, '_ctx', lambda req, company_id, gravar=False: (CID, lambda: c))
    yield c
    c.close()


def criar(**corpo):
    return asyncio.run(C.rota_criar(CID, _Req(corpo)))


def erro(**corpo):
    with pytest.raises(HTTPException) as e:
        criar(**corpo)
    return e.value.status_code, e.value.detail


def test_sugestao_proximo_codigo_e_primeira_classificacao_livre(db):
    r = C.rota_lista(CID, _Req(), pai='2.1.1')
    assert r['sugestao'] == {'code': '503', 'class_code': '2.1.1.003'}     # 003 é o buraco; largura 3 dos irmãos
    assert C.rota_lista(CID, _Req(), pai='1.1.1')['sugestao'] == {'code': '503', 'class_code': '1.1.1.03'}
    assert [s['class_code'] for s in r['sinteticas']] == ['1', '1.1', '1.1.1', '2', '2.1', '2.1.1']


def test_grupo_sem_filhos_usa_a_largura_da_mascara(db):
    db.execute("INSERT INTO plan_accounts VALUES ('v1', ?, '7', '2.1.2', 'OBRIGACOES TRABALHISTAS', 0)", (CID,))
    assert C.rota_lista(CID, _Req(), pai='2.1.2')['sugestao']['class_code'] == '2.1.2.001'


def test_grupo_inexistente_na_sugestao(db):
    with pytest.raises(HTTPException) as e:
        C.rota_lista(CID, _Req(), pai='9.9')
    assert e.value.status_code == 404


def test_cria_conta_analitica_que_ja_vale_no_plano(db):
    r = criar(code='503', class_code='2.1.1.003', descricao='  fornecedor   gama ')
    assert r['conta'] == {'code': '503', 'class_code': '2.1.1.003', 'tipo': 'A', 'description': 'FORNECEDOR GAMA', 'analytical': True}
    assert db.execute("SELECT description, analytical FROM plan_accounts WHERE code='503'").fetchone() == ('FORNECEDOR GAMA', 1)
    assert db.execute("SELECT code FROM motor_plan_extra_v109 WHERE company_id=?", (CID,)).fetchall() == [('503',)]
    assert C.rota_lista(CID, _Req())['pendentes'] == 1


@pytest.mark.parametrize('corpo,status,trecho', [
    ({'code': '500', 'class_code': '2.1.1.003', 'descricao': 'X'}, 409, 'código reduzido 500 já existe'),
    ({'code': '503', 'class_code': '2.1.1.002', 'descricao': 'X'}, 409, 'classificação 2.1.1.002 já existe'),
    ({'code': '503', 'class_code': '2.1.9.001', 'descricao': 'X'}, 409, 'grupo 2.1.9 não existe'),
    ({'code': '503', 'class_code': '2.1.1.001.01', 'descricao': 'X'}, 409, 'é uma conta analítica'),
    ({'code': '503', 'class_code': '2.1.1.03', 'descricao': 'X'}, 409, 'tem 3 dígitos'),
    ({'code': '50A', 'class_code': '2.1.1.003', 'descricao': 'X'}, 422, 'só números'),
    ({'code': '503', 'class_code': '2-1-1', 'descricao': 'X'}, 422, 'formato da máscara'),
    ({'code': '503', 'class_code': '2.1.1.003', 'descricao': 'A;B'}, 422, 'sem ponto e vírgula'),
    ({'code': '503', 'class_code': '2.1.1.003', 'descricao': 'X' * 61}, 422, 'até 60 letras'),
])
def test_validacoes_nao_deixam_repetir_nem_sair_da_mascara(db, corpo, status, trecho):
    s, d = erro(**corpo)
    assert s == status and trecho in d


def test_sem_plano_importado_nao_cria(db):
    db.execute('DELETE FROM plan_versions')
    assert erro(code='503', class_code='2.1.1.003', descricao='X')[0] == 409


def test_sintetica_nova_aceita_filha_nova(db):
    criar(code='600', class_code='2.1.3', tipo='S', descricao='EMPRESTIMOS')
    criar(code='601', class_code='2.1.3.001', descricao='BANCO X')
    assert db.execute("SELECT analytical FROM plan_accounts WHERE code='600'").fetchone() == (0,)
    assert db.execute("SELECT code FROM motor_plan_extra_v109").fetchall() == [('601',)]     # sintética não vai para o motor


def test_txt_em_ordem_de_classificacao_cp1252_e_marca_exportada(db):
    criar(code='600', class_code='2.1.3', tipo='S', descricao='EMPRÉSTIMOS')
    criar(code='503', class_code='2.1.1.003', descricao='FORNECEDOR GAMA')
    criar(code='601', class_code='2.1.3.001', descricao='BANCO X')
    r = C.rota_txt(CID, _Req())
    assert r.body.decode('cp1252') == '503;2.1.1.003;A;FORNECEDOR GAMA;;\r\n600;2.1.3;S;EMPRÉSTIMOS;;\r\n601;2.1.3.001;A;BANCO X;;\r\n'
    assert r.headers['X-DMF-Contas'] == '3'
    with pytest.raises(HTTPException) as e:          # já foram: só sai de novo com todas=1
        C.rota_txt(CID, _Req())
    assert e.value.status_code == 409
    assert C.rota_txt(CID, _Req(), todas=1).headers['X-DMF-Contas'] == '3'


def test_apagar_respeita_filhas_e_exportadas(db):
    criar(code='600', class_code='2.1.3', tipo='S', descricao='EMPRESTIMOS')
    criar(code='601', class_code='2.1.3.001', descricao='BANCO X')
    with pytest.raises(HTTPException) as e:
        C.rota_apagar(CID, '600', _Req())
    assert 'conta 601' in e.value.detail
    assert C.rota_apagar(CID, '601', _Req()) == {'deleted': True}
    assert db.execute("SELECT 1 FROM plan_accounts WHERE code='601'").fetchone() is None
    C.rota_txt(CID, _Req())
    with pytest.raises(HTTPException) as e:
        C.rota_apagar(CID, '600', _Req())
    assert 'já foi para o sistema contábil' in e.value.detail
