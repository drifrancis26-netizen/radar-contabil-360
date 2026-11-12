"""v3.0.117: nota cujos CFOPs não somam o documento não trava o SPED — pede confirmação e marca a nota (SPED fictício)."""
from pathlib import Path

import pytest

pytest.importorskip('fastapi')
import sped_provisao_v327 as S  # noqa: E402

_fonte = (Path(__file__).parent / 'test_sped_provisao_v327.py').read_text(encoding='utf-8')
_ns = {}
exec(_fonte[_fonte.index("CNPJ = '"):_fonte.index('\ndef test_')], _ns)
sped = _ns['sped']


def test_sem_aceite_pede_confirmacao_com_a_nota():
    with pytest.raises(S.SpedDivergente) as e:
        S.ler(sped(valor_nf='4300,00'))
    assert len(e.value.itens) == 1
    assert 'nº 101' in e.value.itens[0] and '4.300,00' in e.value.itens[0] and '300,00' in e.value.itens[0]
    assert 'diferença 4.000,00' in e.value.itens[0]


def test_com_aceite_importa_marca_e_avisa():
    l = S.ler(sped(valor_nf='4300,00'), aceitar=True)
    n = [x for x in l['notas'] if x['numero'] == '101'][0]
    assert n['valor'] == S.Decimal('4300.00')                       # documento preservado
    assert sum(c['valor'] for c in n['cfops']) == S.Decimal('300.00')  # lançamentos seguem o C190
    assert n['diverge'] == {'documento': '4.300,00', 'cfops': '300,00', 'diferenca': '4.000,00'}
    assert any('incompleta' in a and 'nº 101' in a for a in l['avisos'])
    docs = S.documentos_do_cfop(l, '1556', {})
    assert docs[0]['diverge']['documento'] == '4.300,00'


def test_arquivo_certo_nao_pede_nada():
    l = S.ler(sped())
    assert not any(n.get('diverge') for n in l['notas'])


def test_estrutura_quebrada_continua_bloqueando_mesmo_com_aceite():
    with pytest.raises(ValueError, match='9900'):
        S.ler(sped(estraga_9900=True), aceitar=True)
