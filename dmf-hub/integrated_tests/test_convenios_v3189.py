"""v3.0.189: Convênios — leitor do Demonstrativo de Pagamento TISS com prova de fechamento e conferência com o banco.
Só dados sintéticos (tiss_sintetico.py)."""
from decimal import Decimal as D

import pytest

import convenios_v3189 as C
import tiss_sintetico as T


def _ler(*a, **k):
    return C.ler_demonstrativo(T.mensagem(T.demonstrativo(*a, **k)))


def test_le_e_fecha():
    d, = _ler()
    assert d['operadora'] == {'registro_ans': '999991', 'nome': 'OPERADORA FICTICIA SAUDE', 'cnpj': '11222333000181'}
    assert d['numero'] == 'D0001' and d['data_pagamento'] == '2026-10-15' and d['banco'] == '0341'
    assert [p['protocolo'] for p in d['protocolos']] == ['P100', 'P101']
    assert d['informado'] == D('1500.00') and d['processado'] == D('1480.00') and d['liberado'] == D('1380.00')
    assert d['glosa'] == D('120.00') and d['a_receber'] == D('1380.00')
    assert all(isinstance(p['liberado'], D) for p in d['protocolos'])


def test_debitos_e_creditos_entram_no_liquido():
    d, = _ler(ajustes=[('1', 'IRRF', '20.70'), ('2', 'ACERTO', '5.00')])
    assert d['debitos'] == D('20.70') and d['creditos'] == D('5.00') and d['a_receber'] == D('1364.30')
    assert [a['lado'] for a in d['ajustes']] == ['debito', 'credito']


def test_sem_campo_de_glosa_calcula_pela_diferenca():
    d, = _ler(com_glosa=False)
    assert d['glosa'] == D('120.00') and d['protocolos'][0]['glosa'] == D('100.00')


@pytest.mark.parametrize('k,trecho', [
    ({'total_liberado': '1380.01'}, 'valor liberado dos protocolos'),
    ({'final': '1379.99'}, 'liberado − débitos + créditos'),
    ({'ajustes': [('1', 'IRRF', '10.00')], 'final': '1380.00'}, 'liberado − débitos + créditos'),
])
def test_nao_fecha_recusa_o_arquivo_inteiro(k, trecho):
    with pytest.raises(C.ArquivoRecusado) as e:
        _ler(**k)
    assert trecho in str(e.value) and 'Nada foi lido' in str(e.value)


def test_um_centavo_de_diferenca_ja_recusa():
    with pytest.raises(C.ArquivoRecusado):
        _ler(protocolos=[('P1', 'L1', '10.00', '10.00', '10.00')], total_liberado='10.01', final='10.01')


def test_varios_demonstrativos_no_mesmo_arquivo_e_duplicado():
    x = T.mensagem(T.demonstrativo('A1'), T.demonstrativo('A2', data_pagamento='2026-10-20'))
    assert [d['numero'] for d in C.ler_demonstrativo(x)] == ['A1', 'A2']
    with pytest.raises(C.ArquivoRecusado, match='duas vezes'):
        C.ler_demonstrativo(T.mensagem(T.demonstrativo('A1'), T.demonstrativo('A1')))


def test_le_sem_espaco_de_nomes_e_com_outro_prefixo():
    x = T.mensagem(T.demonstrativo()).decode('iso-8859-1')
    sem = x.replace('ans:', '').replace(' xmlns:ans="%s"' % T.NS, '').encode('iso-8859-1')
    outro = x.replace('ans:', 'tiss:').replace('xmlns:ans', 'xmlns:tiss').encode('iso-8859-1')
    assert C.ler_demonstrativo(sem)[0]['a_receber'] == D('1380.00') == C.ler_demonstrativo(outro)[0]['a_receber']


@pytest.mark.parametrize('conteudo,trecho', [
    (b'isto nao e xml', 'XML válido'),
    (b'<?xml version="1.0"?><nota><valor>1</valor></nota>', 'Não é um Demonstrativo de Pagamento'),
    (b'<m><demonstrativoAnaliseConta/></m>', 'Análise de Conta'),
    (T.mensagem(T.demonstrativo(), prefixo='<!DOCTYPE x [<!ENTITY a "b">]>'), 'DOCTYPE'),
    (T.mensagem(T.demonstrativo(sem_cabecalho=True)), 'sem cabeçalho'),
    (T.mensagem(T.demonstrativo()).replace(b'<ans:valorInformado>1000.00', b'<ans:valorInformado>abc'), 'valor inválido'),
    (T.mensagem(T.demonstrativo(data_pagamento='2026-13-40')), 'data inválida'),
    (T.mensagem(T.demonstrativo(ajustes=[('9', 'X', '1.00')])), 'indicador desconhecido'),
])
def test_arquivos_recusados_com_motivo(conteudo, trecho):
    with pytest.raises(C.ArquivoRecusado) as e:
        C.ler_demonstrativo(conteudo)
    assert trecho in str(e.value)


def test_texto_no_lugar_de_bytes_e_arquivo_enorme():
    with pytest.raises(C.ArquivoRecusado):
        C.ler_demonstrativo('texto')
    with pytest.raises(C.ArquivoRecusado, match='grande demais'):
        C.ler_demonstrativo(b'<a>' + b' ' * (C.MAX_BYTES + 1) + b'</a>')


def _mes():
    arquivos, extrato = T.mes_ficticio()
    dem = [d for a in arquivos for d in C.ler_demonstrativo(a)]
    return dem, extrato


def test_conferencia_com_o_banco_no_mes_ficticio():
    dem, extrato = _mes()
    por = {l['numero']: l for l in C.conferir(dem, extrato)}
    assert por['D1001']['situacao'] == 'recebido' and por['D1001']['credito']['id'] == 1 and por['D1001']['dias'] == 0
    assert por['D2001']['situacao'] == 'recebido' and por['D2001']['dias'] == 3
    assert por['D1002']['situacao'] == 'valor_diferente'           # banco recebeu 7.900,00; o demonstrativo diz 8.100,00
    assert por['D1002']['credito']['id'] == 6 and por['D1002']['diferenca'] == D('-200.00')
    assert por['D3001']['situacao'] == 'conferir' and [c['id'] for c in por['D3001']['candidatos']] == [4, 5]
    assert por['D3002']['situacao'] == 'nao_localizado'            # nada caiu perto de 28/10
    assert por['D1001']['a_receber'] == D('23536.50')              # 24.390,15 liberado − 853,65 de retenções


def test_um_credito_nao_serve_a_dois_demonstrativos():
    dem = C.ler_demonstrativo(T.mensagem(
        T.demonstrativo('X1', protocolos=[('P1', 'L1', '100.00', '100.00', '100.00')], data_pagamento='2026-10-10'),
        T.demonstrativo('X2', protocolos=[('P2', 'L2', '100.00', '100.00', '100.00')], data_pagamento='2026-10-10')))
    r = C.conferir(dem, [{'id': 7, 'data': '2026-10-10', 'valor': D('100.00'), 'historico': 'TED'}])
    assert sorted(l['situacao'] for l in r) == ['nao_localizado', 'recebido']
    r2 = C.conferir(dem, [{'id': 7, 'data': '2026-10-10', 'valor': D('100.00')}, {'id': 8, 'data': '2026-10-11', 'valor': D('100.00')}])
    assert [l['situacao'] for l in r2] == ['conferir', 'conferir']          # dois e dois: a pessoa decide


def test_janela_de_dias_e_debito_do_banco_nao_conta():
    dem = _ler(protocolos=[('P1', 'L1', '50.00', '50.00', '50.00')], data_pagamento='2026-10-10')
    def sit(data, valor='50.00'):
        return C.conferir(dem, [{'id': 1, 'data': data, 'valor': D(valor)}])[0]['situacao']
    assert sit('2026-10-09') == 'recebido' and sit('2026-10-15') == 'recebido'
    assert sit('2026-10-08') == 'nao_localizado' and sit('2026-10-16') == 'nao_localizado'
    assert sit('2026-10-10', '-50.00') == 'nao_localizado'


def test_valor_diferente_so_dentro_da_tolerancia_e_o_mais_proximo():
    dem = _ler(protocolos=[('P1', 'L1', '1000.00', '1000.00', '1000.00')], data_pagamento='2026-10-10')
    def r(*valores, **k):
        return C.conferir(dem, [{'id': i, 'data': '2026-10-10', 'valor': D(v)} for i, v in enumerate(valores)], **k)[0]
    assert r('900.00')['situacao'] == 'valor_diferente' and r('900.00')['diferenca'] == D('-100.00')        # 10% exatos: entra
    assert r('899.99')['situacao'] == 'nao_localizado'                                                     # passou de 10%
    assert r('1050.00')['diferenca'] == D('50.00')                                                         # a maior também aparece
    assert r('950.00', '990.00', '1100.00')['credito']['id'] == 1                                          # o mais próximo
    assert r('990.00', '1000.00')['situacao'] == 'recebido'                                                # valor igual sempre ganha
    assert r('990.00', tolerancia_pct=D('0'))['situacao'] == 'nao_localizado'


def test_credito_de_valor_diferente_nao_serve_a_dois_nem_rouba_candidato_do_conferir():
    dem = C.ler_demonstrativo(T.mensagem(
        T.demonstrativo('X1', protocolos=[('P1', 'L1', '1000.00', '1000.00', '1000.00')], data_pagamento='2026-10-10'),
        T.demonstrativo('X2', protocolos=[('P2', 'L2', '1010.00', '1010.00', '1010.00')], data_pagamento='2026-10-10')))
    por = {l['numero']: l for l in C.conferir(dem, [{'id': 1, 'data': '2026-10-10', 'valor': D('1005.00')}])}
    assert sorted(l['situacao'] for l in por.values()) == ['nao_localizado', 'valor_diferente']             # um crédito, um dono
    dem2 = C.ler_demonstrativo(T.mensagem(
        T.demonstrativo('Y1', protocolos=[('P1', 'L1', '500.00', '500.00', '500.00')], data_pagamento='2026-10-10'),
        T.demonstrativo('Y2', protocolos=[('P2', 'L2', '510.00', '510.00', '510.00')], data_pagamento='2026-10-10')))
    por2 = {l['numero']: l for l in C.conferir(dem2, [{'id': 1, 'data': '2026-10-10', 'valor': D('500.00')}, {'id': 2, 'data': '2026-10-11', 'valor': D('500.00')}])}
    assert por2['Y1']['situacao'] == 'conferir' and por2['Y2']['situacao'] == 'nao_localizado'              # os dois de 500 ficam para o Y1


def _tres(valores, extrato, datas=('2026-10-10',) * 3, ans=('999991',) * 3):
    dem = C.ler_demonstrativo(T.mensagem(*[
        T.demonstrativo(f'G{i}', registro_ans=ans[i], protocolos=[(f'P{i}', f'L{i}', v, v, v)], data_pagamento=datas[i]) for i, v in enumerate(valores)]))
    return {l['numero']: l for l in C.conferir(dem, extrato)}


def test_um_credito_paga_todos_os_demonstrativos_da_operadora_na_mesma_data():
    por = _tres(['100.00', '250.00', '50.00'], [{'id': 9, 'data': '2026-10-11', 'valor': D('400.00'), 'historico': 'TED OPERADORA'}])
    assert all(l['situacao'] == 'recebido' and l['agrupado'] and l['credito']['id'] == 9 and l['dias'] == 1 for l in por.values())
    assert por['G0']['grupo'] == ['G1', 'G2'] and por['G0']['credito']['valor'] == D('400.00')


def test_agrupado_nao_vale_para_soma_parcial_outra_operadora_outra_data_nem_credito_repetido():
    cred = lambda v, i=9: {'id': i, 'data': '2026-10-10', 'valor': D(v)}
    assert {l['situacao'] for l in _tres(['100.00', '250.00', '50.00'], [cred('350.00')]).values()} == {'nao_localizado'}          # soma de só dois
    assert {l['situacao'] for l in _tres(['100.00', '250.00', '50.00'], [cred('400.00')], ans=('999991', '999991', '999992')).values()} == {'nao_localizado'}
    assert {l['situacao'] for l in _tres(['100.00', '250.00', '50.00'], [cred('400.00')], datas=('2026-10-10', '2026-10-10', '2026-10-20')).values()} == {'nao_localizado'}
    assert {l['situacao'] for l in _tres(['100.00', '250.00', '50.00'], [cred('400.00', 1), cred('400.00', 2)]).values()} == {'nao_localizado'}   # dois créditos iguais: não escolhe
    por = _tres(['100.00', '250.00', '50.00'], [cred('100.00', 1), cred('300.00', 2)])                      # o igual sai primeiro; sobram dois que somam 300
    assert por['G0']['credito']['id'] == 1 and not por['G0'].get('agrupado') and por['G1']['agrupado'] and por['G2']['credito']['id'] == 2


def test_a_receber_zero_fica_sem_valor():
    dem = _ler(protocolos=[('P1', 'L1', '80.00', '80.00', '0.00')])
    assert C.conferir(dem, [])[0]['situacao'] == 'sem_valor'


def test_resumo_por_operadora_fecha_com_os_demonstrativos():
    dem, extrato = _mes()
    r = C.resumo(dem, C.conferir(dem, extrato))
    assert [x['operadora'] for x in r] == ['BETA ASSISTENCIA MEDICA', 'OPERADORA ALFA SAUDE', 'GAMA PLANOS DE SAUDE']
    alfa = r[1]
    assert alfa['demonstrativos'] == 2 and alfa['protocolos'] == 3
    assert alfa['informado'] == D('34780.40') and alfa['liberado'] == D('32490.15') and alfa['glosa'] == D('2290.25')
    assert alfa['a_receber'] == D('31636.50') and alfa['recebido'] == D('23536.50') and alfa['valor_diferente'] == D('8100.00')
    assert alfa['glosa_pct'] == D('6.58')
    for x in r:
        assert x['recebido'] + x['nao_localizado'] + x['conferir'] + x['valor_diferente'] == x['a_receber']
        assert x['liberado'] - x['debitos'] + x['creditos'] == x['a_receber']
    assert sum(x['a_receber'] for x in r) == sum(d['a_receber'] for d in dem)


def test_modulo_e_puro_sem_fastapi_nem_banco():
    fonte = open(C.__file__, encoding='utf-8').read()
    assert 'fastapi' not in fonte and 'sqlite' not in fonte and 'float(' not in fonte
