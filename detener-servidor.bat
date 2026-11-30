@echo off
rem Detiene el servidor de Solucion Express (el que arranco servidor.bat / servidor.pyw).
rem No se pierde nada: cada venta se guarda en la base apenas se confirma.
cd /d "%~dp0"
if not exist servidor.pid goto nopid
set /p PID=<servidor.pid
rem Solo si ese numero de proceso sigue siendo Python (por las dudas)
tasklist /FI "PID eq %PID%" | find /I "python" >nul
if errorlevel 1 goto viejo
taskkill /PID %PID% /F >nul
del servidor.pid
echo Servidor detenido.
goto fin
:viejo
del servidor.pid
echo El servidor no estaba corriendo.
goto fin
:nopid
echo El servidor no estaba corriendo (no hay servidor.pid).
:fin
timeout /t 4 >nul
