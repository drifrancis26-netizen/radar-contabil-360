"""v1.9 — fechamento do mês: checklist, saldo do banco × Balancete, carteira e busca em todas as fontes.
Dados sintéticos (reaproveita a empresa de teste do motor contábil)."""
import json

from test_v109_motor import client  # noqa: F401  (fixture: empresa 'a', extrato de julho/2026, financeiro, notas)

import fechamento_v19 as F
from hub_imports import parse_bank_ofx


def _balancete(db, rid, fim, saldo_banco):
    import hub_v1
    hub_v1.tables(db)
    reg = {'metadata': {'start': '01/07/2026', 'end': fim}, 'rows': [
        {'codigo': '9', 'classificacao': '1.1.1.02.002', 'descricao': 'BANCO TESTE', 'saldo_anterior_relatorio': '0', 'debito': '0', 'credito': '0', 'saldo_atual': saldo_banco, 'analitica': 'SIM'}]}
    db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', (rid, 'a', 'balancete', rid * 8, 'v', rid + '.pdf', json.dumps(reg), '2026-08-05'))


def _saldo_no_extrato(db, valor, data='2026-07-31'):
    meta = json.loads(db.execute("SELECT metadata_json FROM uploads WHERE id='up'").fetchone()[0])
    meta['daily_balances'] = [{'data': '2026-07-12', 'valor': '1,00'}, {'data': data, 'valor': valor}]
    db.execute("UPDATE uploads SET metadata_json=? WHERE id='up'", (json.dumps(meta),))


def test_interpretar_valor_ou_texto():
    assert F.interpretar('4.725,00') == (472500, [])
    assert F.interpretar('R$ 4725,5') == (472550, [])
    assert F.interpretar('4725') == (472500, [])
    assert F.interpretar('4725.30') == (472530, [])
    assert F.interpretar('Nutrane nf 12061') == (None, ['NUTRANE', 'NF', '12061'])


def test_ofx_guarda_o_saldo_final_do_banco():
    raw = (b'<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKACCTFROM><BANKID>033<ACCTID>123</BANKACCTFROM><BANKTRANLIST>'
           b'<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260710<TRNAMT>-10.00<FITID>1<MEMO>TARIFA</STMTTRN></BANKTRANLIST>'
           b'<LEDGERBAL><BALAMT>1234.56<DTASOF>20260731120000</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>')
    m = parse_bank_ofx(raw)['metadata']
    assert m['saldo_final'] == {'data': '2026-07-31', 'valor': '1234,56'}
    assert F.saldo_extrato(m) == ('2026-07-31', F.D('1234.56'))


def test_saldo_do_banco_confere_ou_diverge_do_balancete(client):
    t, h = client
    from hub_api import _db
    with _db() as db:
        _saldo_no_extrato(db, '920,04')
    d = t.get('/api/v16/company/a/fechamento?competencia=2026-07').json()
    it = {i['key']: i for i in d['itens']}
    assert it['saldo_banco']['status'] == 'pendente' and 'Nenhum Balancete' in it['saldo_banco']['detalhe']
    assert it['extrato']['status'] == 'ok' and it['financeiro']['status'] == 'ok'
    with _db() as db:
        _balancete(db, 'b1', '31/07/2026', '920.04')
    d = t.get('/api/v16/company/a/fechamento?competencia=2026-07').json()
    it = {i['key']: i for i in d['itens']}
    assert it['saldo_banco']['status'] == 'ok' and it['balancete']['status'] == 'ok'
    assert d['saldos'][0]['diferenca'] == '0.00'
    with _db() as db:
        db.execute("DELETE FROM analysis_v1 WHERE id='b1'"); _balancete(db, 'b2', '31/07/2026', '900.00')
    d = t.get('/api/v16/company/a/fechamento?competencia=2026-07').json()
    sb = next(i for i in d['itens'] if i['key'] == 'saldo_banco')
    assert sb['status'] == 'divergente' and d['saldos'][0]['diferenca'] == '20.04'
    # divergente só fica "feito" com explicação, e a marcação é desfeita
    body = {'competencia': '2026-07', 'item': 'saldo_banco', 'status': 'feito', 'responsavel': 'Ana'}
    assert t.post('/api/v16/company/a/fechamento', json=body).status_code == 403
    assert t.post('/api/v16/company/a/fechamento', json=body, headers=h).status_code == 422
    r = t.post('/api/v16/company/a/fechamento', json=dict(body, nota='tarifa lançada em agosto'), headers=h).json()
    sb = next(i for i in r['itens'] if i['key'] == 'saldo_banco')
    assert sb['status'] == 'feito' and sb['auto'] == 'divergente' and sb['marcacao']['responsavel'] == 'Ana'
    r = t.post('/api/v16/company/a/fechamento', json={'competencia': '2026-07', 'item': 'saldo_banco', 'status': ''}, headers=h).json()
    assert next(i for i in r['itens'] if i['key'] == 'saldo_banco')['status'] == 'divergente'


def test_checklist_marcacoes_e_carteira(client):
    t, h = client
    assert t.post('/api/v16/company/a/fechamento', json={'competencia': '2026-13', 'item': 'txt', 'status': 'feito'}, headers=h).status_code == 422
    assert t.post('/api/v16/company/a/fechamento', json={'competencia': '2026-07', 'item': 'xx', 'status': 'feito'}, headers=h).status_code == 422
    assert t.post('/api/v16/company/a/fechamento', json={'competencia': '2026-07', 'item': 'razao', 'status': 'na'}, headers=h).status_code == 422   # "não se aplica" pede motivo
    r = t.post('/api/v16/company/a/fechamento', json={'competencia': '2026-07', 'item': 'razao', 'status': 'na', 'nota': 'empresa sem Razão de clientes'}, headers=h).json()
    assert next(i for i in r['itens'] if i['key'] == 'razao')['status'] == 'na'
    r = t.post('/api/v16/company/a/fechamento', json={'competencia': '2026-07', 'item': 'txt', 'status': 'feito'}, headers=h).json()
    assert next(i for i in r['itens'] if i['key'] == 'txt')['status'] == 'feito'
    # movimentos com decisão: 0 de 3 → aprovar todos fecha o item
    assert next(i for i in r['itens'] if i['key'] == 'conciliacao')['detalhe'].startswith('0 de 3')
    t.post('/api/v11/company/a/motor/params', json={'client_mode': 'unica', 'client_account': '504', 'supplier_mode': 'unica', 'supplier_account': '506', 'transit_account': '2237'}, headers=h)
    t.post('/api/v11/company/a/motor/decision', json={'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR',
                                                      'items': [{'bank_row': 0}, {'bank_row': 1, 'contra': '880'}, {'bank_row': 2, 'contra': '880'}]}, headers=h)
    d = t.get('/api/v16/company/a/fechamento').json()
    assert d['competencia'] == '2026-07' and next(i for i in d['itens'] if i['key'] == 'conciliacao')['status'] == 'ok'
    c = t.get('/api/v16/carteira').json()['carteira']['a']
    assert c['competencia'] == '2026-07' and c['total'] == len(F.ITENS) and c['feitos'] == d['feitos']


def test_busca_acha_valor_e_texto_em_todas_as_fontes(client):
    t, h = client
    r = t.get('/api/v16/company/a/busca?q=1.000,00').json()
    assert r['modo'] == 'valor' and {x['fonte'] for x in r['resultados']} == {'extrato', 'financeiro'}
    r = t.get('/api/v16/company/a/busca?q=77').json()                        # saída de 77,00: valor exato, sem sinal
    assert [x['descricao'] for x in r['resultados']] == ['Pix Enviado DESCONHECIDO']
    r = t.get('/api/v16/company/a/busca?q=alfa alimentos').json()
    assert r['modo'] == 'texto' and r['por_fonte'] == {'extrato': 1, 'financeiro': 1, 'nota_saidas': 1}
    assert t.get('/api/v16/company/a/busca?q=' + 'x' * 130).status_code == 422
    assert t.get('/api/v16/company/zz/busca?q=1').status_code == 404


def test_tela_fiscal_nova_e_contexto_sem_regras(client):
    t, h = client
    assert t.get('/fiscal').status_code == 200 and 'fiscal.js' in t.get('/fiscal').text
    assert t.get('/fiscal-antigo').status_code == 200
    d = t.get('/api/v16/company/a/fiscal').json()
    assert d['homologado'] is False and d['regras'] == [] and d['ultima'] is None     # empresa de teste: sem regras, comparação bloqueada
    assert t.get('/api/v16/company/zz/fiscal').status_code == 404
