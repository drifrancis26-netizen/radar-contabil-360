"""v3.0.194 — Confere (e propõe) as cores dos tokens pelo contraste, no método do Adobe Leonardo:
a cor é definida pela razão de contraste que precisa ter contra o fundo, mantendo matiz e saturação (OKLCH) e
mudando só a luminosidade. Lê assets/dmf_ds.css (bloco claro e bloco escuro).
Uso: python ferramentas/contraste_tokens.py          → lista os pares abaixo do alvo e a cor proposta
     python ferramentas/contraste_tokens.py --aplicar → grava as cores propostas no dmf_ds.css
Alvos (WCAG 2.2): texto 4,5:1; texto apagado/desabilitado (faint) 3:1."""
import math, re, sys
from pathlib import Path

ARQ = Path(__file__).resolve().parents[1] / 'assets' / 'dmf_ds.css'
FUNDOS = ['bg', 'surface', 'surface-2', 'surface-3']
TEXTO = ['ink', 'ink-2', 'muted', 'placeholder', 'brand', 'brand-ink', 'accent-ink', 'pos', 'neg', 'warn', 'info', 'up', 'down', 'violet']
PARES = [(t, f, 4.5) for t in TEXTO for f in FUNDOS[:3]] + [('faint', f, 3.0) for f in FUNDOS[:3]] + \
        [(c, c + '-soft', 4.5) for c in ('pos', 'neg', 'warn', 'info', 'up', 'down', 'violet')] + [('brand-ink', 'brand-soft', 4.5), ('accent-ink', 'mark-soft', 4.5)] + \
        [('on-solid', 'solid', 4.5), ('on-brand', 'brand', 4.5), ('on-neg', 'neg', 4.5), ('on-pos', 'pos', 4.5),
         ('night-ink', 'night', 4.5), ('night-ink', 'night-2', 4.5), ('night-muted', 'night', 4.5), ('night-muted', 'night-2', 4.5)]


def rgb(h): h = h.lstrip('#'); return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
def lin(c): return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
def gam(c): c = max(0, min(1, c)); return 12.92 * c if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055
def lum(h): r, g, b = map(lin, rgb(h)); return .2126 * r + .7152 * g + .0722 * b
def razao(a, b): x, y = sorted((lum(a), lum(b)), reverse=True); return (x + .05) / (y + .05)


def oklch(h):
    r, g, b = map(lin, rgb(h))
    l, m, s = (.4122214708 * r + .5363325363 * g + .0514459929 * b) ** (1 / 3), (.2119034982 * r + .6806995451 * g + .1073969566 * b) ** (1 / 3), (.0883024619 * r + .2817188376 * g + .6299787005 * b) ** (1 / 3)
    L, a, bb = .2104542553 * l + .7936177850 * m - .0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .8086757660 * s
    return L, math.hypot(a, bb), math.atan2(bb, a)


def hexa(L, C, H):
    a, b = C * math.cos(H), C * math.sin(H)
    l, m, s = (L + .3963377774 * a + .2158037573 * b) ** 3, (L - .1055613458 * a - .0638541728 * b) ** 3, (L - .0894841775 * a - 1.2914855480 * b) ** 3
    r, g, bl = 4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.7076147010 * s
    return '#' + ''.join(f'{round(gam(c) * 255):02X}' for c in (r, g, bl))


def ajustar(cor, fundos, alvo):
    """Menor mudança de luminosidade (OKLCH) que atinge o alvo contra todos os fundos."""
    L, C, H = oklch(cor)
    sobe = sum(lum(f) for f in fundos) / len(fundos) < .18          # fundo escuro: clareia; fundo claro: escurece
    for i in range(1, 400):
        n = hexa(max(0, min(1, L + (i if sobe else -i) * .0025)), C, H)
        if all(razao(n, f) >= alvo + .02 for f in fundos):
            return n
    return cor


def blocos(txt):
    claro = re.search(r':root\{(.*?)\n\}', txt, re.S)
    escuro = re.search(r':root\[data-theme="dark"\]\{(.*?)\n\}', txt, re.S)
    return claro, escuro


def tokens(corpo): return dict(re.findall(r'--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})\b', corpo))


def main(aplicar=False):
    txt = ARQ.read_text(encoding='utf-8'); total = 0
    for nome, m in zip(('claro', 'escuro'), blocos(txt)):
        base = tokens(blocos(txt)[0].group(1)); t = dict(base, **tokens(m.group(1)))      # o escuro herda o que não redefine
        trocas = {}
        for texto, fundo, alvo in PARES:
            if texto not in t or fundo not in t: continue
            pior = [f for (x, f, a) in PARES if x == texto and f in t and a == alvo and razao(trocas.get(texto, t[texto]), t[f]) < alvo]
            if fundo in pior and texto not in trocas:
                todos = [t[f] for (x, f, a) in PARES if x == texto and f in t]
                if texto.startswith('on-'):                     # texto sobre cor cheia: quem muda é o fundo? não: avisa
                    print(f'  [{nome}] --{texto} sobre --{fundo}: {razao(t[texto], t[fundo]):.2f} (alvo {alvo}) — rever à mão'); total += 1; continue
                trocas[texto] = ajustar(t[texto], todos, alvo)
        for k, v in trocas.items():
            r0 = min(razao(t[k], t[f]) for (x, f, a) in PARES if x == k and f in t)
            r1 = min(razao(v, t[f]) for (x, f, a) in PARES if x == k and f in t)
            print(f'  [{nome}] --{k}: {t[k]} ({r0:.2f}:1) → {v} ({r1:.2f}:1)'); total += 1
            if aplicar:
                corpo = m.group(1); novo = re.sub(r'(--' + re.escape(k) + r':\s*)#[0-9A-Fa-f]{6}', r'\g<1>' + v, corpo, count=1)
                if novo == corpo and nome == 'escuro':            # o escuro herdava do claro: define no escuro
                    novo = corpo.rstrip() + f'\n  --{k}:{v};   /* v3.0.194: contraste AA no modo escuro */'
                txt = txt.replace(corpo, novo, 1); m = blocos(txt)[0 if nome == 'claro' else 1]
    if aplicar: ARQ.write_text(txt, encoding='utf-8')
    print('pares abaixo do alvo:', total)
    return total


if __name__ == '__main__':
    sys.exit(0 if main('--aplicar' in sys.argv) == 0 or '--aplicar' in sys.argv else 1)
