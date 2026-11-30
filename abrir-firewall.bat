@echo off
rem Crea la regla del Firewall de Windows para que el celular pueda entrar
rem (puerto 8000, solo en redes PRIVADAS). Pide permiso de administrador.
net session >nul 2>nul
if %errorlevel% neq 0 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
netsh advfirewall firewall delete rule name="Ferreteria Digital" >nul 2>nul
netsh advfirewall firewall add rule name="Ferreteria Digital" dir=in action=allow protocol=TCP localport=8000 profile=private
echo.
echo Listo: regla "Ferreteria Digital" creada (puerto 8000, redes privadas).
echo Si el WiFi figura como red PUBLICA, cambialo a PRIVADA en Configuracion de Windows.
pause
