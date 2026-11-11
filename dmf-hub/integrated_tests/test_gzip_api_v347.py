"""v3.0.47: dados das empresas vão comprimidos; login, sessão, senha, usuários e IA nunca."""
from server import _api_de_dados


def test_comprime_dados_da_empresa():
    for p in ('/api/v11/company/c/motor/lancamentos', '/api/v10/company/c/review', '/api/v11/company/c/motor/export',
              '/api/v18/company/c/contas', '/api/v4/companies'):
        assert _api_de_dados(p), p


def test_nunca_comprime_credenciais():
    for p in ('/api/bootstrap', '/api/auth/entrar', '/api/auth/eu', '/api/v21/usuarios', '/api/v21/usuarios/1/empresas',
              '/api/v19/company/c/ia', '/api/v19/company/c/ia/config', '/api/v30/company/c/online', '/assets/x.js'):
        assert not _api_de_dados(p), p
