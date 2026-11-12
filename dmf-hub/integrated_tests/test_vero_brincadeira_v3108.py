"""v3.0.108: Vero voando (brincadeira do administrador) e quem está online — sem mexer na Vero do modo escuro."""
from pathlib import Path

import pytest

pytest.importorskip('fastapi')
import vero_voo_v3108 as V  # noqa: E402

R = Path(__file__).resolve().parents[1]


def test_rotas_e_arquivos_separados_da_vero_do_modo_escuro():
    fonte = (R / 'vero_voo_v3108.py').read_text(encoding='utf-8')
    assert all(f"@router.{m}('/{r}')" in fonte for m, r in (('post', 'voar'), ('get', 'meu'), ('get', 'online')))
    assert "U.exige(req, admin=True)" in fonte                                          # só administrador liga/desliga e vê quem está online
    assert 'SVVoo' in (R / 'assets/vero_voo.js').read_text(encoding='utf-8')            # a do modo escuro continua lá
    assert 'vero_brincadeira.js' in (R / 'assets/nav.js').read_text(encoding='utf-8')
    assert V.LIMITE_VOO == 300 and V.ONLINE <= 30
