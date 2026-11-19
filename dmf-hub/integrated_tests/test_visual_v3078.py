"""v3.0.78 — renovação visual: marca vetorial, refino comum carregado em todas as telas, movimento reduzido respeitado."""
from pathlib import Path
import xml.etree.ElementTree as ET

RAIZ = Path(__file__).resolve().parents[1]
A = RAIZ / 'assets'


def test_marca_vetorial_valida_sem_fonte_externa():
    for n in ('saldovera-logo', 'saldovera-logo-negativo', 'saldovera-logo-mono', 'saldovera-simbolo', 'saldovera-simbolo-branco',
              'saldovera-simbolo-mono', 'favicon', 'saldovera-auditor', 'saldovera-auditor-negativo', 'saldovera-auditor-simbolo', 'saldovera-painel'):
        s = (A / 'brand' / f'{n}.svg').read_text(encoding='utf-8')
        ET.fromstring(s)                       # XML válido
        assert '<text' not in s                # nome em curvas: não depende da fonte instalada no computador
    for n in ('favicon.ico', 'favicon-32.png', 'apple-touch-icon.png', 'saldovera-simbolo-512.png'):
        assert (A / 'brand' / n).stat().st_size > 200


def test_refino_em_todas_as_telas():
    assert '/assets/refino.css' in (A / 'nav.js').read_text(encoding='utf-8')
    for f in ['entrar.html', 'auditor.html', 'workspace.html', *sorted(str(p.relative_to(RAIZ)) for p in (RAIZ / 'plataforma' / 'telas').glob('*.html'))]:
        assert '/assets/refino.css' in (RAIZ / f).read_text(encoding='utf-8'), f


def test_refino_preserva_cores_e_respeita_movimento_reduzido():
    css = (A / 'refino.css').read_text(encoding='utf-8')
    assert 'prefers-reduced-motion:reduce' in css and 'forced-colors' in css and 'tabular-nums' in css
    for t in ('--brand:', '--accent:', '--ink:', '--bg:', '--font:'):   # cores e fontes continuam só em dmf_ds.css
        assert t not in css


def test_auditor_assinatura_propria():
    h = (RAIZ / 'auditor.html').read_text(encoding='utf-8')
    assert 'aud-selo' in h and 'saldovera-auditor-simbolo.svg' in h


def test_ux_ocupado_nao_toca_disabled():
    js = (A / 'ux.js').read_text(encoding='utf-8')
    assert 'sv-ocupado' in js and 'aria-busy' in js and '.disabled =' not in js
    assert "nav.type === 'back_forward'" in js


def test_v3079_carteira_recortes_e_conciliacao_debito_credito():
    js = (A / 'empresas.js').read_text(encoding='utf-8')
    assert "sv.carteira" in js and 'co-chip' in js and 'ArrowDown' in js and 'co-esq' in js
    assert 'id="chips"' in (RAIZ / 'empresas.html').read_text(encoding='utf-8')
    cj = (A / 'conciliar.js').read_text(encoding='utf-8')
    assert '<th colspan="2">Contrapartida</th>' not in cj and cj.count('<th>Débito</th><th>Crédito</th>') >= 2
    assert 'position:sticky;top:120px' in (A / 'conciliar.css').read_text(encoding='utf-8')


def test_v3080_menu_lateral():
    js = (A / 'nav.js').read_text(encoding='utf-8')
    css = (A / 'shell.css').read_text(encoding='utf-8')
    assert "className = 'sv-lado'" in js and "store('sv.lado'" in js and 'SV_FERRAMENTAS_OFF' in js
    assert '(min-width: 900px)' in js and '@media (min-width:900px)' in css      # abaixo disso continua a barra de cima
    assert '.sv-lateral body{padding-left:var(--lado)}' in css and '@media print{.sv-lado{display:none!important}' in css


def test_v3081_painel_proximo_passo_e_fechamento_em_cartoes():
    js = (A / 'inicio.js').read_text(encoding='utf-8')
    assert "getElementById" in js or "$('prox')" in js
    assert 'px-ir' in js and 'Resolver agora' in js and "i.status === 'divergente'" in js
    assert 'id="prox"' in (RAIZ / 'inicio.html').read_text(encoding='utf-8')
    assert '.closing .ledger:not(.sf) .ledger-diff:has(strong.zero)' in (A / 'conciliar.css').read_text(encoding='utf-8')


def test_v3082_sistema_comum_das_telas():
    css = (A / 'telas.css').read_text(encoding='utf-8')
    js = (A / 'nav.js').read_text(encoding='utf-8')
    assert '/assets/telas.css' in js and 'sv-tl-ic' in js and 'window.SV_ICO' in js
    for sel in ('.sv-tl-ic', '.rz-empty', '.pv-vazio', '.ecd-vazio', '.kpis .kpi', '.fx-side input'):
        assert sel in css
    for t in ('--brand:', '--accent:', '--font:'):                # tokens só em dmf_ds.css
        assert t not in css
    cc = (A / 'conciliar.css').read_text(encoding='utf-8')
    assert 'table.lanc td.act{white-space:normal;width:1%}' in cc


def test_v3083_razao_e_controladoria():
    rj = (A / 'razao.js').read_text(encoding='utf-8')
    assert "$('rzProx')" in rj and 'Revisar sugestões' in rj and 'Marcar como revisada' in rj
    assert 'id="rzProx"' in (RAIZ / 'razao.html').read_text(encoding='utf-8')
    cj = (A / 'controladoria.js').read_text(encoding='utf-8')
    assert 'function leitura(m, ant)' in cj and '${leitura(m, ant)}' in cj
    assert '.lh-nums .open' in (A / 'razao.css').read_text(encoding='utf-8')


def test_v3084_provisoes_e_radar():
    pj = (A / 'provisao_mv.js').read_text(encoding='utf-8')
    assert 'pv-prox' in pj and 'data-pxs' in pj and "$('mvGerar').click()" in pj
    pc = (A / 'provisao.css').read_text(encoding='utf-8')
    assert '#mvKpis:not([hidden])' in pc and '#mvKpis .pv-prox' in pc
    assert '.al-top{flex-direction:column-reverse' in (A / 'radar.css').read_text(encoding='utf-8')


def test_v3086_pular_conteudo_nao_reusa_id_das_telas():
    """O atalho 'Pular para o conteúdo' não pode dar ao <main> um id que alguma tela já usa (a Apuração usa #conteudo)."""
    import re
    js = (A / 'nav.js').read_text(encoding='utf-8')
    novo = re.search(r"if \(!m\.id\) m\.id = '([^']+)'", js).group(1)
    for f in RAIZ.glob('*.html'):
        assert f'id="{novo}"' not in f.read_text(encoding='utf-8'), f.name
    for f in A.glob('*.js'):
        assert f"$('{novo}')" not in f.read_text(encoding='utf-8') and f"getElementById('{novo}')" not in f.read_text(encoding='utf-8'), f.name


def test_v3087_listas_grandes_nao_redesenham_tudo_a_cada_clique():
    """Razão: clicar numa linha usa marcar() (só atributos). Conciliação linha a linha: marcar só refaz a barra.
    Medido com 5 mil lançamentos no Razão e 900 no extrato, CPU 4x mais lenta: 3,2 s → 0,23 s e 1,5 s → 0,16 s por clique."""
    import re
    rj = (A / 'razao.js').read_text(encoding='utf-8')
    corpo = re.search(r'function clickRow\(li, ev\) \{(.*?)\n  \}', rj, re.S).group(1)
    assert 'marcar(); tray();' in corpo and 'render()' not in corpo.split('if (x.conciliacao)')[1]
    assert 'content-visibility:auto' in (A / 'razao.css').read_text(encoding='utf-8')
    cj = (A / 'conciliar.js').read_text(encoding='utf-8')
    sync = re.search(r'function syncBtn\(\) \{(.*?)\n  \}', cj, re.S).group(1)
    assert "S.view === 'grupos'" in sync and 'barraAcao(' in sync and 'wireBarra(p)' in sync
    assert cj.count("$('bulkFill')") == 1 and 'wireBarra(p);' in cj.split('function wirePanel()')[1][:80]


def test_v3087_toda_tela_tem_area_principal():
    for f in RAIZ.glob('*.html'):
        if f.name in ('index.html', 'index_fiscal_legacy.html') or 'nav.js' not in (h := f.read_text(encoding='utf-8')):
            continue
        assert '<main' in h or 'role="main"' in h, f.name


def test_v3181_entrar_painel_em_html_sem_frase():
    """v3.0.181: o painel da entrada é HTML (logo, saudação pela hora e três pontos), sem a frase aposentada; a logo não leva frase."""
    css = (A / 'refino.css').read_text(encoding='utf-8')
    assert 'body.sv-entrar::before' not in css and '.ent-painel{display:none}' in css and 'saldovera-painel.svg' not in css
    h = (RAIZ / 'entrar.html').read_text(encoding='utf-8')
    assert 'class="ent-painel"' in h and 'id="entOla"' in h and 'id="verSenha"' in h and 'id="caps"' in h
    assert 'saldovera-logo-painel.svg' in h and 'que confere' not in h
    for f in ('saldovera-logo.svg', 'saldovera-logo-negativo.svg', 'saldovera-logo-mono.svg', 'saldovera-logo-painel.svg', 'saldovera-logo-limpo.svg'):
        svg = (A / 'brand' / f).read_text(encoding='utf-8')
        assert 'que confere' not in svg and 'opacity=".66"' not in svg


def test_v3088_cartao_email_para_convites():
    h = (RAIZ / 'usuarios.html').read_text(encoding='utf-8')
    assert 'id="cardEmail" hidden' in h and "api('/api/v21/email')" in h and "/api/v21/email/teste" in h
    assert 'myaccount.google.com/apppasswords' in h and 'E-mail para convites' in h
    import re
    assert re.search(r'#cardEmail \[hidden\][^{]*\{display:none!important\}', (A / 'conta.css').read_text(encoding='utf-8'))


def test_v3182_redesenho_nao_pisca():
    """aria-busy marca redesenho (Controladoria) e botões ocupados: não pode apagar o texto; a entrada anima só na abertura."""
    css = (A / 'shell.css').read_text(encoding='utf-8')
    assert '[aria-busy=true]{' not in css and '.sv-esqueleto{' in css and 'html.sv-pronto main' in css
    assert "classList.add('sv-pronto')" in (A / 'theme.js').read_text(encoding='utf-8')
