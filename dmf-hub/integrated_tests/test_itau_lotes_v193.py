"""v1.9.3 — extrato Itaú (Lançamentos do período), Gerente MAX com outro cabeçalho, lote do dia,
CNPJ da própria empresa e modo só financeiro com conferência dia a dia.

Os PDFs aqui são SINTÉTICOS (gerados com reportlab no mesmo layout de colunas dos originais), para não
distribuir dados de cliente. O teste com os PDFs reais da SC AGRO é opcional (DMF_TEST_DOCUMENTS)."""
import io
import json
import os
from pathlib import Path

import pytest

from test_v109_motor import client, PARAMS  # noqa: F401  (fixture: empresa 'a', CNPJ 11.222.333/0001-81)

rl = pytest.importorskip('reportlab')


# ------------------------------------------------------------------ PDFs sintéticos

def _itau_pdf(saldo_dia_03='2.200,00', cnpj='11.222.333/0001-81'):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); W, H = 595.275, 841.875
    c = canvas.Canvas(buf, pagesize=(W, H)); c.setFont('Helvetica', 8)
    at = lambda x, top, t: c.drawString(x, H - top - 8, t)
    rt = lambda x, top, t: c.drawRightString(x, H - top - 8, t)
    at(34, 87, 'EMPRESA TESTE'); at(120, 87, 'CNPJ'); at(142, 87, cnpj); at(436, 87, 'Agência'); at(470, 87, '8885'); at(493, 87, 'Conta'); at(519, 87, '0099786-9')
    at(34, 181, 'Lançamentos do período: 01/08/2026 até 31/08/2026')
    at(35, 207, 'Data'); at(86, 207, 'Lançamentos'); at(222, 207, 'Razão Social'); at(359, 207, 'CNPJ/CPF'); rt(505, 207, 'Valor (R$)'); rt(558, 207, 'Saldo (R$)')
    at(35, 220, '31/07/2026'); at(86, 220, 'SALDO ANTERIOR'); rt(558, 220, '1.000,00')
    at(35, 233, '03/08/2026'); at(86, 233, 'PIX RECEBIDO FULANO03/08'); at(222, 233, 'FULANO DE TAL'); at(359, 233, '123.456.789-09'); rt(505, 233, '500,00')
    at(222, 246, 'PRODUTOS ALIMENTICIOS')                       # nome em 3 linhas em volta da data
    at(35, 256.6, '03/08/2026'); at(86, 256.6, 'RECEBIMENTOS'); at(222, 256.6, 'ORLANDIA S A COMERCIO E'); at(359, 256.6, '53.309.845/0001-20'); rt(505, 256.6, '1.000,00')
    at(222, 267.2, 'INDUSTRIA')
    at(35, 280, '03/08/2026'); at(86, 280, 'PIX RECEBIDO EMPRESA03/08'); at(222, 280, 'EMPRESA TESTE LTDA'); at(359, 280, '11.222.333/0002-62'); rt(505, 280, '50,00')
    at(35, 293, '03/08/2026'); at(86, 293, 'SISPAG FORNECEDORES'); rt(505, 293, '-350,00')
    at(35, 306, '03/08/2026'); at(86, 306, 'SALDO TOTAL DISPONÍVEL DIA'); rt(558, 306, saldo_dia_03)
    at(35, 319, '04/08/2026'); at(86, 319, 'TAR PIX PGTO TRANSF'); rt(505, 319, '-1,00')
    at(35, 332, '04/08/2026'); at(86, 332, 'SALDO TOTAL DISPONÍVEL DIA'); rt(558, 332, '2.199,00')
    at(34, 360, 'aviso: Os saldos acima são baseados nas informações disponíveis. www.itau.com.br/empresas')
    c.showPage(); c.save()
    return buf.getvalue()


def _gmx_pdf(cnpj='11.222.333/0001-81', conta='ITAU|8885|99786-9 BA'):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); W, H = 842.01, 595.4
    c = canvas.Canvas(buf, pagesize=(W, H)); c.setFont('Helvetica', 7)
    at = lambda x, top, t: c.drawString(x, H - top - 7, t)
    rt = lambda x, top, t: c.drawRightString(x, H - top - 7, t)
    at(176, 17, 'EMPRESA TESTE - BA'); at(176, 28, 'ROD BR 020, KM 197 - ZONA RURAL'); at(176, 63, f'CNPJ: {cnpj} IE: 1')
    at(301, 91, 'Extrato de Movimentação Financeira'); at(353, 110, 'Período de 01/08/2026 à 31/08/2026'); at(32, 126, conta)
    for x, t in ((69, 'Data'), (97, 'Descrição'), (370, 'Pessoa'), (514, 'Forma Pagto'), (625, 'Crédito'), (700, 'Débito'), (778, 'Saldo')):
        at(x, 139, t)
    at(98, 154, 'SALDO ANTERIOR'); rt(800, 154, '1.000,00')
    linhas = [('03/08/2026', 'FATURA Nº 00944 REF. DOCUMENTOS: 1', 'ALFA ALIMENTOS S/A', 'TRANSFERENCIA', '1.000,00', '0,00', '2.000,00'),
              ('03/08/2026', 'SALDO FRETE Nº 08911', 'TRANSPORTADOR', 'TRANSFERENCIA', '0,00', '300,00', '1.699,99'),   # saldo andou 300,01
              ('03/08/2026', 'PEDAGIO SEM PARAR', 'SEM PARAR', 'DEBITO EM CON', '0,00', '100,00', '1.599,99')]
        # sem linha de valor ambíguo: 3 colunas numéricas sempre preenchidas
    for i, (d, desc, p, f, cr, db, s) in enumerate(linhas):
        top = 168 + 13 * i
        at(42, top, d); at(98, top, desc); at(370, top, p); at(514, top, f); rt(660, top, cr); rt(735, top, db); rt(800, top, s)
    at(651, 260, 'Saldo Anterior: 1.000,00'); at(650, 272, 'Total Créditos: 1.000,00'); at(650, 284, 'Total Débitos: 400,00'); at(650, 296, 'Saldo Atual: 1.599,99')
    at(134, 570, 'GERENTE MAX - O seu gerente do futuro... Página 1 de 1')
    c.showPage(); c.save()
    return buf.getvalue()


# ------------------------------------------------------------------ leitores

def test_itau_le_nomes_em_varias_linhas_e_confere_saldo_diario():
    from hub_imports import parse_bank_pdf, identify_document
    raw = _itau_pdf()
    assert identify_document(raw, 'x.pdf')['kind'] == 'bank'
    r = parse_bank_pdf(raw)
    m = r['metadata']
    assert m['adapter'] == 'itau_lancamentos_v1' and m['compe'] == '341' and m['branch'] == '8885' and m['account'] == '0099786-9'
    assert m['saldo_anterior'] == {'data': '2026-07-31', 'valor': '1000,00'}
    assert m['saldo_final'] == {'data': '2026-08-04', 'valor': '2199,00'}
    assert [x['valor'] for x in r['rows']] == ['500,00', '1000,00', '50,00', '-350,00', '-1,00']
    assert r['rows'][1]['favorecido'] == 'PRODUTOS ALIMENTICIOS ORLANDIA S A COMERCIO E INDUSTRIA'
    assert r['rows'][1]['cnpj_cpf'] == '53.309.845/0001-20'
    assert 'conferidos: 2 de 2' in m['warnings'][0]


def test_itau_bloqueia_quando_saldo_do_dia_nao_fecha():
    from hub_imports import parse_bank_pdf
    with pytest.raises(ValueError, match='saldo diário não fecha'):
        parse_bank_pdf(_itau_pdf(saldo_dia_03='2.300,00'))


def test_gerente_max_com_endereco_sem_rua_e_conta_banco_agencia():
    from finance_gerente_max import parse_gerente_max
    r = parse_gerente_max(_gmx_pdf())
    m = r['metadata']
    assert m['company_detected'] == 'EMPRESA TESTE - BA'
    assert (m['bank_printed'], m['branch_printed'], m['account_printed'], m['account']) == ('ITAU', '8885', '99786-9', '997869')
    assert m['saldo_anterior_impresso'] == '1000,00' and len(r['rows']) == 3
    # o saldo do relatório andou 300,01 no frete impresso como 300,00: aviso, valor mantido
    assert m['arredondamento_linhas'] == 1 and m['arredondamento_total'] == '-0,01'
    assert r['rows'][1]['valor'] == '-300,00' and r['rows'][1]['diferenca_saldo'] == '-0,01'
    assert any('1 lançamento(s) com valor impresso diferente' in w for w in m['warnings'])
    assert any('saldo anterior 1000,00' in w for w in m['warnings'])


# ------------------------------------------------------------------ confronto: lote do dia

def test_lote_do_dia_fecha_sispag_com_muitos_titulos():
    from reconciliation_residual_v108 import sugerir_residuais
    d = '2026-08-03'
    banco = [{'row': 0, 'date': d, 'amount': '-1000'}]
    fin = [{'row': i, 'date': d, 'amount': v} for i, v in enumerate(['-100', '-110', '-120', '-130', '-140', '-150', '-125', '-125.02'])]
    s = sugerir_residuais(banco, fin)
    assert [x['tipo'] for x in s] == ['LOTE_DO_DIA'] and len(s[0]['finance_rows']) == 8 and s[0]['diferenca'] == '0.02'


def test_lote_do_dia_usa_valores_repetidos_ambiguos():
    """10 pedágios de 200 no banco e 1 de 200 + 1 de 1.800 no financeiro, no mesmo dia."""
    from reconciliation_residual_v108 import sugerir_residuais
    d = '2026-08-18'
    amb = [{'date': d, 'amount': '-200', 'bank_rows': list(range(10)), 'finance_rows': [0]}]
    s = sugerir_residuais([], [{'row': 1, 'date': d, 'amount': '-1800'}], ambiguos=amb)
    assert len(s) == 1 and s[0]['tipo'] == 'LOTE_DO_DIA' and len(s[0]['bank_rows']) == 10 and s[0]['diferenca'] == '0'


def test_lote_nao_junta_dia_que_nao_fecha():
    from reconciliation_residual_v108 import sugerir_residuais
    d = '2026-08-03'
    fin = [{'row': i, 'date': d, 'amount': v} for i, v in enumerate(['-100', '-110', '-120', '-130', '-140', '-150', '-125', '-125'])]
    assert sugerir_residuais([{'row': 0, 'date': d, 'amount': '-1500'}], fin) == []


# ------------------------------------------------------------------ classificação pelo CNPJ da contraparte

def test_cnpj_da_propria_empresa_sugere_transferencia_salvo_se_o_financeiro_diz_outra_coisa():
    from classifier_v109 import classificar
    mov = [{'data': '2026-08-03', 'valor': '50,00', 'descricao': 'PIX RECEBIDO EMPRESA03/08', 'favorecido': 'EMPRESA TESTE LTDA', 'cnpj_cpf': '11.222.333/0002-62'},
           {'data': '2026-08-03', 'valor': '70,00', 'descricao': 'PIX RECEBIDO EMPRESA03/08', 'favorecido': 'EMPRESA TESTE LTDA', 'cnpj_cpf': '11.222.333/0001-81'}]
    fin = [{'pessoa': 'ASA INDUSTRIA', 'descricao': 'FATURA 944', 'forma_pagamento': 'TRANSFERENCIA BANCARIA'},
           {'pessoa': 'ASA INDUSTRIA', 'descricao': 'FATURA 945', 'forma_pagamento': 'BOLETO'}]
    params = {'transit_account': '2237', 'client_account': '504'}
    a = classificar(mov, '9', {}, fin, params, empresa={'name': 'EMPRESA TESTE LTDA', 'cnpj': '11222333000181'})
    assert [x['layer'] for x in a] == ['TRANSFERENCIA', 'TRANSFERENCIA'] and a[0]['contra'] == '2237' and 'raiz' in a[0]['reason']
    b = classificar(mov, '9', {0: [0], 1: [1]}, fin, params, empresa={'name': 'EMPRESA TESTE LTDA', 'cnpj': '11222333000181'})
    # financeiro diz que é a fatura de um cliente; "TRANSFERENCIA" como forma de pagamento não muda isso
    assert b[0]['layer'] != 'TRANSFERENCIA' and b[1]['layer'] != 'TRANSFERENCIA'
    fin_t = [{'pessoa': 'TRANSFERENCIA ENTRE CONTAS', 'descricao': 'TRANSFERENCIA ENTRE CONTAS PIAUI ITAU PARA BAHIA ITAU'}]
    c = classificar(mov[:1], '9', {0: [0]}, fin_t, params, empresa={'name': 'EMPRESA TESTE LTDA', 'cnpj': '11222333000181'})
    assert c[0]['layer'] == 'TRANSFERENCIA'


# ------------------------------------------------------------------ rotas: vínculo do Gerente MAX e extrato Itaú

def _conta_itau(nome='Itaú', compe='341'):
    from hub_api import _db
    with _db() as db:
        db.execute("UPDATE bank_accounts SET name=?,compe=?,branch='8885',account_number='0099786-9' WHERE id='bk'", (nome, compe))


def test_gerente_max_vincula_conta_itau_com_zeros_e_recusa_banco_errado(client):
    t, h = client
    _conta_itau()
    r = t.post('/api/v4/company/a/sources/finance', files={'file': ('gmx.pdf', _gmx_pdf())},
               data={'confirm_company': 'true', 'bank_id': 'bk', 'confirm_bank_link': 'true'}, headers=h)
    assert r.status_code == 200 and r.json()['metadata']['bank_id'] == 'bk'
    _conta_itau(nome='Santander', compe='033')
    r = t.post('/api/v4/company/a/sources/finance', files={'file': ('gmx2.pdf', _gmx_pdf(conta='ITAU|8885|99786-9 MT'))},
               data={'confirm_company': 'true', 'bank_id': 'bk', 'confirm_bank_link': 'true'}, headers=h)
    assert r.status_code == 409 and 'ITAU' in r.json()['detail']


def test_extrato_itau_importa_e_guarda_saldo_final(client):
    t, h = client
    _conta_itau()
    raw = _itau_pdf()
    p = t.post('/api/v3/company/a/upload', files={'file': ('itau.pdf', raw)}, data={'kind': 'bank', 'bank_id': 'bk', 'action': 'preview'}, headers=h)
    assert p.status_code == 200, p.text
    s = t.post('/api/v3/company/a/upload', files={'file': ('itau.pdf', raw)}, data={'kind': 'bank', 'bank_id': 'bk', 'confirmed_hash': p.json().get('sha256', '')}, headers=h)
    assert s.status_code == 200 and s.json()['metadata']['saldo_final']['valor'] == '2199,00'


# ------------------------------------------------------------------ modo só financeiro: centavos e dia a dia

def test_so_financeiro_usa_saldo_anterior_impresso_e_marca_centavos(client):
    t, h = client
    _conta_itau()
    r = t.post('/api/v4/company/a/sources/finance', files={'file': ('gmx.pdf', _gmx_pdf())},
               data={'confirm_company': 'true', 'bank_id': 'bk', 'confirm_bank_link': 'true'}, headers=h)
    fid = r.json()['source_id']
    c = t.post('/api/v17/company/a/financeiro-unico', json={'finance_source_id': fid, 'saldo_final': {'valor': '1.599,99'}},
               headers=h).json()['conferencia']
    # 1.000 (impresso) + 1.000 - 300 - 100 = 1.600,00; banco 1.599,99
    assert c['saldo_inicial'] == '1000.00' and c['saldo_inicial_origem'] == 'financeiro'
    assert c['status'] == 'centavos' and c['diferenca'] == '-0.01' and c['explicado_arredondamento'] == '-0.01'


# ------------------------------------------------------------------ PDFs reais (opcional)

REF = Path(os.environ.get('DMF_TEST_DOCUMENTS', '/nonexistent'))


def test_scagro_reais_todos_os_movimentos_pareados():
    banco, fin = REF / 'BAHIA_ITAU_AGOSTO_PDF.pdf', REF / 'ITAU_MTZ_99786-9.pdf'
    if not (banco.exists() and fin.exists()):
        pytest.skip('PDFs reais da SC AGRO são externos; defina DMF_TEST_DOCUMENTS')
    from bank_adapters import itau_lancamentos
    from finance_gerente_max import parse_gerente_max
    from hub_review_v107 import _build
    b = itau_lancamentos(banco.read_bytes()); f = parse_gerente_max(fin.read_bytes())
    assert len(b['rows']) == 499 and b['metadata']['saldo_final']
    assert len(f['rows']) == 1924 and f['metadata']['saldo_anterior_impresso'] == b['metadata']['saldo_anterior']['valor']
    r = _build(b['rows'], f['rows'])
    gb = {g['bank_row'] for g in r['groups']} | {x for g in r['residual'] for x in g['bank_rows']}
    gf = {i for g in r['groups'] for i in g.get('finance_rows', [])} | {x for g in r['residual'] for x in g['finance_rows']}
    assert not [x for x in r['only_bank'] if x['row'] not in gb]
    assert not [x for x in r['only_finance'] if x['row'] not in gf]
