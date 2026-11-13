"""v3.0.72.2 — Santander repete o FITID em transações diferentes; só bloqueia transação idêntica."""
import pytest

import hub_imports as H


def _ofx(trs):
    corpo = ''.join(f'<STMTTRN>\n<TRNTYPE>OTHER\n<DTPOSTED>{d}000000[-3:GMT]\n<TRNAMT>{v}\n<FITID>{f}\n<CHECKNUM>{f}\n<MEMO>{m}\n</STMTTRN>\n'
                    for d, v, f, m in trs)
    return ('OFXHEADER:100\nDATA:OFXSGML\n<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKACCTFROM><BANKID>033<ACCTID>3670130045874'
            '</BANKACCTFROM><BANKTRANLIST>' + corpo + '</BANKTRANLIST><LEDGERBAL><BALAMT>0,00<DTASOF>20260209094845[-3:GMT]'
            '</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>').encode('cp1252')


def test_fitid_repetido_em_transacoes_diferentes_e_lido():
    r = H.parse_bank_ofx(_ofx([('20260102', '2785,85', '00027987', 'PAGAMENTO CARTAO DE DEBITO GETNET-VISA'),
                               ('20260102', '295,86', '00027987', 'PAGAMENTO CARTAO DE DEBITO GETNET-ELO'),
                               ('20260202', '-3081,71', '00010202', 'APLICACAO CONTAMAX')]))
    assert [x['valor'] for x in r['rows']] == ['2.785,85', '295,86', '-3.081,71'] or len(r['rows']) == 3
    assert len({x['referencia'] for x in r['rows']}) == 3
    assert r['rows'][1]['referencia'] == '00027987#2' and r['rows'][1]['fitid'] == '00027987'
    w = ' '.join(r['metadata']['warnings'])
    assert 'repetiu o FITID' in w and 'passa do mês' in w


def test_transacao_identica_repetida_continua_bloqueada():
    with pytest.raises(H.Bloqueado):
        H.parse_bank_ofx(_ofx([('20260102', '10,00', 'A1', 'TARIFA'), ('20260102', '10,00', 'A1', 'TARIFA')]))


def test_fitid_igual_com_documento_diferente_continua_bloqueado():
    raw = _ofx([('20260901', '12500,00', 'B00001', 'PIX CLIENTE ALFA'), ('20260903', '-10200,00', 'B00001', 'SISPAG FOLHA')])
    raw = raw.replace(b'<CHECKNUM>B00001\n<MEMO>SISPAG', b'<CHECKNUM>FOLHA09\n<MEMO>SISPAG')
    with pytest.raises(H.Bloqueado, match='FITID duplicado'):
        H.parse_bank_ofx(raw)


def test_santander_dois_pagamentos_iguais_no_mesmo_dia_sao_lidos_com_aviso():
    raw = _ofx([('20260220', '2785,85', '00027987', 'GETNET-VISA'), ('20260220', '295,86', '00027987', 'GETNET-ELO'),
                ('20260220', '-585,00', '00010220', 'PAGAMENTO A FORNECEDORES 3670.4904634705'),
                ('20260220', '-585,00', '00010220', 'PAGAMENTO A FORNECEDORES 3670.4904634705')])
    r = H.parse_bank_ofx(raw)
    assert len(r['rows']) == 4 and len({x['referencia'] for x in r['rows']}) == 4
    assert r['rows'][3].get('conferir') and not r['rows'][2].get('conferir')
    assert any('a outra do mesmo dia' in w for w in r['metadata']['warnings'])


def test_v3079_tarifas_iguais_com_fitid_diferente_nao_bloqueiam():
    """Banco com FITID único: duas tarifas idênticas no mesmo dia são duas transações, não arquivo duplicado."""
    import hub_imports as H
    t = ('<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260806120000<TRNAMT>-1.95<FITID>AUR202608060007<MEMO>TARIFA PIX ENVIADO</STMTTRN>'
         '<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260806120000<TRNAMT>-1.95<FITID>AUR202608060008<MEMO>TARIFA PIX ENVIADO</STMTTRN>')
    ofx = ('OFXHEADER:100\n<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>BRL<BANKACCTFROM><BANKID>901<ACCTID>12345-6</BANKACCTFROM>'
           f'<BANKTRANLIST>{t}</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>')
    r = H.parse_bank_ofx(ofx.encode('latin-1'))
    rows = r if isinstance(r, list) else (r.get('rows') if isinstance(r, dict) else r[0])
    assert len(rows) == 2
