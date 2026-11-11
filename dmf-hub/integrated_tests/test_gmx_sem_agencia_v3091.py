"""v3.0.91: Gerente MAX com a conta impressa sem agência ("ITAU 99786-9 BA", caso SC AGRO). Antes: 'Conta bancária não
identificada na capa do relatório'. Os formatos já conhecidos continuam iguais."""
import pytest

from finance_gerente_max import conta_da_capa


@pytest.mark.parametrize('linha,esperado', [
    ('ITAU 99786-9 BA', ('ITAU', '', '99786-9', 'BA', '997869')),                 # novo: sem agência
    ('BANCO BTG 02094657-0', ('BANCO BTG', '', '02094657-0', '', '20946570')),   # novo, sem UF
    ('ITAU 8885 99786-9 BA', ('ITAU', '8885', '99786-9', 'BA', '997869')),       # banco agência conta UF
    ('BRADESCO 7914 38-8 GO', ('BRADESCO', '7914', '38-8', 'GO', '388')),
    ('BANCO BTG 50/02094657-0', ('BANCO BTG', '50', '02094657-0', '', '20946570')),
    ('ITAU|8885|99786-9 BA', ('ITAU', '8885', '99786-9', 'BA', '997869')),       # com barras
])
def test_formatos_da_linha_da_conta(linha, esperado):
    c = conta_da_capa(linha, linha)
    assert (c['bank_printed'], c['branch_printed'], c['account_printed'], c['uf_printed'], c['account_full']) == esperado


def test_sem_conta_continua_recusado():
    with pytest.raises(ValueError, match='Conta bancária não identificada'):
        conta_da_capa('ITAU BA', 'ITAU BA')


def test_conta_truncada_sem_digito_nao_vira_conta_completa():
    c = conta_da_capa('CAIXA BANCO SANTANDER GRAOS DA TERRA C.C13002426-', 'CAIXA BANCO SANTANDER GRAOS DA TERRA C.C13002426-')
    assert c['account_full'] is None and c['bank_printed'] == 'SANTANDER'
