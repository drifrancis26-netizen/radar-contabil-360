@echo off
rem Saldovera v3.0.72.7 - abre o Saldovera online (vigia) junto com o Windows, minimizado.
rem Rode uma vez. Para desfazer: REMOVER_INICIO_AUTOMATICO.bat
cd /d "%~dp0"
echo "%CD%" | findstr /I "OneDrive" >nul && (
    echo [ATENCAO] Esta pasta esta dentro do OneDrive. Instale em C:\Saldovera antes de ligar o inicio automatico.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup')+'\Saldovera online.lnk'); $s.TargetPath=$env:ComSpec; $s.Arguments='/c ABRIR_SALDOVERA_ONLINE.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Description='Saldovera online (vigia)'; $s.Save()"
if errorlevel 1 (
    echo [ERRO] Nao consegui criar o atalho de inicializacao.
    pause
    exit /b 1
)
echo [OK] O Saldovera online vai abrir sozinho (minimizado) sempre que este usuario entrar no Windows.
echo      Atalho: %APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Saldovera online.lnk
pause
