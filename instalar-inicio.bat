@echo off
rem Hace que el servidor arranque solo cada vez que se prende la PC.
cd /d "%~dp0"
python run.py --instalar-inicio
pause
