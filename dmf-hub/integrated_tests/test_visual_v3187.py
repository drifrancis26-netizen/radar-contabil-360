"""v3.0.187 (dados fictícios): percentuais com vírgula nos textos que o Saldovera escreve."""
from decimal import Decimal as D
from pathlib import Path

import pytest

pytest.importorskip('fastapi')

import controladoria_v370 as C  # noqa: E402


def test_percentual_com_virgula():
    assert C._pct_br(D('20.0')) == '20' and C._pct_br(D('5.80')) == '5,8' and C._pct_br(D('11.11')) == '11,11'


def test_alerta_de_concentracao_sem_ponto_decimal():
    src = (Path(__file__).resolve().parents[1] / 'radar_v1.py').read_text(encoding='utf-8')
    linha = next(l for l in src.splitlines() if 'CONCENTRACAO_GRUPO' in l and 'Conta representa' in l)
    assert '.replace(".", ",")' in linha
