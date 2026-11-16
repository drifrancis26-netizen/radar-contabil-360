"""Executa as regras financeiras da interface no Node usado pelo projeto."""
from pathlib import Path
import shutil
import subprocess

import pytest


def test_evolucao_contas_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node necessário para os testes da interface")
    test = Path(__file__).parent / "js" / "test_evolucao_v3145.cjs"
    result = subprocess.run([node, "--test", str(test)], text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
