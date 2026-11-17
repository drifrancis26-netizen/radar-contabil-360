"""v3.0.150: cabeçalho (topline) de todas as telas — sem botões sobrepostos nem fora da tela, em várias larguras.
API simulada vazia: mede só a estrutura do cabeçalho. Ativar SALDOVERA_UI_TESTS=1."""
import json, mimetypes, os
from urllib.parse import urlparse
import pytest
from test_controladoria_evolucao_ui_v3145 import ROOT

pytestmark = pytest.mark.skipif(os.getenv("SALDOVERA_UI_TESTS") != "1", reason="Teste de navegador dedicado")
TELAS = ["razao", "controle", "carteira", "provisao", "demonstrativos", "calendario", "radar", "ecd", "revisao", "fiscal", "apuracao", "hospital", "conciliar"]
MEDE = """() => { const h=document.querySelector('header.topline'); if(!h) return {sem:true};
  const els=[...h.querySelectorAll('button,select,input,a.btn,label.btn,h1,.seg')].filter(e=>e.offsetParent&&!e.closest('[hidden]')&&getComputedStyle(e).visibility!=='hidden')
   .filter(e=>!e.closest('.seg')||e.classList.contains('seg')).map(e=>[e,e.getBoundingClientRect()]).filter(([,r])=>r.width>0&&r.height>0); const ruins=[];
  for(let i=0;i<els.length;i++)for(let j=i+1;j<els.length;j++){const[a,ra]=els[i],[b,rb]=els[j];if(a.contains(b)||b.contains(a))continue;
   const w=Math.min(ra.right,rb.right)-Math.max(ra.left,rb.left),hh=Math.min(ra.bottom,rb.bottom)-Math.max(ra.top,rb.top);if(w>1&&hh>1)ruins.push((a.id||a.textContent.trim().slice(0,18))+' x '+(b.id||b.textContent.trim().slice(0,18)));}
  const fora=els.filter(([,r])=>r.right>innerWidth+1||r.left<-1).map(([e])=>e.id||e.textContent.trim().slice(0,18));
  return {ruins,fora,alto:Math.round(h.getBoundingClientRect().height)}; }"""


@pytest.mark.parametrize("tela", TELAS)
def test_cabecalho(tela):
    from playwright.sync_api import sync_playwright
    if not (ROOT / f"{tela}.html").exists(): pytest.skip("tela ausente")
    with sync_playwright() as p:
        b = p.chromium.launch(); res = {}
        for w in (1440, 1100, 900, 640, 390):
            page = b.new_page(viewport={"width": w, "height": 800})
            def rota(req):
                path = urlparse(req.request.url).path
                if path == f"/{tela}": return req.fulfill(status=200, body=(ROOT / f"{tela}.html").read_text(encoding="utf-8"), content_type="text/html")
                if path.startswith("/api/"):
                    j = {"csrf": "x"} if path == "/api/bootstrap" else {"companies": [{"id": "c1", "name": "EMPRESA EXEMPLO DE NOME LONGO LTDA"}]} if path == "/api/v4/companies" else {}
                    return req.fulfill(status=200, body=json.dumps(j), content_type="application/json")
                f = (ROOT / path.lstrip("/")).resolve()
                req.fulfill(status=200 if f.is_file() else 404, body=f.read_bytes() if f.is_file() else b"", content_type=mimetypes.guess_type(str(f))[0] or "text/plain")
            page.route("http://saldovera.test/**", rota); page.goto(f"http://saldovera.test/{tela}?c=c1"); page.wait_for_timeout(500)
            r = page.evaluate(MEDE)
            if os.getenv("SALDOVERA_UI_SHOT"): page.screenshot(path=f"/tmp/h_{os.getenv('SALDOVERA_UI_SHOT')}_{tela}_{w}.png", clip={"x": 0, "y": 0, "width": w, "height": 300})
            if not r.get("sem") and (r["ruins"] or r["fora"]): res[w] = r
            page.close()
        b.close()
        assert not res, res
