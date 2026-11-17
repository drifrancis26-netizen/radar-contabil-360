"""v3.0.148: Portal do cliente — redução dos dados, portão deny-by-default e renderização."""
import json, mimetypes, os
from types import SimpleNamespace
from urllib.parse import urlparse
import pytest
import portal_v3148 as PT

CONTAS = {'408': {'c': '3.1.1', 'n': 'Receita de serviços', 'a': 1}, '510': {'c': '4.1.1.01', 'n': 'Medicamentos', 'a': 1},
          '511': {'c': '4.2.1.01', 'n': 'Pessoal', 'a': 1}, '520': {'c': '4.2.2.01', 'n': 'Energia', 'a': 1}, '550': {'c': '1.1.1.01', 'n': 'Banco', 'a': 1},
          '600': {'c': '2.1.1.01', 'n': 'Fornecedores', 'a': 1}, '3': {'c': '3', 'n': 'RECEITAS', 'a': 0}, '4': {'c': '4', 'n': 'CUSTOS E DESPESAS', 'a': 0},
          '41': {'c': '4.1', 'n': 'CUSTOS', 'a': 0}, '42': {'c': '4.2', 'n': 'DESPESAS', 'a': 0}}


def base():
    bal, cc = {}, []
    for i, m in enumerate(['2026-07', '2026-08', '2026-09']):
        bal[m] = {'id': m, 'nome': 'arquivo-interno.pdf', 'linhas': [['408', 0, 0, 1000000 + i * 100000, -(1000000 + i * 100000)], ['510', 0, 300000 + i * 20000, 0, 300000],
                  ['511', 0, 250000, 0, 250000], ['520', 0, 80000, 0, 80000], ['550', 0, 900000 + i, 0, 900000 + i], ['600', 0, 0, 200000, -200000]]}
        cc += [[m + '-10', '510', 0, 200000, 'Medicamentos', '10'], [m + '-11', '511', 0, 250000, 'Folha', '20']]   # 510 fica 100000+ de resíduo
    return {'contas': CONTAS, 'meses': list(bal), 'balancetes': bal, 'razao': {'lanc': [['2026-07-01', '510', 0, 1, 'HISTORICO SECRETO', '']]},
            'conferencia': {'x': 1}, 'avisos': ['alerta'], 'cc': {'meses': ['2026-08', '2026-09'], 'lanc': cc, 'centros': [{'cc': '10', 'nome': 'UTI'}, {'cc': '20', 'nome': 'Administração'}]}}


def test_so_meses_publicados_e_sem_dados_internos():
    p = PT.dados_do_cliente(base(), ['2026-08', '2026-09', '2099-01'], {'2026-09': 'Reforma'}, PT.SECOES_PADRAO, 'HOSPITAL X')
    txt = json.dumps(p)
    assert p['meses'] == ['2026-08', '2026-09'] and 'mov' in p and '2026-07' not in p['mov'] and '2026-07' not in txt
    for proibido in ('HISTORICO SECRETO', 'arquivo-interno', 'conferencia', 'avisos', 'razao', 'alerta'):
        assert proibido not in txt
    assert p['mensagens'] == {'2026-09': 'Reforma'}


def test_centros_fecham_com_o_resultado_e_residuo_vira_nao_alocado():
    p = PT.dados_do_cliente(base(), ['2026-08'], {}, PT.SECOES_PADRAO, 'H')
    d = p['cc']['dados']['2026-08']
    assert sum(sum(v.values()) for v in d.values()) == 320000 + 250000 + 80000   # = gasto do balancete em ago/26
    assert d['sem']['510'] == 120000 and d['sem']['520'] == 80000 and p['cc']['nomes']['sem'] == 'Não alocado'
    assert p['cc']['nomes']['10'] == 'UTI'


def test_sem_publicacao_nada_vai():
    assert PT.dados_do_cliente(base(), [], {}, PT.SECOES_PADRAO, 'H')['vazio'] is True


def _req(path):
    return SimpleNamespace(url=SimpleNamespace(path=path))


@pytest.mark.parametrize('path', ['/', '/api/bootstrap', '/api/v22/company/x/controladoria/dominio', '/api/v21/usuarios', '/api/v21/portal/x', '/api/v21/portal/x/meses',
                                  '/controladoria', '/usuarios', '/razao', '/api/v13/company/x/dre-cc', '/auditor', '/api/v1/companies'])
def test_cliente_barrado_fora_do_portal(path):
    r = PT.barra_cliente(_req(path), {'papel': 'cliente'})
    assert r is not None and r.status_code in (303, 403)
    if path.startswith('/api/'):
        assert r.status_code == 403


@pytest.mark.parametrize('path', ['/portal', '/api/portal/dados', '/api/portal/empresas', '/api/portal/sessao', '/api/auth/eu', '/api/auth/sair', '/assets/portal.js', '/entrar'])
def test_cliente_alcanca_o_portal(path):
    assert PT.barra_cliente(_req(path), {'papel': 'cliente'}) is None


def test_outros_papeis_seguem_o_fluxo_normal():
    assert PT.barra_cliente(_req('/controladoria'), {'papel': 'membro'}) is None
    assert PT.barra_cliente(_req('/api/v21/usuarios'), {'papel': 'admin'}) is None
    assert PT.barra_cliente(_req('/x'), None) is None


@pytest.mark.skipif(os.getenv('SALDOVERA_UI_TESTS') != '1', reason='Teste de navegador dedicado')
def test_portal_renderiza():
    from playwright.sync_api import sync_playwright
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    payload = PT.dados_do_cliente(base(), ['2026-07', '2026-08', '2026-09'], {'2026-09': 'Resultado do mês puxado pela reforma.'}, PT.SECOES_PADRAO, 'HOSPITAL EXEMPLO')
    with sync_playwright() as p:
        b = p.chromium.launch(); page = b.new_page(viewport={'width': 1360, 'height': 900}); erros = []
        page.on('pageerror', lambda e: erros.append(str(e)))
        def rota(req):
            u = urlparse(req.request.url); path = u.path
            if path == '/portal': return req.fulfill(status=200, body=(root / 'portal.html').read_text(), content_type='text/html')
            if path == '/api/portal/sessao': return req.fulfill(status=200, body='{"csrf":"x","nome":"G","papel":"cliente"}', content_type='application/json')
            if path == '/api/portal/empresas': return req.fulfill(status=200, body='{"empresas":[{"id":"company_1","nome":"HOSPITAL EXEMPLO","meses":3}]}', content_type='application/json')
            if path == '/api/portal/dados': return req.fulfill(status=200, body=json.dumps(payload), content_type='application/json')
            f = (root / path.lstrip('/')).resolve()
            req.fulfill(status=200 if f.is_file() else 404, body=f.read_bytes() if f.is_file() else b'', content_type=mimetypes.guess_type(str(f))[0] or 'text/plain')
        page.route('http://saldovera.test/**', rota); page.goto('http://saldovera.test/portal'); page.wait_for_selector('.pt-kpi')
        assert 'reforma' in page.inner_text('#ptMain')
        if os.getenv('SALDOVERA_UI_SHOT'): page.screenshot(path='/tmp/portal_geral.png', full_page=True)
        for aba in ('resultado', 'centros', 'evolucao', 'posicao'):
            page.click(f'[data-aba="{aba}"]')
            if aba == 'centros': page.click('[data-centro="10"]')
            if os.getenv('SALDOVERA_UI_SHOT') and aba in ('resultado', 'centros'): page.screenshot(path=f'/tmp/portal_{aba}.png', full_page=True)
            t = page.inner_text('#ptMain'); assert 'NaN' not in t and 'undefined' not in t and 'Infinity' not in t
        # v3.0.152: Book de Resultados a partir do portal (só meses publicados)
        assert page.is_visible('#ptBook')
        with page.expect_popup() as pop:
            page.click('#ptBook')
        bk = pop.value; bk.wait_for_load_state()
        h = bk.content(); assert bk.locator('section.s').count() >= 6 and 'HOSPITAL EXEMPLO' in h and 'UTI' in h and 'NaN' not in h and 'undefined' not in h
        assert not erros, erros
        b.close()
