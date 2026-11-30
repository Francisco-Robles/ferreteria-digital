"""Copias de seguridad automáticas de la base.

Al arrancar el programa y después una vez por día mientras sigue abierto, se
copia la base a backups/ferreteria-AAAA-MM-DD.db (una por día: si ya existe la
de hoy, al arrancar se reemplaza por una más nueva). Se guardan las últimas 30.

Se usa la API de backup de sqlite3 (no se copia el archivo "en caliente"): la
copia queda consistente aunque justo se esté guardando una venta.
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from datetime import date
from pathlib import Path

from ..database import DB_PATH

CONSERVAR = 30
_PATRON = "ferreteria-????-??-??.db"


def carpeta_backups(db_path: Path = DB_PATH) -> Path:
    return Path(db_path).parent / "backups"


def hacer_backup(db_path: Path = DB_PATH, carpeta: Path | None = None,
                 dia: date | None = None, conservar: int = CONSERVAR) -> Path:
    """Copia la base a <carpeta>/ferreteria-AAAA-MM-DD.db y borra las más viejas."""
    db_path = Path(db_path)
    carpeta = Path(carpeta) if carpeta else carpeta_backups(db_path)
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = copiar_base(db_path, carpeta / f"ferreteria-{(dia or date.today()).isoformat()}.db")
    rotar(carpeta, conservar)
    return destino


def copiar_base(db_path: Path, destino: Path) -> Path:
    """Copia consistente de la base (API de backup de sqlite3) a `destino`."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_name(destino.name + ".tmp")
    origen = sqlite3.connect(str(db_path), timeout=30)
    try:
        copia = sqlite3.connect(str(temporal))
        try:
            origen.backup(copia)
        finally:
            copia.close()
    finally:
        origen.close()
    os.replace(temporal, destino)   # la copia aparece completa o no aparece
    return destino


def rotar(carpeta: Path, conservar: int = CONSERVAR) -> list[Path]:
    """Deja las `conservar` copias más nuevas (por fecha en el nombre)."""
    copias = sorted(Path(carpeta).glob(_PATRON))
    viejas = copias[:-conservar] if conservar > 0 else copias
    for f in viejas:
        f.unlink(missing_ok=True)
    return viejas


def _log(msg: str) -> None:
    try:
        print(f"[backup] {msg}", flush=True)
    except Exception:
        pass


def iniciar(db_path: Path = DB_PATH, cada_segundos: int = 1800) -> threading.Thread:
    """Backup ahora y después uno por día (revisa cada media hora si cambió el día)."""
    def ciclo():
        try:
            _log(f"copia hecha: {hacer_backup(db_path)}")
        except Exception as e:  # un backup fallido nunca tiene que tirar el programa
            _log(f"no se pudo hacer la copia: {e}")
        while True:
            time.sleep(cada_segundos)
            hoy = carpeta_backups(db_path) / f"ferreteria-{date.today().isoformat()}.db"
            if not hoy.exists():
                try:
                    _log(f"copia del día: {hacer_backup(db_path)}")
                except Exception as e:
                    _log(f"no se pudo hacer la copia del día: {e}")

    hilo = threading.Thread(target=ciclo, name="backups", daemon=True)
    hilo.start()
    return hilo
