"""v3.0.71: Controladoria — encargos estimados, folha no balancete gerencial (contas por natureza) e orçado × realizado.
Dados sintéticos (reaproveita a base do teste da v3.0.70)."""
import asyncio
from decimal import Decimal as D

import pytest

import controladoria_v370 as C
from test_controladoria_v370 import db, _soma  # noqa: F401  (fixture)


class _Req:
    def __init__(self, b): self.b = b
    async def json(self): return self.b


@pytest.fixture
def rotas(db, monkeypatch):  # noqa: F811
    class _Ctx:
        def __enter__(self): return db
        def __exit__(self, *a): return False
    monkeypatch.setattr(C, '_ctx', lambda req, company_id, gravar=False: (company_id, lambda: _Ctx()))
    return db


def test_sem_percentual_nada_e_estimado(db):  # noqa: F811
    f = C.fatos_folha(db, 'c1')
    assert not [x for x in f if x['tipo'] == 'Encargo (estimado)'] and _soma(f, detalhe=C.CUSTO) == D('8162.00')


def test_encargos_estimados_sobre_proventos_por_empregado(rotas):
    asyncio.run(C.rota_config_salvar('c1', _Req({'encargos': {'inss': '20', 'rat': '2,5', 'terceiros': '5.8', 'ferias': '11.11', 'decimo': '8.33'}})))
    f = C.fatos_folha(rotas, 'c1')
    enc = [x for x in f if x['tipo'] == 'Encargo (estimado)']
    # base: proventos que entram no custo, sem FGTS e sem troco — Maria 5000, João 2558
    assert _soma(enc, natureza='INSS patronal (estimado)', pessoa='25 - MARIA DA SILVA') == D('1000.00')
    assert _soma(enc, natureza='INSS patronal (estimado)') == D('1511.60')
    assert _soma(enc, natureza='RAT/FAP (estimado)', pessoa='31 - JOAO SOUZA') == D('63.95')
    assert all(x['detalhe'] == C.CUSTO for x in enc) and {x['centro'] for x in enc} == {'1 - DIRETORIA', '2 - FARMACIA GERAL'}
    assert not [x for x in enc if 'provisões' in x['natureza']]           # encargos sobre provisões só com a opção ligada
    asyncio.run(C.rota_config_salvar('c1', _Req({'encargos_sobre_provisoes': True})))
    sp = [x for x in C.fatos_folha(rotas, 'c1') if x['natureza'] == 'Encargos sobre provisões (estimado)']
    assert _soma(sp, pessoa='25 - MARIA DA SILVA') == D('352.84')          # 5000 × 19,44% × (20+2,5+5,8+8)% = 352,836


@pytest.mark.parametrize('ruim', [{'encargos': {'inss': '120'}}, {'encargos': {'inss': '-1'}},
                                  {'contas_folha': {'Salários': {'debito': '999', 'credito': '2101'}}},
                                  {'contas_folha': {'Salários': {'debito': '3', 'credito': '3'}}}])
def test_config_invalida_recusa(rotas, ruim):
    with pytest.raises(Exception):
        asyncio.run(C.rota_config_salvar('c1', _Req(ruim)))
    assert C.config(rotas, 'c1')['contas_folha'] == {}                   # nada gravado


def test_folha_no_balancete_so_com_debito_e_credito(rotas):
    assert C.balancete(rotas, 'c1', '2026-08')['folha_fora'] == '8162.00'
    asyncio.run(C.rota_config_salvar('c1', _Req({'contas_folha': {
        'Salários': {'debito': '3', 'credito': '2'}, 'FGTS': {'debito': '3', 'credito': '2'},
        'Férias': {'debito': '3', 'credito': ''},                         # incompleta: fora
        'Natureza inventada': {'debito': '3', 'credito': '2'}}})))
    c = C.config(rotas, 'c1')
    assert set(c['contas_folha']) == {'Salários', 'FGTS', 'Férias'}
    b = C.balancete(rotas, 'c1', '2026-08')
    por = {l['conta']: l for l in b['linhas']}
    assert b['fecha'] and por['3']['debito'] == '7704.00' and por['2']['credito'] == '7704.00'     # 7100 salários + 604 FGTS
    assert por['3']['origens'] == {'Folha': '7704.00'}
    assert b['folha_fora'] == '458.00'                                     # adicional noturno sem conta
    # a folha não aparece duas vezes na base: a fonte "folha" continua igual, o contábil ganha as partidas
    f = C.fatos(rotas, 'c1')
    assert _soma(f['folha'], detalhe=C.CUSTO) == D('8162.00') and sum(x['valor'] for x in f['contabil']) == 0


def test_orcado_x_realizado_por_centro(rotas):
    r = asyncio.run(C.rota_orcamento_salvar('c1', _Req({'mes': '2026-08', 'linhas': [
        {'indicador': 'folha', 'centro': '1 - DIRETORIA', 'valor': '5.000,00'},
        {'indicador': 'folha', 'centro': 'CENTRO NOVO', 'valor': '25.000'},          # milhar sem vírgula
        {'indicador': 'compras', 'centro': '14 CAF', 'valor': '1000'},
        {'indicador': 'compras', 'centro': '2 FARMACIA', 'valor': ''}]})))      # em branco: sem orçamento
    assert r['gravadas'] == 3
    o = {(l['indicador'], l['centro']): l for l in C.rota_orcamento('c1', None, '2026-08')['linhas']}
    assert (o[('folha', '1 - DIRETORIA')]['realizado'], o[('folha', '1 - DIRETORIA')]['diferenca'], o[('folha', '1 - DIRETORIA')]['pct']) == ('5400.00', '400.00', '108.0')
    assert (o[('folha', 'CENTRO NOVO')]['realizado'], o[('folha', 'CENTRO NOVO')]['orcado']) == ('0', '25000') and o[('compras', '14 CAF')]['pct'] == '60.0'
    assert o[('compras', '2 FARMACIA')]['orcado'] is None and o[('compras', '2 FARMACIA')]['realizado'] == '400.00'
    # copiar para setembro e recusas
    asyncio.run(C.rota_orcamento_salvar('c1', _Req({'mes': '2026-09', 'copiar_de': '2026-08'})))
    assert C.rota_orcamento('c1', None, '2026-09')['meses_com_orcamento'] == ['2026-08', '2026-09']
    for ruim in ({'mes': 'set', 'linhas': []}, {'mes': '2026-08', 'linhas': [{'indicador': 'folha', 'centro': 'X', 'valor': '-5'}]},
                 {'mes': '2026-08', 'linhas': [{'indicador': 'folha', 'centro': 'X', 'valor': 'abc'}]}, {'mes': '2026-10', 'copiar_de': '2020-01'}):
        with pytest.raises(Exception):
            asyncio.run(C.rota_orcamento_salvar('c1', _Req(ruim)))
    assert len([l for l in C.rota_orcamento('c1', None, '2026-08')['linhas'] if l['orcado']]) == 3   # recusa não apagou o mês
    assert C.rota_orcamento('c2', None, '2026-08')['linhas'] == []


def test_conta_sintetica_recusada(rotas, monkeypatch):
    import notas_mv_v353 as MV
    p = MV._plano(rotas, 'c1'); p['3']['analytical'] = False
    monkeypatch.setattr(MV, '_plano', lambda db, cid: p)
    with pytest.raises(Exception, match=''):
        asyncio.run(C.rota_config_salvar('c1', _Req({'contas_folha': {'Salários': {'debito': '3', 'credito': '2101'}}})))
