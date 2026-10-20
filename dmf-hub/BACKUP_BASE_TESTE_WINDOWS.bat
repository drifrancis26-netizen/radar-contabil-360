@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
if not defined DMF_DATA_DIR set "DMF_DATA_DIR=%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_GITHUB_20261020"
if not exist "%DMF_DATA_DIR%\arquivos.db" (
 echo [INFO] A base de teste anterior ainda nao existe. Nenhum dado para copiar.
 exit /b 0
)
if not exist "%DMF_DATA_DIR%\backups_antes_v107" mkdir "%DMF_DATA_DIR%\backups_antes_v107"
if errorlevel 1 exit /b 1
for /f %%x in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "DATETIME=%%x"
if not defined DATETIME (
 echo [ERRO] Nao foi possivel determinar nome do backup.
 exit /b 1
)
copy /B /Y "%DMF_DATA_DIR%\arquivos.db" "%DMF_DATA_DIR%\backups_antes_v107\arquivos_%DATETIME%.db" >nul
if errorlevel 1 (
 echo [ERRO] Copia da base indisponivel. Feche o Hub antigo e tente novamente.
 exit /b 1
)
echo [OK] Banco SQLite copiado antes da atualizacao:
echo %DMF_DATA_DIR%\backups_antes_v107\arquivos_%DATETIME%.db
exit /b 0
