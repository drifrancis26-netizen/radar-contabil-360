"""v3.0.149: cabeçalho da Controladoria (página real, API simulada) — sem sobreposição, menu de entregas, barra de contexto
e posição de rolagem preservada. Ativar SALDOVERA_UI_TESTS=1."""
import json, mimetypes, os
from urllib.parse import urlparse
import pytest
from test_controladoria_evolucao_ui_v3145 import ROOT, base as _base

pytestmark = pytest.mark.skipif(os.getenv("SALDOVERA_UI_TESTS") != "1", reason="Teste de navegador dedicado")
CID = "company_1"


def base():
    b = _base()
    b["cc"]["centros"] = [{"cc": "70", "nome": "OBRAS"}, {"cc": "10", "nome": "UTI ADULTO"}]
    for i in range(60):   # altura suficiente para rolar
        b["contas"][str(700 + i)] = {"a": 1, "c": f"4.2.{i + 1}", "n": f"Despesa de exemplo {i + 1}"}
        for m in b["balancetes"].values():
            m["linhas"].append([str(700 + i), 0, 1000 * (i + 1), 0, 1000 * (i + 1)])
    return b


def abrir(p, width, height=800, dark=False):
    b = p.chromium.launch(); page = b.new_page(viewport={"width": width, "height": height}, color_scheme="dark" if dark else "light")
    erros = []; page.on("pageerror", lambda e: erros.append(str(e)))
    def rota(req):
        path = urlparse(req.request.url).path
        if path == "/controladoria":
            return req.fulfill(status=200, body=(ROOT / "controladoria.html").read_text(encoding="utf-8"), content_type="text/html")
        if path.startswith("/api/"):
            j = {}
            if path == "/api/bootstrap": j = {"csrf": "x"}
            elif path == "/api/v4/companies": j = {"companies": [{"id": CID, "name": "HOSPITAL EXEMPLO DE NOME COMPRIDO LTDA", "cnpj": "00.000.000/0001-00"}]}
            elif path.endswith("/controladoria/dominio"): j = base()
            elif path == "/api/v21/entrada": j = {"eventos": []}
            return req.fulfill(status=200, body=json.dumps(j), content_type="application/json")
        f = (ROOT / path.lstrip("/")).resolve()
        req.fulfill(status=200 if f.is_file() else 404, body=f.read_bytes() if f.is_file() else b"", content_type=mimetypes.guess_type(str(f))[0] or "text/plain")
    page.route("http://saldovera.test/**", rota)
    if dark: page.add_init_script("try{localStorage.setItem('sv-theme','dark')}catch(e){}")
    page.goto(f"http://saldovera.test/controladoria?c={CID}"); page.wait_for_selector("#tabs button[aria-current=page]")
    page.wait_for_timeout(300)
    return b, page, erros


SOBREPOE = """() => { const els=[...document.querySelectorAll('.ct-head button:not([hidden]), .ct-head select, .ct-head label.btn:not([hidden]), .ct-head h1, #tabs button')]
  .filter(e=>e.offsetParent && !e.closest('[hidden]')).map(e=>[e, e.getBoundingClientRect()]); const ruins=[];
  for (let i=0;i<els.length;i++) for (let j=i+1;j<els.length;j++){ const [a,ra]=els[i],[b,rb]=els[j]; if (a.contains(b)||b.contains(a)) continue;
    if (a.closest('#tabs') && b.closest('#tabs')) continue;
    const w=Math.min(ra.right,rb.right)-Math.max(ra.left,rb.left), h=Math.min(ra.bottom,rb.bottom)-Math.max(ra.top,rb.top);
    if (w>1 && h>1) ruins.push((a.id||a.textContent.trim().slice(0,20))+' x '+(b.id||b.textContent.trim().slice(0,20))); }
  const fora=els.filter(([e,r])=>!e.closest('#tabs') && (r.right>innerWidth+1||r.left<-1)).map(([e])=>e.id||e.textContent.trim().slice(0,20));
  return {ruins, fora, rolagemLateral: document.documentElement.scrollWidth>innerWidth+1}; }"""


@pytest.mark.parametrize("width,dark", [(1440, False), (1100, False), (900, False), (640, False), (390, False), (1440, True), (390, True)])
def test_cabecalho_sem_sobreposicao(width, dark):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, erros = abrir(p, width, dark=dark)
        r = page.evaluate(SOBREPOE)
        if os.getenv("SALDOVERA_UI_SHOT"): page.screenshot(path=f"/tmp/ct_{os.getenv('SALDOVERA_UI_SHOT')}_{width}_{int(dark)}.png")
        assert not r["ruins"], r; assert not r["fora"], r; assert not r["rolagemLateral"], r; assert not erros, erros
        b.close()


def test_menu_mais_teclado_e_filtro_ativo():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, erros = abrir(p, 1280)
        assert page.is_visible("#pBook") and page.is_visible("#btnMais") and not page.is_visible("#mnMais")
        page.focus("#btnMais"); page.keyboard.press("Enter")
        assert page.is_visible("#mnMais") and page.evaluate("document.activeElement.id") == "pPortal"
        page.keyboard.press("ArrowDown"); assert page.evaluate("document.activeElement.id") == "pCCimp"
        r = page.evaluate("(()=>{const r=document.getElementById('mnMais').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight})()"); assert r
        page.keyboard.press("Escape"); assert not page.is_visible("#mnMais") and page.evaluate("document.activeElement.id") == "btnMais"
        # filtro de centro de custo: realce, etiqueta de contexto e limpar
        page.click("#pCC"); page.wait_for_selector("#ccPop:not([hidden])"); page.click("#ccPop input[type=checkbox]")
        page.click('#ccPop [data-ac="aplica"]'); page.wait_for_timeout(200)
        assert "Centro de custo:" in page.inner_text("#ctOnde") and page.is_visible("#pCCx")
        assert page.evaluate("document.getElementById('pCC').classList.contains('on')")
        page.click("#pCCx"); assert "Centro de custo:" not in page.inner_text("#ctOnde") and not page.is_visible("#pCCx")
        assert not erros, erros; b.close()


def test_rolagem_preservada_e_barra_fixa():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, erros = abrir(p, 1280, 520)
        aba = lambda t: page.evaluate("t => document.querySelector(`#tabs [data-tab=${t}]`).click()", t)   # o click do Playwright rola até a aba
        aba("resultado"); page.wait_for_timeout(250)
        page.evaluate("scrollTo(0, 600)"); page.wait_for_timeout(100); y0 = page.evaluate("scrollY"); assert y0 > 150, y0
        topo = page.evaluate("document.getElementById('ctBar').getBoundingClientRect().top"); assert 50 <= topo <= 60, topo   # barra presa sob a barra do app
        page.select_option("#pDe", index=1); page.wait_for_timeout(300)      # mesma aba: mantém a posição
        assert abs(page.evaluate("scrollY") - y0) <= 2
        assert "set" in page.inner_text("#ctOnde").lower() or "2026-09" in page.inner_text("#ctOnde")
        aba("painel"); page.wait_for_timeout(250)   # outra aba: começo do conteúdo, sem ir ao topo da página
        y = page.evaluate("scrollY"); assert 0 < y <= y0, y
        aba("resultado"); page.wait_for_timeout(250)  # voltar: onde estava
        assert abs(page.evaluate("scrollY") - y0) <= 2
        assert not erros, erros; b.close()
