"""v3.0.154: aba Tabelas IBS/CBS em Normas — consulta por NCM e por cClassTrib, sem nada fora da tela. Ativar SALDOVERA_UI_TESTS=1."""
import json, mimetypes, os
from urllib.parse import urlparse, parse_qs
import pytest
from test_controladoria_evolucao_ui_v3145 import ROOT

pytestmark = pytest.mark.skipif(os.getenv("SALDOVERA_UI_TESTS") != "1", reason="Teste de navegador dedicado")


def _api(path, qs):
    import rtc_v3154 as R
    q = {k: v[0] for k, v in qs.items()}
    if path == "/api/bootstrap": return {"csrf": "x"}
    if path == "/api/v3154/rtc/versao": return R.r_versao(q.get("data", "2026-10-10"))
    if path == "/api/v3154/rtc/cclasstrib": return R.r_cclass(q.get("q", ""), q.get("data", ""))
    if path.startswith("/api/v3154/rtc/codigo/"): return R.r_codigo(path.rsplit("/", 1)[1], q.get("tipo", "NCM"), q.get("data", ""))
    if path == "/api/v3150/normas": return {"documentos": []}
    if path == "/api/v4/companies": return {"companies": [{"id": "c1", "name": "EMPRESA EXEMPLO"}]}
    return {}


@pytest.mark.parametrize("w", [1280, 390])
def test_aba_tabelas(w):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(); page = b.new_page(viewport={"width": w, "height": 900})
        def rota(req):
            u = urlparse(req.request.url)
            if u.path == "/normas": return req.fulfill(status=200, body=(ROOT / "normas.html").read_text(encoding="utf-8"), content_type="text/html")
            if u.path.startswith("/api/"): return req.fulfill(status=200, body=json.dumps(_api(u.path, parse_qs(u.query)), default=str), content_type="application/json")
            f = (ROOT / u.path.lstrip("/")).resolve()
            req.fulfill(status=200 if f.is_file() else 404, body=f.read_bytes() if f.is_file() else b"", content_type=mimetypes.guess_type(str(f))[0] or "text/plain")
        page.route("http://saldovera.test/**", rota); page.goto("http://saldovera.test/normas?c=c1#cc=200030"); page.wait_for_timeout(700)
        assert page.locator("#tab").is_visible() and "Venda dos dispositivos médicos" in page.inner_text("#tRes")
        assert "base V0" in page.inner_text("#tInfo")
        page.fill("#tq", "9018.90.99"); page.click("#fTab button[type=submit]"); page.wait_for_timeout(500)
        t = page.inner_text("#tRes"); assert "NCM 90189099" in t and "200030" in t
        fora = page.evaluate("() => [...document.querySelectorAll('#tab *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1).length")
        if os.getenv("SALDOVERA_UI_SHOT"): page.screenshot(path=f"/tmp/rtc_tab_{w}.png", full_page=False)
        b.close()
        assert fora == 0
