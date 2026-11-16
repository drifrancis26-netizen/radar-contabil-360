"""v3.0.142 — trocar o centro de custo de um lançamento na Controladoria (sem lançar nada na Domínio). Dados fictícios.
O ajuste vale enquanto a fonte (Razão/lote) traz o centro antigo; ao reimportar com a Domínio corrigida ele vira "feito"."""
import json
import sqlite3

import pytest

import dre_cc_v3114 as DCC
import controladoria_balancete_v372 as B


def _db(linhas, sha='a' * 64, em='2026-11-01T00:00:00'):
    db = sqlite3.connect(':memory:')
    _arq(db, linhas, sha, em)
    DCC.gravar_cadastro(db, 'c1', [{'code': '11', 'nome': 'FARMACIA GERAL'}, {'code': '70', 'nome': 'OBRAS'}])
    return db


def _arq(db, linhas, sha, em):
    DCC._schema(db)
    db.execute('INSERT OR REPLACE INTO dre_cc_arquivos_v3114 VALUES (?,?,?,?,?,?,?,?)',     # Razão: cobre o mês inteiro
               ('c1', sha, 'razao.pdf', '2026-09-01', '2026-09-30', json.dumps(linhas), em, ''))
    db.execute('INSERT OR REPLACE INTO dre_cc_completos_v3141 VALUES (?,?)', ('c1', sha))


L = [['2026-09-15', '1337', 'D', '417.02', '11', 'VALOR REF. NF 576253 - REFRIGERACAO'],
     ['2026-09-21', '1337', 'D', '18072.00', '70', 'VALOR REF. NF 12276 - OXIGENIO'],
     ['2026-09-21', '1337', 'D', '18072.00', '70', 'VALOR REF. NF 12276 - OXIGENIO']]         # repetido: ocorrências 1 e 2


def test_chave_estavel_e_ocorrencia():
    ks = [k for k, _ in DCC.chaves(L)]
    assert ks[1].endswith('|1') and ks[2].endswith('|2') and len(set(ks)) == 3
    assert ks == [k for k, _ in DCC.chaves([list(x) for x in L])]


def test_trocar_centro_vale_em_tudo_e_lista_para_a_dominio():
    db = _db(L)
    k = DCC.chaves(L)[0][0]
    assert DCC.ajustar(db, 'c1', k, '70', 'era obra', 'Francis') == {'salvo': True, 'de': '11', 'para': '70'}
    ls = DCC._linhas_periodo(db, 'c1', '2026-09-01', '2026-09-30')
    assert [l[4] for l in ls] == ['70', '70', '70']                                       # o filtro por CC já enxerga o 70
    x = DCC.lancamentos(db, 'c1', {'1337'}, '2026-09-01', '2026-09-30')[0]
    assert (x['centro'], x['centro_fonte'], x['ajuste']['estado']) == ('70', '11', 'pendente')
    aj = DCC.listar_ajustes(db, 'c1')
    assert [(a['de'], a['para'], a['estado'], a['motivo'], a['por']) for a in aj] == [('11', '70', 'pendente', 'era obra', 'Francis')]
    assert DCC.ajustar(db, 'c1', k, '11') == {'removido': True} and DCC.listar_ajustes(db, 'c1') == []   # voltar ao da fonte desfaz


def test_reimportar_com_a_dominio_corrigida_vira_feito_e_dominio_manda():
    db = _db(L)
    k = DCC.chaves(L)[0][0]
    DCC.ajustar(db, 'c1', k, '70')
    _arq(db, [['2026-09-15', '1337', 'D', '417.02', '70', 'VALOR REF. NF 576253 - REFRIGERACAO']] + L[1:], 'b' * 64, '2026-11-02T00:00:00')
    assert DCC.listar_ajustes(db, 'c1')[0]['estado'] == 'feito'
    _arq(db, [['2026-09-15', '1337', 'D', '417.02', '', 'VALOR REF. NF 576253 - REFRIGERACAO']] + L[1:], 'c' * 64, '2026-11-03T00:00:00')
    assert DCC.listar_ajustes(db, 'c1')[0]['estado'] == 'diferente'
    assert DCC._linhas_periodo(db, 'c1', '2026-09-01', '2026-09-30')[0][4] == ''        # outro centro na Domínio: vale a Domínio
    _arq(db, L[1:], 'd' * 64, '2026-11-04T00:00:00')
    assert DCC.listar_ajustes(db, 'c1')[0]['estado'] == 'sumiu'


def test_recusa_centro_fora_do_cadastro_e_lancamento_inexistente():
    db = _db(L)
    with pytest.raises(ValueError, match='não está no cadastro'):
        DCC.ajustar(db, 'c1', DCC.chaves(L)[0][0], '99')
    with pytest.raises(ValueError, match='não encontrado'):
        DCC.ajustar(db, 'c1', 'x|y', '70')
    assert DCC.ajustar(db, 'c1', DCC.chaves(L)[1][0], 'sem')['para'] == ''               # "sem centro de custo" é aceito


def test_composicao_poe_o_centro_em_cada_linha_do_razao():
    db = _db(L)
    b = {'inicio': '2026-09-01', 'fim': '2026-09-30'}
    rz = {'lancamentos': [{'data': x[0], 'conta': x[1], 'lado': x[2], 'valor': x[3], 'historico': x[5]} for x in L], 'contas': {}}
    rz, cc, nomes = B._cc_no_razao(db, 'c1', {'1337'}, b, rz)
    assert [x['centro'] for x in rz['lancamentos']] == ['11', '70', '70'] and nomes['70'] == 'OBRAS'
    rz2, _, _ = B._cc_no_razao(db, 'c1', {'1337'}, b, None)                                   # sem Razão na tela Razão
    assert rz2['fonte'] == 'centro_custo' and rz2['contas']['1337']['debito'] == '36561.02'
