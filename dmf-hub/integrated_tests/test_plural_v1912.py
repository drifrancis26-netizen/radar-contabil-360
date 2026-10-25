"""v1.9.12 — plural de verdade no lugar de "conta(s)" (revisão better-interface, área de textos)."""
import io
import re
import tokenize
from pathlib import Path

from texto_pt import plur

ROOT = Path(__file__).resolve().parent.parent
MARCA = re.compile(r'[A-Za-zÀ-ÿ]\((?:s|is|es|ões)\)')
JS_ATUAIS = ['conciliar', 'controle', 'razao', 'ecd', 'radar', 'fiscal', 'inicio', 'empresas', 'agentes', 'demonstrativos',
             'pergunte', 'analista', 'nav', 'mascote', 'select']
PY_COM_MENSAGENS = ['agentes_v196', 'pergunte_v197', 'layouts_v197', 'ecd_v198', 'bank_adapters', 'fechamento_v19',
                    'classifier_v109', 'hub_motor_v109', 'controle_v198', 'folha_v199', 'financeiro_unico_v19', 'hub_imports',
                    'hub_v1', 'hub_setup', 'hub_review_v107', 'export_dominio_txt', 'finance_gerente_max',
                    'reconciliation_residual_v108', 'contas_v195']


def test_plur():
    assert plur(1, 'conta', 'contas') == '1 conta'
    assert plur(0, 'conta', 'contas') == '0 contas'
    assert plur(3, 'conta bancária', 'contas bancárias') == '3 contas bancárias'
    assert plur('1', 'nota', 'notas') == '1 nota'
    assert plur(None, 'nota', 'notas') == 'None notas'


def _strings_js(src):
    """Texto dentro de '…', "…" e `…` (sem as expressões ${…})."""
    for m in re.finditer(r"'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"|`(?:[^`\\]|\\.)*`", src):
        yield re.sub(r'\$\{[^{}]*\}', ' ', m.group(0))


def test_telas_sem_plural_improvisado():
    ruins = []
    for n in JS_ATUAIS:
        p = ROOT / 'assets' / f'{n}.js'
        if not p.exists():
            continue
        for s in _strings_js(p.read_text(encoding='utf-8')):
            if MARCA.search(s) and not s.startswith(('/', "'/", '"/')):
                ruins.append(f'{n}.js: {s[:70]}')
    for f in ('fiscal.html', 'conciliar.html', 'empresas.html', 'inicio.html', 'radar.html', 'controle.html', 'razao.html'):
        p = ROOT / f
        if p.exists() and MARCA.search(re.sub(r'<script.*?</script>', '', p.read_text(encoding='utf-8'), flags=re.S)):
            ruins.append(f)
    assert not ruins, ruins


def test_mensagens_do_servidor_sem_plural_improvisado():
    ruins = []
    for n in PY_COM_MENSAGENS:
        p = ROOT / f'{n}.py'
        toks = tokenize.generate_tokens(io.StringIO(p.read_text(encoding='utf-8')).readline)
        for t in toks:
            if t.type == tokenize.STRING or t.type == getattr(tokenize, 'FSTRING_MIDDLE', -1):
                if MARCA.search(t.string) and not t.string.lstrip('rbfRBF').startswith(("r'", 'r"')) and '\\b' not in t.string:
                    ruins.append(f'{n}.py:{t.start[0]}: {t.string[:60]}')
    assert not ruins, ruins
