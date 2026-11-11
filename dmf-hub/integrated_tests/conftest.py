"""v3.0.20: os testes anteriores ao login reforçado entram como administrador sem código de duas etapas.
A política padrão (duas etapas obrigatórias para administrador) é testada em test_conta_v320.py."""
import pytest


@pytest.fixture(autouse=True)
def _duas_etapas_opcional_por_padrao(monkeypatch, request):
    if 'politica_real' not in request.keywords:
        monkeypatch.setenv('SALDOVERA_2FA', 'opcional')
