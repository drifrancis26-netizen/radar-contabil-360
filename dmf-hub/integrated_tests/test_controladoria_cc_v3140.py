"""v3.0.140 — Balancete da Controladoria respeita o filtro de centro de custo ("só estes" e "todos exceto estes").
Dados fictícios. O resíduo (Balancete − arquivo de CC) conta como "sem centro de custo"."""
import dre_cc_v3114 as DCC
import controladoria_balancete_v372 as B
from test_controladoria_balancete_v3072 import db, _l  # noqa: F401  (fixture e helper)

CC_LINHAS = [['2026-09-03', '40', 'D', '1000.00', '70', 'MEDICAMENTOS OBRA'],
             ['2026-09-04', '40', 'D', '300.00', '11', 'MEDICAMENTOS FARMACIA'],
             ['2026-09-05', '41', 'D', '500.00', '70', 'MATERIAL OBRA'],
             ['2026-09-06', '50', 'D', '1000.00', '', 'HONORARIOS'],
             ['2026-09-07', '60', 'C', '5000.00', '11', 'RECEITA SUS'],
             ['2026-09-07', '10', 'D', '5000.00', '', 'BANCO']]       # patrimonial: ignorada pelo filtro


def _cc(monkeypatch, linhas):
    monkeypatch.setattr(DCC, '_linhas_periodo', lambda db, cid, a, b: [l for l in linhas if a <= l[0] <= b])
    monkeypatch.setattr(DCC, 'centros_nomes', lambda db, cid: {'70': 'OBRAS', '11': 'FARMACIA'})


def test_filtro_parse():
    assert B.filtro_cc('', 'exceto') is None
    assert B.filtro_cc('70, sem', 'exceto') == {'modo': 'exceto', 'centros': {'70', 'sem'}}
    assert B.filtro_cc('70', 'qualquer') == {'modo': 'so', 'centros': {'70'}}
    assert B.filtro_cc("70;x' OR 1", 'so') == {'modo': 'so', 'centros': {'70'}}


def test_so_um_centro_recorta_o_resultado_e_mantem_o_patrimonial(db, monkeypatch):
    _cc(monkeypatch, CC_LINHAS)
    sem = B.montar(db, 'c1')
    r = B.montar(db, 'c1', filtro=B.filtro_cc('70', 'so'))
    assert (_l(r, '4.1.1')['debito'], _l(r, '4.1.1')['atual']) == ('1000.00', '1000.00')
    assert _l(r, '4.1.1')['cc'] == {'70': '1000.00'}
    assert _l(r, '4.1.2')['debito'] == '500.00' and _l(r, '4.2.1')['debito'] == '0'
    assert _l(r, '4.1')['debito'] == '1500.00' and _l(r, '4')['atual'] == '1500.00'          # sintéticas somam as filhas filtradas
    assert _l(r, '3.1')['credito'] == '0'
    assert _l(r, '1.1.1')['atual'] == _l(sem, '1.1.1')['atual'] == '3000.00'                   # ativo segue o Balancete
    assert r['filtro_cc'] == {'modo': 'so', 'centros': ['70'], 'aplicado': True}
    assert any('Filtro de centro de custo: só 70 · OBRAS' in a for a in r['avisos'])
    assert sem['filtro_cc'] is None and _l(sem, '4.1.1')['debito'] == '1500.00'               # sem filtro: intocado


def test_todos_exceto_e_balancete_menos_o_centro(db, monkeypatch):
    _cc(monkeypatch, CC_LINHAS)
    r = B.montar(db, 'c1', filtro=B.filtro_cc('70', 'exceto'))
    med = _l(r, '4.1.1')
    assert med['debito'] == '500.00' and med['cc'] == {'11': '300.00', B.SEM_CC: '200.00'}   # 1.500 − 1.000 do 70
    assert _l(r, '4.1.2')['debito'] == '0' and _l(r, '4.2.1')['debito'] == '1000.00'
    assert _l(r, '3.1')['credito'] == '5000.00' and _l(r, '3')['atual'] == '-5000.00'
    r2 = B.montar(db, 'c1', filtro=B.filtro_cc('sem', 'exceto'))                                # tira o resíduo e o sem CC
    assert _l(r2, '4.1.1')['debito'] == '1300.00' and _l(r2, '4.2.1')['debito'] == '0'


def test_sem_arquivo_de_cc_nao_aplica_e_avisa(db, monkeypatch):
    _cc(monkeypatch, [])
    r = B.montar(db, 'c1', filtro=B.filtro_cc('70', 'so'))
    assert _l(r, '4.1.1')['debito'] == '1500.00' and r['filtro_cc']['aplicado'] is False
    assert any('NÃO aplicado' in a for a in r['avisos'])
