"""v3.0.154 — IBS/CBS: tabelas oficiais da Receita (dados_publicos/rtc_rfb.json.gz), leitura do grupo IBSCBS das notas e
conferência com a tabela. XMLs sintéticos (sem dado de cliente)."""
from decimal import Decimal
from xml.etree import ElementTree as ET

import provisao_xml_v356 as P
import rtc_v3154 as R

TOMA = '11222333000181'


def _ibscbs(cst, cc, vbc, red=None, vcbs=None, vuf=None, pcbs='0.9000', puf='0.1000'):
    gr = lambda: f'<gRed><pRedAliq>{red}</pRedAliq><pAliqEfet>0</pAliqEfet></gRed>' if red is not None else ''
    if red is not None:   # alíquota efetiva coerente com a redução
        ef = lambda p: (Decimal(p) * (1 - Decimal(red) / 100)).quantize(Decimal('0.0001'))
        gr_c = f'<gRed><pRedAliq>{red}</pRedAliq><pAliqEfet>{ef(pcbs)}</pAliqEfet></gRed>'
        gr_u = f'<gRed><pRedAliq>{red}</pRedAliq><pAliqEfet>{ef(puf)}</pAliqEfet></gRed>'
    else:
        gr_c = gr_u = ''
    return (f'<IBSCBS><CST>{cst}</CST><cClassTrib>{cc}</cClassTrib><gIBSCBS><vBC>{vbc}</vBC><gIBSUF><pIBSUF>{puf}</pIBSUF>{gr_u}'
            f'<vIBSUF>{vuf}</vIBSUF></gIBSUF><gIBSMun><pIBSMun>0.0000</pIBSMun><vIBSMun>0.00</vIBSMun></gIBSMun><vIBS>{vuf}</vIBS>'
            f'<gCBS><pCBS>{pcbs}</pCBS>{gr_c}<vCBS>{vcbs}</vCBS></gCBS></gIBSCBS></IBSCBS>')


def _nfe(itens, emissao='2026-10-10', numero=7):
    det = ''.join(f'''<det nItem="{k + 1}"><prod><xProd>ITEM {k}</xProd><NCM>{ncm}</NCM><CFOP>5102</CFOP><qCom>1</qCom><uCom>UN</uCom>
      <vUnCom>{v}</vUnCom><vProd>{v}</vProd></prod><imposto><ICMS><ICMS00/></ICMS>{g}</imposto></det>''' for k, (ncm, v, g) in enumerate(itens))
    tot = sum(Decimal(v) for _, v, _ in itens)
    return f'''<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe2926{numero:038d}"><ide><nNF>{numero}</nNF><dhEmi>{emissao}T10:00:00-03:00</dhEmi>
      <finNFe>1</finNFe><natOp>VENDA</natOp></ide><emit><CNPJ>22333444000155</CNPJ><xNome>DISTRIBUIDORA FICTICIA LTDA</xNome></emit><dest><CNPJ>{TOMA}</CNPJ></dest>{det}
      <total><ICMSTot><vNF>{tot}</vNF></ICMSTot></total></infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>'''.encode()


def _conf(raw):
    n = P.ler_xml(raw, 'x.xml')
    return n, R.conferir(R.de_json(n['rtc']), n['emissao'])


def test_tabela_oficial_carrega():
    t = R.tabelas()
    assert t['versao'] and t['cclass']['000001'] and t['cst']['000']
    assert R.aliquota_ref('2026-06-01') == {'CBS': Decimal('0.9'), 'IBSUF': Decimal('0.1'), 'IBSMun': Decimal('0.0')}
    c = R.cclass('200030', '2026-10-10', '200')
    assert c and c['cst'] == '200' and R.reducao(c, 'CBS', '2026-10-10') == Decimal('60.0')


def test_nota_correta_sem_pontos():
    _, pts = _conf(_nfe([('84713012', '1000.00', _ibscbs('000', '000001', '1000.00', vcbs='9.00', vuf='1.00'))]))
    assert pts == []


def test_reducao_divergente_e_ncm_fora_do_anexo():
    g = _ibscbs('200', '200030', '100.00', red='100.0000', vcbs='0.00', vuf='0.00')
    n, pts = _conf(_nfe([('84713012', '100.00', g)]))      # computador com cClassTrib de dispositivo médico e redução 100%
    msgs = ' | '.join(p['msg'] for p in pts)
    assert 'NCM 84713012 não consta da lista do cClassTrib 200030' in msgs
    assert 'CBS: redução de 100,00% na nota; a tabela oficial do cClassTrib 200030 prevê 60,00%' in msgs
    assert n['rtc']['tem'] is True


def test_conta_base_vezes_aliquota():
    _, pts = _conf(_nfe([('84713012', '1000.00', _ibscbs('000', '000001', '1000.00', vcbs='19.00', vuf='1.00'))]))
    assert any('CBS: base 1.000,00 × 0,90% = 9,00, mas a nota traz 19,00' in p['msg'] for p in pts)


def test_cclass_inexistente_e_cst_trocado():
    _, pts = _conf(_nfe([('84713012', '10.00', _ibscbs('000', '999999', '10.00', vcbs='0.09', vuf='0.01')),
                         ('84713012', '10.00', _ibscbs('200', '000001', '10.00', vcbs='0.09', vuf='0.01'))]))
    msgs = [p['msg'] for p in pts]
    assert any('cClassTrib 999999 não existe' in m for m in msgs)
    assert any('pertence ao CST 000, mas a nota informa CST 200' in m for m in msgs)


def test_sem_grupo_e_antes_de_2026():
    _, pts = _conf(_nfe([('84713012', '10.00', '')]))
    assert len(pts) == 1 and pts[0]['nivel'] == 'info' and 'sem o grupo IBS/CBS' in pts[0]['msg']
    _, pts = _conf(_nfe([('84713012', '10.00', '')], emissao='2025-12-20'))
    assert pts == []


def test_mesmo_ponto_em_varios_itens_vira_um():
    g = _ibscbs('200', '200030', '10.00', red='100.0000', vcbs='0.00', vuf='0.00')
    _, pts = _conf(_nfe([('84713012', '10.00', g)] * 3))
    p = next(p for p in pts if 'NCM 84713012' in p['msg'])
    assert p['itens'] == ['1', '2', '3']


def test_nfse_nacional_le_grupo():
    raw = f'''<NFSe xmlns="http://www.sped.fazenda.gov.br/nfse"><infNFSe Id="NFS29274082233344400015500000000000000000000000"><nNFSe>9</nNFSe>
      <emit><CNPJ>22333444000155</CNPJ><xNome>CLINICA FICTICIA LTDA</xNome></emit><valores><vLiq>1000.00</vLiq></valores>
      <IBSCBS><valores><vBC>1000.00</vBC><uf><pIBSUF>0.10</pIBSUF><pAliqEfetUF>0.10</pAliqEfetUF></uf><mun><pIBSMun>0.00</pIBSMun><pAliqEfetMun>0.00</pAliqEfetMun></mun>
      <fed><pCBS>0.90</pCBS><pAliqEfetCBS>0.90</pAliqEfetCBS></fed></valores><totCIBS><gIBS><vIBSTot>1.00</vIBSTot><gIBSUFTot><vIBSUF>1.00</vIBSUF></gIBSUFTot>
      <gIBSMunTot><vIBSMun>0.00</vIBSMun></gIBSMunTot></gIBS><gCBS><vCBS>9.00</vCBS></gCBS></totCIBS></IBSCBS>
      <DPS><infDPS><dhEmi>2026-10-05T10:00:00-03:00</dhEmi><dCompet>2026-10-01</dCompet><prest><CNPJ>22333444000155</CNPJ></prest><toma><CNPJ>{TOMA}</CNPJ></toma>
      <serv><cServ><cTribNac>040101</cTribNac><xDescServ>Consulta</xDescServ><cNBS>123012100</cNBS></cServ></serv>
      <valores><vServPrest><vServ>1000.00</vServ></vServPrest><trib><tribMun><tpRetISSQN>1</tpRetISSQN></tribMun></trib></valores>
      <IBSCBS><cIndOp>100301</cIndOp><valores><trib><gIBSCBS><CST>000</CST><cClassTrib>000001</cClassTrib></gIBSCBS></trib></valores></IBSCBS>
      </infDPS></DPS></infNFSe></NFSe>'''.encode()
    n, pts = _conf(raw)
    it = n['rtc']['itens'][0]
    assert n['modelo'] == 'NFS-e' and it['cst'] == '000' and it['cc'] == '000001' and it['v_cbs'] == '9.00' and it['nbs'] == '123012100'
    assert pts == []


def test_consulta_por_ncm_e_texto():
    r = R.r_codigo('90189099', 'NCM', '2026-10-10')
    assert any(x['cclass'] == '200030' for x in r['enquadramentos'])
    r = R.r_cclass('dispositivos medicos', '2026-10-10')       # sem acento também acha
    assert any(x['cclass'] == '200030' for x in r['itens'])
    assert R.r_versao('2026-10-10')['aliquota_referencia']['CBS'] == '0.9'


def test_conferencia_do_mes_soma_e_lista():
    a = P.ler_xml(_nfe([('84713012', '1000.00', _ibscbs('000', '000001', '1000.00', vcbs='9.00', vuf='1.00'))], numero=1), 'a.xml')
    b = P.ler_xml(_nfe([('84713012', '10.00', '')], numero=2), 'b.xml')
    c = P.ler_xml(_nfe([('84713012', '100.00', _ibscbs('200', '200030', '100.00', red='100.0000', vcbs='0.00', vuf='0.00'))], numero=3), 'c.xml')
    velha = {**a, 'chave': 'velha'}; velha.pop('rtc')
    r = P.conferencia_rtc([a, b, c, velha], '2026-10')
    assert (r['com_grupo'], r['sem_grupo'], r['sem_leitura']) == (2, 1, 1)
    assert r['valores']['cbs'] == '9.00' and r['valores']['cbs_credito'] == '9.00'
    assert r['sem_grupo_fornecedores'][0]['notas'] == 1
    assert {p['numero'] for p in r['pontos']} == {'3'}
