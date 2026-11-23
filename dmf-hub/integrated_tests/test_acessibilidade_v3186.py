"""v3.0.186 (dados fictícios): acabamento de acessibilidade.
- no celular a aba atual não fica como uma "lasca" na barra: vai para "Mais" junto com as outras;
- passos ainda travados da Configuração (Conciliação) ficam legíveis (contraste AA), sem opacidade;
- campos de data mostram contorno ao receber o foco pelo teclado."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

pytest.importorskip('fastapi')
pw = pytest.importorskip('playwright.sync_api')

RAIZ = Path(__file__).resolve().parents[1]
CID = 'company_11222333000181'


def _porta():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


@pytest.fixture(scope='module')
def base():
    porta = _porta()
    env = dict(os.environ, DMF_DATA_DIR=tempfile.mkdtemp(), PYTHONPATH=os.pathsep.join(sys.path))
    srv = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'server:app', '--port', str(porta), '--log-level', 'warning'],
                           cwd=RAIZ, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f'http://127.0.0.1:{porta}'
    for _ in range(120):
        try:
            urllib.request.urlopen(url + '/api/health'); break
        except Exception:
            time.sleep(.5)
    yield url
    srv.terminate()


def _pagina(p, base, largura):
    b = p.chromium.launch(args=['--no-sandbox'])
    pg = b.new_context(base_url=base, viewport={'width': largura, 'height': 844}).new_page()
    pg.goto('/')
    csrf = pg.evaluate("fetch('/api/bootstrap').then(r=>r.json()).then(j=>j.csrf)")
    pg.evaluate("""([c,cid])=>fetch('/api/v4/company/upsert',{method:'POST',headers:{'content-type':'application/json','x-dmf-csrf':c},
      body:JSON.stringify({company_id:cid,cnpj:'11.222.333/0001-81',name:'EMPRESA TESTE LTDA',tax_regime:'Lucro Presumido'})})""", [csrf, CID])
    return b, pg


def test_celular_aba_atual_vai_para_mais(base):
    with pw.sync_playwright() as p:
        b, pg = _pagina(p, base, 390)
        pg.goto(f'/empresa?c={CID}'); pg.wait_for_timeout(800)
        assert pg.evaluate("document.querySelector('.ab-tabs').getBoundingClientRect().width") < 1
        assert pg.evaluate("!!document.querySelector('.ab-more-m a[aria-current]')")
        assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
        b.close()


def test_passos_travados_legiveis_e_foco_em_data(base):
    with pw.sync_playwright() as p:
        b, pg = _pagina(p, base, 1440)
        pg.goto(f'/conciliar?c={CID}'); pg.wait_for_timeout(800)
        op = pg.evaluate("getComputedStyle(document.querySelector('.step.locked')).opacity")
        assert float(op) == 1
        pg.goto(f'/normas?c={CID}'); pg.wait_for_timeout(500)
        pg.mouse.click(5, 450)
        for _ in range(60):                          # chega ao campo de data pelo Tab, como quem usa o teclado
            pg.keyboard.press('Tab')
            if pg.evaluate("document.activeElement && document.activeElement.id") == 'em':
                break
        assert pg.evaluate("document.activeElement.id") == 'em'
        estilo = pg.evaluate("(()=>{const s=getComputedStyle(document.querySelector('#em'));return s.outlineStyle+'|'+s.boxShadow})()")
        assert not estilo.startswith('none|none'), estilo
        b.close()
