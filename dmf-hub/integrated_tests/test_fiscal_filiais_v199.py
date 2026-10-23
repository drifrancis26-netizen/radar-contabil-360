"""v1.9.9 — Resumo por Acumulador por estabelecimento: a Domínio não consolida, então o Saldovera soma os
acumuladores de vários PDFs da mesma empresa. Documentos sintéticos (dataclass, sem PDF)."""
from decimal import Decimal

import pytest

from dominio_pdf import ParsedPDF, somar_fiscais
from engine import ValidationError


def _doc(cnpj, entradas, saidas, inicio='2026-01', fim='2026-09', nome='r.pdf', h=None):
    ent = [{'codigo': c, 'valor': Decimal(v), 'secao': 'ENTRADAS', 'pagina': 1, 'linha_pdf_y': 100.0} for c, v in entradas]
    sai = [{'codigo': c, 'valor': Decimal(v), 'secao': 'SAÍDAS', 'pagina': 1, 'linha_pdf_y': 500.0} for c, v in saidas]
    tot = {'ENTRADAS': sum((e['valor'] for e in ent), Decimal(0)), 'SAÍDAS': sum((e['valor'] for e in sai), Decimal(0))}
    return ParsedPDF(kind='fiscal', file=nome, hash=h or (cnpj + nome), cnpj=cnpj, company='X', start=inicio, end=fim,
                     scope='NÃO IDENTIFICADO', entries=tuple(ent + sai), totals=tot, pages=1)


def test_soma_acumuladores_das_filiais():
    m = _doc('32.934.172/0001-29', [('1', '100.00'), ('2', '50.00')], [('10', '30.00')], nome='mtz.pdf')
    f = _doc('32.934.172/0006-33', [('1', '25.00'), ('3', '7.50')], [('10', '1.00')], nome='fil.pdf')
    s, avisos = somar_fiscais([f, m])
    assert s.cnpj == '32.934.172/0001-29' and s.scope == 'SOMA DE ESTABELECIMENTOS' and s.pages == 2
    por = {(e['codigo'], e['secao']): e['valor'] for e in s.entries}
    assert por[('1', 'ENTRADAS')] == Decimal('125.00') and por[('2', 'ENTRADAS')] == Decimal('50.00')
    assert por[('3', 'ENTRADAS')] == Decimal('7.50') and por[('10', 'SAÍDAS')] == Decimal('31.00')
    assert s.totals['ENTRADAS'] == Decimal('182.50') and s.totals['SAÍDAS'] == Decimal('31.00')
    assert len(avisos) == 1 and '2 estabelecimento' in avisos[0] and '0006-33' in avisos[0]
    assert somar_fiscais([m]) == (m, [])


def test_recusa_empresa_diferente_periodo_diferente_e_repetido():
    m = _doc('32.934.172/0001-29', [('1', '100.00')], [], nome='a.pdf')
    with pytest.raises(ValidationError, match='empresas diferentes'):
        somar_fiscais([m, _doc('11.222.333/0001-81', [('1', '1.00')], [], nome='b.pdf')])
    with pytest.raises(ValidationError, match='períodos diferentes'):
        somar_fiscais([m, _doc('32.934.172/0006-33', [('1', '1.00')], [], fim='2026-08', nome='c.pdf')])
    with pytest.raises(ValidationError, match='duas vezes'):
        somar_fiscais([m, _doc('32.934.172/0006-33', [('1', '1.00')], [], nome='d.pdf', h=m.hash)])
    with pytest.raises(ValidationError, match='mesmo estabelecimento'):
        somar_fiscais([m, _doc('32.934.172/0001-29', [('1', '1.00')], [], nome='e.pdf')])


def test_soma_conferida_contra_os_totais_impressos():
    m = _doc('32.934.172/0001-29', [('1', '100.00')], [], nome='a.pdf')
    ruim = _doc('32.934.172/0006-33', [('1', '10.00')], [], nome='b.pdf')
    ruim = ParsedPDF(**{**ruim.__dict__, 'totals': {'ENTRADAS': Decimal('99.00'), 'SAÍDAS': Decimal(0)}})
    with pytest.raises(ValidationError, match='não bate com a soma dos totais'):
        somar_fiscais([m, ruim])
