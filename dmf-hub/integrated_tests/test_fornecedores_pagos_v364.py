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


def _sug(rows, valor, layer='REGRA'):
    return {'bank_row': 0, 'date': '2026-08-31', 'amount': valor, 'finance_rows': rows, 'layer': layer, 'contra': '99',
            'status': 'SUGERIDO', 'history': 'SISPAG DIVERSOS', 'lines': [], 'reason': '', 'description': 'SISPAG DIVERSOS'}


def _por_linha(fin, provs, regras=(), cad=()):
    """O que o motor faz: cada linha do financeiro do lote classificada sozinha (classificar de verdade)."""
    from classifier_v109 import classificar, Partes
    sub = classificar(fin, '504', {k: [k] for k in range(len(fin))}, fin, {'supplier_mode': 'unica', 'supplier_account': '2101', 'saved': True},
                      list(cad), Partes([]), Partes(FP.partes_motor(provs, '2026-08-01', '2026-08-31')), list(regras), [], {'name': 'HOSPITAL X', 'cnpj': ''}, {})
    return {k: x for k, x in enumerate(sub)}


SISPAG = (('2026-08-31', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA', '-5500,00'),
          ('2026-08-31', 'REF. A COMPRA/SERV. DE BETA COMERCIO LTDA', '-2585,00'),
          ('2026-08-31', 'FOLHA SALARIO 08/2026', '-2499,00'),
          ('2026-08-31', 'AJUSTES FINANCEIROS ( - )', '-65000,00'))


def test_sispag_vira_um_lancamento_por_linha_do_financeiro():
    fin = _fin(*SISPAG)
    provs = [_nota('a', 'ALFA SERVICOS LTDA', '1', '2026-08-02', '5500.00'), _nota('b', 'BETA COMERCIO LTDA', '7', '2026-08-03', '2585.00')]
    regras = [{'id': 'r1', 'pattern': 'FOLHA', 'account': '2201', 'sign': '-', 'label': 'FOLHA'},
              {'id': 'r2', 'pattern': 'AJUSTES FINANCEIROS', 'account': '3999', 'sign': '-'}]
    pags, _ = FP.pagamentos(fin)
    s = _sug([0, 1, 2, 3], '-75584.00')               # antes: a regra FOLHA mandava o lote INTEIRO para a conta da folha
    FP.desmembrar_lotes([s], fin, _por_linha(fin, provs, regras), FP.cruzar(provs, pags, '2026-08-01', '2026-08-31'), '504')
    assert s['layer'] == 'LOTE' and s['status'] == 'SUGERIDO'
    assert [(p['conta'], p['valor']) for p in s['partes']] == [('2101', '5500.00'), ('2101', '2585.00'), ('2201', '2499.00'), ('3999', '65000.00')]
    assert all(l['credit'] == '504' for l in s['lines']) and len(s['lines']) == 4
    assert s['partes'][0]['historico'].startswith('ALFA SERVICOS LTDA') and s['lote_fin'][0]['situacao'] == 'nota 1 provisionada'
    assert [p['camada'] for p in s['lote_fin']] == ['FORNECEDOR', 'FORNECEDOR', 'REGRA', 'REGRA']


def test_sispag_com_linha_sem_conta_fica_para_completar():
    fin = _fin(*SISPAG)
    provs = [_nota('a', 'ALFA SERVICOS LTDA', '1', '2026-08-02', '5500.00')]
    pags, _ = FP.pagamentos(fin)
    s = _sug([0, 1, 2, 3], '-75584.00', layer='FORNECEDOR')
    FP.desmembrar_lotes([s], fin, _por_linha(fin, provs), FP.cruzar(provs, pags, '2026-08-01', '2026-08-31'), '504')
    assert s['status'] == 'PENDENTE' and s['contra'] == '' and s['partes'] == [] and s['layer'] == 'LOTE'
    assert [p['conta'] for p in s['lote_fin']] == ['2101', '', '', '']          # cada linha guarda a sua sugestão
    assert '1 com conta sugerida, 3 sem conta' in s['reason'] and 'BETA COMERCIO LTDA R$ 2.585,00' in s['reason']
    assert s['lote_fin'][3]['situacao'] == 'sem favorecido' and s['lote_fin'][1]['situacao'] == 'sem nota provisionada'


def test_lote_do_mesmo_fornecedor_numa_conta_so_e_camadas_que_nao_se_mexem():
    fin = _fin(('2026-08-18', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 21660', '-24096,30'),
               ('2026-08-18', 'REF. A COMPRA/SERV. DE ALFA SERVICOS LTDA 21680', '-9385,00'))
    provs = [_nota('a', 'ALFA SERVICOS LTDA', '2483', '2026-08-17', '24096.30'), _nota('b', 'ALFA SERVICOS LTDA', '2484', '2026-08-17', '9384.98')]
    sub = _por_linha(fin, provs)
    s = _sug([0, 1], '-33481.29', layer='PENDENTE')   # o banco debitou 1 centavo a menos
    FP.desmembrar_lotes([s], fin, sub, None, '504')
    assert s['contra'] == '2101' and s['partes'] == [] and s['lines'][0]['value'] == '33481.29' and s['status'] == 'SUGERIDO'
    for layer in ('GRUPO', 'TRANSFERENCIA'):
        g = _sug([0, 1], '-33481.29', layer=layer); FP.desmembrar_lotes([g], fin, sub, None, '504')
        assert g['layer'] == layer and 'lote_fin' not in g
    um = _sug([0], '-24096.30', layer='PENDENTE'); FP.desmembrar_lotes([um], fin, sub, None, '504')
    assert um['layer'] == 'PENDENTE'                  # uma linha só não é lote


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
    sub = {0: {'contra': '200', 'layer': 'FORNECEDOR', 'history': 'ALFA'}, 1: {'contra': '201', 'layer': 'FORNECEDOR', 'history': 'BETA'}}
    s = _sug([0, 1], '-33481.29')
    FP.desmembrar_lotes([s], fin, sub, None, '504')
    assert sum(D(p['valor']) for p in s['partes']) == D('33481.29') and s['partes'][0]['valor'] == '24096.29'
    assert s['lote_fin'][0]['ajuste_centavos'] == '-0.01'
    s = _sug([0, 1], '-33000.00')                          # diferença grande: não sugere
    FP.desmembrar_lotes([s], fin, sub, None, '504')
    assert s['status'] == 'PENDENTE' and 'somam' in s['reason']
