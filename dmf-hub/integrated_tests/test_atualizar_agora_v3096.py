"""v3.0.96: 'Atualizar agora' do administrador — o vigia para de esperar o sistema ficar sem uso e instala já."""
import time

import vigia_saldovera as V


def test_pedido_do_administrador_interrompe_a_espera(tmp_path, monkeypatch):
    monkeypatch.setattr(V, 'AGORA', tmp_path / 'atualizar_agora.txt')
    monkeypatch.setattr(V, 'STATUS', tmp_path / 'status.json')
    monkeypatch.setattr(V, 'saude', lambda *a: {'ocioso_s': 5})          # sempre alguém usando
    (tmp_path / 'atualizar_agora.txt').write_text('admin@escritorio.test 10:35', encoding='utf-8')
    t = time.time()
    motivo = V.esperar_sem_uso()
    assert motivo == 'pedido do administrador (admin@escritorio.test 10:35)' and time.time() - t < 2
    assert not (tmp_path / 'atualizar_agora.txt').exists()               # o pedido vale uma vez


def test_sem_pedido_continua_esperando_sem_uso(tmp_path, monkeypatch):
    monkeypatch.setattr(V, 'AGORA', tmp_path / 'atualizar_agora.txt')
    monkeypatch.setattr(V, 'STATUS', tmp_path / 'status.json')
    monkeypatch.setattr(V, 'saude', lambda *a: {'ocioso_s': 999})        # parado: segue a regra antiga
    assert V.esperar_sem_uso() == 'sem uso'


def test_tela_e_rotas():
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    h = (raiz / 'usuarios.html').read_text(encoding='utf-8')
    assert 'id="cardAtu" hidden' in h and "/api/v21/atualizacao/agora" in h
    u = (raiz / 'usuarios_v210.py').read_text(encoding='utf-8')
    assert "@router.post('/api/v21/atualizacao/agora')" in u and 'exige(req, admin=True)' in u.split("def atualizacao_agora")[1][:200]
