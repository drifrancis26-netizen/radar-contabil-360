"""v1.9.9 — regras do Fiscal × Contábil por empresa: montar, aprovar e comparar com elas. Dados sintéticos."""
from decimal import Decimal

import pytest

from dominio_compare import perfil_da_empresa, reconcile_total_period
from dominio_pdf import ParsedPDF
from engine import ValidationError
from test_v109_motor import client  # noqa: F401

CNPJ = '11.222.333/0001-81'


def _fiscal(itens):
    ent = tuple({'codigo': c, 'valor': Decimal(v), 'secao': s, 'pagina': 1, 'linha_pdf_y': 100.0} for c, v, s in itens)
    tot = {'ENTRADAS': sum((e['valor'] for e in ent if e['secao'] == 'ENTRADAS'), Decimal(0)), 'SAÍDAS': sum((e['valor'] for e in ent if e['secao'] == 'SAÍDAS'), Decimal(0))}
    return ParsedPDF(kind='fiscal', file='f.pdf', hash='f', cnpj=CNPJ, company='', start='2026-01', end='2026-03', scope='', entries=ent, totals=tot, pages=1)


def _contabil(itens):
    ent = tuple({'codigo': c, 'competencia': m, 'valor': Decimal(v), 'natureza': n, 'pagina': 1, 'linha_pdf_y': 100.0} for c, m, v, n in itens)
    return ParsedPDF(kind='contabil', file='c.pdf', hash='c', cnpj=CNPJ, company='', start='2026-01', end='2026-03', scope='CONSOLIDADO', entries=ent, totals={}, pages=1)


REGRAS = [{'grupo': 'Vendas', 'acumuladores': ['5101', '6101'], 'secao': 'SAÍDAS', 'contas': ['408'], 'natureza': 'C', 'operacional': True},
          {'grupo': 'Devoluções', 'acumuladores': ['1202'], 'secao': 'ENTRADAS', 'contas': ['417'], 'natureza': 'D', 'operacional': True}]


def test_compara_com_regras_da_empresa():
    f = _fiscal([('5101', '600.00', 'SAÍDAS'), ('6101', '400.00', 'SAÍDAS'), ('1202', '50.00', 'ENTRADAS'), ('9999', '7.00', 'SAÍDAS')])
    c = _contabil([('408', '2026-01', '300.00', 'C'), ('408', '2026-02', '300.00', 'C'), ('408', '2026-03', '400.00', 'C'), ('417', '2026-02', '50.00', 'D')])
    r, zipb = reconcile_total_period(f, c, confirmed_rules=True, confirmed_scope=True, scope_start='2026-01', scope_end='2026-03', perfil=perfil_da_empresa(REGRAS))
    st = {x['category']: (x['status'], x['difference']) for x in r['rows']}
    assert st == {'VENDAS': ('conciliado', '0.00'), 'DEVOLUÇÕES': ('conciliado', '0.00')}
    assert r['ignored_count'] == 1 and zipb[:2] == b'PK'
    with pytest.raises(ValidationError, match='743'):           # sem perfil continua exigindo a empresa 743
        reconcile_total_period(f, c, confirmed_rules=True, confirmed_scope=True, scope_start='2026-01', scope_end='2026-03')


def test_regras_invalidas_recusadas():
    with pytest.raises(ValidationError):
        perfil_da_empresa([{**REGRAS[0]}, {**REGRAS[1], 'acumuladores': ['5101']}])     # acumulador em dois grupos


def test_rotas_salvar_aprovar_e_reconcile_exige_aprovacao(client):
    t, h = client
    assert t.get('/api/v16/company/a/fiscal').json()['homologado'] is False
    assert t.post('/api/v20/company/a/fiscal/regras', headers=h, json={'regras': [{'grupo': 'X', 'acumuladores': '5101', 'contas': ''}]}).status_code == 422
    r = t.post('/api/v20/company/a/fiscal/regras', headers=h, json={'regras': [{**REGRAS[0], 'acumuladores': '5101;6101', 'contas': '408'}], 'por': 'ana'})
    assert r.status_code == 200 and r.json()['aprovado'] is False
    ctx = t.get('/api/v16/company/a/fiscal').json()
    assert ctx['homologado'] is False and ctx['rascunho']['regras'][0]['acumuladores'] == ['5101', '6101']
    r = t.post('/api/v20/company/a/fiscal/regras', headers=h, json={'regras': REGRAS, 'aprovar': True, 'por': 'ana'})
    assert r.json()['versao'] == 2
    ctx = t.get('/api/v16/company/a/fiscal').json()
    assert ctx['homologado'] is True and ctx['regras_da_empresa'] and ctx['aprovacao']['por'] == 'ana' and len(ctx['regras']) == 2
    assert t.post('/api/v20/company/a/fiscal/regras', json={'regras': REGRAS}).status_code == 403
