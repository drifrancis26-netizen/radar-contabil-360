"""v3.0.99: link de convite/senha nunca sai como localhost ou IP quando há domínio público."""
import pytest

pytest.importorskip('fastapi')

import conta_v320 as C  # noqa: E402


class _R:
    def __init__(self, host):
        self.headers = {'host': host}
        self.base_url = f'http://{host}/'


def test_admin_no_servidor_gera_link_publico(monkeypatch):
    monkeypatch.delenv('SALDOVERA_URL', raising=False)
    monkeypatch.setenv('SALDOVERA_HOSTS', 'app.exemplo.com.br,localhost,127.0.0.1')
    assert C.base_url(_R('localhost:8501')) == 'https://app.exemplo.com.br'
    assert C.base_url(_R('127.0.0.1:8501')) == 'https://app.exemplo.com.br'
    assert C.base_url(_R('app.exemplo.com.br')) == 'https://app.exemplo.com.br'


def test_sem_dominio_publico_usa_o_endereco_do_pedido(monkeypatch):
    monkeypatch.delenv('SALDOVERA_URL', raising=False)
    monkeypatch.setenv('SALDOVERA_HOSTS', 'localhost,127.0.0.1')
    assert C.base_url(_R('localhost:8501')) == 'http://localhost:8501'
