"""v3.0.41: leitor do Safra (v3.0.31 de outra conversa) integrado e aplicação automática no fechamento."""
import io, json, sqlite3
from decimal import Decimal
from reportlab.pdfgen import canvas
import hub_imports as HI
import financeiro_unico_v19 as FU


def _safra(linhas):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(595, 842)); c.setFont('Helvetica', 8); y = 800
    for t in ['Banco Safra', 'Extrato de Movimentação RESTAURANTE TESTE LTDA', 'CNPJ: 11.222.333 | AG: 0123 | CONTA: 12345-6',
              'Período de 01/01/2026 a 31/01/2026', 'Data Lançamento Complemento Valor'] + linhas + ['Banco Safra S/A']:
        c.drawString(30, y, t); y -= 12
    c.save(); return buf.getvalue()


# do mais novo para o mais antigo, como o banco imprime
LINHAS = ['03/01 SALDO TOTAL 150,00', '03/01 SALDO APLIC AUTOMATICA 149,97', '03/01 SALDO CONTA CORRENTE 0,03',
          '03/01 TARIFA PIX QR CODE VENDA SAFRAPAY -0,15', '03/01 APLICACAO AUTOMATICA CDB -50,00',
          '03/01 PIX RECEBIDO SAFRAPAY FULANO DE TAL 123.456.789 00 50,15',
          '02/01 SALDO TOTAL 100,00', '02/01 SALDO APLIC AUTOMATICA 99,97', '02/01 SALDO CONTA CORRENTE 0,03']


def test_safra_identifica_e_le_com_saldos_provados():
    raw = _safra(LINHAS)
    assert HI.identify_document(raw, 's.pdf')['name'].startswith('Extrato Safra')
    r = HI.process(raw, 's.pdf', 'bank')
    m = r['metadata']
    assert m['bank'] == 'SAFRA' and m['account'] == '12345-6' and len(r['rows']) == 3
    assert m['saldo_final'] == {'data': '2026-01-03', 'valor': '0,03'} and m['saldo_aplicacao_final'] == '149,97'


def test_safra_saldo_que_nao_fecha_bloqueia():
    ruim = [l.replace('-0,15', '-0,16') for l in LINHAS]
    try:
        HI.process(_safra(ruim), 's.pdf', 'bank'); assert False
    except ValueError as e:
        assert 'não fecha' in str(e)


def test_aplicacao_automatica_do_extrato_da_mesma_conta():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE uploads (company_id TEXT, kind TEXT, metadata_json TEXT, imported_at TEXT)')
    meta = {'bank_id': 'b1', 'saldo_final': {'data': '2026-01-30', 'valor': '0,03'}, 'saldo_aplicacao_final': '7100,77'}
    db.execute("INSERT INTO uploads VALUES ('c','bank',?,'2026-11-04')", (json.dumps(meta),))
    db.execute("INSERT INTO uploads VALUES ('c','bank',?,'2026-11-04')", (json.dumps({**meta, 'bank_id': 'outro'}),))
    assert FU._aplicacao_automatica(db, 'c', {'bank_id': 'b1'}, '2026-01-30') == Decimal('7100.77')
    assert FU._aplicacao_automatica(db, 'c', {'bank_id': 'b1'}, '2026-01-31') is None     # outro dia: não soma
