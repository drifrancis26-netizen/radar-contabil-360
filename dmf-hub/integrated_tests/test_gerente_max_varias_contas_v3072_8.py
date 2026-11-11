"""v3.0.72.8 — Gerente MAX com várias contas (DA FEIRA GRÃOS): cada conta vira uma parte provada pelo próprio saldo."""
import os
from pathlib import Path

import pytest

import sistema_controle_v320 as SC

PDF = Path(os.environ.get('DMF_TEST_DOCUMENTS', '/nao')) / 'Financeiro_da_feira.pdf'


def test_sugere_conta_pelo_numero_impresso_na_secao():
    p = {'chave_secao': 'X', 'conta': 'CAIXA BANCO SANTANDER DA FEIRA GRAOS C.C13004875-0', 'numero': '13004875-0'}
    bancos = [('b1', 'Santander', '033', '1788', '130048750', '9'), ('b2', 'BB', '001', '1', '4570', '8')]
    assert SC.sugerir_conta(p, bancos, {})[0] == 'b1'


@pytest.mark.skipif(not PDF.exists(), reason='PDF real fora do repositório (DMF_TEST_DOCUMENTS)')
def test_relatorio_real_onze_contas_provadas():
    import hub_imports as H
    r = H.process(PDF.read_bytes(), 'f.pdf', 'finance')
    m = r['metadata']
    assert m['multi_contas'] and m['count'] == 1419 and len(m['partes']) == 11
    assert all(p['conferido'] for p in m['partes'])
    gm = [x for p in r['partes'].values() for x in p['rows'] if 'GERENTE MAX SOFTWARES' in x['pessoa']]
    assert gm and gm[0]['debito'] == '3512,06'          # o fornecedor GERENTE MAX não é confundido com o rodapé
