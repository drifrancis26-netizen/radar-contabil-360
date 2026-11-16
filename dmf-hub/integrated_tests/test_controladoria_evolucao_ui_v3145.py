"""Integração visual com dados sintéticos. Ativar SALDOVERA_UI_TESTS=1."""
import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import urlparse

import pytest

pytestmark = pytest.mark.skipif(os.getenv("SALDOVERA_UI_TESTS") != "1", reason="Teste de navegador dedicado")
ROOT = Path(__file__).resolve().parents[1]


def base():
    contas = {"510": {"a": 1, "c": "4.1.1", "n": "Serviços médicos"},
              "511": {"a": 1, "c": "4.1.2", "n": "Pessoal e encargos"},
              "408": {"a": 1, "c": "3.1.1", "n": "Receitas"},
              "550": {"a": 1, "c": "1.1.1", "n": "Banco"},
              "4": {"a": 0, "c": "4", "n": "Despesas"}}
    bals, cc, lanc = {}, [], []
    for month, cost, rev in [("08", 10000, 100000), ("09", 12000, 150000), ("10", 15000, 200000)]:
        mes = "2026-" + month
        bals[mes] = {"nome": "Exemplo sintético " + mes, "inicio": mes + "-01", "fim": mes + "-28",
                     "linhas": [["510", 0, cost, 0, cost], ["511", 0, 50000, 0, 50000],
                                ["408", 0, 0, rev, -rev], ["550", 0, 48000, 0, 48000]]}
        cc.append([mes + "-20", "510", 0, (int(month) - 7) * 1000, "Amostra CC70", "70"])
        lanc.append([mes + "-20", "510", 0, cost, "Amostra sintética de serviço", "550"])
    return {"ativo": True, "meses": list(bals), "contas": contas, "balancetes": bals,
            "razao": {"lanc": lanc, "arquivos": []}, "cc": {"lanc": cc, "meses": list(bals)},
            "natureza": {}, "conferencia": {"meses": {}, "soltas": []}}


def document():
    return """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/assets/dmf_ds.css"><link rel="stylesheet" href="/assets/shell.css">
<link rel="stylesheet" href="/assets/controladoria.css"><link rel="stylesheet" href="/assets/controladoria_evolucao.css">
</head><body class="app"><main id="main" class="ct-main"></main>
<dialog id="dlgDet"><h2 id="detTit"></h2><p id="detSub"></p><div id="detCorpo"></div><span id="detTot"></span><button id="detCsv">CSV</button></dialog>
<script src="/assets/controladoria_evolucao.js"></script><script src="/assets/controladoria_dominio.js"></script>
<script>
const base = """ + json.dumps(base(), ensure_ascii=False) + """;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
window.__dom=CTDom({api:async()=>base,A:()=>'/fake',esc,
money:c=>(c/100).toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2}),
curto:c=>(c/100).toLocaleString('pt-BR'),nomeMes:m=>m,dataBr:d=>d,cid:()=> 'sintetica',
baixar:(name,rows)=>{window.__csv={name,rows};},toast:()=>{},$:id=>document.getElementById(id)});
window.__draw=()=>{const root=document.getElementById('main');root.innerHTML=__dom.render('evolucao');__dom.liga('evolucao',root,__draw);};
__dom.carregar().then(()=>{__draw();window.__ready=true;});
</script></body></html>"""


@pytest.mark.parametrize("width,dark", [(1440, False), (390, False), (1440, True), (390, True)])
def test_dashboard_contas_layout_and_interaction(width, dark):
    from playwright.sync_api import sync_playwright, expect
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 1000})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def route(req):
            path = urlparse(req.request.url).path
            if path == "/":
                req.fulfill(status=200, body=document(), content_type="text/html")
                return
            candidate = (ROOT / path.lstrip("/")).resolve()
            if candidate.is_relative_to(ROOT / "assets") and candidate.is_file():
                req.fulfill(status=200, body=candidate.read_bytes(),
                            content_type=mimetypes.guess_type(str(candidate))[0] or "application/octet-stream")
            else:
                req.fulfill(status=404, body="")

        page.route("http://saldovera.test/**", route)
        page.goto("http://saldovera.test/")
        page.wait_for_function("window.__ready === true")
        if dark:
            page.evaluate("document.documentElement.dataset.theme='dark'")
        expect(page.get_by_role("heading", name="Análise de variações")).to_be_visible()
        if os.getenv("SALDOVERA_UI_SHOT"):
            page.screenshot(path=f"/tmp/ce_{width}_{int(dark)}.png", full_page=True)
        assert page.evaluate("__dom.TABS.some(t=>t[0]==='evolucao')")
        page.locator("[data-ev-group]").select_option("4")
        page.locator("[data-ev-query]").fill("medicos")
        expect(page.locator(".ce-series h3")).to_have_text("Serviços médicos")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert not errors, errors
        out = Path(os.getenv("SALDOVERA_UI_ARTIFACTS", str(ROOT / ".." / "artifacts" / "controladoria-v3145")))
        out.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out / ("contas-%s-%s.png" % (width, "dark" if dark else "light"))), full_page=True)
        page.locator("[data-ev-detail]").click()
        expect(page.locator("#dlgDet")).to_be_visible()
        expect(page.locator("#detCorpo")).to_contain_text("Amostra sintética")
        page.evaluate("document.getElementById('dlgDet').close()")
        page.locator("[data-ev-csv]").click()
        assert page.evaluate("__csv.rows.some(r=>r[0]==='510')")
        page.locator("[data-ev-month='2026-08']").focus()
        page.keyboard.press("Enter")
        expect(page.locator("[data-ev-focus]")).to_have_value("2026-08")
        page.locator("[data-ev-focus]").select_option("2026-10")
        page.evaluate("__dom.setCC({modo:'so',centros:['70']},'Só 70 · Obras');__draw()")
        expect(page.locator(".ce-values")).to_contain_text("R$ 30,00")
        page.evaluate("__dom.setCC({modo:'exceto',centros:['70']},'Todos exceto 70');__draw()")
        expect(page.locator(".ce-values")).to_contain_text("R$ 120,00")
        page.locator("[data-ev-metric]").select_option("saldo")
        expect(page.get_by_role("heading", name="Nenhuma conta com valores neste recorte")).to_be_visible()
        page.locator("[data-ev-query]").fill("")
        page.locator("[data-ev-group]").select_option("1")
        expect(page.locator(".ce-values")).to_contain_text("R$ 480,00")
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        browser.close()
