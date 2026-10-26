"""Página comercial: cada CSS/JS referenciado ganha ?v=<hash do conteúdo>.

Assim o navegador (e a Cloudflare) nunca misturam o HTML novo com o estilo ou script de uma versão anterior
guardados em cache, e esses arquivos podem continuar com cache longo."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SITE = AQUI / 'site'
ASSETS = AQUI.parent / 'assets'
_REF = re.compile(r'((?:href|src)=")(/(?:_site|assets)/[A-Za-z0-9_./-]+\.(?:css|js))(")')


def _arquivo(url: str) -> Path | None:
    if url.startswith('/_site/'):
        return SITE / url[len('/_site/'):]
    if url.startswith('/assets/'):
        return ASSETS / url[len('/assets/'):]
    return None


def versionar(html: str) -> str:
    def troca(m):
        f = _arquivo(m.group(2))
        if not f or not f.is_file():
            return m.group(0)
        v = hashlib.sha256(f.read_bytes()).hexdigest()[:10]
        return f'{m.group(1)}{m.group(2)}?v={v}{m.group(3)}'
    return _REF.sub(troca, html)


def html(nome: str) -> str:
    return versionar((SITE / nome).read_text(encoding='utf-8'))
