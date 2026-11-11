@echo off
rem Saldovera - tira o Saldovera online da inicializacao do Windows
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Saldovera online.lnk" 2>nul
echo O Saldovera nao abre mais sozinho com o Windows.
pause
