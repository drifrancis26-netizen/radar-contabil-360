@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo ==========================================================
echo    DMF CONTABIL HUB - Diagnostico do Windows v0.4.2
echo ==========================================================
echo Pasta: %CD%
echo.
echo [1] Gerenciador Python:
where py 2>nul
if errorlevel 1 echo [AVISO] Comando py nao encontrado.
py -0p 2>nul
if errorlevel 1 echo [AVISO] py -0p nao encontrou instalacoes.
echo.
echo [2] Python no PATH:
where python 2>nul
python --version 2>nul
echo.
echo [3] Ambiente virtual do Hub:
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" --version
    ".venv\Scripts\python.exe" -m pip --version
    ".venv\Scripts\python.exe" -c "import importlib.util as m; print('FastAPI:',bool(m.find_spec('fastapi')),'Uvicorn:',bool(m.find_spec('uvicorn')),'Multipart:',bool(m.find_spec('multipart')))"
    ".venv\Scripts\python.exe" -c "import socket;s=socket.socket();print('Porta 8501 ocupada:',s.connect_ex(('127.0.0.1',8501))==0);s.close()"
) else (
    echo [INFO] .venv/Scripts/python.exe nao existe.
)
echo.
echo [4] Ultimas 30 linhas do log:
if exist "instalacao_diagnostico.log" (
    powershell -NoProfile -Command "Get-Content -LiteralPath 'instalacao_diagnostico.log' -Tail 30"
) else (
    echo [INFO] Sem log de instalacao ainda.
)
echo.
echo Envie uma imagem desta tela caso o problema continue.
pause

echo.
echo === Verificacao React v18 ===
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -u verificar_frontend.py
) else (
    echo Execute iniciar_windows.bat para criar o ambiente virtual.
)
