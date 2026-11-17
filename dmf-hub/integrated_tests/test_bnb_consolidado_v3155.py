"""v3.0.155: Banco do Nordeste, Extrato Consolidado do mês (um PDF com as contas correntes do titular). Dados fictícios."""
import base64
import io

import pytest

from test_radar_v2 import client  # noqa: F401


def _pdf(contas, mes='Outubro/2026'):
    """contas = [(conta, saldo_cc, [linhas do demonstrativo])]; sem linhas = conta sem movimento."""
    pytest.importorskip('reportlab')
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(595, 842)); c.setFont('Courier', 7)
    y = [820]

    def ln(s):
        if y[0] < 40:
            c.showPage(); c.setFont('Courier', 7); y[0] = 820
            c.drawString(20, y[0], '17/11/2026, 09:28 Internet Banking BNB'); y[0] -= 10
        c.drawString(20, y[0], s); y[0] -= 10
    for s in ('17/11/2026, 09:28 Internet Banking BNB', 'Extrato Consolidado', 'Titular: EMPRESA TESTE LTDA', f'Mês: {mes} Data de Emissão: 17/11/2026',
              'Detalhamento do Extrato', '< RESUMO DAS MOVIMENTACOES NO PERIODO >'):
        ln(s)
    for conta, saldo_cc, linhas in contas:
        ln('> CONTA CORRENTE'); ln(f'AGENCIA: 46 CONTA {conta} - EMPRESA TESTE LTDA')
        ln(f'SALDO CONTA CORRENTE.............................. {saldo_cc}')
        ln('SALDO ATUAL....................................... 0,00')
        ln('***NAO HOUVE MOVIMENTACAO NESTA CONTA NO MES DE REFERENCIA***.')
        if linhas:
            ln('> DEMONSTRATIVO DA MOVIMENTACAO DE CONTA CORRENTE'); ln('_' * 60); ln('DIA HISTORICO DOCUMENTO VALOR SALDO')
            for l in linhas:
                ln(l)
            ln('***NAO HOUVE MOVIMENTACAO NESTA CONTA NO MES DE REFERENCIA***.')
            ln('> MOVIMENTACOES FUNDO TESTE FIF - CNPJ: 00.000.000/0001-91'); ln('SALDO INICIAL 1,000 2,000000 2,00')
    c.showPage(); c.save()
    return buf.getvalue()


A = ('11.111-1', '150,00', ['SALDO ANTERIOR 0,00 100,00', '7 RECEBIMENTO VIA PIX 11971 1.000,00+ 1.100,00', 'APLICACAO FUNDO BN 52639 950,00- 150,00'])
B = ('22.222-2', '0,00', ['SALDO ANTERIOR 0,00 0,00', '1 RESGATE FUNDOS AUTOMATICO 52647 52,50+ 52,50', 'TARIFA PACOTE DE TARIFAS 8227 52,50- 0,00'])
SEM = ('33.333-3', '0,00', [])


def test_uma_conta_com_movimento_le_direto_e_confere_o_saldo():
    import bnb_consolidado_v3155 as BNB
    r = BNB.ler(_pdf([SEM, A]))
    m = r['metadata']
    assert (m['bank'], m['account'], m['start'], m['end']) == ('BANCO DO NORDESTE', '11.111-1', '2026-10-01', '2026-10-31')
    assert [(x['data'], x['valor'], x['natureza'], x['documento']) for x in r['rows']] == [
        ('2026-10-07', '1.000,00', 'C', '11971'), ('2026-10-07', '-950,00', 'D', '52639')]      # linha sem dia = mesmo dia
    assert m['saldo_inicial']['valor'] == '100,00' and m['saldo_final']['valor'] == '150,00'


def test_saldo_que_nao_fecha_bloqueia():
    import bnb_consolidado_v3155 as BNB
    from bancos_v3031 import LeituraBloqueada
    errada = ('11.111-1', '150,00', A[2][:2] + ['APLICACAO FUNDO BN 52639 950,00- 160,00'])
    with pytest.raises(LeituraBloqueada, match='saldo não fecha'):
        BNB.ler(_pdf([errada]))
    with pytest.raises(LeituraBloqueada, match='SALDO CONTA CORRENTE'):
        BNB.ler(_pdf([('11.111-1', '999,00', A[2])]))


def test_varias_contas_com_movimento_sao_separadas_por_conta():
    import bnb_consolidado_v3155 as BNB
    from bancos_v3031 import LeituraBloqueada
    raw = _pdf([A, SEM, B])
    assert BNB.identificar(raw)['dividir'] is True
    with pytest.raises(LeituraBloqueada, match='2 contas com movimento'):
        BNB.ler(raw)
    partes = BNB.dividir('OUTUBRO.pdf', raw)
    assert [n for n, _ in partes] == ['OUTUBRO - conta 11.111-1.pdf', 'OUTUBRO - conta 22.222-2.pdf']
    lidas = [BNB.ler(b) for _, b in partes]
    assert [r['metadata']['account'] for r in lidas] == ['11.111-1', '22.222-2'] and [len(r['rows']) for r in lidas] == [2, 2]
    assert BNB.dividir('x.pdf', partes[0][1]) == [] and 'dividir' not in BNB.identificar(partes[0][1])     # a parte não se divide de novo


def test_outro_pdf_nao_e_reconhecido():
    import bnb_consolidado_v3155 as BNB
    from test_razao_cc_v3141 import _razao_cc
    assert BNB.ler(_razao_cc()) is None and BNB.identificar(_razao_cc()) is None and BNB.dividir('r.pdf', _razao_cc()) == []


def test_importacao_em_lote_separa_e_le_cada_conta(client):
    t, h = client
    raw = _pdf([A, B])
    r = t.post('/api/v18/company/a/lote/identificar', files={'file': ('OUT.pdf', raw, 'application/pdf')}, headers=h).json()
    assert r['tipo'] == 'bank' and r['dividir'] is True and 'erro' not in r
    z = t.post('/api/v22/company/a/lote/desempacotar', files={'file': ('OUT.pdf', raw, 'application/pdf')}, headers=h)
    assert z.status_code == 200, z.text
    arqs = z.json()['arquivos']
    assert len(arqs) == 2
    p = t.post('/api/v18/company/a/lote/identificar', files={'file': (arqs[1]['nome'], base64.b64decode(arqs[1]['b64']), 'application/pdf')}, headers=h).json()
    assert p['tipo'] == 'bank' and p['conta_impressa'] == '22.222-2' and p['linhas'] == 2 and p['inicio'] == '2026-10-01' and not p.get('erro')
