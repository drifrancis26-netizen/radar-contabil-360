"""v1.9.11 — ferramentas/testar_extratos.py: relatório de leitura sem nomes, contas nem valores."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ferramentas'))
sys.path.insert(0, str(ROOT / 'integrated_tests'))

import testar_extratos as T  # noqa: E402
from test_santander_empresas_v1911 import santander_empresas_pdf  # noqa: E402


def test_saneia_historico_entre_aspas_e_numeros_longos():
    msg = 'Santander Empresas: o saldo não fecha (2026-09-02 "PIX JOAO DA SILVA 12345678901": saldo 817,88) conta 130081987'
    out = T.sanear(msg)
    assert 'JOAO' not in out and '12345678901' not in out and '130081987' not in out
    assert '"…"' in out


def test_relatorio_nao_mostra_dados_do_extrato(tmp_path):
    (tmp_path / 'ok.pdf').write_bytes(santander_empresas_pdf(agencia='1'))
    (tmp_path / 'ruim.pdf').write_bytes(santander_empresas_pdf(omitir=3))
    (tmp_path / 'lixo.pdf').write_bytes(b'nao e pdf')
    out = tmp_path / 'rel.txt'
    assert T.main.__code__ is not None
    sys.argv = ['testar_extratos.py', str(tmp_path), '--saida', str(out)]
    assert T.main() == 0
    texto = out.read_text(encoding='utf-8')
    for segredo in ('EMPRESA TESTE', 'JOAO DA SILVA', 'FORNECEDOR FICTICIO', '130', 'Pix Recebido', '1.303', '1917'):
        assert segredo not in texto, segredo
    assert 'LIDO' in texto and 'BLOQUEADO' in texto and 'NAO_E_PDF_LEGIVEL' in texto
    assert 'ok.pdf' not in texto and 'ruim.pdf' not in texto
