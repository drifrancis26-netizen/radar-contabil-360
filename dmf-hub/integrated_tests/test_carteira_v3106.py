"""v3.0.106 (dados fictícios): Carteira da equipe — planilha, regras de rotina, troca de responsável, automático do
Saldovera e receita financeira."""
import io
import json
import sqlite3
from datetime import datetime

import pytest

pytest.importorskip('fastapi')
openpyxl = pytest.importorskip('openpyxl')

import carteira_v3106 as C  # noqa: E402
import ferramentas_v301 as FE  # noqa: E402


def _planilha():
    wb = openpyxl.Workbook(); g = wb.active; g.title = 'GERAL'
    g.append(['  CONTROLE ESTRATÉGICO DE CARTEIRA 2026'])
    g.append(['CNPJ / CPF', 'COD', 'EQUIPE', 'RESPONSÁVEL', 'GRUPO', 'EMPRESAS', 'MATRIZ/FILIAL', 'MOVIMENTO FISCAL 2026', 'REGIME TRIBUTARIO', 'OBSERVAÇÕES'])
    g.append(['11222333000181', 10, 'X', 'MARCOS', 'GRUPO - A', 'ALFA LTDA', 'Matriz', 'COM MOVIMENTO', 'Lucro Real', None])
    g.append(['11222333000262', 11, 'X', 'JEFERSON', 'GRUPO - A', 'ALFA LTDA', 'Filial', 'COM MOVIMENTO', 'Lucro Real', None])
    g.append(['99888777000166', 12, 'X', 'ADRIANO', None, 'BETA LTDA', 'Matriz', 'BAIXADA', 'Simples Nacional', 'NÃO É MAIS CLIENTE'])
    f = wb.create_sheet('FECHAMENTO'); f.append([]); f.append([])
    f.append(['CNPJ / CPF', 'COD', 'EQUIPE', 'RESPONSÁVEL', 'GRUPO', 'EMPRESAS', 'MATRIZ/FILIAL', 'MOV', 'REGIME', datetime(2026, 1, 1), datetime(2026, 2, 1)])
    f.append(['11222333000181', 10, 'X', 'MARCOS', 'GRUPO - A', 'ALFA LTDA', 'Matriz', '', '', 'FECHADO', 'qualquer'])
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def test_planilha_troca_marcos_e_regras():
    cfg = json.loads(json.dumps(C.PADRAO))
    emps, sts = C.ler_planilha(_planilha(), cfg)
    assert [e['responsavel'] for e in emps] == ['CINTIA', 'JEFERSON', 'ADRIANO']
    assert emps[2]['ativa'] is False and emps[0]['regime'] == 'LUCRO REAL'
    assert sts == [{'doc': '11222333000181', 'nome': 'ALFA LTDA', 'obrig': 'fechamento', 'comp': '2026-01', 'status': 'FECHADO'}]
    ob = {o['k']: o for o in cfg['obrigacoes']}
    assert C.aplica(ob['fechamento'], emps[0]) and not C.aplica(ob['fechamento'], emps[1])      # só matriz
    assert C.aplica(ob['rf_lr'], emps[0]) and not C.aplica(ob['rf_lp'], emps[0])                # pelo regime
    assert not C.aplica(ob['fiscal'], emps[2])                                                   # fora da carteira


def test_ferramenta_so_para_quem_for_liberada():
    assert 'carteira' in FE.PADRAO_DESLIGADA and FE.ferramenta_do_caminho('/carteira') == 'carteira'
    assert FE.ferramenta_do_caminho('/api/v31/carteira/status') == 'carteira'


def test_vinculo_filial_pela_matriz_e_periodo_trimestral():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE companies (company_id TEXT, cnpj TEXT, name TEXT, created_at TEXT)')
    db.execute("INSERT INTO companies VALUES ('company_11222333000181','11222333000181','ALFA LTDA','x')")
    v = C.vinculos(db, [{'id': 'a', 'doc': '11222333000181'}, {'id': 'b', 'doc': '11222333000262'}, {'id': 'c', 'doc': '12345678901'}])
    assert v['a'] == {'cid': 'company_11222333000181', 'nome': 'ALFA LTDA'} and v['b']['pela_matriz'] and 'c' not in v
    assert C._periodo({'per': 'trimestral'}, '2026-10') == ['2026-10', '2026-11', '2026-12'] and C._periodo({'per': 'mensal'}, '2026-03') == ['2026-03']
    assert str(C._dec('1.234,56')) == '1234.56' and str(C._dec('500')) == '500.00'
