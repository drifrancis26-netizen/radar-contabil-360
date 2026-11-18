"""v3.0.160: Portal do gestor — filtro por centro de custo, composição dos saldos e lançamentos ao clicar (opt-in)."""
import json, mimetypes, os
from urllib.parse import urlparse, parse_qs
import pytest
import portal_v3148 as PT
from test_portal_v3148 import CONTAS, base as base148

CONTAS2 = dict(CONTAS, **{'700': {'c': '1.2.3.01', 'n': 'Equipamentos hospitalares', 'a': 1}, '701': {'c': '1.2.3.02', 'n': '(-) Depreciação acumulada', 'a': 1},
                          '12': {'c': '1.2', 'n': 'ATIVO NÃO CIRCULANTE', 'a': 0}, '123': {'c': '1.2.3', 'n': 'IMOBILIZADO', 'a': 0},
                          '1': {'c': '1', 'n': 'ATIVO', 'a': 0}, '11': {'c': '1.1', 'n': 'ATIVO CIRCULANTE', 'a': 0}})


def base():
    b = base148(); b['contas'] = CONTAS2
    for i, m in enumerate(b['meses']):
        b['balancetes'][m]['linhas'] += [['700', 1000000 + i * 50000, 50000, 0, 1050000 + i * 50000], ['701', -10000 * i, 0, 10000, -10000 * (i + 1)]]
    b['razao']['lanc'] = [['2026-07-05', '700', 0, 50000, 'NF 101 MONITOR MULTIPARAMETRICO', '600'], ['2026-08-05', '700', 0, 50000, 'NF 202 CAMA HOSPITALAR', '600'],
                          ['2026-09-05', '700', 0, 50000, 'NF 303 DESFIBRILADOR', '600'], ['2026-09-30', '701', 1, 10000, 'DEPRECIACAO SET', '']]
    return b


def test_lancamentos_fica_fora_do_padrao_e_e_valido():
    assert 'lancamentos' not in PT.SECOES_PADRAO and 'lancamentos' in PT.SECOES_VALIDAS


def test_lancamentos_so_de_meses_publicados():
    r = PT.lancamentos_do_cliente(base(), ['2026-08', '2026-09'], '700', '2026-09', acumulado=True)
    assert [l[3] for l in r['lanc']] == ['NF 202 CAMA HOSPITALAR', 'NF 303 DESFIBRILADOR']   # julho não publicado não aparece
    assert r['saldo_anterior'] == 1050000 and r['saldo_final'] == 1150000 and r['debitos'] == 100000
    assert r['lanc'][0][4] == 'Fornecedores'   # contrapartida pelo nome da conta, sem código interno
    r1 = PT.lancamentos_do_cliente(base(), ['2026-08', '2026-09'], '700', '2026-09')
    assert r1['meses'] == ['2026-09'] and len(r1['lanc']) == 1
    with pytest.raises(ValueError):
        PT.lancamentos_do_cliente(base(), ['2026-08'], '700', '2026-09')   # mês não publicado
    with pytest.raises(ValueError):
        PT.lancamentos_do_cliente(base(), ['2026-09'], '12', '2026-09')    # conta sintética


def test_lancamentos_por_centro_de_custo():
    r = PT.lancamentos_do_cliente(base(), ['2026-08', '2026-09'], '510', '2026-09', cc='10')
    assert r['origem'] == 'Razão por centro de custo' and r['lanc'] == [['2026-09-10', 'D', 200000, 'Medicamentos', '']]
    with pytest.raises(ValueError):
        PT.lancamentos_do_cliente(base(), ['2026-09'], '700', '2026-09', cc='10')   # patrimonial não tem centro


@pytest.mark.skipif(os.getenv('SALDOVERA_UI_TESTS') != '1', reason='Teste de navegador dedicado')
def test_portal_filtro_cc_composicao_e_lancamentos():
    from playwright.sync_api import sync_playwright
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    b0 = base(); pub = ['2026-08', '2026-09']
    payload = PT.dados_do_cliente(b0, pub, {}, PT.SECOES_PADRAO + ['lancamentos'], 'HOSPITAL EXEMPLO')
    with sync_playwright() as p:
        b = p.chromium.launch(); page = b.new_page(viewport={'width': 1360, 'height': 900}); erros = []
        page.on('pageerror', lambda e: erros.append(str(e)))
        def rota(req):
            u = urlparse(req.request.url); path = u.path
            if path == '/portal': return req.fulfill(status=200, body=(root / 'portal.html').read_text(), content_type='text/html')
            if path == '/api/portal/sessao': return req.fulfill(status=200, body='{"csrf":"x","nome":"G","papel":"cliente"}', content_type='application/json')
            if path == '/api/portal/empresas': return req.fulfill(status=200, body='{"empresas":[{"id":"company_1","nome":"HOSPITAL EXEMPLO","meses":2}]}', content_type='application/json')
            if path == '/api/portal/dados': return req.fulfill(status=200, body=json.dumps(payload), content_type='application/json')
            if path == '/api/portal/lancamentos':
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                r = PT.lancamentos_do_cliente(b0, pub, q['conta'], q['mes'], q.get('acumulado') == '1', q.get('cc', ''))
                return req.fulfill(status=200, body=json.dumps(r), content_type='application/json')
            f = (root / path.lstrip('/')).resolve()
            req.fulfill(status=200 if f.is_file() else 404, body=f.read_bytes() if f.is_file() else b'', content_type=mimetypes.guess_type(str(f))[0] or 'text/plain')
        page.route('http://saldovera.test/**', rota); page.goto('http://saldovera.test/portal'); page.wait_for_selector('.pt-kpi')
        # filtro por centro de custo: KPI de custos passa a ser o do centro
        assert page.is_visible('#ptCC')
        page.select_option('#ptCC', '10'); page.wait_for_selector('.pt-filtro')
        assert 'UTI' in page.inner_text('.pt-filtro') and 'R$ 2 mil' in page.inner_text('.pt-kpis')
        page.click('[data-aba="resultado"]'); page.click('tr[data-p="4.1"]'); page.click('tr[data-p="4.1.1"]')
        page.click('[data-lc="510"]'); page.wait_for_selector('.pt-dlg .pt-t')
        assert 'Medicamentos' in page.inner_text('.pt-dlg') and 'Razão por centro de custo' in page.inner_text('.pt-dlg')
        page.click('.pt-dlg [data-fecha]')
        page.click('[data-semcc]'); assert not page.is_visible('.pt-filtro')
        # composição do imobilizado até a conta, e lançamentos acumulados
        page.click('[data-aba="posicao"]')
        page.click('tr[data-pp="1.2.3"]')
        t = page.inner_text('#ptMain'); assert 'IMOBILIZADO' in t and 'Equipamentos hospitalares' in t and 'Depreciação' in t
        page.click('[data-lc="700"]'); page.wait_for_selector('.pt-dlg .pt-t')
        d = page.inner_text('.pt-dlg'); assert 'DESFIBRILADOR' in d and 'CAMA HOSPITALAR' in d and 'MONITOR' not in d
        page.fill('#ptLcQ', 'cama'); assert 'DESFIBRILADOR' not in page.inner_text('.pt-dlg tbody')
        page.click('[data-lcm="0"]'); page.wait_for_function("!document.querySelector('.pt-dlg').innerText.includes('CAMA')")
        page.wait_for_selector('.pt-dlg .pt-t')
        if os.getenv('SALDOVERA_UI_SHOT'): page.screenshot(path='/tmp/portal_lanc.png')
        assert not erros, erros
        b.close()
