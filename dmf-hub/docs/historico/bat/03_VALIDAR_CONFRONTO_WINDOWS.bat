@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo ===== DMF v1.0.7: TESTES LOCAIS SEM DADOS OPERACIONAIS =====
if exist ".venv\Scripts\python.exe" (
  set "PY=.venv\Scripts\python.exe"
) else (
  set "PY=python"
)
%PY% -m pytest -q integrated_tests/test_v107_review.py integrated_tests/test_v106_import_flow.py integrated_tests/test_recon_ref_substring.py integrated_tests/test_sqlite_indexes.py integrated_tests/test_v106_sieg_layers.py
if errorlevel 1 (
  echo [FALHA] Nao utilizar na base de producao ate corrigir.
  pause
  exit /b 1
)
where node >nul 2>nul
if not errorlevel 1 (
  node --check assets\confront_review_v107.js
  node --check assets\dominio_ledger_v107.js
)
echo [OK] Testes direcionados executados. PDF externo do Dominio nao acompanha o pacote.
pause
