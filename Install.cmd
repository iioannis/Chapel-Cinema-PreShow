@echo off
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install python-vlc==3.0.21203
if errorlevel 1 goto fail
echo Installation complete. Open Start.cmd next.
pause
exit /b 0
:fail
echo Installation failed. Install 64-bit Python 3.11 or newer including tkinter and the py launcher, then retry.
pause
exit /b 1
