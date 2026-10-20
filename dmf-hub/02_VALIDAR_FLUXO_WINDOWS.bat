@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo [ERRO] Abra primeiro o Hub com o arquivo 01 ou 01B.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -u VALIDAR_FLUXO_v106.py
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo [ERRO] Copie esta janela e envie para diagnostico.
echo.
pause
exit /b %RC%
