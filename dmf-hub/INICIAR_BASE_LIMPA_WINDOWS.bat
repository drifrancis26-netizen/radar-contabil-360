@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "DMF_DATA_DIR=%LOCALAPPDATA%\DMF_Contabil_Hub_LIMPO_v1_0_4"
echo Iniciando DMF Hub v1.0.4 com base independente e inicialmente vazia.
echo Seus bancos anteriores permanecem intactos.
call "%~dp0iniciar_windows.bat"
