"""v3.0.150: base interna de normas — quebra por artigo, revogação, versões por vigência e busca tolerante."""
import sqlite3
import normas_v3150 as N

HTML_V1 = """<html><body><p>LEI COMPLEMENTAR DE EXEMPLO Nº 1</p><p>Institui o Imposto sobre Bens e Serviços (IBS) e a Contribuição Social sobre Bens e Serviços (CBS).</p>
<p>Art. 1º Ficam instituídos o Imposto sobre Bens e Serviços (IBS) e a Contribuição Social sobre Bens e Serviços (CBS).</p>
<p>Art. 2º O contribuinte poderá apropriar créditos do IBS e da CBS relativos às operações em que seja adquirente, observada a não cumulatividade.</p>
<p>Art. 3º Ficam reduzidas em sessenta por cento as alíquotas do IBS e da CBS incidentes sobre serviços de saúde.</p>
<p><strike>Art. 4º Regra antiga sobre documentos fiscais.</strike> (Revogado pela Lei Exemplo nº 2)</p>
<p>Art. 5º O documento fiscal eletrônico conterá o destaque do IBS e da CBS. <strike>Prazo de noventa dias.</strike> (Redação dada pela Lei Exemplo nº 2)</p></body></html>"""


def db():
    c = sqlite3.connect(':memory:'); N.schema(c); return c


def test_quebra_por_artigo_e_revogacao():
    t = N.quebrar(N.texto_do_arquivo('lei.html', HTML_V1.encode()))
    refs = [x[0] for x in t]
    assert refs[0] == 'Preâmbulo' and 'Art. 1º' in refs and 'Art. 5º' in refs
    sit = {x[0]: x[2] for x in t}
    assert sit['Art. 4º'] == 'revogado' and sit['Art. 5º'] == 'alterado' and sit['Art. 2º'] == 'vigente'
    assert 'Redação dada' in dict((x[0], x[3]) for x in t)['Art. 5º']


def test_busca_informal_com_erro_e_sinonimo():
    c = db(); N.importar(c, chave='lc-exemplo', titulo='Lei Complementar Exemplo', esfera='federal', texto=N.texto_do_arquivo('a.html', HTML_V1.encode()), vigencia_inicio='2026-01-01')
    r = N.buscar(c, 'essa nota da credito?', '2026-06-01')
    assert r['resultados'] and r['resultados'][0]['ref'] == 'Art. 2º'
    r = N.buscar(c, 'aliquta reduzida hospital', '2026-06-01')      # erro de digitação + sinônimo
    assert r['resultados'][0]['ref'] == 'Art. 3º' and r['correcoes'].get('aliquta', '').startswith('aliquota')
    assert r['resultados'][0]['doc']['chave'] == 'lc-exemplo'


def test_versoes_e_vigencia():
    c = db(); tx1 = N.texto_do_arquivo('a.html', HTML_V1.encode())
    N.importar(c, chave='lc-exemplo', titulo='LC Exemplo', esfera='federal', texto=tx1, vigencia_inicio='2026-01-01', vigencia_fim='2026-12-31')
    tx2 = tx1.replace('sessenta por cento', 'trinta por cento')
    v2 = N.importar(c, chave='lc-exemplo', titulo='LC Exemplo', esfera='federal', texto=tx2, vigencia_inicio='2027-01-01')
    assert v2['versao'] == 2
    assert 'sessenta' in N.buscar(c, 'saude', '2026-06-01')['resultados'][0]['trecho']
    assert 'trinta' in N.buscar(c, 'saude', '2027-06-01')['resultados'][0]['trecho']
    assert N.importar(c, chave='lc-exemplo', titulo='LC Exemplo', esfera='federal', texto=tx2)['repetido'] is True
    assert N.buscar(c, 'saude', '2025-01-01')['lacuna']


def test_sem_resultado_e_lacuna_e_nao_inventa():
    c = db(); N.importar(c, chave='x', titulo='X', esfera='federal', texto=N.texto_do_arquivo('a.html', HTML_V1.encode()))
    r = N.buscar(c, 'convencao coletiva vigilantes', '2026-06-01')
    assert r['resultados'] == [] and 'Não encontrei' in r['lacuna']


def test_rejeita_arquivo_sem_texto():
    import pytest
    with pytest.raises(ValueError):
        N.importar(db(), chave='x', titulo='X', esfera='federal', texto='nada')


def test_tela_normas():
    import json, mimetypes, os
    from urllib.parse import urlparse, parse_qs
    import pytest
    if os.getenv('SALDOVERA_UI_TESTS') != '1': pytest.skip('Teste de navegador dedicado')
    from pathlib import Path
    from playwright.sync_api import sync_playwright
    root = Path(__file__).resolve().parents[1]; c = db()
    N.importar(c, chave='lc-exemplo', titulo='Lei Complementar Exemplo', esfera='federal', texto=N.texto_do_arquivo('a.html', HTML_V1.encode()), vigencia_inicio='2026-01-01', fonte='https://example.gov.br/lei')
    with sync_playwright() as p:
        for w in (1360, 390):
            b = p.chromium.launch(); page = b.new_page(viewport={'width': w, 'height': 860}); erros = []; page.on('pageerror', lambda e: erros.append(str(e)))
            def rota(req):
                u = urlparse(req.request.url); path = u.path; q = parse_qs(u.query)
                if path == '/normas': return req.fulfill(status=200, body=(root / 'normas.html').read_text(encoding='utf-8'), content_type='text/html')
                if path.startswith('/api/'):
                    if path == '/api/v3150/normas': j = {'documentos': []}
                    elif path.endswith('/buscar'): j = N.buscar(c, q.get('q', [''])[0], q.get('em', [''])[0])
                    elif '/trecho/' in path:
                        r = c.execute('SELECT t.ref,t.texto,t.situacao,t.anotacao FROM normas_trecho_v3150 t WHERE id=?', (int(path.rsplit('/', 1)[1]),)).fetchone()
                        j = {'ref': r[0], 'texto': r[1], 'situacao': r[2], 'anotacao': r[3], 'anterior': None, 'proximo': None,
                             'doc': {'chave': 'lc-exemplo', 'versao': 1, 'titulo': 'Lei Complementar Exemplo', 'esfera': 'federal', 'publicacao': '', 'vigencia_inicio': '2026-01-01', 'vigencia_fim': '', 'fonte': 'https://example.gov.br/lei', 'importado_em': '2026-11-16T00:00:00'}}
                    elif path == '/api/auth/eu': j = {'modo': 'local'}
                    elif path == '/api/v3153/reforma/simular':
                        import reforma_v3153 as R; j = R.simular(json.loads(req.request.post_data))
                    elif path == '/api/v4/companies': j = {'companies': [{'id': 'c1', 'name': 'EMPRESA EXEMPLO'}]}
                    else: j = {'csrf': 'x'} if path == '/api/bootstrap' else {}
                    return req.fulfill(status=200, body=json.dumps(j), content_type='application/json')
                f = (root / path.lstrip('/')).resolve()
                req.fulfill(status=200 if f.is_file() else 404, body=f.read_bytes() if f.is_file() else b'', content_type=mimetypes.guess_type(str(f))[0] or 'text/plain')
            page.route('http://saldovera.test/**', rota); page.goto('http://saldovera.test/normas?c=c1')
            page.fill('#q', 'aliquta reduzida hospital'); page.press('#q', 'Enter'); page.wait_for_selector('.nm-it'); page.wait_for_timeout(300)
            if w > 900: assert 'sessenta por cento' in page.inner_text('#lado')
            assert 'entendi' in page.inner_text('#res') and page.is_visible('#bImp')
            if os.getenv('SALDOVERA_UI_SHOT'): page.screenshot(path=f'/tmp/normas_{w}.png')
            page.click('.nm-modo [data-m=sim]'); assert page.is_visible('#fSim') and not page.is_visible('#consulta')
            page.fill('[name=receita]', '100.000,00'); page.fill('[name=compras_credito]', '40000'); page.fill('[name=aliq_cbs]', '8,8'); page.fill('[name=aliq_ibs]', '17,7'); page.fill('[name=reducao_pct]', '60')
            page.fill('.nm-trib >> nth=0 >> [data-ta]', '0,65'); page.fill('.nm-trib >> nth=1 >> [data-ta]', '3'); page.fill('.nm-trib >> nth=2 >> [data-ta]', '5')
            page.click('#fSim button.primary'); page.wait_for_selector('.nm-kpis')
            t = page.inner_text('#simRes'); assert 'R$ 8.650,00' in t and 'Memória de cálculo' in t and 'Não é alíquota oficial' in t
            if os.getenv('SALDOVERA_UI_SHOT'): page.screenshot(path=f'/tmp/sim_{w}.png', full_page=True)
            assert not erros, erros; b.close()
