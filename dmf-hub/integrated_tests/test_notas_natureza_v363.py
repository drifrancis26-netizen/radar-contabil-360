"""v3.0.63: CFOP e NCM da NF-e, código do serviço da NFS-e, classificação por NCM e sugestões. Dados sintéticos."""
import asyncio
import json
import sqlite3
import sys
import types
from decimal import Decimal

import pytest
from fastapi import HTTPException

import notas_mv_v353 as MV
import notas_natureza_v363 as NAT
import provisao_xml_v356 as X
from test_provisao_xml_v356 import TOMADORA, PRESTADOR, nfse_nacional, nfse_abrasf

CID = 'emp1'


def item(n, cfop='5102', ncm='30049099', prod='DIPIRONA 500MG', q='10', vun='5.00', vprod='50.00', desc='', frete='', ipi='', st=''):
    return f"""<det nItem="{n}"><prod><cProd>{n}</cProd><xProd>{prod}</xProd><NCM>{ncm}</NCM><CFOP>{cfop}</CFOP><uCom>UN</uCom>
      <qCom>{q}</qCom><vUnCom>{vun}</vUnCom><vProd>{vprod}</vProd>{f'<vDesc>{desc}</vDesc>' if desc else ''}{f'<vFrete>{frete}</vFrete>' if frete else ''}</prod>
      <imposto><ICMS><ICMS10>{f'<vICMSST>{st}</vICMSST>' if st else ''}</ICMS10></ICMS>{f'<IPI><IPITrib><vIPI>{ipi}</vIPI></IPITrib></IPI>' if ipi else ''}</imposto></det>"""


def nfe_itens(itens, vnf, numero='7001', natop='VENDA DE MERCADORIA', fat='', fin='1'):
    cobr = f'<cobr><fat><nFat>1</nFat><vLiq>{fat}</vLiq></fat></cobr>' if fat else ''
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe292608{PRESTADOR}5500100000{numero}1000{numero}">
  <ide><natOp>{natop}</natOp><nNF>{numero}</nNF><dhEmi>2026-08-03T11:00:00-03:00</dhEmi><finNFe>{fin}</finNFe></ide>
  <emit><CNPJ>{PRESTADOR}</CNPJ><xNome>DISTRIBUIDORA SINTETICA</xNome></emit><dest><CNPJ>{TOMADORA}</CNPJ></dest>
  {''.join(itens)}<total><ICMSTot><vNF>{vnf}</vNF></ICMSTot></total>{cobr}
</infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>""".encode()


# ------------------------------------------------------------------ catálogo (puro)

@pytest.mark.parametrize('cfop,tipo', [('5102', 'compra'), ('6102', 'compra'), ('5405', 'compra'), ('5551', 'compra'), ('5933', 'compra'),
                                       ('5910', 'remessa'), ('5915', 'remessa'), ('6908', 'remessa'), ('5117', 'remessa'),
                                       ('5152', 'transferencia'), ('5557', 'transferencia'), ('5202', 'devolucao'), ('5949', 'outras'),
                                       ('5999', 'desconhecido'), ('', 'desconhecido')])
def test_tipo_do_cfop_do_fornecedor(cfop, tipo):
    assert NAT.tipo_cfop(cfop) == tipo


def test_operacao_da_nota_pelos_itens():
    assert NAT.operacao([{'cfop': '5102'}, {'cfop': '5405'}])['tipo'] == 'compra'
    assert NAT.operacao([{'cfop': '5910'}, {'cfop': '5152'}])['tipo'] == 'remessa'
    assert NAT.operacao([{'cfop': '5102'}, {'cfop': '5910'}])['tipo'] == 'mista'
    assert NAT.operacao([{'cfop': '5949'}])['tipo'] == 'outras'
    assert NAT.operacao([{'cfop': '5915'}])['texto'] == '5.915 remessa para conserto ou reparo'


@pytest.mark.parametrize('cod,item', [('070201', '07.02'), ('7.02', '07.02'), ('0702', '07.02'), ('702', '07.02'), ('17.19', '17.19'),
                                      ('171901', '17.19'), ('', ''), ('abc', '')])
def test_item_da_lc116(cod, item):
    assert NAT.item_lc116(cod) == item


def test_servico_e_itens_de_inss():
    assert NAT.servico('070201') == {'codigo': '070201', 'municipal': '', 'item': '07.02', 'grupo': 'Engenharia, construção civil e limpeza',
                                     'inss': 'execução de obra', 'generico': False, 'descricao': ''}
    assert NAT.servico('171901')['inss'] == '' and NAT.servico('980101') == {}
    g = NAT.servico('990101', '001', 'Serviços sem a incidência de ISSQN e ICMS')
    assert g['generico'] and g['item'] == '99.01' and g['descricao'] == 'Serviços sem a incidência de ISSQN e ICMS'


def test_ratear_fecha_ao_centavo():
    partes = NAT.ratear(Decimal('100.00'), [Decimal('1'), Decimal('1'), Decimal('1')])
    assert sum(partes) == Decimal('100.00') and sorted(partes) == [Decimal('33.33'), Decimal('33.33'), Decimal('33.34')]
    assert NAT.ratear(Decimal('10'), [Decimal('0')]) is None


def test_regra_ncm_pelo_prefixo_mais_longo():
    rs = {'30': {'debito': '1'}, '3004': {'debito': '2'}, '30049099': {'debito': '3'}}
    assert NAT.regra_ncm(rs, '3004.90.99') == ('30049099', {'debito': '3'})
    assert NAT.regra_ncm(rs, '30041000') == ('3004', {'debito': '2'})
    assert NAT.regra_ncm(rs, '30021000') == ('30', {'debito': '1'})
    assert NAT.regra_ncm(rs, '40151900') == (None, None)


def test_possivel_imobilizado_por_capitulo_e_valor():
    assert NAT.possivel_imobilizado({'ncm': '84713012', 'unitario': Decimal('3500.00')})
    assert not NAT.possivel_imobilizado({'ncm': '84713012', 'unitario': Decimal('1200.00')})      # até R$ 1.200 pode ser despesa
    assert not NAT.possivel_imobilizado({'ncm': '30049099', 'unitario': Decimal('9000.00')})      # medicamento não é ativo


# ------------------------------------------------------------------ leitura da NF-e

def test_nfe_le_itens_cfop_ncm_e_valor_do_item():
    n = X.ler_xml(nfe_itens([item(1, vprod='50.00', desc='2.00', frete='1.50', ipi='0.50', st='3.00'),
                             item(2, ncm='40151900', prod='LUVA', q='100', vun='0.40', vprod='40.00')], '93.00'))
    assert n['natureza_op'] == 'VENDA DE MERCADORIA' and n['operacao']['tipo'] == 'compra' and n['operacao']['cfops'] == ['5102']
    assert [(i['ncm'], i['valor']) for i in n['itens']] == [('30049099', Decimal('53.00')), ('40151900', Decimal('40.00'))]
    assert n['itens'][1]['unitario'] == Decimal('0.40') and n['itens'][1]['quantidade'] == Decimal('100')
    assert not n['problemas'] and n['v'] == X.VERSAO_LEITURA


def test_nfe_mista_e_outras_ficam_para_revisar():
    n = X.ler_xml(nfe_itens([item(1), item(2, cfop='5910', prod='BRINDE')], '100.00'))
    assert n['ajustavel'] == 'mista' and any('5.910 bonificação' in p for p in n['problemas'])
    n = X.ler_xml(nfe_itens([item(1, cfop='5949')], '50.00'))
    assert n['ajustavel'] == 'outras' and any(p.startswith('CFOP 5.949') for p in n['problemas'])


def test_avisos_de_imobilizado_fatura_e_devolucao():
    n = X.ler_xml(nfe_itens([item(1, ncm='84713012', prod='NOTEBOOK', q='2', vun='3500.00', vprod='7000.00')], '7000.00', fat='6800.00'))
    assert any('Possível imobilizado: NOTEBOOK (NCM 8471.30.12, R$ 3.500,00' in a for a in n['avisos'])
    assert any('A fatura da nota cobra R$ 6.800,00' in a for a in n['avisos']) and not n['problemas']
    n = X.ler_xml(nfe_itens([item(1, cfop='5202')], '50.00'))
    assert any('CFOP de devolução' in a for a in n['avisos'])


def test_nfse_traz_codigo_do_servico_e_aviso_de_inss():
    xml = nfse_nacional(serv='1000.00', liq='1000.00').replace(b'<cServ>', b'<cServ><cTribNac>070201</cTribNac>')
    n = X.ler_xml(xml)
    assert n['servico']['item'] == '07.02' and any('costuma ter retenção de INSS' in a for a in n['avisos'])
    n = X.ler_xml(nfse_nacional(serv='1000.00', liq='890.00').replace(b'<cServ>', b'<cServ><cTribNac>070201</cTribNac>'))
    assert not any('costuma ter retenção' in a for a in n['avisos'])                         # INSS deduzido: sem aviso
    a = X.ler_xml(nfse_abrasf().replace(b'<Discriminacao>', b'<ItemListaServico>7.10</ItemListaServico><Discriminacao>'))
    assert a['servico']['grupo'].startswith('Engenharia') and a['servico']['inss'] == 'limpeza e conservação'


# ------------------------------------------------------------------ provisão (_notas/_estado) e lançamento

@pytest.fixture
def db(monkeypatch):
    c = sqlite3.connect(':memory:')
    X._tabelas(c)
    monkeypatch.setattr(X, '_ctx', lambda req, company_id, gravar=False: (CID, lambda: c))
    monkeypatch.setattr(MV, '_plano', lambda db, cid: {})
    monkeypatch.setitem(sys.modules, 'hub_setup', types.SimpleNamespace(company_record=lambda db, cid: (TOMADORA, 'EMPRESA TESTE')))
    yield c
    c.close()


def guardar(db, n):
    db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, n['chave'], n['modelo'], n['emissao'], n['fornecedor_cod'],
               json.dumps(MV._ser(n), ensure_ascii=False), 't.zip', ''))


def estado(db):
    lido, notas, regras, exc, imp, exp = X._estado(db, CID)
    return {n['numero']: n for n in notas}, {n['numero']: n for n in X._estado.ignoradas}, regras, exc, imp


def test_remessa_fica_fora_por_padrao_e_entra_se_incluir(db):
    n = X.ler_xml(nfe_itens([item(1, cfop='5915', prod='MONITOR PARA CONSERTO')], '800.00', numero='7002'))
    guardar(db, n)
    _, fora, *_ = estado(db)
    assert 'Nada a pagar pelo CFOP do fornecedor (5.915 remessa para conserto ou reparo)' in fora['7002']['motivo_fora']
    db.execute('INSERT INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (CID, n['chave'], 'incluir', ''))
    dentro, *_ = estado(db)
    assert '7002' in dentro


def test_mista_incluida_por_escolha_perde_o_problema(db):
    n = X.ler_xml(nfe_itens([item(1), item(2, cfop='5910')], '100.00', numero='7003'))
    guardar(db, n)
    assert estado(db)[0]['7003']['problemas']
    db.execute('INSERT INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (CID, n['chave'], 'incluir', ''))
    x = estado(db)[0]['7003']
    assert not x['problemas'] and 'Nota inteira na provisão (escolha sua).' in x['avisos']


def _ncm(db, pref, deb, destino=''):
    return asyncio.run(X.rota_ncm(CID, type('R', (), {'json': staticmethod(lambda: _co({'prefixo': pref, 'debito': deb, 'destino': destino}))})()))


async def _aw(v):
    return v


def _co(v):
    return _aw(v)


def test_classificacao_por_ncm_divide_o_debito(db):
    n = X.ler_xml(nfe_itens([item(1, vprod='60.00'), item(2, ncm='40151900', prod='LUVA', vprod='40.00')], '100.00', numero='7004'))
    guardar(db, n)
    _ncm(db, '3004', '1301', 'estoque')
    _ncm(db, '40151900', '4205', 'consumo')
    dentro, _, regras, exc, imp = estado(db)
    x = dentro['7004']
    assert x['debitos_ncm'] == [{'conta': '1301', 'valor': Decimal('60.00')}, {'conta': '4205', 'valor': Decimal('40.00')}]
    assert x['debito_resto'] == 0
    ls, motivo = MV.lancamentos(x, {'credito': '2101'}, {})                    # fornecedor sem débito: o NCM basta
    assert not motivo and [(l['lado'], l['conta'], l['valor']) for l in ls] == [('D', '1301', Decimal('60.00')), ('D', '4205', Decimal('40.00')),
                                                                                ('C', '2101', Decimal('100.00'))]
    ls, _ = MV.lancamentos(x, {'debito': '9999', 'credito': '2101', '_excecao': True}, {})     # débito só desta nota vence o NCM
    assert [(l['conta'], l['valor']) for l in ls if l['lado'] == 'D'] == [('9999', Decimal('100.00'))]
    assert X.rota_ncm_lista(CID, None)['regras'][0] == {'prefixo': '3004', 'ncm_fmt': '3004', 'debito': '1301', 'destino': 'estoque',
                                                       'destino_nome': 'Estoque'}


def test_item_sem_ncm_classificado_usa_o_fornecedor_ou_pede_conta(db):
    n = X.ler_xml(nfe_itens([item(1, vprod='60.00'), item(2, ncm='40151900', vprod='40.00')], '100.00', numero='7005'))
    guardar(db, n)
    _ncm(db, '3004', '1301')
    x = estado(db)[0]['7005']
    assert x['debito_resto'] == Decimal('40.00')
    assert 'dos itens sem NCM classificado (R$ 40,00)' in MV.lancamentos(x, {'credito': '2101'}, {})[1]
    ls, _ = MV.lancamentos(x, {'debito': '4299', 'credito': '2101', 'setor': '36'}, {})
    assert [(l['conta'], l['valor'], l['cc']) for l in ls if l['lado'] == 'D'] == [('1301', Decimal('60.00'), '36'), ('4299', Decimal('40.00'), '36')]


def test_itens_que_nao_fecham_com_a_nota_nao_usam_ncm(db):
    n = X.ler_xml(nfe_itens([item(1, vprod='60.00')], '100.00', numero='7006'))
    guardar(db, n)
    _ncm(db, '3004', '1301')
    x = estado(db)[0]['7006']
    assert 'debitos_ncm' not in x and any('classificação por NCM não foi' in a for a in x['avisos'])


def test_ncm_rejeita_prefixo_e_destino_invalidos(db):
    with pytest.raises(HTTPException):
        _ncm(db, '300', '1301')
    with pytest.raises(HTTPException):
        _ncm(db, '3004', '1301', 'outro')
    _ncm(db, '3004', '1301'); _ncm(db, '3004', '')
    assert X.rota_ncm_lista(CID, None)['regras'] == []


# ------------------------------------------------------------------ sugestões e classificação em lote

def _nfse_de(cnpj, nome, numero, item_lc):
    x = nfse_nacional(numero=numero).replace(PRESTADOR.encode(), cnpj.encode()).replace(b'PRESTADORA SINTETICA LTDA', nome.encode())
    return X.ler_xml(x.replace(b'<cServ>', f'<cServ><cTribNac>{item_lc}</cTribNac>'.encode()))


def test_sugestoes_de_debito_credito_e_semelhantes():
    ns = [_nfse_de('11111111000111', 'CONSTRUTORA ALFA LTDA', '1', '070201'), _nfse_de('22222222000122', 'OBRAS BETA LTDA', '2', '070201'),
          _nfse_de('33333333000133', 'REFORMAS GAMA LTDA', '3', '070202'), _nfse_de('44444444000144', 'CONTABIL DELTA', '4', '171901')]
    regras = {'11111111000111': {'debito': '4101', 'credito': '2101'}, '44444444000144': {'debito': '4500', 'credito': '2101'},
              '55555555000155': {'credito': '2101'}}
    plano = {'4101': {'description': 'MANUTENCAO PREDIAL', 'analytical': True}, '2290': {'description': 'OBRAS BETA FORNECEDOR', 'analytical': True}}
    s = X._sugestoes('22222222000122', ns, regras, plano)
    assert s['sugestao_debito']['code'] == '4101' and 'CONSTRUTORA ALFA' in s['sugestao_debito']['motivo'] and '07.02' in s['sugestao_debito']['motivo']
    assert s['sugestao_credito']['code'] == '2290'                                  # nome do fornecedor no plano
    assert [x['cod'] for x in s['semelhantes']] == ['33333333000133']              # mesmo item 07.02, sem classificação; ALFA já tem
    s = X._sugestoes('11111111000111', ns, regras, plano)
    assert [x['cod'] for x in s['semelhantes']] == ['22222222000122', '33333333000133'] and s['sugestao_debito'] is None
    s = X._sugestoes('44444444000144', ns, regras, plano)
    assert s['semelhantes'] == [] and s['sugestao_debito'] is None                   # 17.19: ninguém mais fornece
    s = X._sugestoes('33333333000133', ns, regras, {})
    assert s['sugestao_debito']['code'] == '4101' and s['sugestao_credito']['code'] == '2101'   # conta de fornecedores mais usada (3x)


def test_regra_em_lote_mantem_o_que_cada_fornecedor_ja_tinha(db):
    db.execute("INSERT INTO notas_mv_regras_v353 VALUES (?, '222', '', '2999', '')", (CID,))
    req = type('R', (), {'json': staticmethod(lambda: _co({'fornecedores': ['111', '222', ''], 'debito': '4101'}))})()
    assert asyncio.run(X.rota_regra_lote(CID, req)) == {'saved': True, 'fornecedores': 2}
    assert dict((c, (d, k)) for c, d, k in db.execute('SELECT fornecedor_cod,debito,credito FROM notas_mv_regras_v353')) == {
        '111': ('4101', ''), '222': ('4101', '2999')}
    vazio = type('R', (), {'json': staticmethod(lambda: _co({'fornecedores': ['111']}))})()
    with pytest.raises(HTTPException):
        asyncio.run(X.rota_regra_lote(CID, vazio))


# ------------------------------------------------------------------ casos vistos nos XML reais do SIEG (agosto/2026)

def _com(xml, cod, regime=None, xtrib=None):
    xml = xml.replace(b'<cServ>', f'<cServ><cTribNac>{cod}</cTribNac>'.encode())
    if regime:
        xml = xml.replace(b'<prest>', f'<prest><regTrib><opSimpNac>{regime}</opSimpNac></regTrib>'.encode())
    if xtrib:
        xml = xml.replace(b'<nNFSe>', f'<xTribNac>{xtrib}</xTribNac><nNFSe>'.encode())
    return X.ler_xml(xml)


def test_mei_em_obra_avisa_cpp_e_nao_retencao():
    n = _com(nfse_nacional(serv='8100.00', liq='8100.00'), '070201', regime='2')
    assert n['regime'] == 'MEI'
    assert not any('costuma ter retenção de INSS' in a for a in n['avisos'])
    assert any('Prestador MEI em serviço 07.02' in a and 'art. 18-B' in a for a in n['avisos'])
    n = _com(nfse_nacional(serv='800.00', liq='800.00'), '171901', regime='2')       # MEI em outro serviço: sem aviso
    assert not n['avisos']


def test_sem_incidencia_de_iss_nao_agrupa_fornecedores():
    a = _com(nfse_nacional(numero='1').replace(PRESTADOR.encode(), b'77777777000177'), '990101', xtrib='Servicos sem a incidencia de ISSQN e ICMS')
    b = _com(nfse_nacional(numero='2').replace(PRESTADOR.encode(), b'88888888000188'), '990101')
    assert a['servico']['descricao'].startswith('Servicos sem a incidencia')
    s = X._sugestoes('77777777000177', [a, b], {'88888888000188': {'debito': '4101', 'credito': '2101'}}, {})
    assert s['sugestao_debito'] is None and s['semelhantes'] == []


def test_nfse_sem_tomador_entra_a_revisar_e_nao_some(db):
    n = X.ler_xml(nfse_nacional(numero='27', serv='13094.72', liq='13094.72').replace(f'<toma><CNPJ>{TOMADORA}</CNPJ></toma>'.encode(), b''))
    assert n['tomador'] == ''
    X._sem_tomador(n)
    assert n['ajustavel'] == 'tomador' and n['problemas'] == ['O XML não identifica o tomador: confirme que a nota é desta empresa']
    X._sem_tomador(n)
    assert len(n['problemas']) == 1                                                 # não repete
    guardar(db, n)
    x = estado(db)[0]['27']
    assert x['problemas'] and MV.lancamentos(x, {'debito': '1', 'credito': '2'}, {})[0] is None
    db.execute('INSERT INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (CID, n['chave'], 'incluir', ''))
    x = estado(db)[0]['27']
    assert not x['problemas'] and MV.lancamentos(x, {'debito': '1', 'credito': '2'}, {})[1] == ''


def test_descricao_do_servico_inteira_para_classificar_sem_abrir_o_pdf():
    longa = 'Referente ao servico de instalacao de portas e rodape. ' * 12                 # ~660 caracteres
    n = _com(nfse_nacional(descricao=longa), '070201', xtrib='Execucao, por empreitada ou subempreitada, de obras de construcao civil, hidraulica ou eletrica e de outras obras semelhantes, inclusive sondagem, perfuracao de pocos, escavacao')
    assert len(n['descricao']) > 600 and n['descricao'].startswith('Referente ao servico de instalacao')
    assert n['servico']['descricao'].endswith('escavacao')                              # nome oficial inteiro, sem cortar no meio


@pytest.mark.parametrize('texto,servico,pagamento,generica', [
    ('SERVIÇOS PRESTADOSBR BR DADOS PARA PAGAMENTOBR BANCO INTER  077BR Agência 0001BR Conta 546900020BR CNPJ 68100927000137 PIX',
     'SERVIÇOS PRESTADOS', 'DADOS PARA PAGAMENTO · BANCO INTER 077 · Agência 0001 · Conta 546900020 · CNPJ 68100927000137 PIX', True),
    ('Instalacao de portas e rodape. Retencao INSS 11% DADOS BANCARIOS P PAGTO. Banco Caixa Agencia 4586 Conta 440-8',
     'Instalacao de portas e rodape. Retencao INSS 11%', 'DADOS BANCARIOS P PAGTO. Banco Caixa Agencia 4586 Conta 440-8', False),
    ('Serviços jurídicos', 'Serviços jurídicos', '', False),
    ('SERVIÇO PRESTADO.', 'SERVIÇO PRESTADO.', '', True),
    ('Manutencao<br>preventiva &lt;br/&gt;mensal', 'Manutencao · preventiva · mensal', '', False),
    ('Transporte de carga pela BR 324 ate Feira de Santana', 'Transporte de carga pela BR 324 ate Feira de Santana', '', False),
])
def test_descricao_limpa_e_sem_dados_de_pagamento(texto, servico, pagamento, generica):
    d = NAT.limpar_descricao(texto)
    assert (d['servico'], d['pagamento'], d['generica']) == (servico, pagamento, generica)


def test_dados_de_pagamento_saem_da_descricao_e_do_historico():
    xml = nfse_nacional(descricao='Consultoria tributaria mensal. Chave PIX: 12345678000199')
    n = X.ler_xml(xml)
    assert n['descricao'] == 'Consultoria tributaria mensal.' and n['pagamento'] == 'Chave PIX: 12345678000199'
    assert 'PIX' not in MV.historico(n)
    antiga = dict(n, descricao='SERVIÇOS PRESTADOS BANCO INTER 077 AGENCIA 0001 CONTA 5469')
    del antiga['pagamento']
    X._separar_descricao(antiga)                                                       # nota guardada por versão anterior
    assert antiga['descricao'] == 'SERVIÇOS PRESTADOS' and antiga['desc_generica'] and antiga['pagamento'].startswith('BANCO INTER')


def test_vencimento_e_deposito_em_conta_sao_dados_de_pagamento():
    d = NAT.limpar_descricao('GERENCIAMENTO DA OBRA, MES 16, DE 01/07 A 31/07/26 VENCIMENTO: 10/08/2026 DEPÓSITO EM CONTA')
    assert d['servico'] == 'GERENCIAMENTO DA OBRA, MES 16, DE 01/07 A 31/07/26' and d['pagamento'].startswith('VENCIMENTO: 10/08/2026')
