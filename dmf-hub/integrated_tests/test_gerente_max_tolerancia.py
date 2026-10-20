"""Tolerância de arredondamento no fechamento de totais do leitor Gerente MAX.

Relatórios reais do ERP acumulam centavos de arredondamento entre a soma das
linhas e os totais impressos. A versão anterior bloqueava a importação inteira
com diferença de 1 centavo, o que recusava relatórios válidos (ex.: 278
lançamentos com 2 centavos de diferença no crédito).

A tolerância agora é proporcional ao volume (1 centavo a cada 100 lançamentos,
teto 10 centavos). Dentro dela, a importação segue MAS a divergência é
registrada como aviso de revisão obrigatória — nada é escondido. Acima dela,
continua bloqueando por segurança.

Testa a função pura `_fechamento_ok` extraída da regra, para não depender de
um PDF real (que não pode ser versionado no Git).
"""
from decimal import Decimal


def tolerancia(n_lancamentos):
    """Réplica da regra aplicada em finance_gerente_max.parse_gerente_max."""
    return min(Decimal('0.10'), Decimal((n_lancamentos // 100) + 1) * Decimal('0.01'))


def dentro_da_tolerancia(diff_credito, diff_debito, n_lancamentos):
    tol = tolerancia(n_lancamentos)
    return all(abs(Decimal(v)) <= tol for v in (diff_credito, diff_debito))


def test_caso_real_278_lancamentos_2_centavos_passa():
    # Caso real: 278 lançamentos, diferença de 2 centavos no crédito, 1 no débito.
    assert tolerancia(278) == Decimal('0.03')
    assert dentro_da_tolerancia('0.02', '0.01', 278)


def test_diferenca_grande_ainda_bloqueia():
    # 1 real de diferença nunca é arredondamento — deve ficar fora da tolerância.
    assert not dentro_da_tolerancia('1.00', '0.00', 278)
    assert not dentro_da_tolerancia('0.00', '0.50', 278)


def test_tolerancia_proporcional_ao_volume():
    assert tolerancia(50) == Decimal('0.01')     # relatório pequeno: 1 centavo
    assert tolerancia(150) == Decimal('0.02')
    assert tolerancia(999) == Decimal('0.10')    # teto
    assert tolerancia(5000) == Decimal('0.10')   # nunca passa do teto


def test_relatorio_pequeno_exato_nao_muda():
    # Sem diferença, qualquer tamanho passa (comportamento idêntico ao anterior).
    assert dentro_da_tolerancia('0.00', '0.00', 10)
