"""Exporta las facturas de proveedores y sus pagos de ESTA base a un archivo, para
sumarlos a la base de otra PC (la notebook del negocio) con importar_facturas.py.

    py -3.12 exportar_facturas.py            -> facturas-AAAA-MM-DD.json en esta carpeta
    py -3.12 exportar_facturas.py otro.json

No cambia nada en esta base: solo lee. El archivo lleva:
- cada factura con su proveedor (por nombre), fechas, total, descuento y sus líneas;
- cada pago con su proveedor, a qué factura fue (si fue a una), fecha, forma de pago y
  a qué facturas se aplicó;
- un identificador de origen por factura y por pago (así importarlo dos veces no
  duplica nada) y una verificación (hash) para detectar si se dañó al copiarlo.
"""
from __future__ import annotations

import hashlib
import json
import socket
import sys
import uuid
from datetime import date, datetime
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
# Espacio de nombres fijo: el mismo dato da siempre el mismo identificador de origen
ESPACIO = uuid.UUID("5d0f5e6c-2b1e-4c8e-9a51-6c1f0a7e3b21")


def hash_datos(datos) -> str:
    return hashlib.sha256(json.dumps(datos, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def iso(v):
    return v.isoformat(sep=" ") if isinstance(v, datetime) else (v.isoformat() if isinstance(v, date) else v)


def main() -> None:
    sys.path.insert(0, str(CARPETA))
    from app import main as _app_main  # noqa: F401  (deja la base al día, igual que al abrir el programa)
    from app import models
    from app.database import DB_PATH, SessionLocal

    db = SessionLocal()
    # El origen se arma con esta PC y el id de cada cosa: no cambia si se exporta de nuevo
    pc = socket.gethostname()
    origen_f = {f.id: str(uuid.uuid5(ESPACIO, f"factura|{pc}|{f.id}|{f.fecha_emision}|{f.proveedor_id}"))
                for f in db.query(models.Factura).all()}
    origen_p = {p.id: str(uuid.uuid5(ESPACIO, f"pago|{pc}|{p.id}|{p.registrada_en or p.fecha}"))
                for p in db.query(models.Pago).all()}

    def prov(p):
        return {"nombre": p.nombre, "contacto": p.contacto, "formato_lista": p.formato_lista} if p else None

    facturas = []
    for f in db.query(models.Factura).order_by(models.Factura.fecha_emision, models.Factura.id):
        facturas.append({
            "origen": origen_f[f.id], "proveedor": prov(f.proveedor),
            "fecha_emision": iso(f.fecha_emision), "fecha_vencimiento": iso(f.fecha_vencimiento),
            "total": f.total, "descuento": f.descuento or 0,
            "descuento_tipo": f.descuento_tipo or "$", "descuento_valor": f.descuento_valor if f.descuento_valor is not None else (f.descuento or 0),
            "lineas": [{"descripcion": i.descripcion or (i.producto.nombre if getattr(i, "producto", None) else "") or "",
                        "cantidad": i.cantidad, "precio_unitario": i.precio_unitario, "descuento": i.descuento or 0}
                       for i in f.productos],
            "estado": f.estado, "pagado": f.pagado,
        })
    pagos = []
    for p in db.query(models.Pago).order_by(models.Pago.fecha, models.Pago.id):
        if p.proveedor is None:
            continue   # (un pago sin proveedor no se puede ubicar en la otra base)
        pagos.append({
            "origen": origen_p[p.id], "proveedor": prov(p.proveedor),
            "factura": origen_f.get(p.factura_id) if p.factura_id else None,
            "fecha": iso(p.fecha), "registrada_en": iso(p.registrada_en),
            "tipo": p.tipo, "monto": p.monto,
            "monto_efectivo": p.monto_efectivo or 0, "monto_transferencia": p.monto_transferencia or 0,
            "aplicaciones": [{"factura": origen_f[a.factura_id], "monto": a.monto} for a in p.aplicaciones],
        })
    datos = {"facturas": facturas, "pagos": pagos}
    contenido = {"exportado": f"{datetime.now():%d/%m/%Y %H:%M}", "hash": hash_datos(datos), **datos}

    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else CARPETA / f"facturas-{date.today():%Y-%m-%d}.json"
    destino.write_text(json.dumps(contenido, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Base: {DB_PATH}")
    print(f"{len(facturas)} facturas (total ${sum(f['total'] for f in facturas):,.0f}) y "
          f"{len(pagos)} pagos (${sum(p['monto'] for p in pagos):,.0f}) -> {destino}".replace(",", "."))


if __name__ == "__main__":
    main()
