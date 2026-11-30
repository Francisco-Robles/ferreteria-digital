@echo off
rem Arranca (o vuelve a arrancar) Solucion Express en modo servidor, sin ventana.
rem La direccion y el QR para el celular quedan en DIRECCION.txt
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw servidor.pyw
) else (
  start "" pyw servidor.pyw
)
echo Servidor de Solucion Express iniciado (si ya estaba corriendo, sigue el mismo).
echo La direccion para el celular esta en DIRECCION.txt
timeout /t 4 >nul
