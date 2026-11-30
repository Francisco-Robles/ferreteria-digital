@echo off
rem Crea el acceso directo "Solucion Express" (con el logo) en el Escritorio y en el
rem menu Inicio. Correlo una vez en cada PC (y de nuevo si se mueve la carpeta).
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
  python run.py --crear-acceso
) else (
  py run.py --crear-acceso
)
pause
