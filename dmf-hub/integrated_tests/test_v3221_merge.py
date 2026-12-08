"""v3.0.221 — testes do merge UI/UX + v3.0.220 e da correção do versao.txt.

- versao.txt acompanha o pacote (3.0.221) e /api/health lê a versão na hora.
- GET /configuracoes existe (antes: Not Found) e serve o hub.
- nav.js tem a entrada Configurações e injeta sv_ui.css / sv_ui.js.
- vigia.reconciliar_versao() recria versao.txt quando ele falta (autocura da
  instalação que aplicou a v3.0.220 com o vigia velho).
Dados fictícios; nenhum teste toca na instalação viva nem em dados reais.
"""
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)

TMP = tempfile.mkdtemp()
os.environ['DMF_DATA_DIR'] = TMP


def _carregar_vigia():
    spec = importlib.util.spec_from_file_location('vigia221', os.path.join(RAIZ, 'vigia_saldovera.py'))
    vigia = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vigia)
    return vigia


def test_pacote_traz_versao_txt_3_0_221():
    v = (Path(RAIZ) / 'versao.txt').read_text(encoding='utf-8').strip()
    assert v == '3.0.221', v


def test_health_le_versao_na_hora():
    import server
    assert server._versao() == '3.0.221'
    # o arquivo muda depois de o servidor subir e a leitura acompanha (v3.0.220 lia
    # uma só vez, na importação, e o vigia confiava nesse valor defasado)
    (Path(RAIZ) / 'versao.txt').write_text('3.0.219\n', encoding='utf-8')
    try:
        assert server._versao() == '3.0.219'
    finally:
        (Path(RAIZ) / 'versao.txt').write_text('3.0.221\n', encoding='utf-8')
    assert server._versao() == '3.0.221'


def test_rota_configuracoes_existe_e_health_diz_3_0_221():
    import server
    from fastapi.testclient import TestClient
    c = TestClient(server.app, raise_server_exceptions=False)
    r = c.get('/api/health', headers={'Host': 'localhost'})
    assert r.status_code == 200, r.text
    assert r.json()['versao'] == '3.0.221', r.text
    r = c.get('/configuracoes', headers={'Host': 'localhost'})
    assert r.status_code == 200, r.text
    assert 'Configurações · Saldovera' in r.text
    assert 'data-active="configuracoes"' in r.text


def test_nav_tem_configuracoes_e_carrega_sv_ui():
    nav = (Path(RAIZ) / 'assets' / 'nav.js').read_text(encoding='utf-8')
    assert "['configuracoes', 'Configurações', '/configuracoes']" in nav
    assert "configuracoes: 'Configurações'" in nav
    assert "/assets/sv_ui.css" in nav and "/assets/sv_ui.js" in nav
    assert (Path(RAIZ) / 'assets' / 'sv_ui.css').exists()
    assert (Path(RAIZ) / 'assets' / 'sv_ui.js').exists()
    assert (Path(RAIZ) / 'configuracoes.html').exists()


def test_vigia_recria_versao_txt_quando_falta():
    vigia = _carregar_vigia()
    raiz = Path(tempfile.mkdtemp())
    (raiz / 'atualizacao').mkdir()
    (raiz / 'ATUALIZACAO_v3_0_220_LEIA_PRIMEIRO.txt').write_text('x', encoding='utf-8')
    vigia.RAIZ = raiz
    vigia.PASTA = raiz / 'atualizacao'
    vigia.APLICADOS = raiz / 'atualizacao' / 'aplicados'
    vigia.LOG = raiz / 'atualizacao' / 'vigia.log'
    vigia.STATUS = raiz / 'atualizacao' / 'status.json'
    vigia.VERSAO_ARQ = raiz / 'versao.txt'
    assert not (raiz / 'versao.txt').exists()
    vigia.reconciliar_versao()
    assert (raiz / 'versao.txt').read_text(encoding='utf-8').strip() == '3.0.220'
    # não sobrescreve um versao.txt existente
    (raiz / 'versao.txt').write_text('3.0.221\n', encoding='utf-8')
    vigia.reconciliar_versao()
    assert (raiz / 'versao.txt').read_text(encoding='utf-8').strip() == '3.0.221'
