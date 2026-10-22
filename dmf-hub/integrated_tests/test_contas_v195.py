"""v1.9.5 — Contas do mês e importação em lote (dados sintéticos da fixture do motor: empresa 'a', conta 'bk')."""
import json

from test_v109_motor import client  # noqa: F401
from hub_api import _db

OFX = b"""OFXHEADER:100
<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>BRL
<BANKACCTFROM><BANKID>0033<ACCTID>123<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST><STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20260710<TRNAMT>10.00<FITID>A1<MEMO>PIX</STMTTRN></BANKTRANLIST>
</STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""


def test_contas_lista_o_que_foi_importado_por_conta(client):
    t, h = client
    with _db() as db:
        db.execute("UPDATE uploads SET metadata_json=? WHERE id='up'", (json.dumps({'bank_id': 'bk', 'start': '2026-07-01', 'end': '2026-07-31'}),))
        db.execute("UPDATE v08_sources SET metadata_json=? WHERE id='fn'", (json.dumps({'bank_id': 'bk', 'start': '2026-07-01', 'end': '2026-07-31'}),))
    j = t.get('/api/v18/company/a/contas').json()
    assert j['mes'] == '2026-07'
    c = j['contas'][0]
    assert c['bank_id'] == 'bk' and c['financeiro']['id'] == 'fn' and c['extrato']['id'] == 'up' and not c['so_financeiro']
    r = t.get('/api/v18/company/a/contas/bk/resumo?mes=2026-07').json()
    assert r['modo'] == 'extrato_financeiro' and r['lancamentos']['total'] == 3


def test_so_financeiro_aparece_com_conferencia_e_prova(client):
    t, h = client
    with _db() as db:
        db.execute("UPDATE uploads SET metadata_json=? WHERE id='up'", (json.dumps({'bank_id': 'bk', 'start': '2026-07-01', 'end': '2026-07-31'}),))
        db.execute("UPDATE v08_sources SET metadata_json=? WHERE id='fn'", (json.dumps({'bank_id': 'bk', 'start': '2026-07-01', 'end': '2026-07-31'}),))
    t.post('/api/v17/company/a/financeiro-unico', headers=h, json={'finance_source_id': 'fn', 'saldo_inicial': '100,00', 'saldo_final': {'valor': '1020,04'}})
    r = t.get('/api/v18/company/a/contas/bk/resumo?mes=2026-07').json()
    assert r['modo'] == 'so_financeiro' and r['conferencia']['status'] == 'divergente'
    assert r['prova']['diferenca_com_tudo_aprovado'] == '0.00'          # o extrato acerta o arquivo


def test_lote_identifica_o_arquivo_e_a_conta(client):
    t, h = client
    r = t.post('/api/v18/company/a/lote/identificar', headers=h, files={'file': ('extrato.ofx', OFX)}).json()
    assert r['tipo'] == 'bank' and r['bank_id'] == 'bk' and r['linhas'] == 1
    r = t.post('/api/v18/company/a/lote/identificar', headers=h, files={'file': ('x.ofx', OFX.replace(b'<ACCTID>123', b'<ACCTID>999'))}).json()
    assert r['bank_id'] is None and 'não está cadastrada' in r['motivo']


def test_casar_conta_do_ofx_itau_agencia_mais_conta():
    from contas_v195 import casar_conta
    bancos = [('b1', 'ITAU MTZ', '', '8885', '99786-9', '551'), ('b2', 'ITAU PI', '', '8885', '99670-5', '2070')]
    assert casar_conta('bank', {'bank': 'OFX', 'account': '8885997869'}, bancos)[0] == 'b1'
    assert casar_conta('finance', {'account_printed': '99670-5', 'account': '996705', 'bank_printed': 'ITAU'}, bancos)[0] == 'b2'
