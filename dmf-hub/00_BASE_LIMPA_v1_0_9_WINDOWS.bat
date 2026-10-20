@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
set "DMF_DATA_DIR=%LOCALAPPDATA%\DMF_Contabil_Hub_v1_0_9_BASE_LIMPA"
title DMF Hub v1.0.9 - Base limpa
echo.
echo Base LIMPA, separada das anteriores (nada e apagado):
echo %DMF_DATA_DIR%
echo.
echo Depois que o navegador abrir, clique em "Conciliacao e lancamentos"
echo ou acesse http://127.0.0.1:8501/conciliar
echo.
call "%~dp0iniciar_windows.bat"
exit /b %ERRORLEVEL%
