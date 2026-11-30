"""Suma a ESTA base las deudas exportadas desde otra PC (archivo deudas-*.json).

    py -3.12 importar_deudas.py deudas-2026-11-19.json

- No reemplaza la base: solo AGREGA clientes (si no existen) y deudas.
- No toca ventas, pagos, caja ni nada más.
- Antes de escribir hace una copia de seguridad en backups/.
- Si ya se importó una deuda (mismo identificador de origen), la saltea:
  correrlo dos veces no duplica nada.
- Las deudas se cargan como "anteriores al sistema": los pagos que ya tenían
  (campo cobrado) NO se registran como ventas.
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import sqlite3
import sys
import unicodedata
import re
from datetime import datetime
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
CLAVE_AJUSTE = "deudas_importadas"


def norm(s) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower()).strip()


def hash_datos(datos) -> str:
    return hashlib.sha256(json.dumps(datos, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def servidor_corriendo() -> bool:
    puerto = int(os.environ.get("FERRETERIA_PUERTO") or 8000)
    try:
        with socket.create_connection(("127.0.0.1", puerto), timeout=0.5):
            return True
    except OSError:
        return False


def fecha(s):
    return datetime.fromisoformat(s) if s else None


def salir(msg: str) -> None:
    print("\nERROR: " + msg)
    sys.exit(1)


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sin_preguntar = "--si" in sys.argv
    if not args:
        salir("Indicá el archivo. Ej:  py -3.12 importar_deudas.py deudas-2026-11-19.json")
    archivo = Path(args[0])
    if not archivo.exists():
        salir(f"No encuentro el archivo {archivo}")

    # 1) Verificar el archivo ANTES de tocar nada
    try:
        contenido = json.loads(archivo.read_text(encoding="utf-8"))
        deudas = contenido["deudas"]
        if hash_datos(deudas) != contenido["hash"]:
            raise ValueError("el contenido no coincide con su verificación")
    except Exception as e:  # archivo dañado o incompleto (ej. por el pendrive)
        salir(f"El archivo está dañado o incompleto ({e}). Volvé a copiarlo. No se cambió nada.")

    if servidor_corriendo() and not os.environ.get("FERRETERIA_DB"):
        salir("El programa está abierto. Corré detener-servidor.bat, cerrá la ventana y volvé a intentar.")

    # 2) Abrir la base con el programa nuevo (aplica solo las actualizaciones que falten)
    sys.path.insert(0, str(CARPETA))
    from app import main as _app_main  # noqa: F401  (migraciones)
    from app import models
    from app.database import DB_PATH, SessionLocal

    if not Path(DB_PATH).exists():
        salir(f"No encuentro la base {DB_PATH}")

    db = SessionLocal()
    ajuste = db.get(models.Ajuste, CLAVE_AJUSTE)
    ya = set(json.loads(ajuste.valor)) if ajuste and ajuste.valor else set()
    clientes = {norm(c.nombre): c for c in db.query(models.Cliente).all()}

    nuevas = [d for d in deudas if d["origen"] not in ya]
    salteadas = len(deudas) - len(nuevas)
    clientes_nuevos = sorted({d["cliente"]["nombre"] for d in nuevas if norm(d["cliente"]["nombre"]) not in clientes})
    total = round(sum(d["saldo"] for d in nuevas), 2)

    ventas_antes = db.query(models.Venta).count()
    print(f"Base: {DB_PATH}")
    print(f"Archivo: {archivo.name} (exportado el {contenido['exportado']})")
    print(f"\nDeudas a importar: {len(nuevas)}   (ya importadas antes, se saltean: {salteadas})")
    print(f"Saldo que se suma: ${total:,.0f}".replace(",", "."))
    print(f"Clientes nuevos a crear: {len(clientes_nuevos)}" + (": " + ", ".join(clientes_nuevos) if clientes_nuevos else ""))
    print("\nLas ventas, pagos y la caja NO se tocan.")
    if not nuevas:
        print("\nNo hay nada para importar.")
        return
    if not sin_preguntar and input('\nPara importar escribí IMPORTAR y Enter: ').strip() != "IMPORTAR":
        print("Cancelado. No se cambió nada.")
        return

    # 3) Copia de seguridad
    (CARPETA / "backups").mkdir(exist_ok=True)
    copia = CARPETA / "backups" / f"ferreteria-antes-de-importar-deudas-{datetime.now():%Y-%m-%d_%H%M%S}.db"
    with sqlite3.connect(str(DB_PATH)) as src, sqlite3.connect(str(copia)) as dst:
        src.backup(dst)
    print(f"\nCopia de seguridad: backups/{copia.name}")

    # 4) Importar todo junto (si algo falla, no queda nada a medias)
    try:
        for d in nuevas:
            c = d["cliente"]
            cli = clientes.get(norm(c["nombre"]))
            if cli is None:
                cli = models.Cliente(nombre=c["nombre"], contacto=c.get("contacto"))
                db.add(cli)
                db.flush()
                clientes[norm(c["nombre"])] = cli
            deuda = models.Deuda(
                cliente_id=cli.id, fecha=fecha(d["fecha"]), total=d["total"], cobrado=d["cobrado"],
                monto=d["saldo"], estado=d["estado"], nota=d.get("nota"), trabajo=d.get("trabajo"),
                fecha_saldada=fecha(d.get("fecha_saldada")), anterior_al_sistema=True,
                registrada_en=fecha(d.get("registrada_en")) or datetime.now(),
            )
            deuda.productos = [
                models.ItemProducto(descripcion=i["descripcion"], cantidad=i["cantidad"],
                                    precio_unitario=i["precio_unitario"], descuento=i.get("descuento") or 0,
                                    fecha=fecha(i.get("fecha")), pagado=False)
                for i in d["lineas"]
            ]
            db.add(deuda)
            ya.add(d["origen"])
        if ajuste is None:
            ajuste = models.Ajuste(clave=CLAVE_AJUSTE)
            db.add(ajuste)
        ajuste.valor = json.dumps(sorted(ya))
        db.commit()
    except Exception as e:
        db.rollback()
        salir(f"No se pudo importar ({e}). No se cambió nada.")

    assert db.query(models.Venta).count() == ventas_antes
    print(f"\nListo: {len(nuevas)} deudas importadas"
          + (f" y {len(clientes_nuevos)} clientes nuevos." if clientes_nuevos else "."))


if __name__ == "__main__":
    main()
