"""Gera os arquivos da marca Saldovera (v3.0.78) em assets/brand/.

Símbolo refinado: quadrado de cantos 13/48, o "S" do saldo em traço único com curvas de raio igual, e o visto âmbar
recortado do S por um contorno da cor do fundo (os dois nunca se encostam, inclusive em 16 px). Nome em Inter
convertido em curvas (não depende da fonte instalada): "saldo" semibold + "vera" bold âmbar escuro.
Uso: python ferramentas/marca.py
"""
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

RAIZ = Path(__file__).resolve().parents[1]
FONTES = RAIZ / 'assets' / 'fonts'
SAIDA = RAIZ / 'assets' / 'brand'
PETROLEO, NOITE, TINTA, AMBAR, AMBAR_TXT = '#0F4C5C', '#0A3440', '#12242B', '#F2A541', '#B56E0E'

S = 'M31.6 12H19.4a5.6 5.6 0 0 0 0 11.2h9.2a5.6 5.6 0 0 1 0 11.2H12.4'
VISTO = 'M28.2 31.6l4 4 8-8.8'


def simbolo(fundo=PETROLEO, traco='#FFFFFF', visto=AMBAR, rx=13, dx=0, dy=0):
    return (f'<g transform="translate({dx} {dy})"><rect width="48" height="48" rx="{rx}" fill="{fundo}"/>'
            f'<path d="{S}" fill="none" stroke="{traco}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{VISTO}" fill="none" stroke="{fundo}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{VISTO}" fill="none" stroke="{visto}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>')


def texto(fonte, s, x, y, tamanho, track=0.0):
    f = TTFont(str(FONTES / fonte))
    upm = f['head'].unitsPerEm
    cmap, gs, hmtx = f.getBestCmap(), f.getGlyphSet(), f['hmtx']
    esc = tamanho / upm
    d, cx = [], x
    for ch in s:
        g = cmap.get(ord(ch))
        if not g:
            continue
        pen = SVGPathPen(gs)
        gs[g].draw(TransformPen(pen, (esc, 0, 0, -esc, cx, y)))
        d.append(pen.getCommands())
        cx += hmtx[g][0] * esc + track
    return ' '.join(d), cx


def logo(nome='saldovera-logo.svg', claro=True, mono=False, auditor=False, tagline=True):
    tinta = TINTA if claro else '#FFFFFF'
    vera = (TINTA if claro else '#FFFFFF') if mono else (AMBAR_TXT if claro else AMBAR)
    sim = simbolo(fundo=PETROLEO if claro else '#FFFFFF', traco='#FFFFFF' if claro else PETROLEO,
                  visto=(TINTA if mono else AMBAR) if claro else (PETROLEO if mono else AMBAR), dx=4, dy=8)
    d1, x = texto('Inter-SemiBold.woff', 'saldo', 64, 38, 27, -0.5)
    d2, x2 = texto('Inter-Bold.woff', 'vera', x + 0.5, 38, 27, -0.5)
    partes = [f'<path d="{d1}" fill="{tinta}"/>', f'<path d="{d2}" fill="{vera}"/>']
    w = int(x2) + 10
    if auditor:
        d3, x3 = texto('Inter-SemiBold.woff', 'AUDITOR', x2 + 18, 33.5, 11.5, 1.2)
        partes.append(f'<rect x="{x2 + 10:.1f}" y="19" width="{x3 - x2 - 2:.1f}" height="21" rx="10.5" fill="none" stroke="{AMBAR if not claro else AMBAR_TXT}" stroke-width="1.6"/>')
        partes.append(f'<path d="{d3}" fill="{AMBAR if not claro else AMBAR_TXT}"/>')
        w = int(x3) + 14
    elif tagline:
        d4, x4 = texto('Inter-Medium.woff', 'o saldo que confere', 65, 54, 10.5, 0.35)
        partes.append(f'<path d="{d4}" fill="{tinta}" opacity=".66"/>')
        w = max(w, int(x4) + 8)
    fundo = '' if claro else f'<rect width="{w}" height="64" fill="{NOITE}"/>'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 64" width="{w}" height="64" role="img" aria-label="Saldovera{" Auditor" if auditor else ""}">'
           f'<title>Saldovera{" Auditor" if auditor else " — o saldo que confere"}</title>{fundo}{sim}{"".join(partes)}</svg>')
    (SAIDA / nome).write_text(svg, encoding='utf-8')


def icone(nome, **k):
    (SAIDA / nome).write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="48" height="48" role="img" aria-label="Saldovera">'
                              f'<title>Saldovera</title>{simbolo(**k)}</svg>', encoding='utf-8')


def painel():
    """Painel decorativo da tela Entrar (lado esquerdo em telas largas): noite petróleo, S gigante em filigrana e frase da marca."""
    W, H = 720, 960
    d1, x = texto('Inter-SemiBold.woff', 'saldo', 126, 112, 34, -0.6)
    d2, _ = texto('Inter-Bold.woff', 'vera', x + 0.5, 112, 34, -0.6)
    f1, _ = texto('SourceSerif4-Display-Medium.woff', 'O saldo', 64, 560, 76, -1.2)
    f2, _ = texto('SourceSerif4-Display-Medium.woff', 'que confere.', 64, 648, 76, -1.2)
    l1, _ = texto('Inter-Regular.woff', 'Conciliação, fechamento e auditoria com evidência,', 66, 722, 19, 0)
    l2, _ = texto('Inter-Regular.woff', 'empresa por empresa. Nada é lançado sem aprovação.', 66, 752, 19, 0)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMinYMid slice" aria-hidden="true">'
           f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0F4C5C"/><stop offset="1" stop-color="{NOITE}"/></linearGradient></defs>'
           f'<rect width="{W}" height="{H}" fill="url(#g)"/>'
           f'<g transform="translate(250 150) scale(10.5)" opacity=".07"><path d="{S}" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>'
           f'<g transform="translate(250 150) scale(10.5)" opacity=".5"><path d="{VISTO}" fill="none" stroke="{AMBAR}" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></g>'
           f'{simbolo(fundo="#FFFFFF", traco=PETROLEO, dx=64, dy=76)}'
           f'<path d="{d1}" fill="#fff"/><path d="{d2}" fill="{AMBAR}"/>'
           f'<path d="{f1}" fill="#fff"/><path d="{f2}" fill="#fff"/>'
           f'<path d="{l1}" fill="#D5E4E7" opacity=".85"/><path d="{l2}" fill="#D5E4E7" opacity=".85"/></svg>')
    (SAIDA / 'saldovera-painel.svg').write_text(svg, encoding='utf-8')


if __name__ == '__main__':
    painel()
    icone('saldovera-simbolo.svg'); icone('favicon.svg', rx=11)
    icone('saldovera-simbolo-branco.svg', fundo='#FFFFFF', traco=PETROLEO)
    icone('saldovera-simbolo-mono.svg', fundo=TINTA, traco='#FFFFFF', visto='#FFFFFF')
    icone('saldovera-auditor-simbolo.svg', fundo=NOITE, traco='#FFFFFF')
    logo('saldovera-logo.svg'); logo('saldovera-logo-negativo.svg', claro=False); logo('saldovera-logo-mono.svg', mono=True)
    logo('saldovera-auditor.svg', auditor=True); logo('saldovera-auditor-negativo.svg', claro=False, auditor=True)
    print('ok')
