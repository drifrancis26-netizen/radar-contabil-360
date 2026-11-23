"""v3.0.186 — Varredura de acessibilidade das telas (complementa ferramentas/varredura_telas.py).
Sobe o Saldovera com dados vazios e uma empresa de teste, abre cada tela no Chromium em três modos (computador claro,
computador escuro, celular 390 px) e lista: contraste de texto abaixo de AA (4,5:1; 3:1 em texto grande, considerando a
opacidade), fonte abaixo de 12 px, botão/link sem nome, campo sem rótulo, imagem sem alt, alvo de clique abaixo de 24 px,
rolagem lateral e, no computador, elementos que recebem o foco do Tab sem contorno visível. Prints e res.json em $SAIDA.
Uso: DMF_PYLIB=<pasta com fastapi> python ferramentas/acessibilidade_telas.py [/rota1,/rota2]
Itens desabilitados (área de soltar apagada antes de cadastrar a conta) aparecem e podem ser ignorados."""
import os
CHECKS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05; };
  const nome = e => (e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') && document.getElementById(e.getAttribute('aria-labelledby'))?.textContent || e.textContent || e.title || e.getAttribute('alt') || e.value || '').trim();
  const sel = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).slice(0,2).join('.') : '');
  const lum = c => { const m = c.match(/[\d.]+/g); if (!m) return null; const [r,g,b] = m.slice(0,3).map(v => { v/=255; return v <= .03928 ? v/12.92 : Math.pow((v+.055)/1.055, 2.4); }); return [.2126*r+.7152*g+.0722*b, m[3]===undefined?1:+m[3]]; };
  const bg = e => { let x = e; while (x) { const c = getComputedStyle(x).backgroundColor; const l = lum(c); if (l && l[1] > 0.5) return c; if (getComputedStyle(x).backgroundImage !== 'none') return null; x = x.parentElement; } return 'rgb(255,255,255)'; };
  const out = { lang: document.documentElement.lang, titulo: document.title, botoes_sem_nome: [], campos_sem_rotulo: [], img_sem_alt: [], contraste: [], fonte_pequena: [], alvo_pequeno: [], rolagem_lateral: document.documentElement.scrollWidth > innerWidth + 2, h1: document.querySelectorAll('h1').length, sem_main: !document.querySelector('main,[role=main]'), foco_sem_contorno: [], links_sem_nome: [] };
  document.querySelectorAll('button,[role=button]').forEach(e => { if (vis(e) && !nome(e)) out.botoes_sem_nome.push(sel(e)); });
  document.querySelectorAll('a[href]').forEach(e => { if (vis(e) && !nome(e) && !e.querySelector('img[alt]')) out.links_sem_nome.push(sel(e)); });
  document.querySelectorAll('input,select,textarea').forEach(e => {
    if (!vis(e) || ['hidden','submit','button'].includes(e.type)) return;
    const ok = e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.title || (e.id && document.querySelector(`label[for="${CSS.escape(e.id)}"]`)) || e.closest('label');
    if (!ok) out.campos_sem_rotulo.push(sel(e) + (e.placeholder ? ' ph="' + e.placeholder.slice(0,30) + '"' : ''));
  });
  document.querySelectorAll('img').forEach(e => { if (vis(e) && !e.hasAttribute('alt')) out.img_sem_alt.push(e.src.slice(-40)); });
  const vistos = new Set();
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = w.nextNode())) {
    const t = n.textContent.trim(); if (t.length < 2) continue;
    const e = n.parentElement; if (!e || vistos.has(e) || !vis(e)) continue; vistos.add(e);
    const s = getComputedStyle(e); const fs = parseFloat(s.fontSize); let op=1, y=e; while(y){op*=+getComputedStyle(y).opacity; y=y.parentElement;} if (e.closest('[disabled],[aria-disabled=true],.disabled,.is-disabled')) continue;
    if (fs < 12) out.fonte_pequena.push(sel(e) + ' ' + fs + 'px "' + t.slice(0,25) + '"');
    const b = bg(e); if (!b) continue;
    const L1 = lum(s.color), L2 = lum(b); if (!L1 || !L2) continue;
    const Lt = L1[0]*op*L1[1] + L2[0]*(1-op*L1[1]); const r = (Math.max(Lt,L2[0]) + .05) / (Math.min(Lt,L2[0]) + .05);
    const grande = fs >= 24 || (fs >= 18.66 && +s.fontWeight >= 700);
    if (r < (grande ? 3 : 4.5) && op*L1[1] > 0.15) out.contraste.push(`${sel(e)} ${r.toFixed(2)} ${s.color} em ${b} "${t.slice(0,25)}"`);
  }
  document.querySelectorAll('button,a[href],input[type=checkbox],input[type=radio],select,[role=button],[role=tab]').forEach(e => {
    if (!vis(e)) return; const r = e.getBoundingClientRect(); if (r.width < 24 || r.height < 24) out.alvo_pequeno.push(sel(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  });
  for (const k in out) if (Array.isArray(out[k])) { out['n_' + k] = out[k].length; out[k] = [...new Set(out[k])].slice(0, 12); }
  return out;
}
"""
import os, sys, json, time, subprocess, tempfile, urllib.request
OUT=os.environ.get('SAIDA','/tmp/acessibilidade'); os.makedirs(OUT, exist_ok=True)
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
data = tempfile.mkdtemp()
env = dict(os.environ, DMF_DATA_DIR=data, PYTHONPATH=os.environ.get('DMF_PYLIB','')+':.')
srv = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'server:app', '--port', '8600', '--log-level', 'warning'], env=env,
                       stdout=open(OUT+'/srv.log', 'w'), stderr=subprocess.STDOUT)
for _ in range(80):
    try: urllib.request.urlopen('http://127.0.0.1:8600/api/health'); break
    except Exception: time.sleep(.5)
JS = CHECKS
from playwright.sync_api import sync_playwright
CID='company_11222333000181'
rotas = sys.argv[1].split(',') if len(sys.argv)>1 else ['/inicio','/conciliar','/provisao','/radar','/demonstrativos','/controladoria','/razao','/apuracao','/controle',
 '/calendario','/carteira','/usuarios','/normas','/revisao','/ecd','/portal','/auditor','/hospital','/agentes','/empresa','/fiscal','/entrar','/workspace']
res={}
def foco(pg):
    ruins=[]
    pg.mouse.click(5,450)
    for i in range(30):
        pg.keyboard.press('Tab')
        d=pg.evaluate('''()=>{const e=document.activeElement; if(!e||e===document.body) return null; const s=getComputedStyle(e);
          const vis = s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>0 || s.boxShadow!=='none';
          const r=e.getBoundingClientRect();
          return {vis, el:e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(typeof e.className==='string'&&e.className?'.'+e.className.trim().split(/\\s+/)[0]:''), fora: r.width===0||r.bottom<0||r.top>innerHeight+2000}}''')
        if d and (not d['vis'] or d['fora']): ruins.append(d['el']+(' (invisível)' if d['fora'] else ''))
    return sorted(set(ruins))

with sync_playwright() as p:
    b = p.chromium.launch(args=['--no-sandbox'])
    for modo,vp,cs in (('desk',{'width':1440,'height':900},'light'),('dark',{'width':1440,'height':900},'dark'),('cel',{'width':390,'height':844},'light')):
        ctx = b.new_context(viewport=vp, color_scheme=cs, base_url='http://127.0.0.1:8600', locale='pt-BR', device_scale_factor=1)
        pg = ctx.new_page(); pg.goto('/')
        csrf = pg.evaluate("fetch('/api/bootstrap').then(r=>r.json()).then(j=>j.csrf)")
        pg.evaluate("""([c,cid])=>fetch('/api/v4/company/upsert',{method:'POST',headers:{'content-type':'application/json','x-dmf-csrf':c},
          body:JSON.stringify({company_id:cid,cnpj:'11.222.333/0001-81',name:'EMPRESA TESTE LTDA',tax_regime:'Lucro Presumido'})}).then(r=>r.status)""",[csrf,CID])
        for rt in rotas:
            pg = ctx.new_page()
            url = rt + ('' if rt=='/entrar' else '?c='+CID)
            try: pg.goto(url, wait_until='load', timeout=20000); pg.wait_for_timeout(1500)
            except Exception as e: res[f'{modo}{rt}']={'erro':str(e)[:100]}; continue
            r = pg.evaluate(JS)
            r['foco']=foco(pg) if modo=='desk' else []
            res[f'{modo}{rt}']=r
            pg.screenshot(path=f"{OUT}/{modo}_{rt.strip('/') or 'raiz'}.png", full_page=False)
            pg.close()
        ctx.close()
    b.close()
srv.terminate()
json.dump(res, open(OUT+'/res.json','w'), ensure_ascii=False, indent=1)
