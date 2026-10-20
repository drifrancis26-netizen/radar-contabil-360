"""Frente 4 (visual): garante que o upgrade estético do gráfico de linha do
Radar (radar_elite.js → lineGraph) preserva o contrato que importa:

- acessibilidade: role="img", aria-label no SVG e por ponto, tooltips <title>;
- pontos continuam navegáveis por teclado (tabindex, role=button);
- ids de gradiente únicos por gráfico (sem colisão quando há vários na tela);
- marcadores não são cortados pela borda superior do viewBox.

O teste roda a função real via Node (presente no ambiente de CI deste repo).
Se Node não estiver disponível, o teste é ignorado (skip), não falha.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ASSET = HERE.parent / 'assets' / 'radar_elite.js'
PROBE = HERE / 'radar_linegraph_probe.cjs'


def _run_node():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node não disponível neste ambiente')
    res = subprocess.run([node, str(PROBE), str(ASSET)],
                         capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_grafico_preserva_contrato_visual_e_acessibilidade():
    r = _run_node()
    assert r['vazio_sem_svg'], 'gráfico vazio deveria cair no estado "sem dados", sem SVG'
    assert r['role'] and r['aria'], 'SVG perdeu role="img"/aria-label'
    assert r['pts_nav'] == 4, 'pontos deixaram de ser navegáveis por teclado'
    assert r['titles'] == 4, 'tooltips <title> por ponto sumiram'
    assert r['gradiente'], 'gradiente do upgrade visual ausente'
    assert r['uids_distintos'], 'ids de gradiente colidem entre gráficos na mesma tela'
    assert r['menor_y'] >= 22, 'ponto mais alto é cortado pela borda superior'
