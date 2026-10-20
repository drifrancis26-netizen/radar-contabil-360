@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Execute iniciar_windows.bat uma vez para instalar o ambiente.
 pause
 exit /b 1
)
set "DMF_DATA_DIR=%~dp0demo_data"
".venv\Scripts\python.exe" demo_v1.py
".venv\Scripts\python.exe" start.py
pause
