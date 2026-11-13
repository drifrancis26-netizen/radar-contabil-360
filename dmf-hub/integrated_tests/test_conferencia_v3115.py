"""v3.0.115: conferência da Controladoria — lote com históricos diferentes não é "lado faltando"; lado ausente continua apontado."""
import pytest

pytest.importorskip('fastapi')
import controladoria_dominio_v3105 as CD  # noqa: E402

CONTAS = {'1099': {'c': '4.2.1.01.02.005', 'n': 'OBRA', 'a': 1}, '1137': {'c': '2.1.1.03.02.041', 'n': 'RS', 'a': 1},
          '139': {'c': '2.1.1.03.11.006', 'n': 'INSS RET', 'a': 1}, '679': {'c': '2.1.1.03.11.008', 'n': 'ISS', 'a': 1}}


def _lanc(com_despesa=True):
    l = [['2026-09-04', '1137', 1, 4701476, 'VALOR REF. NFS-e 210 - RS CONSTRUCOES', ''],
         ['2026-09-04', '139', 1, 612098, 'INSS RETIDO REF. NFS-e 210 - RS CONSTRUCOES', ''],
         ['2026-09-04', '679', 1, 250960, 'ISS RETIDO REF. NFS-e 210 - RS CONSTRUCOES', '']]
    if com_despesa:
        l.append(['2026-09-04', '1099', 0, 5564534, 'VALOR REF. NFS-e 210 - RS CONSTRUCOES', ''])
    return l


def test_lote_com_retencoes_nao_e_lado_faltando():
    m = CD.conferencia(CONTAS, {}, _lanc(True), [])['meses']['2026-09']
    assert m['sem_outro_lado']['quantidade'] == 0


def test_razao_com_filtro_de_cc_aponta_a_despesa_faltando():
    m = CD.conferencia(CONTAS, {}, _lanc(False), [])['meses']['2026-09']
    assert m['sem_outro_lado']['quantidade'] >= 1 and m['sem_outro_lado']['debitos_faltando'] == 5564534
