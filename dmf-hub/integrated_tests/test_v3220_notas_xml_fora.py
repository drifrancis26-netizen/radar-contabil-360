"""v3.0.220 (M-8) — teste HTTP da rota nova GET /api/v22/company/{cid}/notas-xml/fora.

Usa TestClient com o router de provisao_xml_v356, banco SQLite temporário em DMF_DATA_DIR
e _local substituído por no-op (o servidor real não é subido; os dados são fictícios).
"""
import json
import os
import sqlite3
import sys
import tempfile
from decimal import Decimal

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

TMP = tempfile.mkdtemp()
os.environ['DMF_DATA_DIR'] = TMP

import hub_api  # noqa: E402
import provisao_xml_v356 as X  # noqa: E402

hub_api._local = lambda request, mutating=True: None  # sem sessão/CSRF neste teste

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

CID = 'company_teste'


def _nota_xml(num, forn, total, cnpj='11111111000111', chave=None):
    return {'chave': chave or f'NFS{num}{cnpj}', 'modelo': 'NFS-e', 'numero': num, 'fornecedor': forn, 'fornecedor_cod': cnpj,
            'emissao': '2026-11-10', 'total': str(total), 'liquido': str(total), 'original': str(total), 'acrescimo': '0', 'desconto': '0',
            'descricao': 'SERVICO', 'impostos': [], 'parcelas': [], 'problemas': [], 'avisos': [], 'devolucao': False,
            'rateio': [{'perc': '100', 'valor': str(total), 'setor': '', 'setor_nome': ''}]}


def _setup():
    with hub_api._db() as db:
        import notas_mv_v353 as MV
        MV._tabelas(db)
        X._tabelas(db)
        db.execute("DELETE FROM notas_mv_arquivos_v353 WHERE company_id=?", (CID,))
        db.execute("DELETE FROM notas_xml_v356 WHERE company_id=?", (CID,))
        db.execute("DELETE FROM notas_mv_cfg_v353 WHERE company_id=?", (CID,))
        db.execute("INSERT OR REPLACE INTO companies VALUES (?,?,?,?)", (CID, '11111111000111', 'EMPRESA TESTE', '2026-12-08'))
        X._tabelas(db)
        db.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)',
                   (CID, 'sha1', 'R.pdf', '2026-11-01', '2026-11-30', 0, json.dumps({'empresa': 'T', 'inicio': '2026-11-01', 'fim': '2026-11-30', 'notas': []}), '2026-12-08'))
        fora = _nota_xml('11', 'BETA LTDA', '700.00', cnpj='22222222000122')
        dentro = _nota_xml('10', 'ALFA SERVICOS LTDA', '500.00')
        for n in (fora, dentro):
            db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, n['chave'], n['modelo'], n['emissao'], n['fornecedor_cod'],
                     json.dumps(n), 'x.zip', '2026-12-08'))
        db.execute('INSERT OR REPLACE INTO notas_mv_cfg_v353 VALUES (?,?)', (CID, json.dumps({'_so_mv': '1'})))
        # a nota 10 tem par no MV (entra); a 11 não tem (fica fora)
        mv = {'lancamento': '100', 'fornecedor_cod': '11111111000111', 'fornecedor': 'ALFA SERVICOS', 'tipo': 'NOTA FISCAL DE SERVICO',
              'numero': '10', 'emissao': '2026-11-10', 'liquido': '500.00', 'original': '500.00', 'acrescimo': '0', 'desconto': '0',
              'total': '500.00', 'descricao': '', 'observacoes': '', 'pagina': 1, 'impostos': [], 'parcelas': [], 'problemas': [],
              'devolucao': False, 'rateio': [{'perc': '100', 'valor': '500.00', 'setor': '34', 'setor_nome': 'X', 'conta_mv': '40', 'conta_mv_nome': 'E', 'custo': '1', 'custo_nome': 'M'}],
              'chave': '11111111000111|10|NOTA FISCAL DE SERVICO|2026-11-10|500.00'}
        db.execute('UPDATE notas_mv_arquivos_v353 SET dados=?, notas=1 WHERE company_id=? AND sha=?',
                   (json.dumps({'empresa': 'T', 'inicio': '2026-11-01', 'fim': '2026-11-30', 'notas': [mv]}), CID, 'sha1'))


def _client():
    app = FastAPI()
    app.include_router(X.router)
    return TestClient(app, raise_server_exceptions=False)


def test_fora_lista_so_a_nota_fora_com_motivo():
    _setup()
    r = _client().get(f'/api/v22/company/{CID}/notas-xml/fora', headers={'Host': 'localhost'})
    assert r.status_code == 200, r.text
    notas = r.json()['notas']
    assert [n['numero'] for n in notas] == ['11']
    assert 'Sem a mesma nota no relatório do MV' in notas[0]['motivo']
    assert notas[0]['fornecedor'] == 'BETA LTDA'


def test_fora_filtra_por_mes():
    _setup()
    c = _client()
    assert c.get(f'/api/v22/company/{CID}/notas-xml/fora?mes=2026-11', headers={'Host': 'localhost'}).json()['notas']
    assert c.get(f'/api/v22/company/{CID}/notas-xml/fora?mes=2026-10', headers={'Host': 'localhost'}).json()['notas'] == []
