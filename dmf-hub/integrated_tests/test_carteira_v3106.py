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


def test_excel_da_carteira_com_quem_exportou_e_cores():
    """v3.0.107: Excel no padrão Saldovera — cabeçalho com usuário e data, uma aba por rotina, cor pela situação."""
    cfg = json.loads(json.dumps(C.PADRAO)); cfg['inicio'] = '2026-01'
    emps, _ = C.ler_planilha(_planilha(), cfg)
    for i, e in enumerate(emps):
        e['id'] = f'e{i}'
    st = {'e0': {'fechamento': {'2026-01': ['FECHADO', 'conferido', 'EMILY', 'x'], '2026-02': ['EM ANDAMENTO', '', 'EMILY', 'x']}}}
    sits = C._situacoes(cfg, emps, st, {}, 2026, cfg['inicio'])
    assert sits[('e0', 'fechamento', '2026-01')][:2] == ('FECHADO', 'ok') and sits[('e0', 'fechamento', '2026-02')][1] == 'and'
    assert sits[('e0', 'fechamento', '2026-03')][3] is True                         # passou do prazo sem concluir
    quando = datetime(2026, 11, 11, 14, 5)
    wb = openpyxl.load_workbook(io.BytesIO(C.planilha_carteira(cfg, emps, sits, {}, 2026, 'Emily Oliveira', quando, 'responsável Cintia')))
    assert wb.sheetnames[:3] == ['Resumo', 'Empresas', 'Fechamento contábil']
    for ws in wb.worksheets:
        assert ws['B5'].value == 'Emily Oliveira' and ws['B6'].value == '11/11/2026 às 14:05' and ws['B7'].value == 'responsável Cintia'
        assert ws['A2'].fill.fgColor.rgb.endswith('0F4C5C')
    f = wb['Fechamento contábil']
    assert f['E10'].value == 'jan' and f['B11'].value == 'ALFA LTDA'
    assert f['E11'].value == 'FECHADO' and f['E11'].fill.fgColor.rgb.endswith('E5F4EC') and f['E11'].font.name == 'Segoe UI'
    assert f['E11'].comment and 'conferido' in f['E11'].comment.text
    assert f['F11'].fill.fgColor.rgb.endswith('E9F1FA')
    assert f.freeze_panes == 'C11' and f.auto_filter.ref.startswith('A10:')


def test_cnpj_da_fonte_pagadora():
    assert C.cnpj_valido('60.701.190/0001-04') and C.cnpj_valido('11222333000181')
    assert not C.cnpj_valido('60701190000105') and not C.cnpj_valido('11111111111111') and not C.cnpj_valido('123')
