"""v3.0.27: Provisões do SPED Fiscal. SPED sintético (nomes e valores inventados) com C100/C190, D100/D190,
nota cancelada e saída; bloco 9 calculado de verdade."""
import pytest

import sped_provisao_v327 as S
from test_v109_motor import client  # noqa: F401

CNPJ = '11222333000181'


def sped(cnpj=CNPJ, valor_nf='300,00', estraga_9900=False):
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
        ['C190', '000', '5102', '0', '80,00', '0', '0', '0', '0', '0', '0', ''],
        ['C990', '0'],
        ['D001', '0'],
        ['D100', '0', '1', 'F2', '57', '00', '1', '', '55', 'CTE55', '10122025', '11122025', '0', '', '40,00', '0', '0', '40,00',
         '0', '0', '0', '0', '', ''],
        ['D190', '000', '1353', '0', '40,00', '0', '0', '0', ''],
        ['D990', '0'],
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


def test_le_somente_entradas_validas():
    l = S.ler(sped())
    assert [(n['registro'], n['numero']) for n in l['notas']] == [('C100', '101'), ('D100', '55')]
    assert l['saidas'] == 1 and [n['numero'] for n in l['fora']] == ['102']
    assert l['notas'][0]['entrada'] == '2025-12-03' and l['notas'][0]['cnpj'] == '99888777000166'


@pytest.mark.parametrize('kw,msg', [({'valor_nf': '310,00'}, 'CFOPs somam'), ({'estraga_9900': True}, '9900')])
def test_arquivo_que_nao_confere_bloqueia(kw, msg):
    with pytest.raises(ValueError, match=msg):
        S.ler(sped(**kw))


def test_recibo_rec_recusado():
    with pytest.raises(ValueError):
        S.ler(b'RC0136442779000142150120261351')


def test_provisoes_e_pendencias():
    l = S.ler(sped())
    plano = {'880': {'analytical': True}, '506': {'analytical': True}, '700': {'analytical': True}}
    regras = {'1556': {'acao': 'provisionar', 'debito': '880'}, '1910': {'acao': 'ignorar'}}
    p = S.provisoes(l, regras, {'conta_fornecedor': '506'}, plano)
    assert any('1353' in x for x in p['pendencias']) and not p['totais']['confere']
    regras['1353'] = {'acao': 'provisionar', 'debito': '880'}
    p = S.provisoes(l, regras, {'conta_fornecedor': '506', 'fornecedores': {'55444333000122': '700'}}, plano)
    assert p['totais']['confere'] and not p['pendencias']
    assert [(x['debit'], x['credit'], str(x['value'])) for x in p['lancamentos']] == [('880', '506', '250.00'), ('880', '700', '40.00')]
    # IPI recuperável separado: mesmo crédito total no fornecedor
    regras['1556']['recupera_ipi'] = True
    p = S.provisoes(l, regras, {'conta_fornecedor': '506', 'separar_impostos': True, 'conta_ipi': '700'}, plano)
    assert [(x['debit'], str(x['value'])) for x in p['lancamentos'][:2]] == [('880', '240.00'), ('700', '10.00')]
    # conta sintética/inexistente bloqueia
    regras['1556'] = {'acao': 'provisionar', 'debito': '1'}
    assert not S.provisoes(l, regras, {'conta_fornecedor': '506'}, plano)['totais']['confere']


def test_fluxo_api_ate_o_txt(client):
    t, h = client
    A = '/api/v22/company/a/sped-provisao'
    r = t.post(A + '/ler', headers=h, files={'file': ('outra.txt', sped(cnpj='99000111000199'))})
    assert r.status_code == 409 and 'CNPJ' in r.json()['detail']                    # segregação por empresa
    r = t.post(A + '/ler', headers=h, files={'file': ('sped.txt', sped())})
    assert r.status_code == 200, r.text
    sha = r.json()['hash']
    assert {c['cfop'] for c in r.json()['cfops']} == {'1556', '1910', '1353'}
    assert t.get(f'{A}/{sha}/dominio.txt').status_code == 409                       # sem regras: pendências
    regras = {'1556': {'acao': 'provisionar', 'debito': '880'}, '1910': {'acao': 'ignorar'}, '1353': {'acao': 'provisionar', 'debito': '880'}}
    assert t.post(A + '/regras', headers=h, json={'regras': regras, 'cfg': {'conta_fornecedor': '506'}}).status_code == 200
    pv = t.get(f'{A}/{sha}/previa').json()
    assert pv['confere'] and pv['totais']['provisionado'] == '290,00' and pv['totais']['ignorado'] == '50,00'
    assert t.get(f'{A}/{sha}/conferencia.xlsx').status_code == 200
    assert t.get(f'{A}/{sha}/dominio.txt').status_code == 409                       # sem código da empresa na Domínio
    assert t.post('/api/v11/company/a/motor/export-settings', json={'dominio_company_code': '546'}, headers=h).status_code == 200
    x = t.get(f'{A}/{sha}/dominio.txt')
    assert x.status_code == 200, x.text
    assert x.headers['x-dmf-lancamentos'] == '2'
    assert t.get(A, headers=h).json()['arquivos'][0]['sha'] == sha
