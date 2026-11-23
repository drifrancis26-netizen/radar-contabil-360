"""v3.0.188: padrão visual único carregado em todas as telas do escritório (nav.js injeta padrao.css por último)."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def test_padrao_carregado_e_so_aparencia():
    nav = (RAIZ / 'assets' / 'nav.js').read_text(encoding='utf-8')
    assert "/assets/padrao.css" in nav and nav.index('/assets/padrao.css') > nav.index('/assets/refino.css')
    css = (RAIZ / 'assets' / 'padrao.css').read_text(encoding='utf-8')
    for k in ('--r-card', '--shadow-card', 'thead th', '--campo-h', ':not(.picker *)'):
        assert k in css
    assert 'display:none' not in css.replace(' ', '')        # padrão não esconde nada da tela


def test_botao_pergunte_sem_mascote_tem_icone():
    js = (RAIZ / 'assets' / 'pergunte.js').read_text(encoding='utf-8')
    assert 'ICO_PERG' in js and "SVMascote.cabeca(30)) || ICO_PERG" in js
