"""v3.0.132: entrada única — o SPED é reconhecido (vai para Provisões) em vez de 'não reconheci'."""
import hub_imports as H


def test_sped_reconhecido_pelo_cabecalho():
    r = H.identify_document(b'|0000|017|0|01012026|31012026|EMPRESA TESTE|12345678000195||SP|\n|9999|2|\n', 'arquivo.txt')
    assert r['kind'] == 'sped'
    r = H.identify_document(b'\xef\xbb\xbf|0000|017|0|01012026|31012026|EMPRESA|', 'sem_extensao')
    assert r['kind'] == 'sped'


def test_ofx_continua_extrato():
    assert H.identify_document(b'OFXHEADER:100\n<OFX><BANKMSGSRSV1>', 'x.ofx')['kind'] == 'bank'
