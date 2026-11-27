@echo off
rem Sensoren van drone A uitlezen zonder te vliegen. Andere drone: test_sensoren.bat B
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if "%1"=="" (%PY% test_sensors.py A) else (%PY% test_sensors.py %1)
pause
