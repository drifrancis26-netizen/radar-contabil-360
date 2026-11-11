"""v3.0.33: o mesmo extrato (5 movimentos, saldo 1.000,00 → 151,99) em 25 formatos e variações e 4 relatórios financeiros,
lidos pelo caminho real (hub_imports.process). Gerados na hora (bateria_leitura_v333.py); .xls só com LibreOffice."""
import importlib
import os
import sys
from decimal import Decimal as D

import pytest

ESP_B = sorted([D('1500.00'), D('-320.45'), D('-39.90'), D('-2000.00'), D('12.34')])
ESP_F = sorted([D('1500.00'), D('-320.45'), D('-2000.00')])


@pytest.fixture(scope='module')
def arquivos(tmp_path_factory):
    out = tmp_path_factory.mktemp('bateria')
    os.environ['BATERIA_OUT'] = str(out)
    sys.modules.pop('bateria_leitura_v333', None)
    importlib.import_module('bateria_leitura_v333')
    return out


def _num(x):
    s = str(x).strip()
    return D(s.replace('.', '').replace(',', '.')) if ',' in s else D(s)


def _ler(arquivos, nome):
    import hub_imports as H
    p = arquivos / nome
    if not p.exists():
        pytest.skip('LibreOffice ausente: .xls não gerado')
    return H.process(p.read_bytes(), nome, 'finance' if nome.startswith('f') else 'bank')


EXTRATOS = ['b01_ponto_virgula_saldo.csv', 'b02_virgula_ponto_iso.csv', 'b03_credito_debito.csv', 'b04_sufixo_dc.csv', 'b05_menos_no_fim.csv',
            'b06_parenteses.csv', 'b07_cifrao.csv', 'b08_tabulacao.txt', 'b09_ano_2_digitos.csv', 'b10_latin1.csv', 'b11_utf8_bom.csv',
            'b12_cabecalho_saldos_rodape.csv', 'b13_coluna_tipo_dc.csv', 'b14_aspas_virgula_no_texto.csv', 'b15_linhas_vazias_espacos.csv',
            'b16_xlsx_numerico.xlsx', 'b17_xlsx_texto.xlsx', 'b18_xlsx_cabecalho.xlsx', 'b19_xls_antigo.xls', 'b20_html_disfarcado.xls',
            'b21_ofx_sgml.ofx', 'b22_ofx_xml.ofx', 'b23_ofx_virgula.ofx', 'b24_pdf_valor_dc.pdf', 'b25_pdf_credito_debito.pdf']


@pytest.mark.parametrize('nome', EXTRATOS)
def test_extrato_em_todo_formato(arquivos, nome):
    r = _ler(arquivos, nome)
    vals = sorted(_num(x['valor']) for x in r['rows'])
    assert vals == ESP_B, (nome, vals)
    assert sorted(str(x['data'])[:10] for x in r['rows']) == ['2026-01-02', '2026-01-03', '2026-01-05', '2026-01-06', '2026-01-07']


@pytest.mark.parametrize('nome', ['f01_pagos_recebidos.csv', 'f02_colunas_recebido_pago.csv', 'f03_xlsx_vencimento_pagamento_cancelado.xlsx'])
def test_financeiro_pagos_usa_data_de_pagamento_e_tira_cancelado(arquivos, nome):
    r = _ler(arquivos, nome)
    assert sorted(_num(x['valor']) for x in r['rows']) == ESP_F
    assert sorted(str(x['data'])[:10] for x in r['rows']) == ['2026-01-02', '2026-01-03', '2026-01-06']


def test_relatorio_so_com_vencimento_nao_vira_pagamento(arquivos):
    with pytest.raises(ValueError, match='vencimento não comprova'):
        _ler(arquivos, 'f04_so_vencimento_sem_baixa.csv')


def test_html_sem_tabela_e_recusado():
    import planilha_conversao_v333 as P
    with pytest.raises(ValueError):
        P.para_xlsx(b'<html><body><p>Sem tabela aqui</p></body></html>')


@pytest.mark.parametrize('conteudo,motivo', [
    ('Data;Histórico;Valor;Saldo\n01/01/2026;SALDO ANTERIOR;;1.000,00\n02/01/2026;PIX;100,00;1.100,00\n03/01/2026;TED;-50,00;1.060,00\n', 'saldo que não fecha'),
    ('Data;Histórico;Valor\n31/09/2026;PIX;100,00\n02/10/2026;TED;-50,00\n', 'data inexistente'),
    ('Data;Histórico;Valor\n02/01/2026;PIX;100\n03/01/2026;TED;-50,5\n', 'valor sem duas casas'),
])
def test_extrato_com_erro_e_barrado_nunca_lido_pela_metade(conteudo, motivo):
    import hub_imports as H
    with pytest.raises(ValueError):
        r = H.process(conteudo.encode(), 'erro.csv', 'bank')
        assert not r.get('rows'), motivo
