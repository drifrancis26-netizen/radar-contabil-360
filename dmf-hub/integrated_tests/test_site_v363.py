"""v3.0.63: página comercial (plataforma/site). Conferências estáticas — rodam sem servidor — e as rotas novas."""
import json
import re
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1] / 'plataforma' / 'site'
ASSETS = Path(__file__).resolve().parents[1] / 'assets'
HTML = (SITE / 'index.html').read_text(encoding='utf-8')


def _arquivo(url):
    if url.startswith('/_site/brand/'):
        return ASSETS / url[len('/_site/'):]
    if url.startswith('/_site/'):
        return SITE / url[len('/_site/'):]
    if url.startswith('/assets/'):
        return ASSETS / url[len('/assets/'):]
    return None


def test_todo_arquivo_local_citado_existe():
    urls = set(re.findall(r'(?:src|href|content)="((?:https://saldovera\.com\.br)?/(?:_site|assets)/[^"?#]+)', HTML))
    assert urls
    faltando = [u for u in urls if not _arquivo(u.replace('https://saldovera.com.br', '')).is_file()]
    assert faltando == []


def test_telas_do_tour_existem_e_tem_o_tamanho_das_marcas():
    from PIL import Image
    tour = (SITE / 'tour.js').read_text(encoding='utf-8')
    imgs = set(re.findall(r'"img": "([a-z0-9-]+)"', tour))
    assert {'conc-topo', 'conc-lista', 'prov-xml', 'razao', 'ecd', 'radar', 'dre', 'convenios'} <= imgs
    for n in imgs:
        f = SITE / 'img' / 'tour' / f'{n}.webp'
        assert f.is_file(), n
        w, h = Image.open(f).size
        assert w >= 1600 and w * 9 == h * 16, n                         # as marcas são em pixels de uma tela 1600×900 (16:9)


def test_tour_tem_todas_as_ferramentas_do_menu_v8():
    tour = (SITE / 'tour.js').read_text(encoding='utf-8')
    for nome in ('Conciliação bancária', 'Provisões', 'Fiscal × Contábil', 'Conciliador de Razão', 'Apuração IRPJ e CSLL', 'Auditoria da ECD',
                 'Radar 360', 'Controladoria', 'Demonstrativos', 'Controle de documentos', 'Calendário contábil', 'Agentes', 'Saldovera Saúde'):
        assert f'"nome": "{nome}"' in tour, nome
    assert 'confere com o balancete' not in tour.lower()                 # a prova da conciliação é a do extrato


def test_dados_estruturados_validos_e_iguais_ao_faq():
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', HTML, re.S).group(1))
    tipos = {g['@type'] for g in ld['@graph']}
    assert {'Organization', 'SoftwareApplication', 'FAQPage'} <= tipos
    faq = next(g for g in ld['@graph'] if g['@type'] == 'FAQPage')['mainEntity']
    perguntas = re.findall(r'<details><summary>(.*?)</summary>', HTML)
    assert [q['name'] for q in faq] == perguntas and len(perguntas) >= 8


def test_imagem_de_compartilhamento_no_tamanho_que_as_redes_leem():
    from PIL import Image
    url = re.search(r'<meta property="og:image" content="([^"]+)"', HTML).group(1)
    f = _arquivo(url.replace('https://saldovera.com.br', ''))
    assert f.suffix in ('.jpg', '.png') and Image.open(f).size == (1200, 630)
    assert f.stat().st_size < 300 * 1024                                # o WhatsApp ignora imagem de prévia muito pesada
    for tag in ('og:url', 'og:type', 'og:locale', 'og:image:width', 'twitter:card'):
        assert f'"{tag}"' in HTML, tag
    assert '<link rel="canonical" href="https://saldovera.com.br/">' in HTML


def test_menu_do_celular_whatsapp_flutuante_e_textos():
    assert 'id="menuBt"' in HTML and 'aria-controls="menu"' in HTML and 'id="menu"' in HTML
    assert 'id="zapFlutua"' in HTML and "'zapFlutua'" in (SITE / 'site.js').read_text(encoding='utf-8')
    assert 'Falar comigo' not in HTML and 'Fale comigo' not in HTML and '84 de 84' not in HTML
    assert '"nome": "Provisões"' in (SITE / 'tour.js').read_text(encoding='utf-8')
    secoes = re.findall(r'<section class="(\w+)', HTML)
    assert secoes.index('funcoes') < secoes.index('como')               # o tour vem logo depois dos problemas


def test_sitemap_e_robots():
    pytest.importorskip('fastapi.testclient')
    from fastapi.testclient import TestClient
    import plataforma.app as A
    site = TestClient(A.app, base_url='https://saldovera.com.br')
    r = site.get('/sitemap.xml')
    assert r.status_code == 200 and '<loc>https://saldovera.com.br/</loc>' in r.text
    rb = site.get('/robots.txt').text
    assert 'Sitemap: https://saldovera.com.br/sitemap.xml' in rb and 'Disallow: /_sv/' in rb
