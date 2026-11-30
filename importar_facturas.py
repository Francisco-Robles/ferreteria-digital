"""Suma a ESTA base las facturas de proveedores y sus pagos exportados desde otra PC
(archivo facturas-*.json, armado con exportar_facturas.py).

    py -3.12 importar_facturas.py facturas-2026-11-26.json

- No reemplaza la base: solo AGREGA proveedores (si no existen), facturas y pagos.
- No toca las listas de productos de los proveedores (las líneas de las facturas entran
  como texto), ni ventas, deudas, clientes ni nada más.
- Los pagos entran con su fecha real y cuentan en la caja y las métricas de ESE día, igual
  que si se hubieran cargado a mano acá con «Fecha del pago». Si ese día ya tenía la caja
  cerrada, el cierre queda marcado como desactualizado (se avisa antes de importar).
- Cada pago se aplica a las mismas facturas que en la otra PC; lo que no estaba aplicado
  queda como saldo a favor (o pasa a las pendientes, con la regla de siempre).
- Antes de escribir hace una copia de seguridad en backups/.
- Si una factura o un pago ya se importó (mismo identificador de origen), lo saltea: correrlo
  dos veces no duplica nada. Si acá ya hay una factura igual (mismo proveedor, fecha y total)
  o un pago igual (mismo proveedor, día y monto) cargados a mano, también los saltea y lo dice.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import sqlite3
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
CLAVE_AJUSTE = "facturas_importadas"     # {origen: id acá} de facturas y pagos ya importados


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


def fecha_hora(s):
    return datetime.fromisoformat(s) if s else None


def dia(s):
    return date.fromisoformat(s[:10]) if s else None


def pesos(n) -> str:
    return f"${n:,.0f}".replace(",", ".")


def salir(msg: str) -> None:
    print("\nERROR: " + msg)
    sys.exit(1)


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sin_preguntar = "--si" in sys.argv
    if not args:
        salir("Indicá el archivo. Ej:  py -3.12 importar_facturas.py facturas-2026-11-26.json")
    archivo = Path(args[0])
    if not archivo.exists():
        salir(f"No encuentro el archivo {archivo}")

    # 1) Verificar el archivo ANTES de tocar nada
    try:
        contenido = json.loads(archivo.read_text(encoding="utf-8"))
        datos = {"facturas": contenido["facturas"], "pagos": contenido["pagos"]}
        if hash_datos(datos) != contenido["hash"]:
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
    from app.services import caja, imputacion

    if not Path(DB_PATH).exists():
        salir(f"No encuentro la base {DB_PATH}")

    db = SessionLocal()
    ajuste = db.get(models.Ajuste, CLAVE_AJUSTE)
    ya: dict[str, int] = json.loads(ajuste.valor) if ajuste and ajuste.valor else {}
    provs = {norm(p.nombre): p for p in db.query(models.Proveedor).all()}
    todos_provs = list(provs.values())

    def sin_parentesis(n):
        return norm(re.sub(r"\(.*?\)", " ", n or ""))

    def buscar_proveedor(d):
        """El proveedor de acá: mismo nombre; si no, el único con el mismo nombre sin lo que va
        entre paréntesis («Aliafor (Jonathan)» = «Aliafor»); si no, el único con el mismo formato
        de lista. None = hay que crearlo."""
        p = provs.get(norm(d["nombre"]))
        if p is not None:
            return p
        candidatos = [x for x in todos_provs if sin_parentesis(x.nombre) == sin_parentesis(d["nombre"])]
        if len(candidatos) == 1:
            return candidatos[0]
        if d.get("formato_lista"):
            candidatos = [x for x in todos_provs if x.formato_lista == d["formato_lista"]]
            if len(candidatos) == 1:
                return candidatos[0]
        return None

    # Lo que ya está cargado a mano acá (para no duplicar)
    def clave_f(prov_nombre, fecha_emision, total):
        return (norm(prov_nombre), str(fecha_emision)[:10], round(total or 0, 2))

    def clave_p(prov_nombre, fecha, monto):
        return (norm(prov_nombre), str(fecha)[:10], round(monto or 0, 2))

    existentes_f = {clave_f(f.proveedor.nombre if f.proveedor else "", f.fecha_emision, f.total): f
                    for f in db.query(models.Factura).all()}
    existentes_p = {clave_p(p.proveedor.nombre if p.proveedor else "", p.fecha, p.monto): p
                    for p in db.query(models.Pago).all()}

    facturas_nuevas, facturas_iguales, pagos_nuevos, pagos_iguales = [], [], [], []
    for f in datos["facturas"]:
        if "f:" + f["origen"] in ya:
            continue
        igual = existentes_f.get(clave_f(f["proveedor"]["nombre"], f["fecha_emision"], f["total"]))
        (facturas_iguales if igual else facturas_nuevas).append((f, igual))
    for p in datos["pagos"]:
        if "p:" + p["origen"] in ya:
            continue
        igual = existentes_p.get(clave_p(p["proveedor"]["nombre"], p["fecha"], p["monto"]))
        (pagos_iguales if igual else pagos_nuevos).append((p, igual))
    salteadas = len(datos["facturas"]) - len(facturas_nuevas) - len(facturas_iguales)
    salteados = len(datos["pagos"]) - len(pagos_nuevos) - len(pagos_iguales)

    por_nombre = {d["proveedor"]["nombre"]: d["proveedor"] for d, _ in facturas_nuevas + pagos_nuevos}
    provs_nuevos = sorted((n for n, d in por_nombre.items() if buscar_proveedor(d) is None), key=norm)
    provs_parecidos = sorted(((n, buscar_proveedor(d).nombre) for n, d in por_nombre.items()
                              if buscar_proveedor(d) is not None and norm(buscar_proveedor(d).nombre) != norm(n)),
                             key=lambda x: norm(x[0]))

    # Días de los pagos que ya tienen la caja cerrada acá (el cierre queda desactualizado)
    dias_pagos = sorted({dia(p["fecha"]) for p, _ in pagos_nuevos})
    dias_cerrados = [d for d in dias_pagos if caja.cierre_vigente(db, d) is not None]
    dias_con_ventas = [d for d in dias_pagos if db.query(models.Venta).filter(
        models.Venta.fecha >= datetime.combine(d, datetime.min.time()),
        models.Venta.fecha < datetime.combine(d, datetime.max.time())).first() is not None]

    print(f"Base: {DB_PATH}")
    print(f"Archivo: {archivo.name} (exportado el {contenido['exportado']})")
    print(f"\nFacturas a importar: {len(facturas_nuevas)}  ({pesos(sum(f['total'] for f, _ in facturas_nuevas))})"
          f"   ya importadas antes, se saltean: {salteadas}")
    print(f"Pagos a importar:    {len(pagos_nuevos)}  ({pesos(sum(p['monto'] for p, _ in pagos_nuevos))})"
          f"   ya importados antes, se saltean: {salteados}")
    if facturas_iguales:
        print(f"\nYa hay acá {len(facturas_iguales)} factura(s) igual(es) (mismo proveedor, fecha y total): NO se importan:")
        for f, _ in facturas_iguales:
            print(f"   - {f['proveedor']['nombre']} {f['fecha_emision']} {pesos(f['total'])}")
    if pagos_iguales:
        print(f"\nYa hay acá {len(pagos_iguales)} pago(s) igual(es) (mismo proveedor, día y monto): NO se importan:")
        for p, _ in pagos_iguales:
            print(f"   - {p['proveedor']['nombre']} {p['fecha'][:10]} {pesos(p['monto'])}")
    print(f"\nProveedores nuevos a crear: {len(provs_nuevos)}" + (": " + ", ".join(provs_nuevos) if provs_nuevos else ""))
    for n, aca in provs_parecidos:
        print(f"   «{n}» va al proveedor que acá se llama «{aca}»")
    if pagos_nuevos:
        print(f"\nLos pagos cuentan en la caja y las métricas de su día ({dias_pagos[0]:%d/%m/%Y} a {dias_pagos[-1]:%d/%m/%Y}).")
        if dias_con_ventas:
            print("   Días que acá ya tienen ventas cargadas: " + ", ".join(f"{d:%d/%m}" for d in dias_con_ventas))
        if dias_cerrados:
            print("   OJO: estos días ya tienen la caja cerrada; el cierre va a quedar desactualizado: "
                  + ", ".join(f"{d:%d/%m/%Y}" for d in dias_cerrados))
    print("\nLas listas de productos, ventas, deudas y clientes NO se tocan.")
    if not facturas_nuevas and not pagos_nuevos:
        print("\nNo hay nada para importar.")
        return
    if not sin_preguntar and input("\nPara importar escribí IMPORTAR y Enter: ").strip().lstrip("﻿").upper() != "IMPORTAR":
        print("Cancelado. No se cambió nada.")
        return

    # 3) Copia de seguridad
    carpeta_backups = Path(DB_PATH).resolve().parent / "backups"   # junto a la base (en la notebook, la del programa)
    carpeta_backups.mkdir(exist_ok=True)
    copia = carpeta_backups / f"ferreteria-antes-de-importar-facturas-{datetime.now():%Y-%m-%d_%H%M%S}.db"
    with sqlite3.connect(str(DB_PATH)) as src, sqlite3.connect(str(copia)) as dst:
        src.backup(dst)
    print(f"\nCopia de seguridad: {copia}")

    # 4) Importar todo junto (si algo falla, no queda nada a medias)
    ventas_antes = db.query(models.Venta).count()
    productos_antes = db.query(models.Producto).count()
    try:
        def proveedor(d):
            p = buscar_proveedor(d)
            if p is None:
                p = models.Proveedor(nombre=d["nombre"], contacto=d.get("contacto") or None,
                                     formato_lista=d.get("formato_lista") or None)
                db.add(p)
                db.flush()
                provs[norm(d["nombre"])] = p
            return p

        facturas: dict[str, models.Factura] = {}     # origen -> factura de acá
        for origen, fid in ya.items():
            f = db.get(models.Factura, fid) if origen.startswith("f:") else None
            if f is not None:
                facturas[origen[2:]] = f
        for f, igual in facturas_iguales:             # las iguales cargadas a mano: los pagos van a esas
            facturas[f["origen"]] = igual
        tocados = set()
        for d in (f for f, _ in facturas_nuevas):
            prov = proveedor(d["proveedor"])
            f = models.Factura(
                proveedor_id=prov.id, fecha_emision=dia(d["fecha_emision"]), fecha_vencimiento=dia(d.get("fecha_vencimiento")),
                total=d["total"], descuento=d.get("descuento") or 0,
                descuento_tipo=d.get("descuento_tipo") or "$", descuento_valor=d.get("descuento_valor") or 0, estado="pendiente",
            )
            f.productos = [models.ItemProducto(descripcion=i["descripcion"], cantidad=i["cantidad"],
                                               precio_unitario=i["precio_unitario"], descuento=i.get("descuento") or 0)
                           for i in d["lineas"]]
            db.add(f)
            db.flush()
            facturas[d["origen"]] = f
            ya["f:" + d["origen"]] = f.id
            tocados.add(prov.id)
        for d in (p for p, _ in pagos_nuevos):
            prov = proveedor(d["proveedor"])
            pago = models.Pago(
                proveedor_id=prov.id, factura=facturas.get(d["factura"]) if d.get("factura") else None,
                tipo=d["tipo"], monto=d["monto"], monto_efectivo=d.get("monto_efectivo") or 0,
                monto_transferencia=d.get("monto_transferencia") or 0,
                fecha=fecha_hora(d["fecha"]), registrada_en=fecha_hora(d.get("registrada_en")) or datetime.now(),
            )
            db.add(pago)
            db.flush()
            # las mismas aplicaciones que en la otra PC (si la factura está acá y no se pasa de su total)
            for a in d.get("aplicaciones", []):
                f = facturas.get(a["factura"])
                monto = round(min(a["monto"], f.saldo), 2) if f is not None else 0
                if monto > imputacion.CENTAVO:
                    db.add(models.AplicacionPago(pago=pago, factura=f, monto=monto))
            ya["p:" + d["origen"]] = pago.id
            caja.tocar_cierre(db, pago.fecha)
            tocados.add(prov.id)
        # lo que haya quedado sin aplicar sigue la regla de siempre; estado de cada factura
        for prov_id in tocados:
            imputacion.acomodar(db, prov_id)
        if ajuste is None:
            ajuste = models.Ajuste(clave=CLAVE_AJUSTE)
            db.add(ajuste)
        # se guardan con prefijo (f: factura, p: pago); los de facturas iguales también, para no volver a mostrarlos
        for f, igual in facturas_iguales:
            ya["f:" + f["origen"]] = igual.id
        for p, igual in pagos_iguales:
            ya["p:" + p["origen"]] = igual.id
        ajuste.valor = json.dumps(ya)
        db.commit()
    except Exception as e:
        db.rollback()
        salir(f"No se pudo importar ({e}). No se cambió nada.")

    assert db.query(models.Venta).count() == ventas_antes
    assert db.query(models.Producto).count() == productos_antes
    deuda = round(sum(f.saldo for f in db.query(models.Factura).all()), 2)
    print(f"\nListo: {len(facturas_nuevas)} facturas y {len(pagos_nuevos)} pagos importados"
          + (f", {len(provs_nuevos)} proveedor{'es' if len(provs_nuevos) != 1 else ''} nuevo{'s' if len(provs_nuevos) != 1 else ''}" if provs_nuevos else "") + ".")
    print(f"Hoy se le debe a los proveedores (en esta base): {pesos(deuda)}")
    if dias_cerrados:
        print("Volvé a cerrar la caja de: " + ", ".join(f"{d:%d/%m/%Y}" for d in dias_cerrados))


if __name__ == "__main__":
    main()
