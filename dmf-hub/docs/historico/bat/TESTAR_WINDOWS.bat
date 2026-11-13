@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -u testar_instalacao.py
) else (
  python -u testar_instalacao.py
)
echo.
if errorlevel 1 echo [ERRO] Copie a mensagem acima.
pause
