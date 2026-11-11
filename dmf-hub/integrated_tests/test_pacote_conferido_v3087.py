"""v3.0.87: o pacote só é montado se Python compila, JS é válido, as telas citam assets que existem e nada ficou fora do Git."""
import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'ferramentas'))
import montar_pacote as M  # noqa: E402


def test_pacote_atual_passa_na_conferencia(monkeypatch):
    monkeypatch.setattr(M.subprocess, 'run', _sem_git(M.subprocess.run))
    assert M.conferir(list(M.arquivos())) == []


def _sem_git(run):
    def f(cmd, *a, **k):
        if cmd[:2] == ['git', 'status']:                        # a árvore pode estar em edição durante os testes
            class R: stdout = ''
            return R()
        return run(cmd, *a, **k)
    return f


def test_recusa_python_quebrado_js_quebrado_e_asset_ausente(tmp_path, monkeypatch):
    monkeypatch.setattr(M, 'RAIZ', tmp_path)
    monkeypatch.setattr(M.subprocess, 'run', _sem_git(M.subprocess.run))
    (tmp_path / 'assets').mkdir()
    (tmp_path / 'ok.py').write_text('x = 1\n')
    (tmp_path / 'ruim.py').write_text('def f(:\n')
    (tmp_path / 'assets' / 'ruim.js').write_text('function (){\n')
    (tmp_path / 'tela.html').write_text('<script src="/assets/sumiu.js"></script><link href="/assets/ruim.js">')
    erros = '\n'.join(M.conferir(['ok.py', 'ruim.py', 'assets/ruim.js', 'tela.html']))
    assert 'ruim.py' in erros and 'ok.py' not in erros
    assert 'assets/sumiu.js' in erros
    if shutil.which('node'):
        assert 'assets/ruim.js: JavaScript inválido' in erros
