@echo off
rem Zoekt drones, verbindt en doet een motortest. Zonder drones: zoek_en_test.bat --sim
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% zoek_en_test.py %*
pause
