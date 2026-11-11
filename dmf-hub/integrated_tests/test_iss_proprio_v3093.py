"""v3.0.93: NFS-e Nacional com ISS NÃO retido (tpRetISSQN 1) cujo vLiq desconta esse ISS: o fornecedor recebe o valor
cheio (caso RA Consultoria). Opção manual 'valor_cheio' para o mesmo caso. Dados fictícios."""
from decimal import Decimal

import pytest

try:
    import provisao_xml_v356 as X
except ImportError as e:
    pytest.skip(str(e), allow_module_level=True)


def test_falta_igual_ao_iss_do_prestador_vira_valor_cheio():
    n = {'impostos': [], 'avisos': [], 'problemas': [], 'iss_proprio': Decimal('240.00')}
    X._inferir(n, Decimal('12000.00'), Decimal('11760.00'))
    assert n['liquido'] == Decimal('12000.00') and not n['problemas'] and 'NÃO ser retido' in n['avisos'][0]


def test_diferenca_que_nao_e_o_iss_continua_para_revisar():
    n = {'impostos': [], 'avisos': [], 'problemas': [], 'iss_proprio': Decimal('240.00')}
    X._inferir(n, Decimal('12000.00'), Decimal('11700.00'))
    assert n['problemas'] and n['ajustavel'] == 'falta'


def test_opcao_valor_cheio_na_tela_e_na_rota():
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    x = (raiz / 'provisao_xml_v356.py').read_text(encoding='utf-8')
    assert "aj == 'valor_cheio' and n.get('ajustavel') == 'falta'" in x and "'valor_cheio', 'sem_retencao'" in x
    assert "valor_cheio: 'não há retenção pelo tomador" in (raiz / 'assets' / 'provisao_mv.js').read_text(encoding='utf-8')
