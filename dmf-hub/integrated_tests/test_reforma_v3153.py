"""v3.0.153: simulador IBS/CBS — cálculo determinístico, arredondamento e premissas; importação por URL só de domínio oficial."""
import pytest
import reforma_v3153 as R
import normas_v3150 as N


def test_simulacao_basica_com_reducao_e_memoria():
    r = R.simular({'receita': '100.000,00', 'compras_credito': 40000, 'aliq_cbs': '8,8', 'aliq_ibs': '17,7', 'reducao_pct': 60,
                   'tributos_atuais': [{'nome': 'PIS', 'aliq': '0,65'}, {'nome': 'COFINS', 'aliq': 3}, {'nome': 'ISS', 'aliq': 5}]})
    assert r['atual']['liquido'] == '8650.00' and r['atual']['carga_pct'] == '8.65'
    assert r['cenario']['cbs'] == '3520.00' and r['cenario']['ibs'] == '7080.00'      # 100.000 × 8,8% × 40%; × 17,7% × 40%
    assert r['cenario']['creditos'] == '10600.00'                                     # 40.000 × 26,5% (sem redução nas compras)
    assert r['cenario']['liquido'] == '0.00' and r['diferenca'] == '-8650.00'
    assert r['cenario']['aliquota_efetiva'] == '10.60'
    assert any('hipótese' in x for x in r['premissas']) and 'não é alíquota oficial' in r['aviso'].lower()
    assert r['memoria'][0][1].startswith('PIS: receita R$ 100.000,00 × 0,65%')


def test_arredondamento_por_etapa():
    r = R.simular({'receita': '0,05', 'aliq_cbs': 10, 'aliq_ibs': 10})
    assert r['cenario']['cbs'] == '0.01' and r['cenario']['ibs'] == '0.01'          # 0,005 → 0,01 (meio para cima)


@pytest.mark.parametrize('o', [{'receita': -1}, {'aliq_cbs': 101}, {'receita': 'abc'}])
def test_valores_invalidos(o):
    with pytest.raises(ValueError):
        R.simular(o)


def test_url_so_oficial():
    with pytest.raises(ValueError):
        N.baixar_oficial('https://exemplo.com/lei.htm')
    with pytest.raises(ValueError):
        N.baixar_oficial('file:///etc/passwd')
    with pytest.raises(ValueError):
        N.baixar_oficial('https://planalto.gov.br.evil.com/x')
