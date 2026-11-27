@echo off
rem Dubbelklik om de interface te starten met de echte drones.
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% -c "import aiohttp, numpy, matplotlib, cflib" >nul 2>nul || (
  echo Pakketten installeren, dit gebeurt maar een keer...
  %PY% -m pip install -r requirements.txt || (echo Installeren mislukt. Is Python geinstalleerd? & pause & exit /b 1)
)
%PY% start_interface.py %*
pause
