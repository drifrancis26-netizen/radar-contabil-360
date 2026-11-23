"""v3.0.190: Saldovera Saúde — glosas por motivo, contas sem retorno, caixa projetado e relatório do diretor.
Só dados sintéticos (tiss_sintetico.py); sqlite em memória; sem FastAPI."""
import json
import sqlite3
from datetime import date
from decimal import Decimal as D

import pytest

import convenios_dados_v3189 as G
import convenios_v3189 as C
import saude_dados_v3190 as SD
import saude_v3190 as S
import tiss_sintetico as T

CID = 'clinica_teste'
HOJE = date(2026, 11, 23)


# ---------------------------------------------------------------- leitor da análise de conta
def test_analise_fecha_e_distribui_a_glosa_por_motivo():
    d, = S.ler_analise(T.mensagem_analise(T.analise()))
    assert d['operadora']['registro_ans'] == '999991' and d['numero'] == 'A0001' and d['data_emissao'] == '2026-10-20'
    assert (d['informado'], d['liberado'], d['glosa']) == (D('280.00'), D('230.00'), D('50.00'))
    assert [(m['codigo'], m['valor'], m['guias'], m['itens']) for m in d['motivos']] == [('1705', D('30.00'), 1, 1), ('1801', D('20.00'), 1, 1)]
    assert sum(m['valor'] for m in d['motivos']) == d['glosa']
    assert d['guias_glosadas'] == [{'guia': 'G2', 'protocolo': 'P900', 'informado': D('80.00'), 'liberado': D('30.00'), 'glosa': D('50.00'), 'motivos': ['1705', '1801']}]
    assert [p['codigo'] for p in d['procedimentos']] == ['40302580', '40301630']


def test_analise_nao_guarda_dado_do_paciente():
    d = S.ler_analise(T.mensagem_analise(T.analise(nome_paciente='MARIA DE TESTE', carteira='9876543210')))
    js = json.dumps(d, default=str)
    assert 'MARIA' not in js and '9876543210' not in js and 'SG1' not in js and 'SG2' not in js


def test_glosa_da_guia_sem_item_e_do_protocolo_entram_pelo_motivo_informado():
    x = T.analise(protocolos=[{'protocolo': 'P1', 'lote': 'L1', 'data': '2026-09-01', 'glosa_prot': ('1308', '15.00'), 'guias': [
        {'guia': 'G1', 'motivos_guia': [('3052', 'SEM AUTORIZACAO')], 'glosa_guia_extra': '40.00', 'itens': [('1', 'A', '100.00', '100.00', [])]},
        {'guia': 'G2', 'motivos_guia': [('3052', ''), ('1705', '')], 'glosa_guia_extra': '10.00', 'itens': [('2', 'B', '50.00', '50.00', [])]},
        {'guia': 'G3', 'glosa_guia_extra': '5.00', 'itens': [('3', 'C', '20.00', '20.00', [])]}]}])
    d, = S.ler_analise(T.mensagem_analise(x))
    m = {k['codigo']: (k['valor'], k['descricao']) for k in d['motivos']}
    assert m == {'3052': (D('40.00'), 'SEM AUTORIZACAO'), '1705+3052': (D('10.00'), 'Vários motivos na guia: 1705, 3052'),
                 'sem_motivo': (D('5.00'), ''), '1308': (D('15.00'), '')}
    assert d['glosa'] == D('70.00') == sum(v for v, _ in m.values()) and d['liberado'] == D('100.00')


@pytest.mark.parametrize('k,trecho', [({'geral_liberado': '229.99'}, 'valor liberado dos protocolos'), ({'glosa_geral': False}, None)])
def test_analise_que_nao_fecha_e_recusada(k, trecho):
    x = T.mensagem_analise(T.analise(**k))
    if trecho is None:
        assert S.ler_analise(x)[0]['glosa'] == D('50.00')               # sem glosa geral: calcula pela soma dos protocolos
        return
    with pytest.raises(C.ArquivoRecusado, match=trecho):
        S.ler_analise(x)


def test_guia_que_nao_soma_o_protocolo_e_recusada():
    x = T.mensagem_analise(T.analise()).replace(b'<ans:valorInformadoGuia>80.00', b'<ans:valorInformadoGuia>81.00')
    with pytest.raises(C.ArquivoRecusado, match='valor informado das guias do protocolo P900'):
        S.ler_analise(x)


def test_arquivo_errado_e_recusado_com_motivo():
    with pytest.raises(C.ArquivoRecusado, match='Demonstrativo de Pagamento'):
        S.ler_analise(T.mensagem(T.demonstrativo()))
    with pytest.raises(C.ArquivoRecusado, match='Não é um Demonstrativo de Análise'):
        S.ler_analise(b'<a><b/></a>')
    with pytest.raises(C.ArquivoRecusado, match='duas vezes'):
        S.ler_analise(T.mensagem_analise(T.analise('X'), T.analise('X')))


def test_meses_ficticios_conversam_com_os_pagamentos():
    ds = [d for a in T.analises_ficticias() for d in S.ler_analise(a)]
    assert sum(d['glosa'] for d in ds) == D('7490.25')                  # a mesma glosa dos demonstrativos de pagamento fictícios
    assert {d['numero']: d['liberado'] for d in ds} == {'AC1001': D('24390.15'), 'AC1002': D('8100.00'), 'BC2001': D('32100.00')}


# ---------------------------------------------------------------- regras puras de retorno e caixa
def test_envelhecer_e_faixas():
    env = [{'id': 1, 'registro_ans': '999991', 'operadora': 'A', 'lote': 'L1', 'protocolo': '', 'data_envio': '2026-11-01', 'valor': D('100.00')},
           {'id': 2, 'registro_ans': '999991', 'operadora': 'A', 'lote': 'L2', 'protocolo': 'P2', 'data_envio': '2026-08-01', 'valor': D('300.00')},
           {'id': 3, 'registro_ans': '999991', 'operadora': 'A', 'lote': 'L3', 'protocolo': '', 'data_envio': '2026-09-20', 'valor': D('50.00')}]
    out, tot = S.envelhecer(env, {('999991', 'L:L3'): {'fonte': 'pagamento'}}, HOJE)
    assert [(o['id'], o['situacao'], o['faixa']) for o in out] == [(2, 'sem_retorno', 'mais_90'), (1, 'sem_retorno', 'ate_30'), (3, 'respondido', '61_90')]
    assert tot == {'ate_30': D('100.00'), '31_60': D('0'), '61_90': D('0'), 'mais_90': D('300.00')}
    assert [S.faixa(d) for d in (0, 30, 31, 60, 61, 90, 91)] == ['ate_30', 'ate_30', '31_60', '31_60', '61_90', '61_90', 'mais_90']


def test_prazo_mediano_precisa_de_tres_amostras():
    assert S.prazo_mediano([('2026-09-01', '2026-10-01'), ('2026-09-01', '2026-10-11')]) is None
    assert S.prazo_mediano([('2026-09-01', '2026-10-01'), ('2026-09-01', '2026-10-11'), ('2026-09-01', '2026-11-20')]) == 40
    assert S.prazo_mediano([('2026-09-01', '2026-10-01')] * 2 + [('2026-09-01', '2026-10-21')] * 2) == 40


def test_projetar_caixa_semana_a_semana():
    e = [{'data': '2026-11-20', 'valor': D('1000.00')}, {'data': '2026-12-02', 'valor': D('500.00')}]
    r = S.projetar_caixa(D('100.00'), '2026-11-23', e, D('800.00'), D('100.00'), 3)
    assert [(s['inicio'], s['convenios'], s['saldo']) for s in r['semanas']] == [                # o de 20/11 está atrasado: fica fora
        ('2026-11-23', D('0'), D('-600.00')), ('2026-11-30', D('500.00'), D('-800.00')), ('2026-12-07', D('0'), D('-1500.00'))]
    assert r['negativas'] == 3 and r['menor'] == {'semana': 3, 'inicio': '2026-12-07', 'saldo': D('-1500.00')} and r['atrasado'] == D('1000.00')
    assert S.projetar_caixa(None, '2026-11-23', [], D('1'), D('0'), 2)['menor'] is None


# ---------------------------------------------------------------- guarda e painéis
def _base(extrato=True):
    arquivos, ext = T.mes_ficticio()
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE uploads (id TEXT PRIMARY KEY, company_id TEXT, kind TEXT, sha256 TEXT, filename TEXT, bytes INTEGER, imported_at TEXT, metadata_json TEXT)')
    db.execute('CREATE TABLE extractions (upload_id TEXT PRIMARY KEY, company_id TEXT, rows_json TEXT)')
    if extrato:
        linhas = [{'data': x['data'], 'descricao': x['historico'], 'valor': f"{x['valor']:.2f}".replace('.', ',')} for x in ext]
        meta = {'bank_id': 'b1', 'saldo_final': {'data': '21/10/2026', 'valor': '50.000,00'}}
        db.execute("INSERT INTO uploads VALUES ('ext1', ?, 'bank', 'x', 'extrato.pdf', 1, '', ?)", (CID, json.dumps(meta)))
        db.execute('INSERT INTO extractions VALUES (?,?,?)', ('ext1', CID, json.dumps(linhas)))
    for a in arquivos:
        G.importar(db, CID, a, 'pag.xml')
    for a in T.analises_ficticias():
        SD.importar_analise(db, CID, a, 'ana.xml')
    return db


def test_importar_analise_nao_duplica_e_recusa_conflito():
    db = _base()
    a = T.analises_ficticias()[0]
    assert SD.importar_analise(db, CID, a, 'x.xml')['repetidos'] == 2
    with pytest.raises(G.Conflito):
        SD.importar_analise(db, CID, T.mensagem_analise(T.analise('AC1001', '999991')), 'y.xml')
    assert db.execute('SELECT COUNT(*) FROM saude_analises_v3190').fetchone()[0] == 3
    assert SD.excluir_analise(db, CID, '999991', 'AC1002') == 1 and SD.excluir_analise(db, CID, '999991', 'AC1002') == 0


def test_painel_de_glosas_do_mes():
    p = SD.glosas_painel(_base(), CID, '2026-10-01', '2026-10-31')
    t = p['totais']
    assert (t['demonstrativos'], t['informado'], t['glosa'], t['glosa_pct']) == (3, '72080.40', '7490.25', '10.39')
    assert [(m['codigo'], m['valor'], m['pct']) for m in p['motivos']] == [
        ('1801', '3550.25', '47.40'), ('3052', '3200.00', '42.72'), ('1705', '620.00', '8.28'), ('1308', '120.00', '1.60')]
    assert sum(D(m['valor']) for m in p['motivos']) == D(t['glosa'])
    assert p['motivos'][1]['descricao'] == 'CONTA SEM AUTORIZACAO PREVIA' and p['motivos'][0]['operadoras'] == ['BETA ASSISTENCIA MEDICA', 'OPERADORA ALFA SAUDE']
    assert [(o['operadora'], o['glosa_pct'], o['motivo_maior']) for o in p['operadoras']] == [
        ('BETA ASSISTENCIA MEDICA', '13.94', '3052'), ('OPERADORA ALFA SAUDE', '6.58', '1801')]
    assert p['procedimentos'][0]['codigo'] == '40301630' and p['procedimentos'][0]['valor'] == '3550.25'
    assert p['guias'][0]['guia'] == 'B-1' and p['guias'][0]['glosa'] == '3200.00'
    assert [x['mes'] for x in p['tendencia']] == ['2026-05', '2026-06', '2026-07', '2026-08', '2026-09', '2026-10']
    assert p['tendencia'][-1]['pct'] == '10.39' and p['tendencia'][0]['pct'] is None
    assert json.dumps(p)


def test_enviados_sem_retorno_e_analisado_sem_pagamento():
    db = _base()
    SD.adicionar_enviado(db, CID, {'operadora': 'OPERADORA ALFA SAUDE', 'lote': 'L53', 'data_envio': '2026-09-10', 'valor': '9.120,00'})
    SD.adicionar_enviado(db, CID, {'registro_ans': '999992', 'lote': 'L99', 'protocolo': '', 'data_envio': '10/08/2026', 'valor': '15000'})
    SD.adicionar_enviado(db, CID, {'registro_ans': '999994', 'operadora': 'DELTA SAUDE', 'protocolo': 'P1', 'data_envio': '2026-11-10', 'valor': '1.000,00'})
    with pytest.raises(ValueError, match='já está'):
        SD.adicionar_enviado(db, CID, {'registro_ans': '999992', 'lote': 'L99', 'data_envio': '2026-08-10', 'valor': '1'})
    for ruim, msg in (({'operadora': 'NAO EXISTE', 'lote': 'x', 'data_envio': '2026-01-01', 'valor': '1'}, 'registro ANS'),
                      ({'registro_ans': '999991', 'data_envio': '2026-01-01', 'valor': '1'}, 'lote ou do protocolo'),
                      ({'registro_ans': '999991', 'lote': 'x', 'data_envio': '2099-01-01', 'valor': '1'}, 'futura'),
                      ({'registro_ans': '999991', 'lote': 'x', 'data_envio': '2026-01-01', 'valor': '-1'}, 'maior que zero')):
        with pytest.raises(ValueError, match=msg):
            SD.adicionar_enviado(db, CID, ruim)
    # D3002 (P721) pago; análise só cobre P501..P611, todos pagos → nenhum analisado sem pagamento
    assert SD.analisados_sem_pagamento(db, CID, HOJE) == []
    SD.importar_analise(db, CID, T.mensagem_analise(T.analise('AC9', '999992', 'BETA ASSISTENCIA MEDICA', '2026-10-25', [
        {'protocolo': 'P700', 'lote': 'L70', 'data': '2026-07-30', 'guias': [{'guia': 'Z', 'itens': [('1', 'X', '2000.00', '1800.00', [('200.00', '1801')])]}]}])), 'z.xml')
    r = SD.retorno_painel(db, CID, HOJE)
    env = {e['lote'] or e['protocolo']: e for e in r['enviados']}
    assert env['L53']['situacao'] == 'respondido' and env['L53']['retorno']['fonte'] == 'pagamento'
    assert env['L99']['situacao'] == 'sem_retorno' and env['L99']['faixa'] == 'mais_90' and env['P1']['faixa'] == 'ate_30'
    assert r['analisados_sem_pagamento'][0]['protocolo'] == 'P700' and r['analisados_sem_pagamento'][0]['faixa'] == 'mais_90'
    t = r['totais']
    assert (t['sem_retorno'], t['sem_pagamento'], t['em_aberto'], t['mais_90'], t['respondidos']) == ('16000.00', '1800.00', '17800.00', '16800.00', 1)
    assert r['operadoras'][0]['operadora'] == 'BETA ASSISTENCIA MEDICA' and r['operadoras'][0]['mais_90'] == '16800.00'
    assert SD.excluir_enviado(db, CID, env['P1']['id']) == 1


def test_importar_planilha_colada_e_tudo_ou_nada():
    db = _base()
    texto = 'Operadora;Lote;Protocolo;Data;Valor\nOPERADORA ALFA SAUDE;L80;;01/11/2026;1.500,00\n999992;L81;P81;2026-11-02;2500'
    assert SD.importar_enviados(db, CID, texto) == {'novos': 2}
    ruim = 'OPERADORA ALFA SAUDE\tL90\t\t01/11/2026\t100,00\nOPERADORA ALFA SAUDE\tL91\t\t31/02/2026\t100,00'
    with pytest.raises(ValueError, match='Linha 2: Data inválida'):
        SD.importar_enviados(db, CID, ruim)
    assert [e['lote'] for e in SD.enviados(db, CID)] == ['L80', 'L81']          # a linha 1 do texto ruim não ficou


def test_caixa_projetado_usa_saldo_medias_e_previstos():
    db = _base()
    SD.adicionar_enviado(db, CID, {'registro_ans': '999992', 'lote': 'L99', 'data_envio': '2026-11-01', 'valor': '10.000,00'})
    c = SD.caixa_painel(db, CID, HOJE)
    assert c['saldo']['valor'] == '50000.00' and c['saldo']['data'] == '2026-10-21' and c['saldo']['defasagem_dias'] == 33
    pr = c['premissas']
    assert pr['dias_de_historico'] == 17 and pr['saida_semanal'] == '1729.41'                  # 4.200,00 em 17 dias
    assert pr['outras_entradas_semanal'] == '0.00'          # todos os créditos do mês fictício são de convênio ou candidatos a convênio
    assert pr['prazo_padrao'] == 74                                                            # referência, sem histórico da operadora
    assert pr['prazos'] == [{'registro_ans': '999991', 'dias': 5, 'amostras': 3}]               # só a ALFA tem 3 protocolos pagos
    e = [x for x in c['entradas'] if x['origem'] == 'enviado sem retorno'][0]
    assert e['data'] == '2027-01-14' and e['valor'] == '8605.90'                               # 10.000 − 13,94% de glosa histórica da BETA
    assert len(c['semanas']) == 12 and c['semanas'][0]['saldo'] == '48270.59' and c['atrasado'] == '0.00'
    assert c['negativas'] == 0 and c['menor']['semana'] == 12      # saídas sem entradas de convênio até janeiro: o menor saldo é o da última semana
    c2 = SD.caixa_painel(db, CID, HOJE, saida_semanal=D('9000.00'), outras_semanal=D('0'), prazo_padrao=30)
    assert c2['premissas']['saida_editada'] and c2['premissas']['prazo_padrao'] == 30 and c2['negativas'] > 0
    assert c2['menor']['saldo'].startswith('-')


def test_caixa_sem_extrato_nao_inventa_saldo():
    c = SD.caixa_painel(_base(extrato=False), CID, HOJE)
    assert c['saldo']['valor'] is None and c['menor'] is None and c['premissas']['saida_semanal'] == '0.00'
    assert all(s['saldo'] is None for s in c['semanas'])


def test_relatorio_do_diretor_junta_tudo_e_e_json():
    r = SD.relatorio(_base(), CID, '2026-10-01', '2026-10-31', HOJE)
    assert r['convenios']['totais']['em_aberto'] == '200.00' and r['glosas']['motivos'][0]['codigo'] == '1801'
    assert r['caixa']['saldo']['valor'] == '50000.00' and 'faixas_sem_retorno' in r['retorno']
    assert json.dumps(r)


def test_modulos_puros_sem_fastapi_nem_float():
    for m in (S, SD):
        fonte = open(m.__file__, encoding='utf-8').read()
        assert 'fastapi' not in fonte and 'float(' not in fonte
