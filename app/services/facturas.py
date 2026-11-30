"""Facturas de proveedores: la lista del proveedor se va armando con sus facturas.

Al guardar una factura, cada línea se busca en la lista de ese proveedor:
1. por el producto elegido (si es de ese proveedor),
2. si no, por código (sin distinguir mayúsculas ni espacios),
3. si no, por nombre normalizado (sin acentos, mayúsculas ni espacios de más).

- No está  -> se da de alta como Producto del proveedor con el precio unitario de la factura.
- Está y el precio cambió -> se actualiza el precio.
- Está con el mismo precio -> no se toca.
Las líneas sin precio no dan de alta nada (no se agregan productos a $0).

`sincronizar_lista(..., aplicar=False)` solo dice qué haría (previsualización).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .. import models
from .parsers.base import norm


def _clave_codigo(codigo) -> str:
    return norm(codigo).replace(" ", "") if codigo else ""


def sincronizar_lista(db: Session, proveedor_id: int, items, lineas: list, aplicar: bool) -> list[dict]:
    """`items` = líneas tal como llegaron (con `codigo`); `lineas` = los ItemProducto
    armados (mismo orden). Si `aplicar`, crea/actualiza productos y vincula cada
    línea a su producto. Devuelve qué pasa con cada línea."""
    productos = db.query(models.Producto).filter(models.Producto.proveedor_id == proveedor_id).all()
    por_id = {p.id: p for p in productos}
    por_codigo = {_clave_codigo(p.codigo): p for p in productos if p.codigo}
    por_nombre = {norm(p.nombre): p for p in productos}

    acciones = []
    for n, (item, linea) in enumerate(zip(items, lineas), 1):
        codigo = (getattr(item, "codigo", None) or "").strip() or None
        nombre = linea.descripcion
        precio = round(linea.precio_unitario or 0, 2)

        prod = por_id.get(linea.producto_id) if linea.producto_id else None
        if prod is None and codigo:
            prod = por_codigo.get(_clave_codigo(codigo))
        if prod is None:
            prod = por_nombre.get(norm(nombre))

        accion = {"linea": n, "descripcion": nombre, "codigo": codigo or (prod.codigo if prod else None),
                  "precio_nuevo": precio, "precio_anterior": prod.precio if prod else None,
                  "producto_id": prod.id if prod else None}
        if prod is None and precio <= 0:
            accion["accion"] = "sin_precio"
        elif prod is None:
            accion["accion"] = "nuevo"
            if aplicar:
                prod = models.Producto(nombre=nombre, codigo=codigo, precio=precio, proveedor_id=proveedor_id)
                db.add(prod)
                db.flush()
                accion["producto_id"] = prod.id
                # para que otra línea igual de la misma factura no lo cree dos veces
                por_id[prod.id] = prod
                por_nombre[norm(nombre)] = prod
                if codigo:
                    por_codigo[_clave_codigo(codigo)] = prod
        elif precio > 0 and abs((prod.precio or 0) - precio) > 0.005:
            accion["accion"] = "actualiza"
            if aplicar:
                prod.precio = precio
        else:
            accion["accion"] = "sin_cambios"
        if aplicar and prod is not None:
            linea.producto_id = prod.id
        acciones.append(accion)
    return acciones


def registrar_informe(db: Session, factura: models.Factura, acciones: list[dict]):
    """Deja en "Informes de listas" lo que la factura cambió en la lista del
    proveedor (productos nuevos, aumentos y bajas), igual que al importar una
    lista. Si no cambió nada, no crea informe. Devuelve el informe o None."""
    nuevos = [a for a in acciones if a["accion"] == "nuevo"]
    actualizados = [a for a in acciones if a["accion"] == "actualiza"]
    if not nuevos and not actualizados:
        return None

    def variacion(a):
        anterior = a["precio_anterior"]
        return round((a["precio_nuevo"] - anterior) / anterior * 100, 2) if anterior else None

    aumentos = [a for a in actualizados if a["precio_nuevo"] > (a["precio_anterior"] or 0)]
    bajas = [a for a in actualizados if a not in aumentos]
    promedio = lambda xs: round(sum(xs) / len(xs), 2) if xs else 0.0  # noqa: E731
    informe = models.InformeImportacion(
        proveedor_id=factura.proveedor_id,
        archivo=f"Factura #{factura.id}",
        factura_id=factura.id,
        primera_carga=False,
        total_lista=len(acciones),
        nuevos=len(nuevos), aumentos=len(aumentos), bajas=len(bajas),
        sin_cambios=sum(1 for a in acciones if a["accion"] == "sin_cambios"),
        no_figuran=0,  # una factura no trae la lista entera: no se informa lo que "no figura"
        aumento_promedio=promedio([v for v in map(variacion, aumentos) if v is not None]),
        baja_promedio=promedio([v for v in map(variacion, bajas) if v is not None]),
    )
    db.add(informe)
    db.flush()
    for tipo, grupo in (("nuevo", nuevos), ("aumento", aumentos), ("baja", bajas)):
        for a in grupo:
            db.add(models.CambioImportacion(
                informe_id=informe.id, tipo=tipo, nombre=a["descripcion"], codigo=a["codigo"],
                precio_anterior=a["precio_anterior"] if tipo != "nuevo" else None,
                precio_nuevo=a["precio_nuevo"], variacion=variacion(a) if tipo != "nuevo" else None,
            ))
    return informe
