"""v3.0.147: Book de Resultados (PDF) — gera as 6 páginas com os números da Controladoria, sem NaN/undefined."""
import os, mimetypes
from urllib.parse import urlparse
import pytest
from test_controladoria_evolucao_ui_v3145 import ROOT, document

pytestmark = pytest.mark.skipif(os.getenv("SALDOVERA_UI_TESTS") != "1", reason="Teste de navegador dedicado")


def test_book_gera_paginas():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(); page = b.new_page()
        def route(req):
            path = urlparse(req.request.url).path
            if path == "/":
                return req.fulfill(status=200, body=document().replace('<script src="/assets/controladoria_dominio.js">',
                    '<script src="/assets/controladoria_book.js"></script><script src="/assets/controladoria_dominio.js">'), content_type="text/html")
            f = (ROOT / path.lstrip("/")).resolve()
            req.fulfill(status=200 if f.is_file() else 404, body=f.read_bytes() if f.is_file() else b"",
                        content_type=mimetypes.guess_type(str(f))[0] or "text/plain")
        page.context.route("http://saldovera.test/**", route); page.goto("http://saldovera.test/")
        page.wait_for_function("window.__ready === true")
        with page.expect_popup() as pop:
            html = page.evaluate("CTBook.abrir({D: __dom.D, esc, money: c=>(c/100).toLocaleString('pt-BR',{minimumFractionDigits:2}), nomeMes: m=>m, empresa: 'CLIENTE EXEMPLO LTDA', cnpj: '00.000.000/0001-00', mat: 100})")
        bk = pop.value; bk.wait_for_load_state()
        assert bk.locator("section.s").count() == 7   # capa + 6 seções (com a ponte do resultado)
        assert "NaN" not in html and "undefined" not in html and "Infinity" not in html
        assert "Centro 70" in html and "Ponte do resultado" in html
        assert "Receita líquida" in html and "Resultado do período" in html
        if os.getenv("SALDOVERA_UI_SHOT"):   # a janela aberta por document.write não termina a espera de fontes do Playwright: reabre o mesmo HTML
            p2 = b.new_page(viewport={"width": 1300, "height": 760}); p2.route("http://saldovera.test/**", route)
            p2.route("http://saldovera.test/__book", lambda r: r.fulfill(status=200, body=html, content_type="text/html")); p2.goto("http://saldovera.test/__book"); p2.wait_for_timeout(400)
            for i in range(7): p2.locator("section.s").nth(i).screenshot(path=f"/tmp/book_{i+1}.png")
        # v3.0.151: CNPJ formatado, composição ao clicar, DRE configurável
        assert "00.000.000/0001-00" in bk.inner_text("section.capa")
        bk.click(".kpi b[data-c]"); assert bk.is_visible("#cp") and "Receitas" in bk.inner_text("#cpL") and "Total" in bk.inner_text("#cpL")
        bk.keyboard.press("Escape"); assert not bk.is_visible("#cp")
        assert bk.locator("#dreNv option").count() >= 1 and bk.locator("#dreBody tr").count() >= 4
        bk.hover("#dreBody tr >> nth=0"); bk.click("#dreBody tr >> nth=0 >> .hx"); assert "Ocultas" in bk.inner_text("#dreCtl")
        bk.click("#dreCtl [data-r]"); assert "Ocultas" not in bk.inner_text("#dreCtl")
        bk.click("#dreBody td.foco >> nth=0"); assert bk.is_visible("#cp")
        b.close()
