"""Offline tests for optional SIEG ideas; no network or company document used."""
import base64,io,zipfile
import pytest
import sieg_nf_parser as p
import sieg_nf_match as m
import sieg_client as c

NFE='''<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe35260712345678000190550010000001231000001234"><ide><nNF>123</nNF><serie>1</serie><tpNF>1</tpNF><dhEmi>2026-07-15T10:30:00-03:00</dhEmi></ide><emit><CNPJ>12345678000190</CNPJ></emit><dest><CNPJ>99888777000166</CNPJ></dest><total><ICMSTot><vNF>15000.00</vNF></ICMSTot></total></infNFe></NFe></nfeProc>'''
NFSE='''<CompNfse><Nfse><InfNfse><Numero>789</Numero><DataEmissao>2026-07-10</DataEmissao><PrestadorServico><IdentificacaoPrestador><Cnpj>12345678000190</Cnpj></IdentificacaoPrestador></PrestadorServico><TomadorServico><IdentificacaoTomador><CpfCnpj><Cnpj>77666555000133</Cnpj></CpfCnpj></IdentificacaoTomador></TomadorServico><Servico><Valores><ValorServicos>3200.00</ValorServicos></Valores></Servico></InfNfse></Nfse></CompNfse>'''

def test_nfe_namespace_value_and_cnpj():
    n=p.parse_nf_xml(NFE);assert (n['modelo'],n['numero'],n['valor'])==('NFe','123','15000.00')
    assert p.sentido_para_empresa(n,'12.345.678/0001-90')=='emitida'
    assert p.sentido_para_empresa(n,'77666555000133')=='nao_pertence'

def test_nfse_nested_tomador():
    n=p.parse_nf_xml(NFSE)
    assert (n['numero'],n['valor'],n['dest_cnpj'])==('789','3200.00','77666555000133')
    assert p.sentido_para_empresa(n,'77666555000133')=='recebida'

def test_reject_invalid_xml_and_dtd():
    with pytest.raises(ValueError):p.parse_nf_xml('<Broken')
    with pytest.raises(ValueError):p.parse_nf_xml('<!DOCTYPE foo [<!ENTITY bar SYSTEM "file:///x">]><foo>&bar;</foo>')
    with pytest.raises(ValueError):p.parse_nf_xml('<banana/>')

def test_nf_match_sign_date_and_token():
    note={'numero':'123','valor':'1500.00','data_emissao':'2026-07-01','sentido':'emitida','modelo':'NFe'}
    base={'id':'L1','data':'2026-07-31','valor':'1500,00','documento':'NF123'}
    assert m.sugerir_vinculos([note],[base])[0]['vinculo']=='DOCUMENTO_E_VALOR'
    assert m.sugerir_vinculos([note],[dict(base,valor='-1500,00')])==[]
    assert m.sugerir_vinculos([note],[dict(base,data='2026-06-30')])==[]
    weak=m.sugerir_vinculos([note],[dict(base,documento='9912345')])
    assert weak and weak[0]['vinculo']=='VALOR_E_SENTIDO'

def test_nf_match_once_only():
    note={'numero':'123','valor':'1500.00','data_emissao':'2026-07-01','sentido':'emitida'}
    items=m.sugerir_vinculos([note,note],[{'id':'L','data':'2026-08-01','valor':'1500,00','documento':'NF123'}])
    assert len(items)==1

def test_transport_disabled_without_real_credentials(monkeypatch):
    for key in ('DMF_SIEG_API_KEY','DMF_SIEG_JWT','DMF_SIEG_OAUTH_TOKEN','DMF_SIEG_ENABLED'):monkeypatch.delenv(key,raising=False)
    assert c.credentials_status()=={'api_key':False,'jwt':False,'oauth_token':False,'ready':False}
    with pytest.raises(c.SiegNotConfigured):c.baixar_xmls('12345678000190','2026-07-01','2026-07-31')

def test_transport_disabled_even_after_mock_credential(monkeypatch):
    for key in ('DMF_SIEG_API_KEY','DMF_SIEG_JWT','DMF_SIEG_OAUTH_TOKEN','DMF_SIEG_ENABLED'):monkeypatch.setenv(key,'1')
    with pytest.raises(c.SiegNotConfigured):c.baixar_xmls('12345678000190','2026-07-01','2026-07-31')

def test_transport_decompresses_only_xml():
    mem=io.BytesIO()
    with zipfile.ZipFile(mem,'w') as z:
        z.writestr('a.xml','<NFe>A</NFe>');z.writestr('b.xml','<NFSe>B</NFSe>');z.writestr('log.txt','secret')
    rows=c._xmls_from_response({'zip':base64.b64encode(mem.getvalue()).decode()})
    assert rows==['<NFe>A</NFe>','<NFSe>B</NFSe>']
