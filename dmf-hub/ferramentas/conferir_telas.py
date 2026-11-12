"""Confere todas as telas num Saldovera rodando, antes de mandar uma versão ao escritório (v3.0.87).

Uso:  python ferramentas/conferir_telas.py [http://127.0.0.1:8633] [company_id]
Precisa do Playwright (pip install playwright; playwright install chromium). Só lê: abre cada tela, não clica em nada.

Para cada tela, em 3 tamanhos (1440 claro, 1280 escuro, 800 claro), recusa:
- erro de JavaScript na página;
- área principal vazia ou invisível (foi o que deixou a Apuração em branco na v3.0.75–85);
- rolagem horizontal da página inteira;
- arquivo de /assets/ que não carregou (404/500).
Sai com código 1 se achar algo, e lista o quê.
"""
import sys

from playwright.sync_api import sync_playwright

SEM_EMPRESA = ['', 'controle', 'calendario', 'carteira', 'usuarios', 'agentes']
COM_EMPRESA = ['empresa', 'conciliar', 'provisao', 'fiscal', 'razao', 'apuracao', 'ecd', 'radar', 'controladoria',
               'demonstrativos', 'cadastros']
TAMANHOS = ((1440, 900, 'light'), (1280, 720, 'dark'), (800, 900, 'light'))

OLHAR = """() => {
  const m = document.getElementById('svPrincipal') || document.querySelector('main,[role="main"]');
  const r = m ? m.getBoundingClientRect() : null;
  const txt = m ? (m.innerText || '').trim().length : 0;
  return {sobra: document.documentElement.scrollWidth - innerWidth, temMain: !!m,
          alto: r ? Math.round(r.height) : 0, visivel: !!m && getComputedStyle(m).display !== 'none' && getComputedStyle(m).visibility !== 'hidden',
          texto: txt, titulo: document.title};
}"""


def conferir(base: str, cid: str) -> list[str]:
    problemas = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for w, h, tema in TAMANHOS:
            ctx = b.new_context(viewport={'width': w, 'height': h})
            ctx.add_init_script(f"try{{localStorage.setItem('sv.theme','{tema}')}}catch(e){{}}")
            pg = ctx.new_page()
            erros, faltando = [], []
            pg.on('pageerror', lambda e: erros.append(str(e)[:160]))
            pg.on('response', lambda r: faltando.append(f'{r.status} {r.url}') if '/assets/' in r.url and r.status >= 400 else None)
            for tela in SEM_EMPRESA + COM_EMPRESA:
                url = f'{base}/{tela}' + (f'?c={cid}' if tela in COM_EMPRESA else '')
                erros.clear(); faltando.clear()
                pg.goto(url, wait_until='load')   # há consultas periódicas: 'networkidle' nunca chega
                pg.wait_for_timeout(1500)
                o = pg.evaluate(OLHAR)
                onde = f'/{tela} {w}px {tema}'
                if erros:
                    problemas.append(f'{onde}: erro de JavaScript: {erros[0]}')
                if faltando:
                    problemas.append(f'{onde}: não carregou {faltando[0]}')
                if not o['temMain'] or not o['visivel'] or o['alto'] < 120 or o['texto'] < 20:
                    problemas.append(f'{onde}: área principal vazia ou escondida ({o})')
                if o['sobra'] > 2:
                    problemas.append(f'{onde}: rolagem horizontal de {o["sobra"]}px')
            ctx.close()
        b.close()
    return problemas


if __name__ == '__main__':
    base = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8633').rstrip('/')
    cid = sys.argv[2] if len(sys.argv) > 2 else 'company_12345678000195'
    achados = conferir(base, cid)
    print('\n'.join(achados) if achados else f'Todas as {len(SEM_EMPRESA + COM_EMPRESA)} telas OK em {len(TAMANHOS)} tamanhos.')
    sys.exit(1 if achados else 0)
