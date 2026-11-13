"""v3.0.134: leitor genérico de extrato em PDF ligado como última tentativa (layout sem leitor próprio).
Só aceita quando todos os saldos impressos conferem; um saldo errado continua bloqueando. Dados fictícios."""
import io

import pytest

pytest.importorskip('reportlab')
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import hub_imports as H

CAB = ['EXTRATO DE CONTA - COOPERATIVA AURORA DE CREDITO', 'Agência: 0123 Conta: 45678-9', 'Período: 01/10/2026 a 31/10/2026',
       'Data Histórico Valor Saldo', '01/10/2026 SALDO ANTERIOR 1.000,00']
MOV = ['05/10/2026 PIX RECEBIDO CLIENTE ALFA LTDA 250,00 1.250,00',
       '07/10/2026 TARIFA PACOTE DE SERVICOS 15,00- 1.235,00',
       '10/10/2026 PAGAMENTO BOLETO FORNECEDOR BETA 500,00- 735,00',
       '20/10/2026 TED RECEBIDA GAMA SERVICOS 1.100,50 1.835,50']


def _pdf(linhas):
    b = io.BytesIO(); c = canvas.Canvas(b, pagesize=A4); y = 800
    for ln in linhas:
        c.setFont('Helvetica', 9); c.drawString(40, y, ln); y -= 14
    c.save()
    return b.getvalue()


def test_layout_desconhecido_lido_pela_prova_de_saldo():
    raw = _pdf(CAB + MOV + ['31/10/2026 SALDO FINAL 1.835,50'])
    H._CACHE.clear()
    assert H.identify_document(raw, 'aurora.pdf')['kind'] == 'bank'
    r = H.process(raw, 'aurora.pdf', 'bank')
    m = r['metadata']
    assert m['adapter'] == 'generico_saldo_conferido_v1' and m['requires_review'] and m['account'] == '45678-9'
    assert [x['valor'] for x in r['rows']] == ['250,00', '-15,00', '-500,00', '1.100,50']
    assert m['saldo_final']['valor'] == '1.835,50'


def test_saldo_impresso_errado_continua_sem_leitura():
    errado = MOV[:2] + ['10/10/2026 PAGAMENTO BOLETO FORNECEDOR BETA 500,00- 745,00'] + MOV[3:]
    raw = _pdf(CAB + errado + ['31/10/2026 SALDO FINAL 1.835,50'])
    H._CACHE.clear()
    assert H.identify_document(raw, 'aurora2.pdf')['kind'] == 'support'
    with pytest.raises(ValueError):
        H.process(raw, 'aurora2.pdf', 'bank')
