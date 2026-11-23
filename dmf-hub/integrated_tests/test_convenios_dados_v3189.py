"""v3.0.189: Convênios — guarda, painel e confirmação humana (sqlite em memória, dados sintéticos, sem FastAPI)."""
import json
import sqlite3

import pytest

import convenios_dados_v3189 as G
import convenios_v3189 as C
import tiss_sintetico as T

CID = 'clinica_teste'


def _banco(extrato=None, cid=CID):
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE uploads (id TEXT PRIMARY KEY, company_id TEXT, kind TEXT, sha256 TEXT, filename TEXT, bytes INTEGER, imported_at TEXT, metadata_json TEXT)')
    db.execute('CREATE TABLE extractions (upload_id TEXT PRIMARY KEY, company_id TEXT, rows_json TEXT)')
    if extrato is not None:
        linhas = [{'data': x['data'], 'descricao': x['historico'], 'favorecido': '', 'valor': f"{x['valor']:.2f}".replace('.', ',')} for x in extrato]
        db.execute("INSERT INTO uploads VALUES ('ext1', ?, 'bank', 'x', 'extrato_outubro.pdf', 1, '2026-11-01', '{}')", (cid,))
        db.execute('INSERT INTO extractions VALUES (?,?,?)', ('ext1', cid, json.dumps(linhas)))
    return db


def _mes(db, cid=CID):
    arquivos, extrato = T.mes_ficticio()
    for i, a in enumerate(arquivos):
        G.importar(db, cid, a, f'demo{i}.xml')
    return extrato


def _linha(p, numero):
    return next(l for l in p['linhas'] if l['numero'] == numero)


def test_importa_guarda_e_nao_duplica():
    db = _banco()
    arq = T.mensagem(T.demonstrativo('A1'), T.demonstrativo('A2', data_pagamento='2026-10-20'))
    r = G.importar(db, CID, arq, 'a.xml')
    assert (r['novos'], r['repetidos']) == (2, 0) and len(r['sha256']) == 64
    assert G.importar(db, CID, arq, 'a.xml')['novos'] == 0 and G.importar(db, CID, arq, 'a.xml')['repetidos'] == 2
    assert db.execute('SELECT COUNT(*) FROM conv_demonstrativos_v3189').fetchone()[0] == 2
    d = G.demonstrativos(db, CID, '2026-10-01', '2026-10-31')
    assert [x['numero'] for x in d] == ['A1', 'A2'] and d[0]['a_receber'] == C.Decimal('1380.00') and d[0]['arquivo'] == 'a.xml'
    assert G.demonstrativos(db, CID, '2026-10-16', '2026-10-31')[0]['numero'] == 'A2'


def test_mesmo_numero_com_valor_diferente_e_recusado_e_nada_grava():
    db = _banco()
    G.importar(db, CID, T.mensagem(T.demonstrativo('A1')), 'a.xml')
    outro = T.mensagem(T.demonstrativo('NOVO'), T.demonstrativo('A1', protocolos=[('P9', 'L9', '10.00', '10.00', '10.00')]))
    with pytest.raises(G.Conflito, match='valores diferentes'):
        G.importar(db, CID, outro, 'b.xml')
    assert db.execute('SELECT COUNT(*) FROM conv_demonstrativos_v3189').fetchone()[0] == 1       # nem o "NOVO" entrou


def test_arquivo_que_nao_fecha_nao_grava():
    db = _banco()
    G._tabelas(db)
    with pytest.raises(C.ArquivoRecusado):
        G.importar(db, CID, T.mensagem(T.demonstrativo('A1', final='1.00')), 'a.xml')
    assert db.execute('SELECT COUNT(*) FROM conv_demonstrativos_v3189').fetchone()[0] == 0


def test_empresas_nao_se_misturam():
    db = _banco()
    G.importar(db, 'emp_a', T.mensagem(T.demonstrativo('A1')), 'a.xml')
    G.importar(db, 'emp_b', T.mensagem(T.demonstrativo('A1', protocolos=[('P9', 'L9', '10.00', '10.00', '10.00')])), 'b.xml')
    assert G.painel(db, 'emp_a', '2026-10-01', '2026-10-31')['totais']['a_receber'] == '1380.00'
    assert G.painel(db, 'emp_b', '2026-10-01', '2026-10-31')['totais']['a_receber'] == '10.00'
    assert G.excluir(db, 'emp_a', '999991', 'A1') == 1 and G.painel(db, 'emp_b', '2026-10-01', '2026-10-31')['totais']['demonstrativos'] == 1


def test_painel_do_mes_ficticio():
    extrato = T.mes_ficticio()[1]
    db = _banco(extrato)
    _mes(db)
    p = G.painel(db, CID, '2026-10-01', '2026-10-31')
    t = p['totais']
    assert t['demonstrativos'] == 5 and t['informado'] == '83280.40' and t['liberado'] == '75790.15' and t['glosa'] == '7490.25'
    assert t['a_receber'] == '76186.50' and t['recebido'] == '56886.50' and t['conferir'] == '5600.00' and t['glosa_pct'] == '8.99'
    assert p['extrato'] == {'tem': True, 'de': '2026-10-05', 'ate': '2026-10-21'}
    assert _linha(p, 'D1001')['situacao'] == 'recebido' and _linha(p, 'D1001')['confirmado'] is False
    d2 = _linha(p, 'D1002')                                                   # o banco recebeu 7.900,00 em 21/10; faltam 200,00
    assert d2['situacao'] == 'valor_diferente' and d2['credito']['id'] == 'ext1:5' and d2['diferenca'] == '-200.00' and d2['falta'] == '200.00'
    assert _linha(p, 'D3002')['situacao'] == 'sem_extrato'                    # o extrato termina em 21/10; 28/10 não dá para afirmar
    assert t['nao_localizado'] == '0.00' and t['valor_diferente'] == '8100.00' and t['sem_extrato'] == '5600.00' and t['em_aberto'] == '200.00'
    assert [r['descricao'] for r in p['retencoes']] == ['ISS RETIDO', 'IRRF'] and p['retencoes'][0]['valor'] == '487.80'
    for r in p['operadoras']:
        soma = sum(C.Decimal(r[k]) for k in ('recebido', 'nao_localizado', 'conferir', 'valor_diferente', 'sem_extrato', 'cobrar'))
        assert soma == C.Decimal(r['a_receber'])
    assert json.dumps(p)                                                       # tudo serializável; valores como texto com 2 casas
    assert all(isinstance(v, str) for v in (t['a_receber'], p['linhas'][0]['a_receber'], p['operadoras'][0]['glosa_pct']))


def test_sem_extrato_importado_nada_e_dado_como_nao_localizado():
    db = _banco()
    _mes(db)
    p = G.painel(db, CID, '2026-10-01', '2026-10-31')
    assert p['extrato']['tem'] is False and {l['situacao'] for l in p['linhas']} == {'sem_extrato'}
    assert p['totais']['sem_extrato'] == p['totais']['a_receber'] and p['totais']['nao_localizado'] == '0.00'


def test_base_sem_tabelas_de_extrato_nao_quebra():
    db = sqlite3.connect(':memory:')
    G.importar(db, CID, T.mensagem(T.demonstrativo('A1')), 'a.xml')
    assert G.painel(db, CID, '2026-10-01', '2026-10-31')['linhas'][0]['situacao'] == 'sem_extrato'


def test_confirmacao_humana_resolve_o_conferir_e_prende_o_credito():
    extrato = T.mes_ficticio()[1]
    db = _banco(extrato)
    _mes(db)
    cands = _linha(G.painel(db, CID, '2026-10-01', '2026-10-31'), 'D3001')['candidatos']
    assert [c['id'] for c in cands] == ['ext1:3', 'ext1:4']
    G.decidir(db, CID, '999993', 'D3001', 'recebido', 'ext1:3', 'TED da operadora', 'Ana')
    p = G.painel(db, CID, '2026-10-01', '2026-10-31')
    l = _linha(p, 'D3001')
    assert l['situacao'] == 'recebido' and l['confirmado'] is True and l['credito']['id'] == 'ext1:3' and l['por'] == 'Ana'
    assert p['totais']['conferir'] == '0.00' and p['totais']['recebido'] == '62486.50' and l['falta'] == '0.00'
    with pytest.raises(ValueError, match='já foi apontado'):
        G.decidir(db, CID, '999993', 'D3002', 'recebido', 'ext1:3')
    G.decidir(db, CID, '999993', 'D3001', '')                                 # desfaz: volta ao indício automático
    assert _linha(G.painel(db, CID, '2026-10-01', '2026-10-31'), 'D3001')['situacao'] == 'conferir'


def test_marcar_para_cobrar_e_validacoes():
    extrato = T.mes_ficticio()[1]
    db = _banco(extrato)
    _mes(db)
    G.decidir(db, CID, '999991', 'D1002', 'cobrar', obs='sem apontar o crédito')
    p = G.painel(db, CID, '2026-10-01', '2026-10-31')
    assert _linha(p, 'D1002')['situacao'] == 'cobrar' and p['totais']['cobrar'] == '8100.00' and p['totais']['nao_localizado'] == '0.00'
    assert p['totais']['em_aberto'] == '8100.00'                               # marcar para cobrar não tira o valor do número principal
    G.decidir(db, CID, '999991', 'D1002', 'cobrar', 'ext1:5', 'Pagou 7.900,00; cobrar a diferença')
    p = G.painel(db, CID, '2026-10-01', '2026-10-31')
    l = _linha(p, 'D1002')
    assert l['situacao'] == 'cobrar' and l['credito']['id'] == 'ext1:5' and l['falta'] == '200.00' and p['totais']['em_aberto'] == '200.00'
    with pytest.raises(ValueError, match='já foi apontado'):                   # o crédito de 7.900,00 já tem dono
        G.decidir(db, CID, '999993', 'D3002', 'recebido', 'ext1:5')
    with pytest.raises(ValueError):
        G.decidir(db, CID, '999991', 'D1002', 'pago')
    with pytest.raises(ValueError, match='500'):
        G.decidir(db, CID, '999991', 'D1002', 'cobrar', obs='x' * 501)
    with pytest.raises(LookupError):
        G.decidir(db, CID, '999991', 'NAOEXISTE', 'cobrar')


def test_credito_confirmado_nao_vira_candidato_de_outro():
    db = _banco([{'data': '2026-10-10', 'valor': C.Decimal('100.00'), 'historico': 'TED'}])
    G.importar(db, CID, T.mensagem(
        T.demonstrativo('X1', protocolos=[('P1', 'L1', '100.00', '100.00', '100.00')], data_pagamento='2026-10-10'),
        T.demonstrativo('X2', protocolos=[('P2', 'L2', '100.00', '100.00', '100.00')], data_pagamento='2026-10-10')), 'x.xml')
    G.decidir(db, CID, '999991', 'X2', 'recebido', 'ext1:0')
    p = G.painel(db, CID, '2026-10-01', '2026-10-31')
    assert _linha(p, 'X2')['situacao'] == 'recebido' and _linha(p, 'X1')['situacao'] == 'nao_localizado'


def test_pagamento_agrupado_no_painel_e_confirmacao_de_cada_um():
    db = _banco([{'data': '2026-10-10', 'valor': C.Decimal('400.00'), 'historico': 'TED OPERADORA'}])
    G.importar(db, CID, T.mensagem(*[T.demonstrativo(f'G{i}', protocolos=[(f'P{i}', f'L{i}', v, v, v)], data_pagamento='2026-10-10')
                                     for i, v in enumerate(['100.00', '250.00', '50.00'])]), 'g.xml')
    p = G.painel(db, CID, '2026-10-01', '2026-10-31')
    assert all(l['situacao'] == 'recebido' and l['agrupado'] and l['credito']['id'] == 'ext1:0' for l in p['linhas'])
    assert p['totais']['recebido'] == '400.00' and p['totais']['em_aberto'] == '0.00'
    for n in ('G0', 'G1', 'G2'):                                              # o mesmo crédito confirma os três
        G.decidir(db, CID, '999991', n, 'recebido', 'ext1:0')
    p = G.painel(db, CID, '2026-10-01', '2026-10-31')
    assert all(l['confirmado'] and l['credito']['id'] == 'ext1:0' for l in p['linhas']) and p['totais']['recebido'] == '400.00'
    G.importar(db, CID, T.mensagem(T.demonstrativo('G9', protocolos=[('P9', 'L9', '1.00', '1.00', '1.00')], data_pagamento='2026-10-10')), 'g9.xml')
    with pytest.raises(ValueError, match='já foi apontado'):                   # passaria do valor do crédito
        G.decidir(db, CID, '999991', 'G9', 'recebido', 'ext1:0')
    G.importar(db, CID, T.mensagem(T.demonstrativo('H1', registro_ans='999992', protocolos=[('P8', 'L8', '0.00', '0.00', '0.00')], data_pagamento='2026-10-10')), 'h.xml')
    with pytest.raises(ValueError, match='já foi apontado'):                   # outra operadora não divide o crédito
        G.decidir(db, CID, '999992', 'H1', 'recebido', 'ext1:0')
    assert G.credito_por_ref(db, CID, 'ext1:0')['valor'] == C.Decimal('400.00') and G.credito_por_ref(db, CID, 'ext1:7') is None and G.credito_por_ref(db, CID, 'x') is None


def test_interruptor_por_empresa_comeca_desligado_e_nao_vaza_entre_empresas():
    db = _banco()
    assert G.saude_ativa(db, 'emp_a') is False
    assert G.saude_definir(db, 'emp_a', True) == {'ativa': True} and G.saude_ativa(db, 'emp_a') is True and G.saude_ativa(db, 'emp_b') is False
    G.saude_definir(db, 'emp_a', False)
    assert G.saude_ativa(db, 'emp_a') is False and db.execute('SELECT COUNT(*) FROM saude_empresas_v3189').fetchone()[0] == 1


def test_excluir_apaga_tambem_a_decisao():
    db = _banco()
    G.importar(db, CID, T.mensagem(T.demonstrativo('A1')), 'a.xml')
    G.decidir(db, CID, '999991', 'A1', 'cobrar')
    assert G.excluir(db, CID, '999991', 'A1') == 1 and G.excluir(db, CID, '999991', 'A1') == 0
    assert db.execute('SELECT COUNT(*) FROM conv_decisoes_v3189').fetchone()[0] == 0


def test_valor_do_extrato_em_varios_formatos_e_linha_ruim_ignorada():
    db = _banco()
    linhas = [{'data': '2026-10-10', 'descricao': 'A', 'valor': '1.380,00'}, {'data': '2026-10-10', 'descricao': 'B', 'valor': 'R$ 50,00'},
              {'data': '', 'descricao': 'sem data', 'valor': '10,00'}, {'data': '2026-10-11', 'descricao': 'ruim', 'valor': 'abc'},
              {'data': '2026-10-12', 'descricao': 'debito', 'valor': '-1.380,00'}]
    db.execute("INSERT INTO uploads VALUES ('e', ?, 'bank', 'x', 'e.ofx', 1, '', '{}')", (CID,))
    db.execute('INSERT INTO extractions VALUES (?,?,?)', ('e', CID, json.dumps(linhas)))
    cr, cob = G.creditos_banco(db, CID, '2026-10-01', '2026-10-31')
    assert [(c['id'], str(c['valor'])) for c in cr] == [('e:0', '1380.00'), ('e:1', '50.00')] and cob == ('2026-10-10', '2026-10-12')


def test_modulo_de_dados_nao_importa_fastapi():
    fonte = open(G.__file__, encoding='utf-8').read()
    assert 'fastapi' not in fonte and 'float(' not in fonte
