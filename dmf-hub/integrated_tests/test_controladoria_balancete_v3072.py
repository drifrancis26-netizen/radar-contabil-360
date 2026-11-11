"""v3.0.72 — Balancete da Domínio na Controladoria: saldos da Domínio (nada somado por cima), composição pelo Saldovera,
centro de custo, grupos gerenciais; e MV × XML contando uma vez só. Dados sintéticos."""
import asyncio
import json
import sqlite3
from decimal import Decimal as D

import pytest

import controladoria_v370 as C
import controladoria_balancete_v372 as B


def _bal_rows():
    L = lambda cod, cls, desc, an, ant, deb, cre, atu: {'codigo': cod, 'classificacao': cls, 'descricao': desc, 'analitica': 'SIM' if an else 'NAO',
                                                           'saldo_anterior_relatorio': ant, 'debito': deb, 'credito': cre, 'saldo_atual': atu}
    return [L('1', '1', 'ATIVO', 0, '1000,00', '5000,00', '3000,00', '3000,00'),
            L('2', '1.1', 'ATIVO CIRCULANTE', 0, '1000,00', '5000,00', '3000,00', '3000,00'),
            L('10', '1.1.1', 'BANCO ITAU', 1, '1000,00', '5000,00', '3000,00', '3000,00'),
            L('3', '4', 'CUSTOS E DESPESAS', 0, '0,00', '3000,00', '0,00', '3000,00'),
            L('4', '4.1', 'CUSTOS ASSISTENCIAIS', 0, '0,00', '2000,00', '0,00', '2000,00'),
            L('40', '4.1.1', 'MEDICAMENTOS', 1, '0,00', '1500,00', '0,00', '1500,00'),
            L('41', '4.1.2', 'MATERIAL HOSPITALAR', 1, '0,00', '500,00', '0,00', '500,00'),
            L('5', '4.2', 'DESPESAS ADMINISTRATIVAS', 0, '0,00', '1000,00', '0,00', '1000,00'),
            L('50', '4.2.1', 'HONORARIOS', 1, '0,00', '1000,00', '0,00', '1000,00'),
            L('6', '3', 'RECEITAS', 0, '0,00', '0,00', '5000,00', '-5000,00'),
            L('60', '3.1', 'RECEITA SUS', 1, '0,00', '0,00', '5000,00', '-5000,00')]


@pytest.fixture
def db(monkeypatch):
    d = sqlite3.connect(':memory:')
    d.execute('CREATE TABLE uploads (id TEXT, company_id TEXT, kind TEXT, sha256 TEXT, filename TEXT, bytes INTEGER, imported_at TEXT, metadata_json TEXT)')
    d.execute('CREATE TABLE extractions (company_id TEXT, upload_id TEXT, rows_json TEXT)')
    d.execute("INSERT INTO uploads VALUES ('b9','c1','balancete','h','balancete_set.xlsx',1,'',?)", (json.dumps({'start': '01/09/2026', 'end': '30/09/2026', 'count': 11}),))
    d.execute("INSERT INTO extractions VALUES ('c1','b9',?)", (json.dumps(_bal_rows()),))
    fatos = [C._f(data='2026-09-05', centro='14', pessoa='Provisão (notas do MV)', conta='40', valor=D('1200.00')),
             C._f(data='2026-09-05', centro='', pessoa='Provisão (notas do MV)', conta='41', valor=D('500.00')),
             C._f(data='2026-09-10', centro='', pessoa='Conciliação bancária', conta='10', valor=D('-2500.00')),
             C._f(data='2026-08-30', centro='14', pessoa='Provisão (XML)', conta='40', valor=D('999.00')),        # fora do período
             C._f(data='2026-09-12', centro='', pessoa='Provisão (XML)', conta='77', valor=D('10.00'))]          # conta fora do balancete
    monkeypatch.setattr(C, 'fatos_contabil', lambda db, cid: fatos)

    class _C:
        def __enter__(self): return d
        def __exit__(self, *a): return False
    monkeypatch.setattr(C, '_ctx', lambda req, cid, g=False: (cid, lambda: _C()))
    return d


def _l(r, cls):
    return next(l for l in r['linhas'] if l['classe'] == cls)


def test_saldos_sao_os_da_dominio_e_a_composicao_explica_sem_somar(db):
    r = B.montar(db, 'c1')
    med = _l(r, '4.1.1')
    assert (med['anterior'], med['debito'], med['atual']) == ('0.00', '1500.00', '1500.00')            # Domínio, intocado
    assert med['origens'] == {'Provisão (notas do MV)': '1200.00', B.OUTROS: '300.00'}                  # 1.200 explicado + 300 direto
    assert med['cc'] == {'14': '1200.00', B.SEM_CC: '300.00'}
    assert _l(r, '1.1.1')['origens'] == {'Conciliação bancária': '-2500.00', B.OUTROS: '4500.00'}
    sint = _l(r, '4.1')
    assert sint['atual'] == '2000.00' and sint['cc'] == {'14': '1200.00', B.SEM_CC: '800.00'}           # sintética soma as filhas
    assert r['contas_fora_do_balancete'] == ['77'] and r['fecha'] and r['centros'] == ['14', B.SEM_CC]
    assert [(g['nome'], g['itens']) for g in r['grupos']] == [('1.1 ATIVO CIRCULANTE', ['1.1.1']), ('4.1 CUSTOS ASSISTENCIAIS', ['4.1.1', '4.1.2']),
                                                             ('4.2 DESPESAS ADMINISTRATIVAS', ['4.2.1']), ('3.1 RECEITA SUS', ['3.1'])]
    assert r['grupos_padrao']


class _Req:
    def __init__(self, b): self.b = b
    async def json(self): return self.b


def test_grupos_gerenciais_salvos_e_validados(db):
    salvar = lambda b: asyncio.run(B.rota_grupos('c1', _Req(b)))
    salvar({'grupos': [{'nome': 'Custos assistenciais', 'itens': ['4.1', '4.2.1']}, {'nome': 'Receita', 'itens': ['3']}]})
    r = B.montar(db, 'c1')
    assert not r['grupos_padrao'] and r['grupos'][0] == {'nome': 'Custos assistenciais', 'itens': ['4.1', '4.2.1']}
    for ruim in ({'grupos': [{'nome': 'A', 'itens': ['4.1']}, {'nome': 'B', 'itens': ['4.1']}]}, {'grupos': [{'nome': 'A'}, {'nome': 'a'}]},
                 {'grupos': [{'nome': '', 'itens': []}]}):
        with pytest.raises(Exception):
            salvar(ruim)
    assert B.montar(db, 'c1')['grupos'][1]['nome'] == 'Receita'                                         # recusa não gravou nada
    salvar({'padrao': True})
    assert B.montar(db, 'c1')['grupos_padrao']


def test_composicao_lista_so_o_periodo_e_filtra_por_centro(db):
    r = B.rota_composicao('c1', None, '40,41')
    assert r['quantidade'] == 2 and r['total'] == '1700.00'
    assert B.rota_composicao('c1', None, '40', '', '14')['quantidade'] == 1
    with pytest.raises(Exception):
        B.rota_composicao('c1', None, '')


def test_sem_balancete_importado(db):
    db.execute('DELETE FROM uploads')
    assert B.montar(db, 'c1') == {'balancetes': [], 'linhas': []}


def test_mesma_nota_no_mv_e_no_xml_conta_uma_vez(monkeypatch):
    import provisao_xml_v356 as X
    n_xml = [{'fornecedor': 'FORN A', 'numero': '10', 'emissao': '2026-09-01', 'total': D('100'), 'modelo': 'NF-e', 'tambem_no_mv': True},
             {'fornecedor': 'FORN B', 'numero': '11', 'emissao': '2026-09-01', 'total': D('50'), 'modelo': 'NF-e', 'devolucao': True}]
    monkeypatch.setattr(X, '_notas', lambda db, cid: n_xml)
    fs = C.fatos_xml(None, 'c1')
    assert [(f['doc'], f['valor']) for f in fs] == [('11', D('-50'))]                                   # MV vence; devolução negativa
