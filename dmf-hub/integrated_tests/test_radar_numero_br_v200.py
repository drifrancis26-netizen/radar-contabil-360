"""v2.0.0: o Radar lê os números do Balancete no formato que o servidor entrega.

Bug reproduzido: as linhas do Balancete chegam como texto "-9612400,00" (vírgula decimal).
O conversor N() do radar.js usava Number(), que devolve NaN; "De onde veio a receita"
mostrava "Sem receitas" com R$ 9,61 mi de receita, e a gaveta da conta mostrava "—".
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ASSET = Path(__file__).resolve().parent.parent / 'assets' / 'radar.js'


def _n(valores):
    node = shutil.which('node')
    if not node:
        pytest.skip('Node não disponível neste ambiente')
    src = ASSET.read_text(encoding='utf-8')
    m = re.search(r'^  const N = .*?;\n(?=  const MINUS)', src, re.S | re.M)
    assert m, 'conversor N() não encontrado em radar.js'
    prog = m.group(0) + f'\nprocess.stdout.write(JSON.stringify({json.dumps(valores)}.map(v => {{ const r = N(v); return r === null ? null : (Number.isNaN(r) ? "NaN" : r); }})));'
    res = subprocess.run([node, '-e', prog], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_virgula_decimal_do_balancete():
    assert _n(['-9612400,00', '31600,50', '0,00']) == [-9612400, 31600.5, 0]


def test_milhar_com_ponto_e_virgula_decimal():
    assert _n(['1.234.567,89', '-1.000,00']) == [1234567.89, -1000]


def test_formatos_que_ja_funcionavam_continuam():
    assert _n(['-9612400.00', '12.5', 42, -3.25, '', None]) == [-9612400, 12.5, 42, -3.25, None, None]


def test_texto_invalido_continua_invalido():
    assert _n(['abc']) == ['NaN']
