@echo off
rem Saldovera v3.0.185 - desliga o inicio automatico (tarefa "Saldovera online (guarda)" e o atalho antigo)
cd /d "%~dp0"
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Saldovera online.lnk" 2>nul
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" continuidade_v3185.py remover
) else (
    schtasks /Delete /TN "Saldovera online (guarda)" /F >nul 2>&1
    if not exist "atualizacao" mkdir atualizacao
    echo desligado> "atualizacao\sem_inicio_automatico.txt"
)
echo O Saldovera nao abre mais sozinho com o Windows. Para ligar de novo: INICIAR_COM_WINDOWS.bat
pause
