@echo off
rem Saldovera - atualiza para o Saldovera_ATUAL.zip mantendo o .venv e os dados
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0atualizar_saldovera.ps1"
pause
