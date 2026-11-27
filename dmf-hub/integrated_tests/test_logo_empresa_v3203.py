"""v3.0.203 — logo da empresa para o Book de Resultados. Dados fictícios."""
import base64
from pathlib import Path

from test_folha_lanc_v3199 import CID, amb  # noqa: F401

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
RAIZ = Path(__file__).resolve().parents[1]


def test_logo_grava_le_troca_e_apaga(amb):
    import hub_api
    c, h = amb
    L = f'/api/v22/company/{CID}/logo'
    assert c.get(L).status_code == 404
    assert c.post(L, files={'file': ('l.png', PNG, 'image/png')}).status_code in (401, 403)          # sem o cabeçalho de gravação
    assert c.post(L, files={'file': ('l.txt', b'texto', 'text/plain')}, headers=h).status_code == 422
    assert c.post(L, files={'file': ('l.png', PNG + b'0' * (600 * 1024), 'image/png')}, headers=h).status_code == 413
    r = c.post(L, files={'file': ('l.png', PNG, 'image/png')}, headers=h)
    assert r.status_code == 200 and r.json()['tipo'] == 'png'
    g = c.get(L)
    assert g.status_code == 200 and g.content == PNG and g.headers['content-type'] == 'image/png'
    assert (hub_api.STORE / 'logos' / f'{CID}.png').is_file()                                         # fica na pasta de dados
    jpg = b'\xff\xd8\xff\xe0' + b'0' * 40
    assert c.post(L, files={'file': ('l.jpg', jpg, 'image/jpeg')}, headers=h).json()['tipo'] == 'jpg'
    assert c.get(L).headers['content-type'] == 'image/jpeg' and not (hub_api.STORE / 'logos' / f'{CID}.png').exists()
    assert c.get('/api/v22/company/company_99999999000199/logo').status_code in (403, 404)          # outra empresa não enxerga
    assert c.get('/api/v22/logos').json()['ids'] == [CID]                                             # v3.0.204: quem tem logo
    assert c.delete(L, headers=h).json()['havia'] is True and c.get(L).status_code == 404
    assert c.get('/api/v22/logos').json()['ids'] == []


def test_book_usa_o_logo_so_quando_existe_e_e_imagem():
    js = (RAIZ / 'assets' / 'controladoria_book.js').read_text(encoding='utf-8')
    assert "data:image\\/(png|jpeg);base64," in js and 'class="lg"' in js and 'clip-path="url(#lgc)"' in js
    assert '<circle cx="1090" cy="150" r="5" fill="#F2A541"/>' in js                                 # sem logo, a capa de sempre
    html = (RAIZ / 'controladoria.html').read_text(encoding='utf-8')
    assert 'id="pLogoArq"' in html and 'id="pLogoTira"' in html
    assert 'logo: S.logo' in (RAIZ / 'assets' / 'controladoria.js').read_text(encoding='utf-8')
