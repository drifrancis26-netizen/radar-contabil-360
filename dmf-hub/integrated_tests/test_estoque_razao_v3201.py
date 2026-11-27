"""v3.0.201 — conciliador de estoque (relatório do cliente × Razão da conta de estoque). Dados fictícios."""
import json
from decimal import Decimal

import pytest

import estoque_relatorio_v3201 as L
import estoque_razao_v3201 as E
from test_radar_v2 import client  # noqa: F401

CAB = """                                 AGRO FICTICIA LTDA
                                 CNPJ: 11.222.333/0002-62 IE: 000000
                                                                                         Resumo
                                                                                         Saldo Anterior:     {ant}
                                                                                         Total Entradas:     {ent}
                                 Relatório de Histórico de Produtos                      Total Saídas:       {sai}
                                        Período: {ini} à {fim}                           Qtde Estoque:       {fin}
Filtros - Produto: SOJA EM GRAOS - Ref.: 000006
          Tipo                 Data          Nº Doc.                            Histórico                    Vl. Unit.     Entrada         Saída               Saldo
      Saldo Anterior                                   Saldo Anterior                                                                                           {ant}
"""
LINHAS_OUT = [
    ('Compra Estoque', '02/10/2026', '101', 'FORNECEDOR UM LTDA', '2,00', '3.000,0', '0,0', '8.000,0'),
    ('NF-e Saída', '03/10/2026', '000500', 'CLIENTE ALFA SA', '2,90', '0,0', '4.000,0', '4.000,0'),
    ('Compra Estoque', '10/10/2026', '102', 'FORNECEDOR DOIS LTDA', '2,10', '2.000,0', '0,0', '6.000,0'),
    ('Compra Estoque', '20/10/2026', '103', 'FORNECEDOR TRES LTDA', '2,20', '1.000,0', '0,0', '7.000,0'),
]


def relatorio(linhas=LINHAS_OUT, ant='5.000,0', ent='6.000,0', sai='4.000,0', fin='7.000,0', ini='01/10/2026', fim='31/10/2026', espaco='  '):
    t = CAB.format(ant=ant, ent=ent, sai=sai, fin=fin, ini=ini, fim=fim)
    for tp, d, doc, h, vu, e, s, sl in linhas:
        t += f'     {tp}{espaco}{d}     {doc}    {h}        {vu}     {e}     {s}     {sl}\n'
    return t + '\n16/11/2026 11:11:25      Sistema de estoque                Página 1 de 1\n'


def test_leitura_com_prova_e_arredondamento():
    p = L.ler_historico_produtos(relatorio(), 'BA/BA - SOJA OUT.pdf')[0]
    assert p['local'] == 'BA' and p['ref'] == '000006' and p['qtd_final'] == Decimal('7000.0')
    assert p['valor_entradas'] == Decimal('12400.00') and len(p['linhas']) == 4 and p['inicio'] == '2026-10-01'
    # leitura do Windows (pdfplumber) junta o tipo e a data com um espaço só
    assert len(L.ler_historico_produtos(relatorio(espaco=' '))[0]['linhas']) == 4
    # quantidades exibidas arredondadas: 0,1 de diferença no resumo é arredondamento, não erro
    assert L.ler_historico_produtos(relatorio(fin='7.000,1', linhas=LINHAS_OUT[:3] + [LINHAS_OUT[3][:7] + ('7.000,1',)]))[0]['qtd_final'] == Decimal('7000.1')


def test_pagina_faltando_e_recusada():
    with pytest.raises(L.ErroLeitura, match='não confere'):
        L.ler_historico_produtos(relatorio(linhas=[LINHAS_OUT[0], LINHAS_OUT[2], LINHAS_OUT[3]]))
    with pytest.raises(L.ErroLeitura, match='estoque do relatório'):
        L.ler_historico_produtos(relatorio(fin='9.000,0'))


def test_planilha_de_posicao():
    rows = [['Código', 'Produto', 'Quantidade', 'Custo unitário'], ['10', 'MILHO EM GRAOS', '1.000,0', '1,20'], ['Total', '', '', '']]
    p = L.ler_planilha_posicao(rows, 'posicao.xlsx', '2026-10-01', '2026-10-31')
    assert len(p) == 1 and p[0]['valor_final'] == Decimal('1200.00')


def _razao(cid='a', conta='900', nome='ESTOQUE DE SOJA', ant='10000.00', fim='31/10/2026'):
    import hub_api
    import razao_v14 as RZ
    lanc = [
        {'data': '02/10/2026', 'numero': '1', 'historico': 'VALOR REF NF 101 FORNECEDOR UM', 'debito': Decimal('6000.00'), 'credito': Decimal(0), 'contrapartida': '', 'filial': ''},
        {'data': '10/10/2026', 'numero': '2', 'historico': 'VALOR REF NF 102 FORNECEDOR DOIS', 'debito': Decimal('4200.00'), 'credito': Decimal(0), 'contrapartida': '', 'filial': ''},
        {'data': '31/10/2026', 'numero': '3', 'historico': 'BAIXA CMV DO MES', 'debito': Decimal(0), 'credito': Decimal('9000.00'), 'contrapartida': '', 'filial': ''},
    ]
    sa = Decimal(ant)
    lido = {'metadata': {'inicio': '01/10/2026', 'fim': fim}, 'contas': [{'codigo': conta, 'classificacao': '1.1.4.01.001', 'nome': nome, 'saldo_anterior': sa,
            'total_debito': Decimal('10200.00'), 'total_credito': Decimal('9000.00'), 'saldo_final': sa + Decimal('1200.00'), 'lancamentos': lanc}]}
    with hub_api._db() as db:
        RZ.gravar_contas(db, cid, lido, b'%PDF-teste', 'pdf', 'razao.pdf', 'sha-teste')


def test_conferencia_ajuste_aprovado_e_arquivo(client):
    t, h = client
    _razao()
    up = t.post('/api/v3201/company/a/estoque/relatorios', files={'file': ('soja.txt', relatorio().encode('utf-8'))}, data={'caminho': 'BA/BA - SOJA OUT.txt'}, headers=h)
    assert up.status_code == 200 and up.json()['arquivos'][0]['ok'], up.text
    # outra empresa não entra
    outra = relatorio().replace('11.222.333/0002-62', '99.888.777/0001-00').encode()
    r = t.post('/api/v3201/company/a/estoque/relatorios', files={'file': ('x.txt', outra)}, headers=h).json()['arquivos'][0]
    assert not r['ok'] and 'outra empresa' in r['erro']

    cf = t.get('/api/v3201/company/a/estoque/conferencia/900').json()
    assert cf['conta']['parece_estoque'] and cf['fim'] == '2026-10-31'
    pr = cf['produtos'][0]
    assert pr['sugerida'] and pr['conta'] == '' and cf['proposta'] is None          # sugere, mas não liga sozinho
    assert t.post('/api/v3201/company/a/estoque/mapa', json={'chaves': [pr['chave']], 'conta': '900'}, headers=h).status_code == 200

    cf = t.get('/api/v3201/company/a/estoque/conferencia/900').json()
    pr = cf['produtos'][0]
    assert pr['metodo'] == 'medio_entradas' and pr['valor'] == '14466.67'
    assert cf['diferenca'] == '-3266.67' and cf['cmv_apurado'] == '5733.33'
    e = cf['entradas']
    assert e['casados'] == 2 and e['n_so_relatorio'] == 1 and e['so_relatorio'][0]['doc'] == '103' and e['n_so_razao'] == 0
    p = cf['proposta']
    assert p['debito'] == '900' and p['valor'] == '3266.67' and p['bloqueios']                 # falta a conta de CMV

    assert t.post('/api/v3201/company/a/estoque/conferencia/900/aprovar', json={'fim': '2026-10-31', 'valor': '3266.67'}, headers=h).status_code == 422
    assert t.post('/api/v3201/company/a/estoque/conta/900', json={'conta_cmv': '950', 'cc': ''}, headers=h).status_code == 200
    # valor diferente do que está na tela é recusado
    assert t.post('/api/v3201/company/a/estoque/conferencia/900/aprovar', json={'fim': '2026-10-31', 'valor': '1.00'}, headers=h).status_code == 409
    ok = t.post('/api/v3201/company/a/estoque/conferencia/900/aprovar', json={'fim': '2026-10-31', 'valor': '3.266,67'}, headers=h)
    assert ok.status_code == 200, ok.text
    assert t.post('/api/v3201/company/a/estoque/conferencia/900/aprovar', json={'fim': '2026-10-31'}, headers=h).status_code == 409

    txt = t.get('/api/v3201/company/a/estoque/ajustes.txt?fim=2026-10-31').content.decode('cp1252')
    assert txt.startswith('31/10/2026;900;950;3266,67;;AJUSTE DE ESTOQUE CONF. RELATORIO 10/2026 - ESTOQUE DE SOJA;1;')
    cf = t.get('/api/v3201/company/a/estoque/conferencia/900').json()
    assert cf['ajuste_do_mes'] and cf['proposta'] is None
    assert t.get('/api/v3201/company/a/estoque/conferencia-xlsx/900').status_code == 200

    # desfazer tira o ajuste do arquivo e a avaliação do mês
    aid = cf['ajuste_do_mes']['id']
    assert t.post(f'/api/v3201/company/a/estoque/ajuste/{aid}/desfazer', headers=h).status_code == 200
    assert t.get('/api/v3201/company/a/estoque/ajustes.txt?fim=2026-10-31').status_code == 404


def test_mes_seguinte_usa_custo_medio_movel(client):
    t, h = client
    _razao()
    t.post('/api/v3201/company/a/estoque/relatorios', files={'file': ('s.txt', relatorio().encode())}, data={'caminho': 'BA/BA - SOJA OUT.txt'}, headers=h)
    ch = t.get('/api/v3201/company/a/estoque/conferencia/900').json()['produtos'][0]['chave']
    t.post('/api/v3201/company/a/estoque/mapa', json={'chaves': [ch], 'conta': '900'}, headers=h)
    t.post('/api/v3201/company/a/estoque/conta/900', json={'conta_cmv': '950'}, headers=h)
    # custo informado vence o cálculo
    t.post('/api/v3201/company/a/estoque/custo', json={'chave': ch, 'fim': '2026-10-31', 'custo': '1,60'}, headers=h)
    cf = t.get('/api/v3201/company/a/estoque/conferencia/900').json()
    assert cf['produtos'][0]['metodo'] == 'informado' and cf['relatorio']['estoque_final'] == '11200.00' and cf['diferenca'] == '0.00'
    assert cf['proposta'] is None
    # sem diferença, a aprovação grava só a avaliação (estoque inicial do mês seguinte)
    assert t.post('/api/v3201/company/a/estoque/conferencia/900/aprovar', json={'fim': '2026-10-31', 'valor': '0'}, headers=h).json()['lancamento'] is False
    nov = [('Compra Estoque', '05/11/2026', '201', 'FORNECEDOR UM LTDA', '2,00', '1.000,0', '0,0', '8.000,0')]
    t.post('/api/v3201/company/a/estoque/relatorios', files={'file': ('n.txt', relatorio(nov, ant='7.000,0', ent='1.000,0', sai='0,0', fin='8.000,0', ini='01/11/2026', fim='30/11/2026').encode())},
           data={'caminho': 'BA/BA - SOJA NOV.txt'}, headers=h)
    cf = t.get('/api/v3201/company/a/estoque/conferencia/900?fim=2026-11-30').json()
    pr = cf['produtos'][0]
    # (7.000 × 1,60 + 2.000) ÷ 8.000 = 1,65
    assert pr['metodo'] == 'medio_movel' and pr['custo'] == '1.650000' and pr['valor'] == '13200.00'
    assert any('meses diferentes' in b for b in (cf['proposta'] or {}).get('bloqueios', [])) or cf['avisos']


def test_conta_que_parece_estoque():
    assert E.parece_estoque('1.1.4.01.001', 'Estoque de mercadorias para revenda')
    assert E.parece_estoque('1.1.5.03.01.001', 'ESTOQUE MATERIAL MEDICO HOSPITALAR')
    assert not E.parece_estoque('2.1.1.01', 'FORNECEDORES')
    assert not E.parece_estoque('4.1.1', 'CUSTO DAS MERCADORIAS VENDIDAS')
