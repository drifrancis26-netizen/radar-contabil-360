"""Varredura das telas: sobe o Saldovera com dados vazios, abre cada tela no Chrome e lista erros de JavaScript,
pedidos que falham e problemas visuais simples (rolagem lateral, botão sem estilo, rótulo quebrado). Gera prints em /tmp/varre.
Uso: python ferramentas/varredura_telas.py (precisa do playwright e do Chrome)."""
import os, sys, json, time, subprocess, tempfile, urllib.request
os.chdir('/home/claude/radar-contabil-360/dmf-hub')
data = tempfile.mkdtemp()
env = dict(os.environ, DMF_DATA_DIR=data, PYTHONPATH='/tmp/pylib:.')
srv = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'server:app', '--port', '8600', '--log-level', 'warning'], env=env,
                       stdout=open('/tmp/varre/srv.log', 'w'), stderr=subprocess.STDOUT)
for _ in range(60):
    try:
        urllib.request.urlopen('http://127.0.0.1:8600/api/health'); break
    except Exception:
        time.sleep(.5)
from playwright.sync_api import sync_playwright
CID = 'company_11222333000181'
out = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': 1440, 'height': 900}, base_url='http://127.0.0.1:8600')
    pg = ctx.new_page()
    pg.goto('/')
    csrf = pg.evaluate("fetch('/api/bootstrap').then(r=>r.json()).then(j=>j.csrf)")
    r = pg.evaluate("""([c,cid])=>fetch('/api/v4/company/upsert',{method:'POST',headers:{'content-type':'application/json','x-dmf-csrf':c},
      body:JSON.stringify({company_id:cid,cnpj:'11.222.333/0001-81',name:'EMPRESA TESTE LTDA',tax_regime:'Lucro Presumido'})}).then(r=>r.status)""", [csrf, CID])
    print('upsert', r)
    rotas = ['/', '/inicio', '/conciliar', '/provisao', '/radar', '/demonstrativos', '/controladoria', '/razao', '/apuracao', '/controle',
             '/calendario', '/carteira', '/usuarios', '/normas', '/revisao', '/ecd', '/portal', '/auditor', '/hospital', '/agentes',
             '/empresa', '/cadastros', '/workspace', '/fiscal', '/entrar']
    for rt in rotas:
        erros, falhas = [], []
        pg = ctx.new_page()
        pg.on('console', lambda m: erros.append(m.text[:220]) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: erros.append('JS: ' + str(e)[:220]))
        pg.on('response', lambda resp: falhas.append(f'{resp.status} {resp.url[21:][:110]}') if resp.status >= 400 else None)
        url = rt + (('&' if '?' in rt else '?') + 'c=' + CID if rt not in ('/entrar',) else '')
        try:
            st = pg.goto(url, wait_until='load', timeout=20000).status
        except Exception as e:
            st = 'ERRO ' + str(e)[:80]
        pg.wait_for_timeout(2500)
        # problemas visuais simples: texto estourando a largura, botões sem estilo
        vis = pg.evaluate("""()=>{const o=[];const W=document.documentElement.clientWidth;
          if(document.documentElement.scrollWidth>W+2)o.push('rolagem horizontal: '+document.documentElement.scrollWidth+'px');
          for(const b of document.querySelectorAll('button')){const s=getComputedStyle(b);if(b.offsetParent&&s.borderStyle!=='none'&&s.backgroundColor==='rgb(239, 239, 239)')o.push('botão nativo: '+(b.textContent||'').trim().slice(0,40))}
          for(const l of document.querySelectorAll('label')){const s=getComputedStyle(l);if(l.offsetParent&&s.display.includes('flex')&&[...l.childNodes].filter(n=>n.nodeType===3&&n.textContent.trim()).length>1)o.push('rótulo flex quebrado: '+l.textContent.trim().slice(0,40))}
          return o.slice(0,8)}""")
        nome = rt.strip('/') or 'raiz'
        pg.screenshot(path=f'/tmp/varre/{nome}.png', full_page=False)
        out[rt] = {'status': st, 'erros': erros[:8], 'falhas': falhas[:10], 'visual': vis}
        pg.close()
    b.close()
srv.terminate()
json.dump(out, open('/tmp/varre/res.json', 'w'), ensure_ascii=False, indent=1)
for k, v in out.items():
    if v['erros'] or v['falhas'] or v['visual'] or v['status'] != 200:
        print(k, v['status']); [print('   E', x) for x in v['erros']]; [print('   F', x) for x in v['falhas']]; [print('   V', x) for x in v['visual']]
