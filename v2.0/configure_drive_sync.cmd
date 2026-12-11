@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
 ".venv\Scripts\python.exe" -m observer.configure_archive
) else (
 py -3.12 -m observer.configure_archive
)
pause
