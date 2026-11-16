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
        page.route("http://saldovera.test/**", route); page.goto("http://saldovera.test/")
        page.wait_for_function("window.__ready === true")
        with page.expect_popup() as pop:
            html = page.evaluate("CTBook.abrir({D: __dom.D, esc, money: c=>(c/100).toLocaleString('pt-BR',{minimumFractionDigits:2}), nomeMes: m=>m, empresa: 'CLIENTE EXEMPLO LTDA', cnpj: '00.000.000/0001-00', mat: 100})")
        bk = pop.value; bk.wait_for_load_state()
        assert bk.locator("section.s").count() == 6
        assert "NaN" not in html and "undefined" not in html and "Infinity" not in html
        assert "CC70" in html or "70" in bk.locator("section.s").nth(4).inner_text()
        assert "Receita líquida" in html and "Resultado do período" in html
        if os.getenv("SALDOVERA_UI_SHOT"):
            bk.set_viewport_size({"width": 1340, "height": 800}); bk.screenshot(path="/tmp/book.png", full_page=True)
        b.close()
