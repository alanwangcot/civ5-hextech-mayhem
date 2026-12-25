@echo off
python "%~dp0spectator.py" %*
if errorlevel 1 pause
