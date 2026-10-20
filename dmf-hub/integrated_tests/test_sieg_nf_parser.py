"""Parser de XML de NF-e e NFS-e (Camada 1 da integração SIEG).

Valida extração dos campos usados no cruzamento e o isolamento por CNPJ:
uma nota só "pertence" à empresa se ela for emitente/prestador ou
destinatário/tomador — nunca uma nota de outra empresa do escritório.

Sem rede, sem credenciais, XMLs sintéticos com a estrutura real dos schemas.
"""
import sieg_nf_parser as S

NFE_SAIDA = '''<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe35260712345678000190550010000001231000001234" versao="4.00">
<ide><nNF>123</nNF><serie>1</serie><tpNF>1</tpNF><dhEmi>2026-07-15T10:30:00-03:00</dhEmi></ide>
<emit><CNPJ>12345678000190</CNPJ><xNome>GRAOS DA TERRA LTDA</xNome></emit>
<dest><CNPJ>99888777000166</CNPJ><xNome>CLIENTE LTDA</xNome></dest>
<total><ICMSTot><vNF>15000.00</vNF></ICMSTot></total></infNFe></NFe></nfeProc>'''

NFE_ENTRADA = '''<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><infNFe Id="NFe35260799888777000166550010000004561000004567">
<ide><nNF>456</nNF><tpNF>0</tpNF><dhEmi>2026-07-20T08:00:00-03:00</dhEmi></ide>
<emit><CNPJ>55444333000122</CNPJ><xNome>FORNECEDOR SA</xNome></emit>
<dest><CNPJ>12345678000190</CNPJ><xNome>GRAOS DA TERRA LTDA</xNome></dest>
<total><ICMSTot><vNF>8674.71</vNF></ICMSTot></total></infNFe></NFe>'''

NFSE = '''<CompNfse><Nfse><InfNfse><Numero>789</Numero><DataEmissao>2026-07-10</DataEmissao>
<PrestadorServico><IdentificacaoPrestador><Cnpj>12345678000190</Cnpj></IdentificacaoPrestador><RazaoSocial>GRAOS DA TERRA LTDA</RazaoSocial></PrestadorServico>
<TomadorServico><IdentificacaoTomador><CpfCnpj><Cnpj>77666555000133</Cnpj></CpfCnpj></IdentificacaoTomador><RazaoSocial>TOMADOR ME</RazaoSocial></TomadorServico>
<Servico><Valores><ValorServicos>3200.00</ValorServicos></Valores></Servico></InfNfse></Nfse></CompNfse>'''

EMPRESA = '12.345.678/0001-90'  # Grãos da Terra, com máscara — deve normalizar


def test_nfe_saida():
    n = S.parse_nf_xml(NFE_SAIDA)
    assert n['modelo'] == 'NFe'
    assert n['numero'] == '123'
    assert n['valor'] == '15000.00'
    assert n['data_emissao'] == '2026-07-15'
    assert len(n['chave']) == 44
    assert n['tipo_operacao'] == 'saida'
    assert S.sentido_para_empresa(n, EMPRESA) == 'emitida'


def test_nfe_entrada():
    n = S.parse_nf_xml(NFE_ENTRADA)
    assert n['valor'] == '8674.71'
    assert n['emit_cnpj'] == '55444333000122'
    assert n['dest_cnpj'] == '12345678000190'
    assert S.sentido_para_empresa(n, EMPRESA) == 'recebida'


def test_nfse_prestador_e_tomador():
    n = S.parse_nf_xml(NFSE)
    assert n['modelo'] == 'NFSe'
    assert n['numero'] == '789'
    assert n['emit_cnpj'] == '12345678000190'   # prestador
    assert n['dest_cnpj'] == '77666555000133'    # tomador (aninhado em CpfCnpj)
    assert n['valor'] == '3200.00'
    assert S.sentido_para_empresa(n, EMPRESA) == 'emitida'
    assert S.sentido_para_empresa(n, '77666555000133') == 'recebida'


def test_isolamento_por_cnpj():
    # Nota entre duas empresas que não são a ativa: não pertence.
    outra = '''<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><infNFe Id="NFe00">
    <ide><nNF>1</nNF><tpNF>1</tpNF><dhEmi>2026-07-01</dhEmi></ide>
    <emit><CNPJ>11111111000111</CNPJ></emit><dest><CNPJ>22222222000122</CNPJ></dest>
    <total><ICMSTot><vNF>100.00</vNF></ICMSTot></total></infNFe></NFe>'''
    n = S.parse_nf_xml(outra)
    assert S.sentido_para_empresa(n, EMPRESA) == 'nao_pertence'


def test_xml_invalido():
    import pytest
    with pytest.raises(ValueError):
        S.parse_nf_xml(b'<nao fecha a tag')


def test_xml_nao_e_nota():
    import pytest
    with pytest.raises(ValueError):
        S.parse_nf_xml('<outraCoisa><campo>x</campo></outraCoisa>')


def test_cnpj_vazio_nunca_pertence():
    n = S.parse_nf_xml(NFE_SAIDA)
    assert S.sentido_para_empresa(n, '') == 'nao_pertence'
