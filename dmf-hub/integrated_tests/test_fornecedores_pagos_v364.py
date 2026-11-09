"""v3.0.64: favorecido no financeiro do MV, lote do banco (SISPAG) aberto por fornecedor e pago × em aberto."""
import json
import sqlite3
from decimal import Decimal as D

import pytest

import fornecedores_pagos_v364 as FP
from mv_extrato_v301 import separar_historico, completar_mv


@pytest.mark.parametrize('hist,op,pessoa,ref,doc', [
    ('REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 21660', 'pagamento', 'ALFA SERVICOS LTDA', '21660', ''),
    ('CONTA DE ADIANTAMENTO DE BETA DISTRIBUIDORA LTDA 27', 'adiantamento', 'BETA DISTRIBUIDORA LTDA', '27', ''),
    ('REF. A COMPRA/SERV. DE FABRICA DE PLACAS GAMA', 'pagamento', 'FABRICA DE PLACAS GAMA', '', ''),
    ('REF. A COMPRA/SERV. DE JOAO DA SILVA SANTOS 12345678909 104', 'pagamento', 'JOAO DA SILVA SANTOS', '104', '12345678909'),
    ('REF. A COMPRA/SERV. DE 11.222.333 MARIA DE SOUZA 889624906', 'pagamento', 'MARIA DE SOUZA', '889624906', '11222333'),
    ('CONTA DE ADIANTAMENTO DE CASA DELTA COMERCIO LTDACASA DELTA COMERCIO LTDA 57', 'adiantamento', 'CASA DELTA COMERCIO LTDA', '57', ''),
    ('REEMBOLSO FUNCIONARIO PEDRO ALVES', 'reembolso', 'PEDRO ALVES', '', ''),
    ('REEMBOLSO DR. FABIO LIMA', 'reembolso', 'FABIO LIMA', '', ''),
    ('ADIANTAMENTO SALARIO QUINZENA 08/2026', 'folha', '', '', ''),
    ('GUIA DAE', 'imposto', '', '', ''),
    ('TARIFA C/C SISPAG', 'tarifa', '', '', ''),
    ('AJUSTES FINANCEIROS ( - )', 'ajuste', '', '', ''),
    ('DESPESAS COM TRANSPORTE', '', '', '', ''),
])
def test_separa_favorecido_do_historico_do_mv(hist, op, pessoa, ref, doc):
    s = separar_historico(hist)
    assert (s['operacao'], s['pessoa'], s['referencia'], s['cpf_cnpj']) == (op, pessoa, ref, doc)


def test_completar_mv_descricao_curta_e_idempotente():
    rows = [{'descricao': 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 21660', 'valor': '-10,00'},
            {'descricao': 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA', 'valor': '-1,00'},
            {'descricao': 'GUIA DAE', 'valor': '-5,00'}, {'descricao': 'PIX QUALQUER', 'valor': '-1,00'}]
    assert completar_mv(rows) == 2
    assert rows[0]['descricao'] == 'PAGTO REF 21660' and rows[0]['pessoa'] == 'ALFA SERVICOS LTDA'
    assert rows[0]['historico_mv'].startswith('REF. A COMPRA') and rows[1]['descricao'] == 'PAGTO'
    assert rows[2]['operacao'] == 'imposto' and 'pessoa' not in rows[2] and rows[2]['descricao'] == 'GUIA DAE'
    assert 'operacao' not in rows[3]
    assert completar_mv(rows) == 0 and rows[0]['descricao'] == 'PAGTO REF 21660'


def _fin(*linhas):
    rows = [{'data': d, 'descricao': h, 'valor': v} for d, h, v in linhas]
    completar_mv(rows)
    return rows


def _nota(ch, forn, num, em, val, parcelas=()):
    return {'origem': 'XML', 'chave': ch, 'fornecedor': forn, 'numero': num, 'emissao': em, 'valor': D(val),
            'parcelas': [{'valor': D(v), 'vencimento': vc} for v, vc in parcelas]}


def test_estorno_do_mv_nao_conta_como_pagamento():
    pags, est = FP.pagamentos(_fin(('2026-08-14', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 289373', '-1452,92'),
                                   ('2026-08-14', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 289373', '1452,92'),
                                   ('2026-08-20', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 289373', '-1452,92')))
    assert est == 1 and len(pags) == 1 and pags[0]['data'] == '2026-08-20'


def test_cruzar_valor_centavos_parcela_soma_provavel_e_vencida():
    fin = _fin(('2026-08-18', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 1', '-24096,30'),
               ('2026-08-18', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 2', '-9385,00'),          # nota 9.384,98
               ('2026-08-20', 'REF. A COMPRA/SERV. DE BETA COMERCIO LTDA 3', '-500,00'),          # parcela 1 de 2
               ('2026-08-21', 'CONTA DE ADIANTAMENTO DE GAMA HOSPITALAR LTDA 4', '-100,00'),
               ('2026-08-21', 'CONTA DE ADIANTAMENTO DE GAMA HOSPITALAR LTDA 5', '-200,00'),      # 300 = 120 + 180
               ('2026-08-25', 'CONTA DE ADIANTAMENTO DE DELTA MEDICA LTDA 6', '-2659,65'),        # nota 2.684,65
               ('2026-08-26', 'REF. A COMPRA/SERV. DE EPSILON SEM NOTA LTDA', '-700,00'))
    provs = [_nota('n1', 'ALFA SERVICOS LTDA', '2483', '2026-08-17', '24096.30'),
             _nota('n2', 'ALFA SERVICOS LTDA', '2484', '2026-08-17', '9384.98'),
             _nota('n3', 'BETA COMERCIO LTDA EPP', '77', '2026-08-02', '1000.00', [('500.00', '2026-08-20'), ('500.00', '2026-09-20')]),
             _nota('n4', 'GAMA HOSPITALAR LTDA', '10', '2026-08-15', '120.00'),
             _nota('n5', 'GAMA HOSPITALAR LTDA', '11', '2026-08-16', '180.00'),
             _nota('n6', 'DELTA MEDICA LTDA', '8006', '2026-08-25', '2684.65'),
             _nota('n7', 'ZETA LTDA', '9', '2026-08-05', '50.00', [('50.00', '2026-08-15')]),
             _nota('n8', 'ZETA LTDA', '1', '2026-06-05', '70.00')]                                 # mês anterior, não paga agora
    pags, _ = FP.pagamentos(fin)
    c = FP.cruzar(provs, pags, '2026-08-01', '2026-08-31')
    p = {x['valor']: x for x in c['pagamentos']}
    n = {x['chave']: x for x in c['notas']}
    assert p[D('24096.30')]['notas'] == ['n1'] and p[D('9385.00')]['notas'] == ['n2'] and p[D('9385.00')]['diferenca'] == D('0.02')
    assert n['n3']['situacao'] == 'parcial' and n['n3']['aberto'] == D('500.00') and n['n3']['aviso'] == 'venceu em 20/08/2026 e não aparece paga no financeiro'
    assert {n['n4']['situacao'], n['n5']['situacao']} == {'paga'} and 'soma' in p[D('100.00')]['como']
    d = p[D('2659.65')]
    assert d['situacao'] == 'sem_nota' and d['provavel']['numero'] == '8006' and 'Adiantamento' in d['motivo'] and 'Provável: nota 8006' in d['motivo']
    assert p[D('700.00')]['situacao'] == 'sem_nota' and p[D('700.00')]['fornecedor'] == ''
    assert n['n7']['situacao'] == 'aberta' and n['n7']['aviso'].startswith('venceu em 15/08')
    assert 'n8' not in n                                    # nota antiga sem pagamento agora: não se afirma que está aberta
    r = FP.resumo(c)
    assert r['pago_sem_nota'] == D('3359.65') and r['adiantamentos_sem_nota'] == D('2659.65')
    assert r['em_aberto'] == D('500.00') + D('2684.65') + D('50.00') and r['vencidas'] == 2
    assert FP.planilha(dict(c, resumo=r), '2026-08-01', '2026-08-31')[:2] == b'PK'


def _sug(rows, valor):
    return {'bank_row': 0, 'date': '2026-08-31', 'amount': valor, 'finance_rows': rows, 'layer': 'FORNECEDOR', 'contra': '99',
            'status': 'SUGERIDO', 'history': 'SISPAG DIVERSOS', 'lines': [], 'reason': ''}


def test_lote_sispag_com_parte_sem_nota_fica_pendente_e_mostra_quem_recebeu():
    fin = _fin(('2026-08-31', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA', '-5500,00'),
               ('2026-08-31', 'REF. A COMPRA/SERV. DE BETA COMERCIO LTDA', '-2585,00'),
               ('2026-08-31', 'AJUSTES FINANCEIROS ( - )', '-65000,00'),
               ('2026-08-31', 'FOLHA SALARIO 08/2026', '-2499,00'))
    provs = [_nota('a', 'ALFA SERVICOS LTDA', '1', '2026-08-02', '5500.00')]
    pags, _ = FP.pagamentos(fin)
    s = _sug([0, 1, 2, 3], '-75584.00')
    FP.aplicar_lotes([s], fin, FP.cruzar(provs, pags, '2026-08-01', '2026-08-31'),
                     {'supplier_mode': 'unica', 'supplier_account': '200'}, [], '504')
    assert [x['pessoa'] for x in s['lote_fin']][:2] == ['ALFA SERVICOS LTDA', 'BETA COMERCIO LTDA']
    assert s['lote_fin'][0]['situacao'] == 'nota 1 provisionada' and s['lote_fin'][0]['conta'] == '200'
    assert s['lote_fin'][2]['operacao'] == 'ajuste sem favorecido'
    assert s['status'] == 'PENDENTE' and s['contra'] == '' and s['lines'] == []          # antes: o lote todo ia para Fornecedores
    assert 'pergunte ao cliente' in s['reason'] and '1 com nota provisionada' in s['reason']


def test_lote_sispag_todo_com_nota_sugere_desmembrado_por_fornecedor():
    fin = _fin(('2026-08-18', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 21660', '-24096,30'),
               ('2026-08-18', 'REF. A COMPRA/SERV. DE BETA COMERCIO LTDA 21680', '-9385,00'))
    provs = [_nota('a', 'ALFA SERVICOS LTDA', '2483', '2026-08-17', '24096.30'),
             _nota('b', 'BETA COMERCIO LTDA', '2484', '2026-08-17', '9385.00')]
    pags, _ = FP.pagamentos(fin)
    cr = FP.cruzar(provs, pags, '2026-08-01', '2026-08-31')
    s = _sug([0, 1], '-33481.30'); s['layer'] = 'PENDENTE'
    cad = [{'role': 'fornecedor', 'name': 'BETA COMERCIO LTDA', 'account_out': '201'}]
    FP.aplicar_lotes([s], fin, cr, {'supplier_mode': 'unica', 'supplier_account': '200'}, cad, '504')
    assert s['status'] == 'SUGERIDO' and s['layer'] == 'FORNECEDOR'
    assert [(p['conta'], p['valor']) for p in s['partes']] == [('200', '24096.30'), ('201', '9385.00')]
    assert all(l['credit'] == '504' for l in s['lines']) and s['partes'][0]['historico'] == 'PAGTO ALFA SERVICOS LTDA REF 21660'
    s2 = _sug([0, 1], '-33481.30')                         # mesma conta para todos: um lançamento só
    FP.aplicar_lotes([s2], fin, cr, {'supplier_mode': 'unica', 'supplier_account': '200'}, [], '504')
    assert s2['contra'] == '200' and s2['partes'] == [] and s2['lines'][0]['value'] == '33481.30'


def test_partes_motor_respeita_janela():
    provs = [_nota('a', 'ALFA', '1', '2026-01-10', '1'), _nota('b', 'BETA', '2', '2026-03-01', '1'), _nota('c', 'GAMA', '3', '2026-09-01', '1')]
    assert [p['parte_nome'] for p in FP.partes_motor(provs, '2026-08-01', '2026-08-31')] == ['BETA']


def test_calcular_le_o_financeiro_do_mv_guardado(monkeypatch):
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE v08_sources (id TEXT, company_id TEXT, metadata_json TEXT, rows_json TEXT)')
    rows = [{'data': '2026-08-18', 'descricao': 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 9', 'valor': '-10,00'}]   # importado antes da v3.0.64
    db.execute('INSERT INTO v08_sources VALUES (?,?,?,?)', ('f1', 'c1', json.dumps({'source': 'MV_EXTRATO_BANCARIO', 'start': '2026-08-01', 'end': '2026-08-31'}), json.dumps(rows)))
    db.execute('INSERT INTO v08_sources VALUES (?,?,?,?)', ('f2', 'c1', json.dumps({'source': 'OUTRO'}), '[]'))
    monkeypatch.setattr(FP, 'provisoes', lambda db, cid: [_nota('a', 'ALFA SERVICOS LTDA', '9', '2026-08-01', '10.00')])
    c = FP.calcular(db, 'c1', '2026-08-01', '2026-08-31')
    assert c['resumo']['pagas'] == 1 and c['fontes'][0]['id'] == 'f1'
    with pytest.raises(Exception):
        FP.calcular(db, 'c1', '2026-09-01', '2026-09-30')
    with pytest.raises(Exception):
        FP.calcular(db, 'c1', '2026-08-31', '2026-08-01')


def test_lote_desmembrado_com_centavos_do_banco_fecha_no_valor_do_banco():
    fin = _fin(('2026-08-18', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 1', '-24096,30'),
               ('2026-08-18', 'REF. A COMPRA/SERV. DE BETA COMERCIO LTDA 2', '-9385,00'))
    provs = [_nota('a', 'ALFA SERVICOS LTDA', '1', '2026-08-17', '24096.30'), _nota('b', 'BETA COMERCIO LTDA', '2', '2026-08-17', '9385.00')]
    pags, _ = FP.pagamentos(fin)
    cr = FP.cruzar(provs, pags, '2026-08-01', '2026-08-31')
    cad = [{'role': 'fornecedor', 'name': 'BETA COMERCIO LTDA', 'account_out': '201'}]
    s = _sug([0, 1], '-33481.29')                          # o banco debitou 1 centavo a menos
    FP.aplicar_lotes([s], fin, cr, {'supplier_mode': 'unica', 'supplier_account': '200'}, cad, '504')
    assert sum(D(p['valor']) for p in s['partes']) == D('33481.29') and s['partes'][0]['valor'] == '24096.29'
    assert 'Diferença de R$ -0,01' in s['reason']
    s = _sug([0, 1], '-33000.00')                          # diferença grande: não sugere
    FP.aplicar_lotes([s], fin, cr, {'supplier_mode': 'unica', 'supplier_account': '200'}, cad, '504')
    assert s['status'] == 'PENDENTE' and 'somam' in s['reason']
