@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe preshow.py --direct-ha
pause
