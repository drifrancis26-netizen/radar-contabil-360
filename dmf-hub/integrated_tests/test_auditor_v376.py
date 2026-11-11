"""v3.0.76 — Saldovera Auditor: acesso individual (auditor_acesso), bloqueio de rotas/arquivos e fontes com versão."""
import asyncio
import json
import sqlite3
import types
from contextlib import contextmanager
from decimal import Decimal

import pytest

import auditor_v376 as A


class Req:
    def __init__(self, path, method='GET', body=None, user=None):
        self.url = types.SimpleNamespace(path=path)
        self.method, self._b, self.user = method, body or {}, user
        self.headers = {}

    async def json(self):
        return self._b


@pytest.fixture
def amb(tmp_path, monkeypatch):
    db = sqlite3.connect(tmp_path / 'a.db', isolation_level=None)
    db.executescript('''
      CREATE TABLE usuarios_v210 (id TEXT, email TEXT, nome TEXT, papel TEXT, ativo INTEGER);
      CREATE TABLE companies (company_id TEXT, name TEXT, cnpj TEXT);
      CREATE TABLE analysis_v1 (id TEXT, company_id TEXT, kind TEXT, sha256 TEXT, plan_version TEXT, filename TEXT, result_json TEXT, created_at TEXT);
      CREATE TABLE razao_v14_contas (company_id TEXT, conta TEXT, classificacao TEXT, nome TEXT, inicio TEXT, fim TEXT, sha256 TEXT, filename TEXT,
        saldo_anterior TEXT, total_debito TEXT, total_credito TEXT, saldo_final TEXT, lancamentos_json TEXT, imported_at TEXT);
      CREATE TABLE bank_accounts (id TEXT, company_id TEXT, name TEXT, account_number TEXT, dominio_code TEXT);
      CREATE TABLE uploads (id TEXT, company_id TEXT, kind TEXT, sha256 TEXT, filename TEXT, bytes INTEGER, imported_at TEXT, metadata_json TEXT);
      CREATE TABLE extractions (company_id TEXT, upload_id TEXT, rows_json TEXT);
      CREATE TABLE v08_sources (id TEXT, company_id TEXT, kind TEXT, sha256 TEXT, filename TEXT, metadata_json TEXT, rows_json TEXT, imported_at TEXT);
      INSERT INTO usuarios_v210 VALUES ('adm1','francis02work@gmail.com','Rodrigo Francis','admin',1), ('m1','emily@x.com','Emily','membro',1);
      INSERT INTO companies VALUES ('c1','ASSOCIACAO TRISTAO DA CUNHA','21163811000183');
      INSERT INTO bank_accounts VALUES ('b1','c1','Banco do Brasil','31768-3','729');''')

    @contextmanager
    def _db():
        yield db
    monkeypatch.setattr(A, '_db', _db)
    sv = types.SimpleNamespace(servidor=lambda: True, usuario_da_sessao=lambda r: r.user, exige=lambda r, admin=False: r.user)
    import sys
    monkeypatch.setitem(sys.modules, 'usuarios_v210', sv)
    return db


ADM = {'id': 'adm1', 'email': 'francis02work@gmail.com', 'nome': 'Rodrigo Francis', 'papel': 'admin'}
MEM = {'id': 'm1', 'email': 'emily@x.com', 'nome': 'Emily', 'papel': 'membro'}


def _balancete(db, i, sha, criado, fim='31/12/2025', banco='1915.67', despesa='65272.40'):
    rows = [{'codigo': '729', 'classificacao': '1.1.10.200.03', 'descricao': 'BANCO DO BRASIL 31768-3', 'saldo_atual': banco, 'analitica': 'SIM'},
            {'codigo': '900', 'classificacao': '4.2.10.100.1', 'descricao': 'ALUGUEL DE IMOVEL', 'saldo_atual': despesa, 'analitica': 'SIM'}]
    db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', (i, 'c1', 'balancete', sha, 'p', f'bal_{i}.pdf',
               json.dumps({'rows': rows, 'metadata': {'start': '01/01/2025', 'end': fim}}), criado))


def test_cenario_1_e_5_admin_unico_recebe_acesso_e_pode_conceder_a_outro(amb):
    assert A.tem_acesso(Req('/auditor', user=ADM)) and A.portao(Req('/auditor', user=ADM)) is None
    assert not A.tem_acesso(Req('/auditor', user=MEM))
    asyncio.run(A.conceder('m1', Req('/api/auditor/acessos/m1', 'POST', {'conceder': True}, ADM)))
    assert A.tem_acesso(Req('/auditor', user=MEM))
    with pytest.raises(A.HTTPException):                       # membro com acesso não concede a ninguém
        asyncio.run(A.conceder('m1', Req('/x', 'POST', {'conceder': False}, MEM)))
    asyncio.run(A.conceder('m1', Req('/x', 'POST', {'conceder': False}, ADM)))
    assert not A.tem_acesso(Req('/auditor', user=MEM))
    A._schema(amb)                                              # retirar não "devolve" pela semente
    assert amb.execute('SELECT COUNT(*) FROM aud_acessos').fetchone()[0] == 1


@pytest.mark.parametrize('path', ['/auditor', '/api/auditor/trabalhos', '/api/auditor/documentos/x', '/api/auditor/papeis/x/xlsx', '/assets/auditor.js', '/assets/auditor.css'])
def test_cenario_3_usuario_comum_recebe_404_em_rota_e_arquivo(amb, path):
    assert A.e_rota_auditor(path)
    r = A.portao(Req(path, user=MEM))
    assert r is not None and r.status_code == 404
    with pytest.raises(A.HTTPException) as e:
        A._exige(Req(path, user=MEM))
    assert e.value.status_code == 404


def test_cenario_2_rotas_do_saldovera_nao_passam_pelo_portao(amb):
    for p in ('/conciliar', '/api/v22/company/c1/notas-xml', '/assets/nav.js', '/auditoria-fiscal'):
        assert not A.e_rota_auditor(p)
    assert A.portao(Req('/assets/auditor.js', user=None)).status_code == 404     # arquivo sem sessão
    assert A.portao(Req('/auditor', user=None)) is None                          # página sem sessão: vai para Entrar


def test_cenario_4_fontes_com_origem_versao_e_atualizacao_preservando_a_anterior(amb):
    _balancete(amb, 'bal1', 'aaa', '2026-01-10T10:00:00')
    amb.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?)', ('u1', 'c1', 'bank', 'eee', 'extrato_bb.pdf', 1, '2026-01-11T10:00:00',
                json.dumps({'bank_id': 'b1', 'start': '2025-12-01', 'end': '2025-12-31', 'saldo_final': '1915.67'})))
    tid = asyncio.run(A.criar_trabalho(Req('/api/auditor/trabalhos', 'POST', {'company_id': 'c1', 'data_base': '2025-12-31'}, ADM)))['id']
    disp = A.fontes_cliente('c1', Req('/x', user=ADM))['fontes']
    sel = [{'origem_tabela': f['origem_tabela'], 'origem_id': f['origem_id']} for f in disp]
    assert asyncio.run(A.aproveitar(tid, Req('/x', 'POST', {'fontes': sel}, ADM)))['aproveitadas'] == 2
    t = A.trabalho(tid, Req('/x', user=ADM))
    bal = next(f for f in t['fontes'] if f['tipo'] == 'balancete')
    assert bal['sha256'] == 'aaa' and bal['versao'] == 1 and bal['origem_id'] == 'bal1' and bal['versao_origem'] == '2026-01-10T10:00:00'
    # papéis automáticos
    pb = next(p for p in t['papeis'] if p['tipo'] == 'bancos')
    asyncio.run(A.salvar_papel(pb['id'], Req('/x', 'POST', {'gerar': True}, ADM)))
    assert A.papel(pb['id'], Req('/x', user=ADM))['resultado']['linhas'][0]['situacao'] == 'confere'
    pl = next(p for p in t['papeis'] if p['codigo'] == '50.1')
    asyncio.run(A.salvar_papel(pl['id'], Req('/x', 'POST', {'config': {'prefixos': ['4.2.10']}, 'gerar': True}, ADM)))
    assert A.papel(pl['id'], Req('/x', user=ADM))['resultado']['total_atual'] == '65272.40'
    # o cliente reimporta o balancete do mesmo período no Saldovera → versão nova sinalizada, nada muda sozinho
    _balancete(amb, 'bal2', 'bbb', '2026-02-01T09:00:00', despesa='70000.00')
    t = A.trabalho(tid, Req('/x', user=ADM))
    assert len(t['novas_versoes']) == 1 and A.papel(pl['id'], Req('/x', user=ADM))['resultado']['total_atual'] == '65272.40'
    r = A.atualizar_fonte(tid, t['novas_versoes'][0]['fonte_id'], Req('/x', 'POST', {}, ADM))
    assert r['versao'] == 2
    t = A.trabalho(tid, Req('/x', user=ADM))
    bals = [f for f in t['fontes'] if f['tipo'] == 'balancete']
    assert [(f['versao'], f['ativa'], f['sha256']) for f in bals] == [(1, 0, 'aaa'), (2, 1, 'bbb')]      # anterior guardada
    assert next(p for p in t['papeis'] if p['id'] == pl['id'])['desatualizado']
    asyncio.run(A.salvar_papel(pl['id'], Req('/x', 'POST', {'gerar': True}, ADM)))
    p = A.papel(pl['id'], Req('/x', user=ADM))
    assert p['resultado']['total_atual'] == '70000.00' and p['versao'] == 2 and p['versoes'][0]['versao'] == 1
    h = A.historico(tid, Req('/x', user=ADM))['historico']
    assert {x['acao'] for x in h} >= {'criar', 'aproveitar', 'gerar', 'atualizar versão'}


def test_materialidade_igual_ao_papel_103_do_escritorio():
    r = A.calcular_materialidade({'referencial': 'despesas', 'valor': '34.702.998,01', 'risco': 'Alto', 'percentual': '1.3'})
    assert (r['mg'], r['pm'], r['ct']) == ('451138.97', '315797.28', '22556.95')


def test_revisor_nao_revisa_o_proprio_papel_e_pontos_abertos_bloqueiam(amb):
    tid = asyncio.run(A.criar_trabalho(Req('/x', 'POST', {'company_id': 'c1', 'data_base': '2025-12-31'}, ADM)))['id']
    pid = A.trabalho(tid, Req('/x', user=ADM))['papeis'][0]['id']
    asyncio.run(A.salvar_papel(pid, Req('/x', 'POST', {'assinar': 'preparado'}, ADM)))
    with pytest.raises(A.HTTPException):
        asyncio.run(A.salvar_papel(pid, Req('/x', 'POST', {'assinar': 'revisado'}, ADM)))
    asyncio.run(A.conceder('m1', Req('/x', 'POST', {'conceder': True}, ADM)))
    asyncio.run(A._crud('aud_revisoes', ('papel_id', 'texto', 'resposta', 'resolvido_por', 'resolvido_em'))(tid, Req('/x', 'POST', {'papel_id': pid, 'texto': 'Falta carta'}, MEM)))
    with pytest.raises(A.HTTPException):
        asyncio.run(A.salvar_papel(pid, Req('/x', 'POST', {'assinar': 'revisado'}, MEM)))
