"""v3.0.191: guia visual (doc 54). O produto é universal: as telas dizem "sistema contábil"; o leitor de relatórios
continua reconhecendo os arquivos pelo texto que eles trazem."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
TELAS = [p for p in list(RAIZ.glob('*.html')) + list((RAIZ / 'assets').glob('*.js'))
         if p.name not in ('cadastros.html', 'index.html', 'app.js', 'app360.js')]


def test_telas_nao_citam_o_sistema_de_um_fornecedor():
    ruins = []
    for p in TELAS:
        for n, linha in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
            if re.match(r'\s*(//|/\*|\*)', linha):
                continue
            if re.search(r"\b(n[ao]|d[ao]|à|ao|pel[ao]|para [ao]) Domínio\b|Arquivo Domínio|[Cc]ódigo Domínio", linha):
                ruins.append(f'{p.name}:{n}')
    assert not ruins, ruins[:10]


def test_leitor_continua_reconhecendo_o_relatorio():
    assert 'Layout Balancete Domínio não identificado' in (RAIZ / 'assets' / 'app360.js').read_text(encoding='utf-8')


def test_lancamentos_viram_cartoes_em_tela_estreita_e_avisos_nao_cobrem_a_tabela():
    css = (RAIZ / 'assets' / 'conciliar.css').read_text(encoding='utf-8')
    assert '@media (max-width:700px){\n  table.lanc{display:block' in css and 'grid-template-areas:"sel d d v"' in css
    saud = (RAIZ / 'assets' / 'saudacao.js').read_text(encoding='utf-8')
    assert '1.3)' not in saud and "(|inicio|empresa|empresas|carteira)" in saud       # sem quique; só nas telas de entrada
    assert 'na-barra' in (RAIZ / 'assets' / 'ajuda.js').read_text(encoding='utf-8')
    assert '--shadow-card:none' in (RAIZ / 'assets' / 'padrao.css').read_text(encoding='utf-8')   # borda OU sombra


def test_movimento_das_referencias_v3192():
    css = (RAIZ / 'assets' / 'padrao.css').read_text(encoding='utf-8')
    for k in ('--ease-chegada:cubic-bezier(.16,1,.3,1)', '::selection', '@keyframes svChega', 'prefers-reduced-motion:reduce'):
        assert k in css
    js = (RAIZ / 'assets' / 'movimento.js').read_text(encoding='utf-8')
    assert 'el.textContent = fim' in js and 'prefers-reduced-motion' in js      # o texto final é o da tela; respeita reduzir movimento
    assert '/assets/movimento.js' in (RAIZ / 'assets' / 'nav.js').read_text(encoding='utf-8')
    assert (RAIZ / 'REFERENCIAS_VISUAIS.md').exists()


def test_confirmacao_propria_v3193():
    js = (RAIZ / 'assets' / 'confirma.js').read_text(encoding='utf-8')
    assert 'window.SVConfirma' in js and "d.close('nao')" in js and 'window.confirm(texto)' in js     # sem <dialog>, cai na nativa
    nav = (RAIZ / 'assets' / 'nav.js').read_text(encoding='utf-8')
    assert '/assets/confirma.js' in nav and 'SVConfirma.provisoria = true' in nav                       # nunca fica sem confirmação
    usados = [p.name for p in (RAIZ / 'assets').glob('*.js') if 'await SVConfirma(' in p.read_text(encoding='utf-8')]
    assert len(usados) >= 12
    for nome in usados:                                   # toda tela que usa carrega o nav.js (que injeta a confirmação)
        for h in RAIZ.glob('*.html'):
            t = h.read_text(encoding='utf-8')
            if f'assets/{nome}' in t:
                assert 'assets/nav.js' in t, (h.name, nome)


def test_tokens_passam_no_contraste_v3194():
    import importlib.util
    spec = importlib.util.spec_from_file_location('ct', RAIZ / 'ferramentas' / 'contraste_tokens.py')
    ct = importlib.util.module_from_spec(spec); spec.loader.exec_module(ct)
    assert ct.main() == 0            # nenhum par texto/fundo dos tokens abaixo do alvo, no claro e no escuro
    nav = (RAIZ / 'assets' / 'nav.js').read_text(encoding='utf-8')
    assert 'viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"' in nav   # traço único dos ícones
