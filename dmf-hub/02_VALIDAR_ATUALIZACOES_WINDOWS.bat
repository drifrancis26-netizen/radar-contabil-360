@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo [ATENCAO] Execute primeiro 01_INSTALAR_E_ABRIR_TESTE_WINDOWS.bat
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -u VALIDAR_INSTALACAO_GITHUB.py
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo [ERRO] Envie uma captura desta janela para diagnostico.
pause
exit /b %RC%
