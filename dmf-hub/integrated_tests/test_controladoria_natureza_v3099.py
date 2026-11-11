"""v3.0.99: natureza gerencial (CAPEX × OPEX) e Balancete PDF da Domínio — dados fictícios."""
from decimal import Decimal

import pytest

pytest.importorskip('fastapi')

import controladoria_natureza_v3099 as N  # noqa: E402

CFG = {'naturezas': ['OPEX', 'CAPEX'], 'padrao': 'OPEX', 'escopo': ['4', '1.3'],
       'regras': [{'tipo': 'centro', 'valor': '70', 'natureza': 'CAPEX'}, {'tipo': 'conta', 'valor': '900', 'natureza': 'CAPEX'},
                  {'tipo': 'conta', 'valor': '1.3', 'natureza': 'CAPEX'}]}


def _l(conta, classe, mov, cc):
    return {'conta': conta, 'classe': classe, 'analitica': True, 'movimento': Decimal(mov), 'cc': {k: Decimal(v) for k, v in cc.items()}}


def test_centro_obra_vira_capex_e_resto_opex():
    ls = [_l('10', '4.1.01', '300', {'70': '100', '7': '150', '(sem centro de custo)': '50'}),
          _l('900', '4.2.05', '80', {'7': '80'}),                      # conta da obra: CAPEX mesmo noutro centro
          _l('20', '1.3.1.01', '500', {}),                            # imobilizado: CAPEX
          _l('30', '2.1.1.01', '-999', {'70': '-999'})]               # fornecedor (passivo): fora da conta
    tot = N.aplicar(CFG, ls)
    assert tot == {'OPEX': Decimal('200'), 'CAPEX': Decimal('680')}
    assert ls[0]['nat'] == {'CAPEX': Decimal('100'), 'OPEX': Decimal('200')}
    assert 'nat' not in ls[3]


def test_ordem_das_regras_decide():
    cfg = {**CFG, 'regras': [{'tipo': 'conta', 'valor': '900', 'natureza': 'OPEX'}] + CFG['regras']}
    assert N.natureza(cfg, '900', '4.2.05', '70') == 'OPEX'
    assert N.natureza(CFG, '900', '4.2.05', '70') == 'CAPEX'


def test_balancete_pdf_linhas_e_prova(monkeypatch):
    import balancete_dominio_pdf_v3099 as B
    cab = 'Empresa: TESTE LTDA\nC.N.P.J.: 11.222.333/0001-81\nPeríodo: 01/08/2026 - 30/09/2026\nBALANCETE\nCódigo Classificação Descrição da conta Saldo Anterior Débito Crédito Saldo Atual'
    corpo = '\n'.join([cab,
        '1 4 DESPESAS 0,00 1 500,00 0,00 1 500,00D',
        '2 4.1 OPERACIONAIS 0,00 1 500,00 0,00 1 500,00D',
        '10 4.1.01 ENERGIA 0,00 1 000,00 0,00 1 000,00D',
        '11 4.1.02 AGUA E ESGOTO DO SETOR 0,00 500,00 0,00 500,00D',
        '20 2 PASSIVO 0,00 0,00 1 500,00 1 500,00C',
        '21 2.1 FORNECEDORES 0,00 0,00 1 500,00 1 500,00C',
        '22 2.1.01 FORNECEDOR ALFA 0,00 0,00 1 500,00 1 500,00C',
        '90 2.9.9.01 COOPERATIVA DE PROFISSIONAIS DO BRAS0I,L0 0- COOP 0,00 0,00 0,00',
        '91 2.9.9.02 SOLTA SEM GRUPO 0,00 0,00 10,00 10,00C'])
    monkeypatch.setattr(B, '_paginas', lambda raw: (cab, [corpo]))
    r = B.parse(b'x')
    rows = {x['codigo']: x for x in r['rows']}
    assert rows['10']['debito'] == '1000,00' and rows['22']['saldo_atual'] == '-1500,00'
    assert rows['90']['descricao'] == 'COOPERATIVA DE PROFISSIONAIS DO BRASIL - COOP'
    assert r['metadata']['count'] == 9


def test_balancete_pdf_soma_errada_bloqueia(monkeypatch):
    import balancete_dominio_pdf_v3099 as B
    cab = 'Período: 01/08/2026 - 31/08/2026\nBALANCETE\nCódigo Classificação Saldo Anterior Saldo Atual'
    corpo = '\n'.join(['1 4 DESPESAS 0,00 900,00 0,00 900,00D', '2 4.1 OPER 0,00 1 000,00 0,00 1 000,00D', '10 4.1.01 X 0,00 1 000,00 0,00 1 000,00D',
                       '11 4.1.02 Y 0,00 0,00 0,00 0,00', '12 4.1.03 Z 0,00 0,00 0,00 0,00'])
    monkeypatch.setattr(B, '_paginas', lambda raw: (cab, [corpo]))
    with pytest.raises(ValueError, match='não é a soma'):
        B.parse(b'x')
