"""v3.0.160: Book — escolha dos meses de comparação, tabelas longas continuam na página seguinte e gráfico de evolução
com resultado negativo abaixo do zero (sem cruzar os rótulos dos meses). Dados sintéticos."""
import os, mimetypes
from urllib.parse import urlparse
import pytest
from test_controladoria_evolucao_ui_v3145 import ROOT, document

pytestmark = pytest.mark.skipif(os.getenv("SALDOVERA_UI_TESTS") != "1", reason="Teste de navegador dedicado")

ESTRESSE = """(() => { const D = __dom.D, b = D.base;
  // 30 centros de custo e despesas que deixam o resultado negativo em out/set
  for (const [m, v] of [['2026-08', 30000], ['2026-09', 900000], ['2026-10', 1600000]]) {
    for (let i = 0; i < 30; i++) b.cc.lanc.push([m + '-15', '511', 0, Math.round(v / 30) + i * 100, 'Amostra', String(100 + i)]);
    const l = b.balancetes[m].linhas.find(x => x[0] === '511'); l[2] += v; l[4] += v; const r = D.mov[m]['511']; r[1] += v; r[3] += v; }
  return true; })()"""
ABRE = ("CTBook.abrir({D: __dom.D, esc, money: c=>(c/100).toLocaleString('pt-BR',{minimumFractionDigits:2}), nomeMes: m=>m,"
        " empresa: 'CLIENTE EXEMPLO LTDA', cnpj: '00.000.000/0001-00', mat: 100%s})")


def _abre(play, extra=""):
    b = play.chromium.launch(); page = b.new_page()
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
    page.evaluate(ESTRESSE)
    with page.expect_popup() as pop:
        html = page.evaluate(ABRE % extra)
    bk = pop.value; bk.wait_for_load_state(); bk.wait_for_function("document.querySelectorAll('#dreBody tr').length > 0")
    return b, page, bk, html


SEM_SOBREPOSICAO = """() => [...document.querySelectorAll('section.s:not(.capa)')].map(s => {
  const f = s.querySelector('footer').getBoundingClientRect().top, o = s.querySelector('.obs');
  const lim = o ? o.getBoundingClientRect().top : f;
  const rs = [...s.querySelectorAll('table.t > tbody > tr')];
  return rs.length && rs[rs.length - 1].getBoundingClientRect().bottom > lim + 1 ? s.querySelector('h2').textContent : null; }).filter(Boolean)"""


def test_book_meses_escolhidos_e_paginacao():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, bk, html = _abre(p)
        assert "NaN" not in html and "undefined" not in html
        # padrão: último mês e o anterior; as opções de comparação são só meses anteriores ao analisado
        assert bk.input_value("#bkM") == "2026-10" and bk.input_value("#bkP") == "2026-09"
        assert bk.locator("#bkP option").all_inner_texts() == ["Sem comparação", "2026-09", "2026-08"]
        # tabela de 30 centros: continua na página seguinte, Total aparece, rodapé não cobre linha
        assert bk.evaluate(SEM_SOBREPOSICAO) == []
        assert bk.locator("section.s.cont").count() >= 1 and any("centro de custo" in t and t.endswith("(continuação)") for t in bk.locator("section.s.cont h2").all_inner_texts())
        assert bk.locator("section.s tr.fim th", has_text="Total").count() == 1
        assert "Demais centros" in html   # 30 centros > 24: o restante soma numa linha e o Total fecha
        pgs = bk.locator("section.s:not(.capa) footer .pg").all_inner_texts()
        assert pgs == [str(i).zfill(2) for i in range(2, len(pgs) + 2)]
        # gráfico: resultado negativo fica entre o zero e os rótulos dos meses
        geo = bk.evaluate("""() => { const s = document.querySelector('svg.ch:not(.wf)'), ax = [...s.querySelectorAll('text.ax')].map(t => t.getBBox()),
          vl = [...s.querySelectorAll('text.vl')].map(t => t.getBBox()), z = s.querySelector('line.base');
          return { neg: s.querySelectorAll('text.vl.neg').length, choque: vl.some(v => ax.some(a => v.x < a.x + a.width && a.x < v.x + v.width && v.y < a.y + a.height && a.y < v.y + v.height)),
                   zero: !!z, ptsAbaixo: [...s.querySelectorAll('circle.pt')].filter(c => +c.getAttribute('cy') > +z.getAttribute('y1')).length }; }""")
        assert geo["zero"] and geo["neg"] >= 1 and geo["ptsAbaixo"] >= 1 and not geo["choque"]
        # escolher a comparação refaz o Book na mesma janela
        bk.select_option("#bkP", "2026-08"); bk.wait_for_function("document.getElementById('bkP') && document.getElementById('bkP').value === '2026-08' && document.querySelectorAll('#dreBody tr').length > 0")
        assert "2026-08" in bk.inner_text("#dreT thead") and "De 2026-08 para 2026-10" in bk.inner_text("body")
        assert bk.evaluate(SEM_SOBREPOSICAO) == []
        # sem comparação: sem ponte; analisar set/26 corta o período em set e compara com ago
        bk.select_option("#bkP", ""); bk.wait_for_function("document.getElementById('bkP') && document.getElementById('bkP').value === ''")
        assert "Ponte do resultado" not in bk.inner_text("body")
        bk.select_option("#bkM", "2026-09"); bk.wait_for_function("document.getElementById('bkM') && document.getElementById('bkM').value === '2026-09'")
        assert bk.input_value("#bkP") == "2026-08" and "2026-10" not in bk.inner_text("#dreT")
        b.close()


def test_book_abre_com_meses_informados():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, bk, html = _abre(p, ", mes: '2026-09', comparar: '2026-08'")
        assert bk.input_value("#bkM") == "2026-09" and bk.input_value("#bkP") == "2026-08"
        b.close()


def test_cc_cada_coluna_abre_o_seu_mes_v3175():
    """v3.0.175: na tabela de centros de custo, o mês anterior e o período abrem a própria composição."""
    import pathlib
    js = (pathlib.Path(__file__).resolve().parent.parent / 'assets' / 'controladoria_book.js').read_text(encoding='utf-8')
    assert 'data-c="x:cc${i}p"' in js and 'data-c="x:cc${i}a"' in js and "X['cc' + i + 'p']" in js and 'x.cp[l[1]]' in js
