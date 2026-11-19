"""v1.9.11 — extrato PDF "Santander Empresas" (portal/app novo).

Layout real: do mais novo para o mais antigo, histórico em uma linha acima e outra abaixo da data, continuação no
topo da página seguinte, saldo impresso em cada linha e quadro "Saldo / Posição em" no fim. Os PDFs aqui são
gerados com empresa e valores fictícios, no mesmo desenho do extrato do banco.
"""
import io
from decimal import Decimal

import pytest

import bank_adapters as B
from test_v109_motor import client  # noqa: F401  (fixture: empresa 'a', EMPRESA TESTE LTDA)

# cronológico: (data, linhas do histórico, documento, valor)
MOVS = [
    ('01/09/2026', ['Pix Recebido 01027058000191'], '', '161,42'),
    ('01/09/2026', ['Pagamento Cartao De Debito', 'GETNET-MAESTRO'], '0000612881', '42,50'),
    ('01/09/2026', ['Pagamento De Boleto Outros Bancos', 'FORNECEDOR FICTICIO AGRO'], '0000000000', '-1.303,27'),
    ('02/09/2026', ['Pix Enviado 15281516 JOAO DA SILVA', 'FICTICIO'], '', '-20,00'),
    ('02/09/2026', ['Pix Recebido 05368342535'], '15543487', '15,00'),
    ('30/09/2026', ['Pagamento Darf Em Canais INTERNET', 'SIMPLES NACIONAL'], '222341', '-548,20'),
    ('30/09/2026', ['Pix Recebido 78692717568'], '', '2.050,00'),
]
ABERTURA = Decimal('1917.23')


def _br(d):
    s = f'{abs(d):,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')
    return ('-' if d < 0 else '') + s


def _dec(s):
    return Decimal(s.replace('.', '').replace(',', '.'))


def santander_empresas_pdf(movs=MOVS, titular='EMPRESA TESTE LTDA', conta='123', agencia='2135', adultera=None, quebra_em=None, omitir=None):
    """Gera o PDF no desenho do Santander Empresas. `quebra_em`: índice (na ordem impressa) do lançamento cuja
    2ª linha do histórico vai para o topo da página seguinte."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    saldos, s = [], ABERTURA
    for m in movs:
        s += _dec(m[3]); saldos.append(s)
    impressos = list(reversed(list(zip(movs, saldos))))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    H = A4[1]

    def txt(x, top, t, font=10, right=False, bold=True):
        c.setFont('Helvetica-Bold' if bold else 'Helvetica', font)
        (c.drawRightString if right else c.drawString)(x, H - top - font, t)

    txt(429, 45, 'Santander Empresas', 12)
    txt(34, 94, titular); txt(367, 94, f'Agência: {agencia}', bold=False); txt(484, 94, f'Conta: {conta}', bold=False)
    txt(31, 138, 'Períodos: 01/09/2026 a 30/09/2026', bold=False)
    txt(424, 138, 'Data/Hora: 20/10/2026 as 11h08', bold=False)
    txt(404, 152, 'Saldo disponível para uso: R$ 368,86', bold=False)
    for x, t in ((49, 'Data'), (95, 'Histórico'), (306, 'Documento'), (420, 'Valor'), (452, '(R$)'), (513, 'Saldo'), (548, '(R$)')):
        txt(x, 168, t, bold=False)
    top = 197
    for i, ((data, hist, doc, valor), saldo) in enumerate(impressos):
        if omitir == i:
            continue
        if adultera is not None and i == adultera:
            saldo += Decimal('10')
        txt(33, top, data)
        if doc:
            txt(301, top, doc)
        txt(466, top, valor, right=True); txt(564, top, _br(saldo), right=True)
        if len(hist) == 1:
            txt(92, top, hist[0])
        else:
            txt(92, top - 7, hist[0])
            if quebra_em == i:
                c.showPage(); top = 35
                txt(92, top, hist[1]); top = 60 - 30
            else:
                txt(92, top + 7, hist[1])
        top += 30
        if quebra_em is None and top > 760:
            c.showPage(); top = 60
    txt(33, top + 10, 'Saldo de ContaMax 120,36', bold=False)
    txt(33, top + 25, 'Saldo Disponível 248,50', bold=False)
    txt(33, top + 40, 'Posição em: 20/10/2026', bold=False)
    txt(33, top + 55, 'A – Saldo de Conta Corrente 248,50', bold=False)
    c.showPage(); c.save()
    return buf.getvalue()


def test_reconhece_le_em_ordem_cronologica_e_confere_saldo():
    from hub_imports import parse_bank_pdf, identify_document, br
    raw = santander_empresas_pdf()
    assert identify_document(raw, 'extrato.pdf')['kind'] == 'bank'
    r = parse_bank_pdf(raw)
    m, rows = r['metadata'], r['rows']
    assert m['adapter'] == 'santander_empresas_v1' and m['compe'] == '033' and m['branch'] == '2135' and m['account'] == '123'
    assert m['count'] == len(MOVS) and [x['valor'] for x in rows] == [br(_dec(v[3])) for v in MOVS]   # cronológico
    assert m['saldo_anterior'] == {'data': '2026-09-01', 'valor': '1917,23'}
    total = ABERTURA + sum(_dec(v[3]) for v in MOVS)
    assert m['saldo_final']['valor'] == f'{total:.2f}'.replace('.', ',')
    assert rows[2]['descricao'] == 'Pagamento De Boleto Outros Bancos FORNECEDOR FICTICIO AGRO' and rows[2]['valor'] == '-1303,27'
    assert rows[3]['favorecido'] == 'JOAO DA SILVA FICTICIO'
    assert rows[0]['cnpj_cpf'] == '01027058000191' and rows[0]['favorecido'] == ''
    assert rows[5]['descricao'] == 'Pagamento Darf Em Canais INTERNET SIMPLES NACIONAL' and rows[5]['documento'] == '222341'
    assert len({x['referencia'] for x in rows}) == len(rows)
    assert any('ContaMax' in w for w in m['warnings'])            # quadro do fim ignorado e avisado


def test_historico_que_continua_na_pagina_seguinte():
    from hub_imports import parse_bank_pdf
    # na ordem impressa, o índice 1 é o Darf (2 linhas): a 2ª linha vai para o topo da página 2
    rows = parse_bank_pdf(santander_empresas_pdf(quebra_em=1))['rows']
    assert any(x['descricao'] == 'Pagamento Darf Em Canais INTERNET SIMPLES NACIONAL' for x in rows)


def test_bloqueia_quando_um_saldo_nao_fecha():
    from hub_imports import parse_bank_pdf
    with pytest.raises(ValueError, match='saldo não fecha linha a linha'):
        parse_bank_pdf(santander_empresas_pdf(adultera=3))


def test_bloqueia_quando_falta_um_lancamento():
    """Saldos do extrato completo, mas uma linha não aparece no PDF: a leitura não pode passar."""
    from hub_imports import parse_bank_pdf
    with pytest.raises(ValueError, match='saldo não fecha linha a linha'):
        parse_bank_pdf(santander_empresas_pdf(omitir=3))


def test_titular_cortado_pelo_banco_so_quando_e_o_comeco_da_razao_social():
    meta = {'bank': 'SANTANDER', 'compe': '033', 'branch': '2135', 'account': '130081987', 'cnpj': '',
            'company_detected': 'ACCIOLY S COMERCIO DE PRODUTOS E SERVICO'}
    banco = ('Santander', '033', '2135', '13008198-7')
    ok = B.validate_identity(meta, banco, '11222333000181', 'ACCIOLY S COMERCIO DE PRODUTOS E SERVICOS LTDA')
    assert ok['holder'] == 'NOME_CORTADO_PELO_BANCO' and ok['account'] == 'MATCH'
    with pytest.raises(ValueError, match='Titular do extrato diferente'):
        B.validate_identity(meta, banco, '11222333000181', 'OUTRA EMPRESA DE PRODUTOS E SERVICOS LTDA')
    with pytest.raises(ValueError, match='Titular do extrato diferente'):   # nome curto não vale como corte
        B.validate_identity(dict(meta, company_detected='ACCIOLY'), banco, '11222333000181', 'ACCIOLY S COMERCIO LTDA')
    with pytest.raises(ValueError, match='Conta diferente'):
        B.validate_identity(dict(meta, account='999999'), banco, '11222333000181', 'ACCIOLY S COMERCIO DE PRODUTOS E SERVICOS LTDA')


def test_importa_pela_tela_com_previa_e_guarda_saldos(client):
    t, h = client
    raw = santander_empresas_pdf(agencia='1')
    p = t.post('/api/v3/company/a/upload', files={'file': ('extrato-pj.pdf', raw)}, data={'kind': 'bank', 'bank_id': 'bk', 'action': 'preview'}, headers=h)
    assert p.status_code == 200, p.text
    s = t.post('/api/v3/company/a/upload', files={'file': ('extrato-pj.pdf', raw)},
               data={'kind': 'bank', 'bank_id': 'bk', 'confirmed_hash': p.json().get('sha256', '')}, headers=h)
    assert s.status_code == 200, s.text
    m = s.json()['metadata']
    assert m['saldo_anterior']['valor'] == '1917,23' and m['count'] == len(MOVS)


def test_regra_unica_do_titular_usada_tambem_na_tela_de_importacao():
    assert B.titular_confere('EMPRESA TESTE LTDA', 'Empresa Teste Ltda.') == 'EXATO'
    assert B.titular_confere('ACCIOLY S COMERCIO DE PRODUTOS E SERVICO', 'ACCIOLY S COMERCIO DE PRODUTOS E SERVICOS LTDA') == 'CORTADO'
    assert B.titular_confere('ACCIOLY S COMERCIO', 'ACCIOLY S COMERCIO DE PRODUTOS E SERVICOS LTDA') is None
    assert B.titular_confere('OUTRA S COMERCIO DE PRODUTOS E SERVICO', 'ACCIOLY S COMERCIO DE PRODUTOS E SERVICOS LTDA') is None
    import inspect, hub_api
    assert 'titular_confere' in inspect.getsource(hub_api)


def test_linha_de_abertura_com_valor_zero_v3166():
    """v3.0.166: conta aberta no período imprime "Abertura 0,00 0,00": não é lançamento, mas não bloqueia a leitura."""
    from hub_imports import parse_bank_pdf
    r = parse_bank_pdf(santander_empresas_pdf([('01/09/2026', ['Abertura'], '', '0,00')] + MOVS))
    assert r['metadata']['count'] == len(MOVS) and not any(x['descricao'] == 'Abertura' for x in r['rows'])
    assert any('Abertura' in w and 'não movimenta' in w for w in r['metadata']['warnings'])
    # v3.0.179: outra linha zerada não bloqueia mais: fica fora com ATENÇÃO, porque o saldo fecha linha a linha sem ela
    r2 = parse_bank_pdf(santander_empresas_pdf(MOVS[:3] + [('02/09/2026', ['Pix Recebido 05368342535'], '', '0,00')] + MOVS[3:]))
    assert r2['metadata']['count'] == len(MOVS) and any(w.startswith('ATENÇÃO') and 'valor zero' in w for w in r2['metadata']['warnings'])

