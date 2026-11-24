"""v3.0.56–v3.0.61: provisão de notas de entrada pelos XML (NFS-e Nacional, NFS-e ABRASF, CT-e, NF-e).

Dados sintéticos. Cobre a leitura de cada modelo, as retenções (listadas, deduzidas do líquido pelas alíquotas legais
e tiradas da descrição), as notas que ficam para revisão, os eventos de cancelamento, o pacote zip e as regras que
deixam nota fora da provisão (valor zero, mesma nota em dois padrões, cancelada, já exportada pelo MV, ajustes).
"""
import io
import json
import sqlite3
import zipfile
from decimal import Decimal

import pytest

import notas_mv_v353 as MV
import provisao_xml_v356 as X

TOMADORA = '11222333000181'
PRESTADOR = '44555666000199'


# ------------------------------------------------------------------ fábricas de XML sintético

def nfse_nacional(serv='1000.00', liq='1000.00', iss='0', iss_retido=False, irrf='', csll='', inss='', desc_incond='',
                  numero='123', descricao='SERVICOS DE CONSULTORIA', info='', cstat='', tomador=TOMADORA, emissao='2026-08-10'):
    trib_fed = ''.join(f'<{t}>{v}</{t}>' for t, v in (('vRetCP', inss), ('vRetIRRF', irrf), ('vRetCSLL', csll)) if v)
    desconto = f'<vDescCondIncond><vDescIncond>{desc_incond}</vDescIncond></vDescCondIncond>' if desc_incond else ''
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<NFSe xmlns="http://www.sped.fazenda.gov.br/nfse"><infNFSe Id="NFS3550308{numero.zfill(10)}">
  <nNFSe>{numero}</nNFSe>{f'<cStat>{cstat}</cStat>' if cstat else ''}
  <emit><CNPJ>{PRESTADOR}</CNPJ><xNome>PRESTADORA SINTETICA LTDA</xNome></emit>
  <valores><vISSQN>{iss}</vISSQN><vLiq>{liq}</vLiq></valores>
  {f'<xInfComp>{info}</xInfComp>' if info else ''}
  <DPS><infDPS>
    <dhEmi>{emissao}T10:00:00-03:00</dhEmi><dCompet>2026-07-31</dCompet>
    <prest><CNPJ>{PRESTADOR}</CNPJ></prest><toma><CNPJ>{tomador}</CNPJ></toma>
    <serv><cServ><xDescServ>{descricao}</xDescServ></cServ></serv>
    <valores><vServPrest><vServ>{serv}</vServ></vServPrest>{desconto}
      <trib><tribMun><tpRetISSQN>{'2' if iss_retido else '1'}</tpRetISSQN></tribMun><tribFed>{trib_fed}</tribFed></trib>
    </valores>
  </infDPS></DPS>
</infNFSe></NFSe>""".encode()


def nfse_abrasf(numero='77', serv='2000.00', liq='1867.00', iss='40.00', pis='13.00', cofins='60.00', csll='20.00', ir='0'):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<CompNfse xmlns="http://www.abrasf.org.br/nfse.xsd"><Nfse><InfNfse>
  <Numero>{numero}</Numero><CodigoVerificacao>AB12CD</CodigoVerificacao>
  <DataEmissao>2026-08-12T09:00:00</DataEmissao><Competencia>2026-08-01</Competencia>
  <Servico><Valores><ValorServicos>{serv}</ValorServicos><IssRetido>1</IssRetido><ValorIssRetido>{iss}</ValorIssRetido>
    <ValorPis>{pis}</ValorPis><ValorCofins>{cofins}</ValorCofins><ValorCsll>{csll}</ValorCsll><ValorIr>{ir}</ValorIr>
  </Valores><Discriminacao>LIMPEZA E CONSERVACAO</Discriminacao></Servico>
  <ValoresNfse><ValorLiquidoNfse>{liq}</ValorLiquidoNfse></ValoresNfse>
  <PrestadorServico><IdentificacaoPrestador><Cnpj>{PRESTADOR}</Cnpj></IdentificacaoPrestador><RazaoSocial>LIMPA TUDO LTDA</RazaoSocial></PrestadorServico>
  <TomadorServico><IdentificacaoTomador><CpfCnpj><Cnpj>{TOMADORA}</Cnpj></CpfCnpj></IdentificacaoTomador></TomadorServico>
</InfNfse></Nfse></CompNfse>""".encode()


def cte(toma='3', vtprest='850.00', vrec='850.00', cstat='100'):
    tomador = f'<toma3><toma>{toma}</toma></toma3>' if toma != '4' else f'<toma4><toma>4</toma><CNPJ>{TOMADORA}</CNPJ></toma4>'
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<cteProc xmlns="http://www.portalfiscal.inf.br/cte"><CTe><infCte Id="CTe29260844555666000199570010000004561000004561">
  <ide><nCT>456</nCT><dhEmi>2026-08-05T08:00:00-03:00</dhEmi>{tomador}
    <xMunIni>SALVADOR</xMunIni><UFIni>BA</UFIni><xMunFim>FEIRA DE SANTANA</xMunFim><UFFim>BA</UFFim></ide>
  <emit><CNPJ>{PRESTADOR}</CNPJ><xNome>TRANSPORTADORA SINTETICA</xNome></emit>
  <rem><CNPJ>99888777000166</CNPJ></rem><dest><CNPJ>{TOMADORA}</CNPJ></dest>
  <vPrest><vTPrest>{vtprest}</vTPrest><vRec>{vrec}</vRec></vPrest>
</infCte></CTe><protCTe><infProt><cStat>{cstat}</cStat></infProt></protCTe></cteProc>""".encode()


def nfe(numero='9001', vnf='1500.00', fin='1', cstat='100'):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe29260844555666000199550010000090011000090011">
  <ide><nNF>{numero}</nNF><dhEmi>2026-08-03T11:00:00-03:00</dhEmi><finNFe>{fin}</finNFe></ide>
  <emit><CNPJ>{PRESTADOR}</CNPJ><xNome>DISTRIBUIDORA SINTETICA</xNome></emit>
  <dest><CNPJ>{TOMADORA}</CNPJ></dest>
  <det nItem="1"><prod><xProd>LUVA DE PROCEDIMENTO</xProd></prod></det>
  <total><ICMSTot><vNF>{vnf}</vNF></ICMSTot></total>
</infNFe></NFe><protNFe><infProt><cStat>{cstat}</cStat></infProt></protNFe></nfeProc>""".encode()


def cancel_nfse(chave='35503080000000123'):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<evento xmlns="http://www.sped.fazenda.gov.br/nfse"><infEvento><pedRegEvento><infPedReg>
  <chNFSe>{chave}</chNFSe><dhEvento>2026-08-15T10:00:00-03:00</dhEvento>
  <e101101><xDesc>Cancelamento de NFS-e</xDesc><cMotivo>1</cMotivo><xMotivo>ERRO NA EMISSAO</xMotivo></e101101>
</infPedReg></pedRegEvento></infEvento></evento>""".encode()


def cancel_nfe(chave='29260844555666000199550010000090011000090011'):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<procEventoNFe xmlns="http://www.portalfiscal.inf.br/nfe"><evento><infEvento>
  <chNFe>{chave}</chNFe><dhEvento>2026-08-04T09:00:00-03:00</dhEvento><tpEvento>110111</tpEvento>
  <detEvento><xJust>MERCADORIA NAO ENTREGUE</xJust></detEvento>
</infEvento></evento></procEventoNFe>""".encode()


def _imps(n):
    return {i['tipo']: i['valor'] for i in n['impostos']}


# ------------------------------------------------------------------ leitura de cada modelo

def test_nfse_nacional_com_iss_irrf_e_csrf_fecha():
    n = X.ler_xml(nfse_nacional(serv='10000.00', liq='9185.00', iss='200.00', iss_retido=True, irrf='150.00', csll='465.00'))
    assert n['modelo'] == 'NFS-e' and n['numero'] == '123' and n['fornecedor_cod'] == PRESTADOR and n['tomador'] == TOMADORA
    assert n['emissao'] == '2026-08-10' and n['competencia'] == '2026-07-31'
    assert n['total'] == Decimal('10000.00') and n['liquido'] == Decimal('9185.00')
    assert _imps(n) == {'ISS': Decimal('200.00'), 'IRRF': Decimal('150.00'), 'CSRF': Decimal('465.00')}
    assert not n['problemas'] and not n['avisos']
    assert n['rateio'] == [{'perc': '100', 'valor': Decimal('10000.00'), 'setor': '', 'setor_nome': ''}]


def test_iss_nao_retido_nao_vira_retencao():
    n = X.ler_xml(nfse_nacional(serv='1000.00', liq='1000.00', iss='50.00', iss_retido=False))
    assert n['impostos'] == [] and not n['problemas']


def test_desconto_incondicionado_reduz_o_bruto():
    n = X.ler_xml(nfse_nacional(serv='1000.00', desc_incond='100.00', liq='900.00'))
    assert n['total'] == Decimal('900.00') and n['desconto'] == Decimal('100.00') and not n['problemas']


@pytest.mark.parametrize('liq,esperado', [('890.00', Decimal('110.00')),     # INSS 11% (Lei 8.212/91, art. 31)
                                          ('965.00', Decimal('35.00'))])     # INSS 3,5% (CPRB) — v3.0.57
def test_inss_deduzido_do_liquido_pelas_aliquotas_legais(liq, esperado):
    n = X.ler_xml(nfse_nacional(serv='1000.00', liq=liq))
    assert _imps(n) == {'INSS': esperado} and not n['problemas']
    assert any('deduzida do líquido' in a for a in n['avisos'])


def test_irrf_mais_csrf_deduzidos_juntos():
    n = X.ler_xml(nfse_nacional(serv='1000.00', liq='938.50'))        # 1,5% + 4,65% = 61,50
    assert _imps(n) == {'IRRF': Decimal('15.00'), 'CSRF': Decimal('46.50')} and not n['problemas']


def test_inss_escrito_so_na_descricao_v361():
    n = X.ler_xml(nfse_nacional(serv='10000.00', liq='8571.39', descricao='MAO DE OBRA. VALOR DO INSS: R$ 1.428,61'))
    assert _imps(n) == {'INSS': Decimal('1428.61')} and not n['problemas']
    assert any('descrição da nota' in a for a in n['avisos'])


def test_diferenca_sem_explicacao_fica_para_revisar():
    n = X.ler_xml(nfse_nacional(serv='1000.00', liq='930.00'))
    assert n['ajustavel'] == 'falta' and n['falta'] == Decimal('70.00') and n['impostos'] == []
    assert any('não diz de qual imposto' in p for p in n['problemas'])


def test_retencao_informada_mas_liquido_nao_reduzido():
    n = X.ler_xml(nfse_nacional(serv='1000.00', liq='1000.00', irrf='15.00'))
    assert n['ajustavel'] == 'negativo' and any('não foi reduzido' in p for p in n['problemas'])


def test_liquido_confirmado_pela_descricao_v361():
    n = X.ler_xml(nfse_nacional(serv='1000.00', liq='1000.00', irrf='15.00', descricao='DUPLICATA VALOR LIQUIDO 985,00'))
    assert n['liquido'] == Decimal('985.00') and not n['problemas'] and n.get('ajustavel') is None


def test_situacao_da_nfse_nao_autorizada_vira_problema():
    n = X.ler_xml(nfse_nacional(cstat='999'))
    assert any('Situação da NFS-e' in p for p in n['problemas'])


def test_nfse_abrasf_soma_pis_cofins_csll_na_csrf():
    n = X.ler_xml(nfse_abrasf())
    assert n['tipo'].endswith('(NFS-e municipal)') and n['chave'] == f'ABRASF-{PRESTADOR}-77-AB12CD'
    assert _imps(n) == {'ISS': Decimal('40.00'), 'CSRF': Decimal('93.00')}
    assert n['liquido'] == Decimal('1867.00') and not n['problemas'] and n['tomador'] == TOMADORA


@pytest.mark.parametrize('toma', ['3', '4'])
def test_cte_tomador_pelo_toma3_e_toma4(toma):
    n = X.ler_xml(cte(toma=toma))
    assert n['modelo'] == 'CT-e' and n['tomador'] == TOMADORA and n['total'] == Decimal('850.00')
    assert n['chave'] == '29260844555666000199570010000004561000004561' and not n['problemas']
    assert n['descricao'] == 'FRETE SALVADOR/BA A FEIRA DE SANTANA/BA'


def test_cte_tomador_remetente_nao_e_a_empresa():
    assert X.ler_xml(cte(toma='0'))['tomador'] == '99888777000166'


def test_cte_valor_a_receber_diferente_e_nao_autorizado():
    n = X.ler_xml(cte(vrec='800.00', cstat='101'))
    assert n['liquido'] == Decimal('800.00')
    assert any('Valor a receber' in p for p in n['problemas']) and any('não autorizado' in p for p in n['problemas'])


def test_nfe_le_destinataria_e_devolucao():
    n = X.ler_xml(nfe())
    assert n['modelo'] == 'NF-e' and n['tomador'] == TOMADORA and n['total'] == n['liquido'] == Decimal('1500.00')
    assert n['emissao'] == '2026-08-03' and not n['devolucao'] and not n['problemas']
    assert X.ler_xml(nfe(fin='4'))['devolucao'] is True
    assert any('não autorizada' in p for p in X.ler_xml(nfe(cstat='110'))['problemas'])


def test_valor_zero_marcado_sem_problema_de_valor():
    n = X.ler_xml(nfse_nacional(serv='0', liq='0'))
    assert n.get('zero') is True and 'Nota sem emitente, data ou valor' not in n['problemas']


# ------------------------------------------------------------------ eventos e segurança

def test_cancelamento_nfse_e_nfe_viram_eventos_v359():
    e = X.ler_xml(cancel_nfse(), 'canc.xml')
    assert e == {'evento': 'cancelamento', 'chave_nota': '35503080000000123', 'tipo': 'Cancelamento', 'motivo': 'ERRO NA EMISSAO',
                 'substituta': '', 'data': '2026-08-15', 'arquivo': 'canc.xml'}
    e = X.ler_xml(cancel_nfe())
    assert e['evento'] == 'cancelamento' and e['chave_nota'].startswith('2926') and e['motivo'] == 'MERCADORIA NAO ENTREGUE'


def test_doctype_e_xml_desconhecido_sao_recusados():
    with pytest.raises(ValueError, match='DOCTYPE'):
        X.ler_xml(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><NFSe/>')
    with pytest.raises(ValueError, match='não reconhecido'):
        X.ler_xml(b'<qualquer><coisa/></qualquer>')
    with pytest.raises(ValueError, match='2 MB'):
        X.ler_xml(b' ' * (X.MAX_XML + 1))


def test_pacote_zip_separa_notas_eventos_e_erros():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('agosto/nfse.xml', nfse_nacional())
        z.writestr('agosto/abrasf.XML', nfse_abrasf())
        z.writestr('agosto/frete.xml', cte())
        z.writestr('agosto/cancelamento.xml', cancel_nfse())
        z.writestr('agosto/quebrado.xml', b'<NFSe><infNFSe>')
        z.writestr('agosto/leia.txt', b'nao e xml')
    notas, erros = X.ler_pacote(buf.getvalue(), 'agosto.zip')
    assert sorted(n['modelo'] for n in notas) == ['CT-e', 'NFS-e', 'NFS-e']
    assert len(erros) == 1 and erros[0]['arquivo'].endswith('quebrado.xml')
    assert [e['chave_nota'] for e in X.ler_pacote.eventos] == ['35503080000000123']


def test_xml_solto_tambem_e_aceito():
    notas, erros = X.ler_pacote(nfe(), 'nota.xml')
    assert len(notas) == 1 and not erros and notas[0]['arquivo'] == 'nota.xml'


# ------------------------------------------------------------------ o que fica fora da provisão (_notas)

CID = 'emp1'


@pytest.fixture
def db():
    c = sqlite3.connect(':memory:')
    X._tabelas(c)
    yield c
    c.close()


def _guardar(db, n):
    db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, n['chave'], n['modelo'], n['emissao'], n['fornecedor_cod'],
               json.dumps(MV._ser(n), ensure_ascii=False), 'teste.zip', '2026-11-09T00:00:00+00:00'))


def _por_numero(db):
    return {n['numero']: n for n in X._notas(db, CID)}


def test_mesma_nfse_no_padrao_municipal_e_nacional_entra_uma_vez_v359(db):
    _guardar(db, X.ler_xml(nfse_nacional(numero='77', serv='2000.00', liq='2000.00')))
    _guardar(db, X.ler_xml(nfse_abrasf(numero='77', liq='2000.00', iss='0', pis='0', cofins='0', csll='0')))
    ns = X._notas(db, CID)
    assert len(ns) == 2 and sum(1 for n in ns if not n.get('ignorada')) == 1
    fora = next(n for n in ns if n.get('ignorada'))
    assert fora['chave'].startswith('ABRASF') and 'entra uma vez só' in fora['motivo_fora']


def test_nota_cancelada_fica_fora_e_avisa_se_ja_foi_para_a_dominio(db):
    n = X.ler_xml(nfse_nacional(numero='123'))
    _guardar(db, n)
    db.execute('INSERT INTO notas_xml_cancel_v359 VALUES (?,?,?,?,?,?,?)', (CID, X._dig(n['chave']), 'Cancelamento', 'ERRO', '', '2026-08-15', ''))
    x = _por_numero(db)['123']
    assert x['cancelada'] and x['ignorada'] and 'Cancelamento em 15/08/2026 (ERRO)' in x['motivo_fora']
    db.execute('INSERT INTO notas_mv_exportados_v353 VALUES (?,?,?)', (CID, n['chave'], ''))
    assert 'estorne o lançamento' in _por_numero(db)['123']['motivo_fora']


def test_valor_zero_fica_fora_salvo_se_incluir(db):
    _guardar(db, X.ler_xml(nfse_nacional(numero='5', serv='0', liq='0')))
    assert 'valor zero' in _por_numero(db)['5']['motivo_fora']
    chave = _por_numero(db)['5']['chave']
    db.execute('INSERT INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (CID, chave, 'incluir', ''))
    assert not _por_numero(db)['5'].get('ignorada')


def test_ajuste_escolhe_o_imposto_da_diferenca(db):
    n = X.ler_xml(nfse_nacional(numero='9', serv='1000.00', liq='930.00'))
    _guardar(db, n)
    db.execute('INSERT INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (CID, n['chave'], 'IRRF', ''))
    x = _por_numero(db)['9']
    assert _imps(x) == {'IRRF': Decimal('70.00')} and not x['problemas'] and x['ajuste'] == 'IRRF'


@pytest.mark.parametrize('ajuste,liquido,impostos', [('manter_retencao', Decimal('985.00'), {'IRRF': Decimal('15.00')}),
                                                      ('sem_retencao', Decimal('1000.00'), {})])
def test_ajuste_quando_o_liquido_nao_foi_reduzido(db, ajuste, liquido, impostos):
    n = X.ler_xml(nfse_nacional(numero='8', serv='1000.00', liq='1000.00', irrf='15.00'))
    _guardar(db, n)
    db.execute('INSERT INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (CID, n['chave'], ajuste, ''))
    x = _por_numero(db)['8']
    assert x['liquido'] == liquido and _imps(x) == impostos and not x['problemas']


def test_ajuste_ignorar(db):
    n = X.ler_xml(nfe(numero='31'))
    _guardar(db, n)
    db.execute('INSERT INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (CID, n['chave'], 'ignorar', ''))
    assert _por_numero(db)['31']['ignorada']


def test_nfe_que_ja_foi_pelo_mv_nao_entra_de_novo_v357(db):
    _guardar(db, X.ler_xml(nfe(numero='9001')))
    mv = {'notas': [{'numero': '009001', 'fornecedor': 'DISTRIBUIDORA SINTÉTICA LTDA', 'tipo': 'NOTA FISCAL', 'chave': 'mv-1', 'rateio': []}]}
    db.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)', (CID, 'sha', 'mv.pdf', '', '', 1, json.dumps(mv), ''))
    x = _por_numero(db)['9001']
    assert not x.get('ignorada') and any('também está no relatório do MV' in a for a in x['avisos'])
    db.execute('INSERT INTO notas_mv_exportados_v353 VALUES (?,?,?)', (CID, 'mv-1', ''))
    x = _por_numero(db)['9001']
    assert x['ignorada'] and x['motivo_fora'] == 'Já foi para o sistema contábil pelo relatório do MV'


def test_setor_sugerido_pela_mesma_nota_no_mv(db):
    _guardar(db, X.ler_xml(nfse_nacional(numero='123')))
    mv = {'notas': [{'numero': '123', 'fornecedor': 'PRESTADORA SINTETICA', 'tipo': 'NOTA FISCAL DE SERVICO', 'chave': 'mv-2',
                     'rateio': [{'setor': '36', 'setor_nome': 'CONTABILIDADE', 'valor': '1000.00'}]}]}
    db.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)', (CID, 'sha2', 'mv.pdf', '', '', 1, json.dumps(mv), ''))
    x = _por_numero(db)['123']
    assert x['rateio'][0]['setor'] == '36' and any('Setor 36 sugerido' in a for a in x['avisos'])


def test_lancamento_da_nota_xml_fecha_debito_e_credito():
    n = X.ler_xml(nfse_nacional(serv='10000.00', liq='9185.00', iss='200.00', iss_retido=True, irrf='150.00', csll='465.00'))
    ls, motivo = MV.lancamentos(n, {'debito': '339', 'credito': '109'}, {'ISS': '24', 'IRRF': '25', 'CSRF': '138'})
    assert not motivo
    deb = sum(l['valor'] for l in ls if l['lado'] == 'D')
    cred = sum(l['valor'] for l in ls if l['lado'] == 'C')
    assert deb == cred == Decimal('10000.00')
    assert {l['conta']: l['valor'] for l in ls if l['lado'] == 'C'} == {'109': Decimal('9185.00'), '24': Decimal('200.00'),
                                                                     '25': Decimal('150.00'), '138': Decimal('465.00')}


def test_mesma_nfse_com_valor_escrito_diferente_entra_uma_vez_v3156(db):
    # o Nacional traz "18400" e o municipal "18400.00": é a mesma nota
    _guardar(db, X.ler_xml(nfse_nacional(numero='483', serv='18400', liq='18400')))
    _guardar(db, X.ler_xml(nfse_abrasf(numero='483', serv='18400.00', liq='18400.00', iss='0', pis='0', cofins='0', csll='0')))
    ns = X._notas(db, CID)
    assert len(ns) == 2 and sum(1 for n in ns if not n.get('ignorada')) == 1
