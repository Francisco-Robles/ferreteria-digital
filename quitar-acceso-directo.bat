@echo off
rem Quita los accesos directos "Solucion Express" del Escritorio y del menu Inicio.
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
  python run.py --quitar-acceso
) else (
  py run.py --quitar-acceso
)
pause
