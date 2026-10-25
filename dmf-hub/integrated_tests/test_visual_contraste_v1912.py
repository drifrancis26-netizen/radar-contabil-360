"""v1.9.12 — contraste dos tokens de cor (WCAG 1.4.3 / 1.4.11), revisão better-interface.

Texto de status (âmbar, verde) precisa de 4,5:1 sobre os fundos em que aparece; texto e ícones sobre preenchimento da
marca, do vermelho e do verde usam --on-brand / --on-neg / --on-pos, que trocam de cor no tema escuro.
"""
import re
from pathlib import Path

import pytest

ASSETS = Path(__file__).resolve().parent.parent / 'assets'


def _tokens():
    css = (ASSETS / 'dmf_ds.css').read_text(encoding='utf-8')
    claro = css[css.index(':root{'):css.index('}', css.index(':root{'))]
    escuro = css[css.index(':root[data-theme="dark"]{'):]
    escuro = escuro[:escuro.index('}')]
    ler = lambda bloco: dict(re.findall(r'--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})', bloco))
    c = ler(claro)
    e = dict(c); e.update(ler(escuro))
    return c, e


def _lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def razao(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


PARES_TEXTO = [('warn', 'bg'), ('warn', 'warn-soft'), ('warn', 'surface'), ('warn', 'surface-2'),
               ('pos', 'bg'), ('pos', 'pos-soft'), ('pos', 'surface'), ('pos', 'surface-2'),
               ('neg', 'bg'), ('neg', 'neg-soft'), ('neg', 'surface'),
               ('muted', 'surface-3'), ('muted', 'bg'), ('muted', 'surface'),
               ('up', 'up-soft'), ('up', 'surface'), ('down', 'down-soft'), ('down', 'surface'),
               ('on-brand', 'brand'), ('on-neg', 'neg'), ('on-pos', 'pos'), ('on-solid', 'solid')]


@pytest.mark.parametrize('tema', ['claro', 'escuro'])
def test_pares_de_texto_passam_4_5(tema):
    c, e = _tokens()
    t = c if tema == 'claro' else e
    falhas = [(f, b, round(razao(t[f], t[b]), 2)) for f, b in PARES_TEXTO if razao(t[f], t[b]) < 4.5]
    assert not falhas, falhas


def test_sem_branco_fixo_sobre_preenchimento_de_cor():
    ruins = []
    for css in ASSETS.glob('*.css'):
        for regra in re.findall(r'[^{}]+\{[^}]*\}', css.read_text(encoding='utf-8')):
            if re.search(r'background:\s*var\(--(brand|neg|pos)\b', regra) and re.search(r'color:\s*(#fff\b|#ffffff\b|white\b)', regra, re.I):
                ruins.append(f'{css.name}: {regra.strip()[:80]}')
    assert not ruins, ruins


def test_atencao_dos_indices_usa_o_ambar_da_marca():
    css = (ASSETS / 'radar.css').read_text(encoding='utf-8')
    assert '.ind.q.t-a{--ic:var(--warn);--ic-soft:var(--warn-soft)}' in css


TELAS_ATUAIS = ['shell', 'empresas', 'inicio', 'conciliar', 'controle', 'radar', 'razao', 'demonstrativos', 'fiscal', 'ecd', 'agentes']


def test_texto_nao_usa_o_cinza_decorativo():
    """--faint (2,6:1) é para linhas e enfeites; texto e ícones de controle usam --muted."""
    ruins = [f'{n}.css' for n in TELAS_ATUAIS
             if re.search(r'(?<![-\w])color:var\(--faint\)', (ASSETS / f'{n}.css').read_text(encoding='utf-8'))]
    assert not ruins, ruins


# ---------------------------------------------------------------- texto cortado, janela estreita e selos
def _css(nome):
    return (ASSETS / nome).read_text(encoding='utf-8')


def test_legenda_dos_cartoes_do_radar_nao_e_cortada():
    regra = re.search(r'\.kpi-foot\{[^}]*\}', _css('radar.css')).group(0)
    assert 'nowrap' not in regra and 'overflow:hidden' not in regra and 'flex-wrap:wrap' in regra


def test_janela_estreita_quebra_linha_em_vez_de_estourar():
    assert '.ct-tools{display:flex;flex-wrap:wrap;' in _css('conciliar.css')
    assert '.rules-box{max-width:100%;overflow-x:auto}' in _css('conciliar.css')
    assert 'minmax(min(320px,100%),1fr)' in _css('radar.css')
    regra = re.search(r'\.al-kind\{[^}]*\}', _css('radar.css')).group(0)
    assert 'nowrap' not in regra and 'min-width:0' in regra


def test_selos_usam_o_menor_tamanho_da_escala():
    assert re.search(r'\.ind-sit\{[^}]*font-size:var\(--fs-xs\)', _css('radar.css'))
    assert re.search(r'\.al-kind\{[^}]*font-size:var\(--fs-xs\)', _css('radar.css'))
    assert 'font:600 var(--fs-xs)/1 var(--font)' in (ASSETS / 'mascote.js').read_text(encoding='utf-8')


def test_sem_transition_all_nas_telas_atuais():
    ruins = [n for n in TELAS_ATUAIS if re.search(r'transition:\s*all\b', _css(f'{n}.css'))]
    assert not ruins, ruins


def test_painel_mostra_uma_conta_por_linha_no_saldo_do_banco():
    py = (ASSETS.parent / 'fechamento_v19.py').read_text(encoding='utf-8')
    assert """st['saldo_banco'] = ('ok', '\\n'.join(""" in py
    js = (ASSETS / 'inicio.js').read_text(encoding='utf-8')
    assert "esc(i.detalhe).replace(/\\n/g, '<br>')" in js
