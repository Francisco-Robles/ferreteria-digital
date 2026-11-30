@echo off
rem Saca el arranque automatico del servidor.
cd /d "%~dp0"
python run.py --quitar-inicio
pause
