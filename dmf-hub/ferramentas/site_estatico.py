"""Gera a página comercial do Saldovera como site estático (hospedagem gratuita, ex.: Cloudflare Pages).

    python ferramentas/site_estatico.py [pasta_saida]       (padrão: dist/site-saldovera + .zip)

Sem servidor, o formulário vira uma mensagem pronta no WhatsApp (nada é gravado) e o botão Entrar avisa que o acesso
é por convite. Quando a aplicação estiver no ar, gere com --app https://app.saldovera.com.br/_sv/entrar."""
import argparse
import re
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from plataforma.pagina import versionar  # noqa: E402
SITE = RAIZ / 'plataforma' / 'site'
ASSETS = RAIZ / 'assets'


def gerar(saida: Path, app: str | None) -> Path:
    if saida.exists():
        shutil.rmtree(saida)
    (saida / '_site' / 'img').mkdir(parents=True)
    meta = '<meta name="sv-estatico" content="1">' + (f'<meta name="sv-app" content="{app}">' if app else '')
    html = versionar((SITE / 'index.html').read_text(encoding='utf-8')).replace('<head>', '<head>\n' + meta, 1)
    (saida / 'index.html').write_text(html, encoding='utf-8')
    priv = versionar((SITE / 'privacidade.html').read_text(encoding='utf-8'))
    priv = re.sub(r'\s*<li><b>Proteção contra abuso:</b>.*?</li>', '', priv, flags=re.S)
    priv = priv.replace('dado ao marcar a caixa do formulário', 'dado ao marcar a caixa do formulário e ao enviar a mensagem pelo WhatsApp ou e-mail')
    (saida / 'privacidade.html').write_text(priv, encoding='utf-8')
    for f in ('site.css', 'site.js', 'tour.js'):
        shutil.copy(SITE / f, saida / '_site' / f)
    for pasta, tipos in (('img', ('*.webp',)), ('video', ('*.mp4', '*.webp'))):
        for t in tipos:
            for f in (SITE / pasta).rglob(t):
                alvo = saida / '_site' / f.relative_to(SITE)
                alvo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(f, alvo)
    (saida / 'assets' / 'brand').mkdir(parents=True)
    shutil.copy(ASSETS / 'dmf_ds.css', saida / 'assets' / 'dmf_ds.css')
    shutil.copy(ASSETS / 'mascote.js', saida / 'assets' / 'mascote.js')
    shutil.copytree(ASSETS / 'fonts', saida / 'assets' / 'fonts')
    for f in ('favicon.svg', 'favicon.ico', 'apple-touch-icon.png', 'saldovera-simbolo.svg', 'saldovera-logo-negativo.svg'):
        shutil.copy(ASSETS / 'brand' / f, saida / 'assets' / 'brand' / f)
    shutil.copy(ASSETS / 'brand' / 'favicon.ico', saida / 'favicon.ico')
    (saida / 'robots.txt').write_text('User-agent: *\nAllow: /\n')
    (saida / '_headers').write_text(
        '/*\n  X-Content-Type-Options: nosniff\n  X-Frame-Options: DENY\n  Referrer-Policy: strict-origin-when-cross-origin\n'
        '  Strict-Transport-Security: max-age=31536000\n  Permissions-Policy: camera=(), microphone=(), geolocation=()\n'
        '/_site/*\n  Cache-Control: public, max-age=86400\n/assets/*\n  Cache-Control: public, max-age=86400\n')
    # confere que nada da aplicação (dados, código do servidor) entrou no pacote
    proibido = [p for p in saida.rglob('*') if p.suffix in ('.py', '.db', '.sqlite', '.zip', '.json', '.env')]
    if proibido:
        sys.exit(f'Arquivo indevido no site: {proibido}')
    # a Cloudflare recusa arquivos acima de 25 MiB
    grandes = [p for p in saida.rglob('*') if p.is_file() and p.stat().st_size > 25 * 1024 * 1024]
    if grandes:
        sys.exit(f'Arquivo acima de 25 MiB (limite da Cloudflare): {grandes}')
    return Path(shutil.make_archive(str(saida), 'zip', saida))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('saida', nargs='?', default=str(RAIZ / 'dist' / 'site-saldovera'))
    ap.add_argument('--app', default=None)
    a = ap.parse_args()
    z = gerar(Path(a.saida), a.app)
    n = sum(1 for p in Path(a.saida).rglob('*') if p.is_file())
    print(f'{n} arquivos · {z} ({z.stat().st_size // 1024} KB)')
