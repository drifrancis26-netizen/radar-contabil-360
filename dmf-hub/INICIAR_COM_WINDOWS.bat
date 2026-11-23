@echo off
rem Saldovera v3.0.185 - mantem o Saldovera online no ar: tarefa agendada "Saldovera online (guarda)" deste usuario
rem (no logon e a cada 5 minutos confere; se caiu, abre o vigia minimizado). Sem senha e sem administrador.
rem O vigia ja liga isto sozinho; este arquivo serve para religar depois do REMOVER_INICIO_AUTOMATICO.bat.
cd /d "%~dp0"
echo "%CD%" | findstr /I "OneDrive" >nul && (
    echo [ATENCAO] Esta pasta esta dentro do OneDrive. Instale em C:\Saldovera antes de ligar o inicio automatico.
    pause
    exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
    echo [ATENCAO] Abra primeiro o ABRIR_SALDOVERA.bat desta pasta uma vez, para instalar o Saldovera.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" continuidade_v3185.py instalar
if errorlevel 1 (
    echo [ERRO] Nao consegui criar a tarefa agendada. Veja a mensagem acima.
    pause
    exit /b 1
)
echo [OK] O Saldovera online volta sozinho se cair ou se o computador reiniciar (depois que este usuario entrar no Windows).
pause
