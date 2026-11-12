"""v3.0.27: Provisões do SPED Fiscal. SPED sintético (nomes e valores inventados) com C100/C190, D100/D190,
nota cancelada e saída; bloco 9 calculado de verdade."""
import pytest

import sped_provisao_v327 as S
from test_v109_motor import client  # noqa: F401

CNPJ = '11222333000181'


def sped(cnpj=CNPJ, valor_nf='300,00', estraga_9900=False, ipi_duplo=False):
    corpo = [
        ['0000', '019', '0', '01122025', '31122025', 'EMPRESA TESTE LTDA', cnpj, '', 'BA', '123', '2919207', '', '', 'A', '1'],
        ['0001', '0'],
        ['0150', 'F1', 'FORNECEDOR UM LTDA', '1058', '99888777000166', '', '', '2919207', '', 'RUA', '1', '', 'CENTRO'],
        ['0150', 'F2', 'TRANSPORTES DOIS', '1058', '55444333000122', '', '', '2919207', '', 'RUA', '2', '', 'CENTRO'],
        ['0990', '5'],
        ['C001', '0'],
        ['C100', '0', '1', 'F1', '55', '00', '1', '101', 'CHAVE101', '01122025', '03122025', valor_nf, '1', '0', '0', '300,00',
         '0', '0', '0', '0', '0', '0', '0', '0', '10,00', '0', '0', '0', '0'],
        ['C190', '000', '1556', '0', '250,00', '0', '0', '0', '0', '0', '10,00', ''],
        ['C190', '040', '1910', '0', '50,00', '0', '0', '0', '0', '0', '0', ''],
        ['C100', '0', '1', 'F1', '55', '02', '1', '102', 'CHAVE102', '01122025', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', ''],
        ['C100', '1', '0', '', '65', '00', '1', '900', 'CHAVE900', '05122025', '05122025', '80,00', '0', '0', '0', '80,00',
         '9', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0'],
        ['C190', '000', '5102', '0', '84,00' if ipi_duplo else '80,00', '0', '8,00', '0', '0', '0', '4,00' if ipi_duplo else '0', ''],
        ['C990', '0'],
        ['D001', '0'],
        ['D100', '0', '1', 'F2', '57', '00', '1', '', '55', 'CTE55', '10122025', '11122025', '0', '', '40,00', '0', '0', '40,00',
         '0', '0', '0', '0', '', ''],
        ['D190', '000', '1353', '0', '40,00', '0', '0', '0', ''],
        ['D990', '0'],
        ['E001', '0'],
        ['E100', '01122025', '31122025'],
        ['E110', '8,00', '0', '2,00', '0', '0', '0', '1,00', '0', '0', '9,00', '0', '9,00', '0', '0'],
        ['E111', 'BA009999', 'acrescimo teste', '2,00'],
        ['E111', 'BA029999', 'exclusao teste', '1,00'],
        ['E990', '0'],
        ['9001', '0'],
    ]
    regs = [r[0] for r in corpo] + ['9900', '9990', '9999']
    tipos = sorted(set(regs))
    cont = {k: regs.count(k) for k in tipos}
    cont['9900'] = len(tipos)
    bloco9 = [['9900', k, str(cont[k] + (1 if estraga_9900 and k == 'C190' else 0))] for k in tipos]
    total = len(corpo) + len(bloco9) + 2
    linhas = corpo + bloco9 + [['9990', str(len(bloco9) + 3)], ['9999', str(total)]]
    return ('\r\n'.join('|' + '|'.join(r) + '|' for r in linhas) + '\r\n').encode('latin-1') + b'\x15\xff assinatura'


def test_le_entradas_saidas_e_apuracao():
    l = S.ler(sped())
    assert [(n['registro'], n['op'], n['numero']) for n in l['notas']] == [('C100', 'E', '101'), ('C100', 'S', '900'), ('D100', 'E', '55')]
    assert [n['numero'] for n in l['fora']] == ['102']
    assert l['notas'][0]['data'] == '2025-12-03' and l['notas'][1]['participante'] == 'CONSUMIDOR FINAL'
    assert l['e110']['icms_recolher'] == S.Decimal('9.00') and len(l['e111']) == 2


@pytest.mark.parametrize('kw,msg', [({'valor_nf': '310,00'}, 'CFOPs não somam'), ({'estraga_9900': True}, '9900')])
def test_arquivo_que_nao_confere_bloqueia(kw, msg):
    with pytest.raises(ValueError, match=msg):
        S.ler(sped(**kw))


def test_ipi_contado_duas_vezes_no_c190_e_aceito_com_aviso():
    l = S.ler(sped(ipi_duplo=True))
    n = [x for x in l['notas'] if x['numero'] == '900'][0]
    assert n['cfops'][0]['valor'] == S.Decimal('80.00') and 'IPI' in l['avisos'][0]
    p = S.provisoes(l, REGRAS, CFG, PLANO)
    assert p['totais']['saidas']['notas'] == S.Decimal('80.00') and any('IPI' in a for a in p['avisos'])
    with pytest.raises(S.SpedDivergente, match='CFOPs não somam'):   # diferença que não é o IPI pede confirmação (v3.0.117)
        S.ler(sped(ipi_duplo=True, valor_nf='301,00'))


def test_recibo_rec_recusado():
    with pytest.raises(ValueError, match='REC'):
        S.ler(b'RC0136442779000142150120261351')


PLANO = {c: {'analytical': True} for c in ('880', '506', '700', '504', '300', '310', '210')}
REGRAS = {'1556': {'acao': 'provisionar', 'debito': '880'}, '1910': {'acao': 'ignorar'}, '1353': {'acao': 'provisionar', 'debito': '880'},
          '5102': {'acao': 'provisionar', 'credito': '300'}}
CFG = {'conta_fornecedor': '506', 'conta_clientes': '504'}


def test_provisoes_entradas_e_saidas():
    l = S.ler(sped())
    p = S.provisoes(l, {k: v for k, v in REGRAS.items() if k != '1353'}, CFG, PLANO)
    assert any('1353' in x for x in p['pendencias']) and not p['totais']['confere']
    p = S.provisoes(l, REGRAS, {**CFG, 'participantes': {'55444333000122': '700'}}, PLANO)
    assert p['totais']['confere'] and not p['pendencias']
    assert [(x['debit'], x['credit'], str(x['value'])) for x in p['lancamentos']] == [
        ('880', '506', '250.00'), ('504', '300', '80.00'), ('880', '700', '40.00')]
    h = p['lancamentos'][0]['history']
    assert h.startswith('AQUISICAO DE MATERIAL DE USO E CONSUMO CONF. NF-E 101') and 'FORNECEDOR UM' in h
    assert p['lancamentos'][1]['history'].startswith('VENDA DE MERCADORIA CONF. NFC-E 900')


def test_icms_das_saidas_e_ajustes_conferem_com_e110():
    l = S.ler(sped())
    p = S.provisoes(l, REGRAS, {**CFG, 'lancar_icms_saidas': True, 'conta_icms_vendas': '310', 'conta_icms_recolher': '210'}, PLANO)
    ic = [(x['debit'], x['credit'], str(x['value'])) for x in p['lancamentos'] if x['tipo'] in ('ICMS', 'AJUSTE ICMS')]
    assert ic == [('310', '210', '8.00'), ('310', '210', '2.00'), ('210', '310', '1.00')]
    assert p['totais']['icms']['lancado_liquido'] == S.Decimal('9.00') == p['totais']['icms']['e110_recolher'] and not p['avisos']


def test_ipi_recuperavel_e_conta_invalida():
    l = S.ler(sped())
    rg = {**REGRAS, '1556': {'acao': 'provisionar', 'debito': '880', 'recupera_ipi': True}}
    p = S.provisoes(l, rg, {**CFG, 'separar_impostos': True, 'conta_ipi': '700'}, PLANO)
    assert [(x['debit'], str(x['value'])) for x in p['lancamentos'][:2]] == [('880', '240.00'), ('700', '10.00')]
    rg['1556'] = {'acao': 'provisionar', 'debito': '1'}
    assert not S.provisoes(l, rg, CFG, PLANO)['totais']['confere']


def test_agrupado_e_excecao():
    l = S.ler(sped())
    rg = {**REGRAS, '1556': {'acao': 'provisionar', 'debito': '880', 'agrupar': 'mes'}}
    p = S.provisoes(l, rg, CFG, PLANO)
    assert p['lancamentos'][-1]['date'] == '2025-12-31' and 'REF. 12/2025' in [x for x in p['lancamentos'] if x['cfop'] == '1556'][0]['history']
    nid = S.nota_id(l['notas'][0])
    p = S.provisoes(l, rg, CFG, PLANO, {(nid, '1556'): {'acao': 'ignorar'}})
    assert p['totais']['entradas']['ignorado'] == S.Decimal('300.00') and p['totais']['confere']


def test_fluxo_api_ate_o_txt(client):
    t, h = client
    A = '/api/v22/company/a/sped-provisao'
    r = t.post(A + '/ler', headers=h, files={'file': ('outra.txt', sped(cnpj='99000111000199'))})
    assert r.status_code == 409 and 'CNPJ' in r.json()['detail']                    # segregação por empresa
    r = t.post(A + '/ler', headers=h, files={'file': ('sped.txt', sped())})
    assert r.status_code == 200, r.text
    sha = r.json()['hash']
    assert {c['cfop'] for c in r.json()['cfops']} == {'1556', '1910', '1353', '5102'}
    assert t.get(f'{A}/{sha}/dominio.txt').status_code == 409                       # sem regras: pendências
    regras = {k: v for k, v in REGRAS.items()}
    regras['5102'] = {'acao': 'provisionar', 'credito': '880'}
    assert t.post(A + '/regras', headers=h, json={'regras': regras, 'cfg': {'conta_fornecedor': '506', 'conta_clientes': '504'}}).status_code == 200
    pv = t.get(f'{A}/{sha}/previa').json()
    assert pv['confere'] and pv['totais']['entradas']['provisionado'] == '290,00' and pv['totais']['entradas']['ignorado'] == '50,00'
    nid = t.get(f'{A}/{sha}/cfop/1556').json()['documentos'][0]['id']
    assert t.post(A + '/excecao', headers=h, json={'nota': nid, 'cfop': '1556', 'acao': 'ignorar'}).status_code == 200
    assert t.get(f'{A}/{sha}/previa').json()['totais']['entradas']['ignorado'] == '300,00'
    assert t.post(A + '/excecao', headers=h, json={'nota': nid, 'cfop': '1556', 'acao': None}).status_code == 200
    assert t.get(f'{A}/{sha}/conferencia.xlsx').status_code == 200
    assert t.get(f'{A}/{sha}/dominio.txt').status_code == 409                       # sem código da empresa na Domínio
    assert t.post('/api/v11/company/a/motor/export-settings', json={'dominio_company_code': '546'}, headers=h).status_code == 200
    x = t.get(f'{A}/{sha}/dominio.txt')
    assert x.status_code == 200, x.text
    assert x.headers['x-dmf-lancamentos'] == '3'
    assert t.get(A, headers=h).json()['arquivos'][0]['sha'] == sha
