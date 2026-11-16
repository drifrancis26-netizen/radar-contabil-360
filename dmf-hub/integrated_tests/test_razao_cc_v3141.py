"""v3.0.141 — Razão da Domínio com quebra por centro de custo e relatório "Centros de Custos". PDFs sintéticos, dados fictícios.
- o leitor separa os blocos por centro (a mesma conta aparece em vários centros) e junta por conta para o Razão da conta;
- o cadastro dá o código de cada nome; o Razão vira lançamentos com CC das contas de resultado (como o lote 11758);
- o Razão cobre o período inteiro e substitui o lote dos mesmos dias."""
import io
import json
import sqlite3
from decimal import Decimal as D

import pytest

import dre_cc_v3114 as DCC
import razao_dominio as R


def _canvas():
    pytest.importorskip('reportlab')
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(595, 842)); c.setFont('Helvetica', 7)
    return buf, c, (lambda x, y, s, d=False: (c.drawRightString if d else c.drawString)(x, 842 - y, s))


def _razao_cc():
    buf, c, t = _canvas()
    t(0, 20, 'Empresa:'); t(70, 20, 'EMPRESA TESTE LTDA')
    t(0, 30, 'C.N.P.J.:'); t(70, 30, '11.222.333/0001-81')
    t(0, 40, 'Período:'); t(70, 40, '01/09/2026 - 30/09/2026'); t(0, 50, 'CONSOLIDADO'); t(260, 60, 'RAZÃO')
    for x, s in ((10, 'Data'), (90, 'Histórico'), (287, 'Cta.C.Part.'), (389, 'Débito'), (447, 'Crédito'), (500, 'Saldo'), (540, 'Saldo-Exercício')):
        t(x, 70, s)
    y = [80]

    def ln(*partes):
        for p in partes: t(*((p[0], y[0]) + tuple(p[1:])))
        y[0] += 11

    def conta(cod, cls, nome, ant='0,00'):
        ln((0, 'Conta:'), (53, cod), (69, '-'), (76, cls), (210, nome)); ln((81, 'SALDO ANTERIOR'), (590, ant, True))

    def lanc(data, hist, deb, cre, saldo, exerc):
        ln((0, data), (81, hist), *([(415, deb, True)] if deb else []), *([(476, cre, True)] if cre else []), (530, saldo, True), (590, exerc, True))
    ln((0, 'Centro de Custos:'), (70, 'Sem Centro de Custo'))
    conta('10', '1.1.1.02.01.001', 'BANCO TESTE', '5 000,00D')
    lanc('03/09/2026', 'PAGAMENTO OBRA', '', '1 000,00', '1 000,00C', '4 000,00D')
    conta('1131', '4.2.1.01.11.021', 'SERVICOS DE ARQUITETURA')
    lanc('05/09/2026', 'PROJETO', '200,00', '', '200,00D', '200,00D')
    ln((0, 'Centro de Custos:'), (70, 'OBRAS'))
    conta('1099', '4.2.1.01.02.005', 'DESPESAS COM OBRA')
    lanc('03/09/2026', 'NFS-e 1 CONSTRUTORA', '1 000,00', '', '1 000,00D', '1 000,00D')
    ln((0, 'Centro de Custos:'), (70, 'FARMÁCIA GERAL'))
    conta('1099', '4.2.1.01.02.005', 'DESPESAS COM OBRA')
    lanc('10/09/2026', 'NF 2 REFORMA FARMACIA', '500,00', '', '500,00D', '500,00D')
    conta('40', '4.1.1.01.01.001', 'MEDICAMENTOS')
    lanc('11/09/2026', 'NF 3 MEDICAMENTOS', '300,00', '', '300,00D', '300,00D')
    c.showPage(); c.save()
    return buf.getvalue()


def _cadastro(total=3):
    buf, c, t = _canvas()
    t(0, 20, 'EMPRESA TESTE LTDA'); t(233, 50, 'CENTROS DE CUSTOS')
    t(16, 70, 'Código'); t(52, 70, 'Descrição'); t(296, 70, 'Código'); t(330, 70, 'Departamento')
    for i, (cod, nome, dc, dn) in enumerate((('11', 'FARMACIA GERAL', '7', 'APOIO/ASSISTENCIAL'), ('12', 'FARMÁCIA', '7', 'APOIO/ASSISTENCIAL'),
                                             ('70', 'OBRAS', '4', 'APOIO/OPERACIONAIS'))):
        t(44, 82 + 11 * i, cod, True); t(52, 82 + 11 * i, nome); t(324, 82 + 11 * i, dc, True); t(330, 82 + 11 * i, dn)
    t(300, 130, f'Total de centros de custos listados: {total}')
    c.showPage(); c.save()
    return buf.getvalue()


def test_blocos_por_centro_e_juntar_por_conta():
    r = R.ler(_razao_cc())
    assert r['conferido'], r['avisos']
    assert r['metadata']['por_centro'] is True
    assert [(c['codigo'], c['centro']) for c in r['contas']] == [('10', 'Sem Centro de Custo'), ('1131', 'Sem Centro de Custo'), ('1099', 'OBRAS'),
                                                                 ('1099', 'FARMÁCIA GERAL'), ('40', 'FARMÁCIA GERAL')]
    j = R.juntar_por_conta(r['contas'])
    obra = next(c for c in j if c['codigo'] == '1099')
    assert len(j) == 4 and obra['total_debito'] == D('1500.00') and [e['centro'] for e in obra['lancamentos']] == ['OBRAS', 'FARMÁCIA GERAL']
    assert next(c for c in j if c['codigo'] == '10')['saldo_final'] == D('4000.00')


def test_razao_sem_quebra_continua_igual():
    from test_razao_consolidado_v199 import _pdf
    r = R.ler(_pdf())
    assert r['metadata']['por_centro'] is False and r['contas'][0]['centro'] is None


def test_cadastro_le_codigo_e_confere_total():
    cad = DCC.ler_cadastro(_cadastro())
    assert [(c['code'], c['nome'], c['depto']) for c in cad] == [('11', 'FARMACIA GERAL', 'APOIO/ASSISTENCIAL'), ('12', 'FARMÁCIA', 'APOIO/ASSISTENCIAL'),
                                                                ('70', 'OBRAS', 'APOIO/OPERACIONAIS')]
    with pytest.raises(ValueError, match='diz 4 centros'):
        DCC.ler_cadastro(_cadastro(total=4))
    with pytest.raises(ValueError, match='não é o relatório'):
        DCC.ler_cadastro(_razao_cc())


def _db():
    return sqlite3.connect(':memory:')


def test_razao_vira_lancamentos_com_cc_so_de_resultado():
    db, lido = _db(), R.ler(_razao_cc())
    with pytest.raises(ValueError, match='sem código no cadastro: FARMÁCIA GERAL, OBRAS'):
        DCC.gravar_razao(db, 'c1', lido, 'razao.pdf', 'a' * 64)
    DCC.gravar_cadastro(db, 'c1', DCC.ler_cadastro(_cadastro()))
    r = DCC.gravar_razao(db, 'c1', lido, 'razao.pdf', 'a' * 64)
    assert r == {'inicio': '2026-09-01', 'fim': '2026-09-30', 'linhas': 4, 'centros': 2, 'resultado_sem_cc': 1}
    ls = sorted(DCC._linhas_periodo(db, 'c1', '2026-09-01', '2026-09-30'))
    assert [(l[0], l[1], l[2], l[3], l[4]) for l in ls] == [('2026-09-03', '1099', 'D', '1000.00', '70'), ('2026-09-05', '1131', 'D', '200.00', ''),
                                                            ('2026-09-10', '1099', 'D', '500.00', '11'), ('2026-09-11', '40', 'D', '300.00', '11')]
    assert DCC.centros_nomes(db, 'c1')['70'] == 'OBRAS'


def test_razao_cobre_o_periodo_e_substitui_o_lote_dos_mesmos_dias():
    db = _db(); DCC._schema(db)
    lote = [['2026-09-20', '1099', 'D', '999.00', '70', 'LOTE ANTIGO'], ['2026-10-02', '1099', 'D', '50.00', '70', 'LOTE DE OUTUBRO']]
    db.execute('INSERT INTO dre_cc_arquivos_v3114 VALUES (?,?,?,?,?,?,?,?)', ('c1', 'b' * 64, 'lote.txt', '2026-09-20', '2026-10-02', json.dumps(lote), '2026-11-01T00:00:00', ''))
    DCC.gravar_cadastro(db, 'c1', DCC.ler_cadastro(_cadastro()))
    DCC.gravar_razao(db, 'c1', R.ler(_razao_cc()), 'razao.pdf', 'a' * 64)
    hist = {l[5] for l in DCC._linhas_periodo(db, 'c1', '2026-09-01', '2026-10-31')}
    assert 'LOTE ANTIGO' not in hist and 'LOTE DE OUTUBRO' in hist     # 20/09 é do Razão (sem lançamento); outubro fica com o lote
