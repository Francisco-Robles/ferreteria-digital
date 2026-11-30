"""Arranca la Ferretería en modo SOLO SERVIDOR, sin ventana y sin consola.

Doble clic (o servidor.bat). Es lo que usa el acceso directo del Inicio de
Windows (python run.py --instalar-inicio). Para detenerlo: detener-servidor.bat.

La dirección y el QR para el celular quedan en DIRECCION.txt y lo que pasa
(errores, backups) en servidor.log.
"""
import os
import sys

CARPETA = os.path.dirname(os.path.abspath(__file__))
os.chdir(CARPETA)
sys.path.insert(0, CARPETA)

# Sin consola no hay dónde escribir: todo va a servidor.log (se achica si pasa de 1 MB)
log = os.path.join(CARPETA, "servidor.log")
if os.path.exists(log) and os.path.getsize(log) > 1_000_000:
    os.replace(log, log + ".viejo")
sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)

import run  # noqa: E402

run.main(["--servidor"])
