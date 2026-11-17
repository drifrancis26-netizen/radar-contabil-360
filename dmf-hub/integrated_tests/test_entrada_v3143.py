"""v3.0.143 — pasta de entrada: reconhece o relatório pelo título, acha a empresa pelo CNPJ, espera o arquivo parar de
crescer, importa o cadastro antes do Razão e move para importados/recusados. PDFs sintéticos, dados fictícios."""
import contextlib
import sqlite3

import pytest

import entrada_v3143 as E
import hub_api
from test_razao_cc_v3141 import _razao_cc


def test_tipo_pelo_titulo():
    assert E.tipo_do_relatorio('Empresa: X\nC.N.P.J.: 1\nCONSOLIDADO\nRAZÃO\nData Histórico Saldo') == 'razao'
    assert E.tipo_do_relatorio('X\nCENTROS DE CUSTOS\nCódigo Descrição Código Departamento') == 'cadastro'
    assert E.tipo_do_relatorio('BALANCETE  EMPRESA EXEMPLO LTDA  CNPJ: 96.701.123/0001-29') == 'balancete'
    assert E.tipo_do_relatorio('Razão social: EMPRESA\nNOTA FISCAL\nSaldo') == ''
    assert E.cnpj_do_texto('C.N.P.J.: 56.228.293/0001-13 Emissão: 16/11/2026') == '56228293000113'


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    pytest.importorskip('reportlab')
    d = sqlite3.connect(':memory:', check_same_thread=False)
    d.execute('CREATE TABLE companies (company_id TEXT, cnpj TEXT, name TEXT, created_at TEXT)')
    d.execute("INSERT INTO companies VALUES ('c1','11.222.333/0001-81','EMPRESA TESTE LTDA','')")

    @contextlib.contextmanager
    def fake():
        yield d
    monkeypatch.setattr(hub_api, '_db', fake)
    monkeypatch.setenv('DMF_PASTA_ENTRADA', str(tmp_path))
    vistos = []
    monkeypatch.setitem(E.IMPORTADORES, 'razao', lambda cid, raw, nome: vistos.append(('razao', cid)) or 'Razão: ok')
    return tmp_path, d, vistos


def _cad_com_cnpj():
    import io
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(595, 842)); c.setFont('Helvetica', 7)
    t = lambda x, y, s, r=False: (c.drawRightString if r else c.drawString)(x, 842 - y, s)
    t(0, 20, 'EMPRESA TESTE LTDA'); t(0, 30, 'C.N.P.J.: 11.222.333/0001-81'); t(233, 50, 'CENTROS DE CUSTOS')
    t(16, 70, 'Código'); t(52, 70, 'Descrição'); t(296, 70, 'Código'); t(330, 70, 'Departamento')
    t(44, 82, '70', True); t(52, 82, 'OBRAS'); t(324, 82, '4', True); t(330, 82, 'APOIO/OPERACIONAIS')
    t(300, 100, 'Total de centros de custos listados: 1')
    c.showPage(); c.save()
    return buf.getvalue()


def test_espera_parar_de_crescer_e_importa_cadastro_antes_do_razao(ambiente):
    pasta, db, vistos = ambiente
    (pasta / 'b_razao.pdf').write_bytes(_razao_cc())
    (pasta / 'a_centros.pdf').write_bytes(_cad_com_cnpj())
    tam = {}
    assert E.varrer(tam) == []                                   # 1ª olhada: ainda pode estar sendo gravado
    ev = E.varrer(tam)
    assert [(e['tipo'], e['ok']) for e in ev] == [('cadastro', True), ('razao', True)]
    assert vistos == [('razao', 'c1')]
    assert db.execute("SELECT nome FROM notas_setores_v359 WHERE company_id='c1' AND code='70'").fetchone() == ('OBRAS',)
    importados = list((pasta / 'importados').rglob('*.pdf'))
    assert len(importados) == 2 and not list(pasta.glob('*.pdf'))
    assert 'cadastro de centros de custos: 1 centros' in (pasta / 'registro.txt').read_text(encoding='utf-8')


def test_recusa_empresa_desconhecida_e_relatorio_estranho(ambiente):
    pasta, db, _ = ambiente
    db.execute("UPDATE companies SET cnpj='99999999000199'")
    (pasta / 'razao.pdf').write_bytes(_razao_cc())
    import io
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.drawString(50, 800, 'NOTA DE DEBITO 123'); c.drawString(50, 780, 'C.N.P.J.: 11.222.333/0001-81'); c.save()
    (pasta / 'outro.pdf').write_bytes(buf.getvalue())
    tam = {}; E.varrer(tam); ev = E.varrer(tam)
    assert sorted((e['arquivo'], e['ok']) for e in ev) == [('outro.pdf', False), ('razao.pdf', False)]
    motivos = {p.name: p.read_text(encoding='utf-8') for p in (pasta / 'recusados').glob('*.motivo.txt')}
    assert any('nenhuma empresa cadastrada no Saldovera com o CNPJ 11222333000181' in m for m in motivos.values())
    assert any('Relatório não reconhecido' in m for m in motivos.values())


def test_comparativo_de_movimento_entra_pela_pasta_v3157(ambiente, monkeypatch):
    """v3.0.157: o Comparativo de Movimento também entra pela pasta, pela mesma gravação da tela."""
    assert E.tipo_do_relatorio('EMPRESA X\nC.N.P.J.: 1\nCOMPARATIVO DE MOVIMENTO\nCódigo Classificação') == 'comparativo'
    pasta, db, vistos = ambiente
    import io
    import hub_v08
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.drawString(50, 800, 'EMPRESA TESTE LTDA')
    c.drawString(50, 790, 'C.N.P.J.: 11.222.333/0001-81'); c.drawString(200, 770, 'COMPARATIVO DE MOVIMENTO'); c.save()
    chamadas = []
    monkeypatch.setattr(hub_v08, 'gravar_comparativo', lambda cid, raw, nome: chamadas.append((cid, nome)) or
                        {'start': '2026-08', 'end': '2026-10', 'account_count': 3})
    (pasta / 'cmp.pdf').write_bytes(buf.getvalue()); (pasta / 'raz.pdf').write_bytes(_razao_cc())
    tam = {}; E.varrer(tam); ev = E.varrer(tam)
    assert [(e['tipo'], e['ok']) for e in ev] == [('razao', True), ('comparativo', True)]
    assert chamadas == [('c1', 'cmp.pdf')]
    assert 'Comparativo de Movimento 2026-08 a 2026-10: 3 contas' in ev[1]['mensagem']
