"""v3.0.43: arquivo da Domínio com o nome EMPRESA_BANCO_COMPETENCIA."""
from hub_motor_v109 import nome_arquivo


def test_nome_empresa_banco_competencia():
    assert nome_arquivo('RESTAURANTE RANCHO DO CUPIM LAURO LTDA', 'BRADESCO · 22020-5', '2026-01-02', '2026-01-30') == \
        'RESTAURANTE_RANCHO_DO_CUPIM_LAURO_BRADESCO_01-2026'


def test_nome_sem_acento_e_periodo_de_dois_meses():
    assert nome_arquivo('Café São João ME', 'Itaú · 1', '2026-01-31', '2026-02-02') == 'CAFE_SAO_JOAO_ITAU_01-2026_a_02-2026'
