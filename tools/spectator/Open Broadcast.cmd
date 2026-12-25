@echo off
python "%~dp0spectator.py" --map %*
if errorlevel 1 pause
