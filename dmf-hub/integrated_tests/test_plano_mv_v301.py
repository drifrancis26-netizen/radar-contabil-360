"""v3.0.1: Plano de Contas do MV (SOULMV). PDF fictício gerado no próprio teste, no layout do relatório
"Plano de Contas em ordem de código contábil" (nenhum dado de cliente no repositório)."""
import io

import pytest
from fastapi.testclient import TestClient

from hub_setup import parse_plan

CONTAS = [
    ('1', '1', 'S', 'ATIVO'), ('1.1', '2', 'S', 'CIRCULANTE'), ('1.1.1', '3', 'S', 'DISPONIVEL'),
    ('1.1.1.01', '4', 'S', 'CAIXA E BANCOS'), ('1.1.1.01.01', '5', 'S', 'BANCOS CONTA MOVIMENTO'),
    ('1.1.1.01.01.001', '620', 'A', 'BANCO EXEMPLO S.A.'), ('1.1.1.01.01.002', '691', 'A', 'CONTA TRANSITORIA'),
    ('2', '100', 'S', 'PASSIVO'), ('2.1', '101', 'S', 'CIRCULANTE'), ('2.1.1', '102', 'S', 'FORNECEDORES'),
    ('2.1.1.01', '103', 'S', 'FORNECEDORES NACIONAIS'), ('2.1.1.01.01', '104', 'S', 'FORNECEDORES'),
    ('2.1.1.01.01.001', '105', 'A', 'FORNECEDORES DIVERSOS'),
    ('4', '400', 'S', 'DESPESAS'), ('4.7', '651', 'S', 'IMPOSTOS SOBRE FATURAMENTO'), ('4.7.1', '786', 'S', 'IMPOSTOS'),
    ('4.7.1.01', '788', 'S', 'IMPOSTOS SOBRE FATURAMENTO'),
    ('4.7.1.01.01', '790', 'A', 'IMPOSTOS SOBRE FATURAMENTO'),          # analítica no MV, mas com filhas
    ('4.7.1.01.01.001', '791', 'A', 'ISS SOBRE FATURAMENTO'), ('4.7.1.01.01.002', '792', 'A', 'PIS SOBRE FATURAMENTO'),
]


def pdf_mv(contas=CONTAS, extra=None):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4)
    por_pagina = 12
    for ini in range(0, len(contas), por_pagina):
        y = 800
        for txt in ('CLINICA EXEMPLO LTDA Página: %d' % (ini // por_pagina + 1), 'SOULMV - Sistema de Contabilidade Emitido por: TESTE',
                    'PLANO DE CONTAS EM ORDEM DE CÓDIGO CONTÁBIL Em: 26/10/2026 10:05', 'PLANO: PL_001, CONTA: TODAS, ORDEM DO RELATÓRIO: CÓDIGO'):
            c.drawString(40, y, txt); y -= 16
        for x, t in ((40, 'Código Contábil'), (160, 'Grau'), (200, 'Código Reduzido'), (290, 'Tipo de Conta'), (370, 'Descrição da Conta')):
            c.drawString(x, y, t)
        y -= 18
        for cl, cod, tipo, desc in contas[ini:ini + por_pagina]:
            c.drawString(40, y, cl); c.drawString(160, y, str(len(cl.split('.'))))
            c.drawRightString(278, y, cod); c.drawString(280, y, 'Sintética' if tipo == 'S' else 'Analítica'); c.drawString(370, y, desc)
            y -= 16
        if extra and ini == 0:
            c.drawString(40, y, extra)
        c.drawString(40, 40, 'CLINICA EXEMPLO - RODAPÉ DO RELATÓRIO.')
        c.showPage()
    c.save()
    return buf.getvalue()


def test_le_o_plano_do_mv_pelo_codigo_reduzido():
    r = parse_plan(pdf_mv(), 'R_PLACON.pdf')
    m = r['metadata']
    assert m['scope'] == 'PLANO DE CONTAS · PDF MV' and m['count'] == len(CONTAS)
    contas = {x['code']: x for x in r['rows']}
    assert contas['620'] == {'code': '620', 'class_code': '1.1.1.01.01.001', 'description': 'BANCO EXEMPLO S.A.', 'analytical': True}
    assert contas['5']['analytical'] is False
    # analítica no MV com subcontas: vira sintética e aparece no aviso
    assert contas['790']['analytical'] is False and contas['791']['analytical'] is True
    assert m['tipo_corrigido'] == ['790'] and '790 4.7.1.01.01' in m['warning']
    assert m['analytics'] == 5           # 620, 691, 105, 791, 792


def test_linha_nao_lida_bloqueia_a_importacao():
    with pytest.raises(ValueError, match='linhas que não foram lidas'):
        parse_plan(pdf_mv(extra='1.1.9.99 4 XX CONTA COM LINHA QUEBRADA'), 'R_PLACON.pdf')


def test_grau_que_nao_confere_bloqueia():
    # linha montada à mão com grau 5 para uma classificação de 6 níveis
    with pytest.raises(ValueError, match='grau 5 não confere'):
        parse_plan(pdf_mv(CONTAS[:6], extra='1.1.1.01.01.003 5 777Analítica OUTRA CONTA'), 'R_PLACON.pdf')


def test_codigo_reduzido_repetido_bloqueia():
    rep = CONTAS + [('2.1.1.01.01.002', '620', 'A', 'OUTRA CONTA')]
    with pytest.raises(ValueError, match='Código reduzido repetido no plano do MV'):
        parse_plan(pdf_mv(rep), 'R_PLACON.pdf')


def test_excel_exportado_do_mv_tambem_e_aceito():
    csv = 'Código Contábil;Grau;Código Reduzido;Tipo de Conta;Descrição da Conta\n' + '\n'.join(
        f"{cl};{len(cl.split('.'))};{cod};{'Sintética' if t == 'S' else 'Analítica'};{d}" for cl, cod, t, d in CONTAS[:13]) + '\n'
    r = parse_plan(csv.encode('utf-8'), 'plano_mv.csv')
    contas = {x['code']: x for x in r['rows']}
    assert contas['620']['class_code'] == '1.1.1.01.01.001' and contas['620']['analytical'] is True
    assert contas['104']['analytical'] is False


def test_salva_pelo_mesmo_fluxo_da_tela(tmp_path, monkeypatch):
    import hub_api, hub_setup
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'd'); monkeypatch.setattr(hub_api, 'DB', tmp_path / 'd' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    from server import app
    c = TestClient(app, base_url='http://127.0.0.1:8501')
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    assert c.post('/api/v3/company', json={'company_id': 'clinica', 'cnpj': '96701123000129', 'name': 'CLINICA EXEMPLO LTDA'}, headers=h).status_code == 200
    raw = pdf_mv()
    p = c.post('/api/v3/company/clinica/plan/inspect', files={'file': ('R_PLACON.pdf', raw)}, headers=h)
    assert p.status_code == 200, p.text
    assert p.json()['metadata']['scope'] == 'PLANO DE CONTAS · PDF MV'
    s = c.post('/api/v3/company/clinica/plan/save', files={'file': ('R_PLACON.pdf', raw)}, data={'confirm_all': 'true'}, headers=h)
    assert s.status_code == 200 and s.json()['count'] == len(CONTAS), s.text
    busca = c.get('/api/v3/company/clinica/plan/search?q=BANCO EXEMPLO').json()
    assert busca['accounts'][0]['code'] == '620'
