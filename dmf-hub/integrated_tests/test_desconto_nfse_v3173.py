"""v3.0.173 — NFS-e com desconto condicionado: a diferença do líquido pode ser marcada como desconto do fornecedor."""
from decimal import Decimal

import provisao_xml_v356 as PX
from test_sieg_v3164 import cli, CID  # noqa: F401

XML = b'''<NFSe xmlns="http://www.sped.fazenda.gov.br/nfse"><infNFSe Id="NFS29274082299888777000166000000000000126110000000001"><nNFSe>1</nNFSe>
 <emit><CNPJ>99888777000166</CNPJ><xNome>OBRAS FICTICIAS LTDA</xNome></emit><valores><vISSQN>44.40</vISSQN><vTotalRet>154.40</vTotalRet><vLiq>815.60</vLiq></valores>
 <DPS><infDPS><dhEmi>2026-11-04T10:00:00-03:00</dhEmi><dCompet>2026-11-04</dCompet><prest><CNPJ>99888777000166</CNPJ></prest>
 <toma><CNPJ>11222333000181</CNPJ><xNome>EMPRESA SIEG LTDA</xNome></toma><serv><cServ><cTribNac>070202</cTribNac><xDescServ>PISO. RETENCAO CONTRATUAL 3%</xDescServ></cServ></serv>
 <valores><vServPrest><vServ>1000.00</vServ></vServPrest><vDescCondIncond><vDescCond>30.00</vDescCond></vDescCondIncond>
 <trib><tribMun><tpRetISSQN>2</tpRetISSQN></tribMun><tribFed><vRetCP>110.00</vRetCP></tribFed></trib></valores></infDPS></DPS></infNFSe></NFSe>'''


def test_desconto_condicionado_vira_desconto_por_escolha(cli):
    c, h, mp = cli
    import hub_api
    notas, erros = PX.ler_pacote(XML, 'n.xml')
    n = notas[0]
    assert n['ajustavel'] == 'falta' and Decimal(str(n['falta'])) == Decimal('30.00') and 'desconto condicionado' in n['problemas'][0]
    with hub_api._db() as db:
        PX.gravar_pacote(db, CID, notas, [], erros, 't')
    assert c.post(f'/api/v22/company/{CID}/notas-xml/ajuste', json={'chave': n['chave'], 'ajuste': 'desconto'}, headers=h).status_code == 200
    with hub_api._db() as db:
        x = [k for k in PX._notas(db, CID) if k['chave'] == n['chave']][0]
    assert x['total'] == Decimal('970.00') and x['liquido'] == Decimal('815.60') and not x['problemas']
    assert x['total'] - sum(i['valor'] for i in x['impostos']) == x['liquido']          # a nota fecha
    assert Decimal(str(x['rateio'][0]['valor'])) == Decimal('970.00')
    c.post(f'/api/v22/company/{CID}/notas-xml/ajuste', json={'chave': n['chave'], 'ajuste': ''}, headers=h)             # desfaz
    with hub_api._db() as db:
        x = [k for k in PX._notas(db, CID) if k['chave'] == n['chave']][0]
    assert x['total'] == Decimal('1000.00') and x['problemas']
