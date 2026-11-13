@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [ERRO] Execute primeiro INICIAR_BASE_LIMPA_WINDOWS.bat para instalar Python.
  pause
  exit /b 1
)
echo Cole o caminho completo de um extrato PDF ou OFX.
set /p "ARQUIVO=Caminho: "
".venv\Scripts\python.exe" testar_extrato_local.py "%ARQUIVO%"
echo.
pause
