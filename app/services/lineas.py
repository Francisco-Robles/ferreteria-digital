"""Líneas (ItemProducto) de deudas, facturas y pedidos.

Una línea puede ser un producto de la lista de un proveedor (`producto_id`) o
texto libre (`descripcion`). Si viene un producto y no viene texto, se copia
el nombre del producto a `descripcion`: así la línea sigue diciendo lo mismo
aunque después cambie o se borre la lista.
"""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models

# En deudas, el importe cargado sin detalle ("me debe $5000") es una línea más, con su fecha
SIN_DETALLE = "Sin detalle"
# Corrección del saldo a mano: una línea con la diferencia (puede ser negativa)
AJUSTE = "Ajuste de saldo"


def armar_lineas(db: Session, items, fecha_por_defecto: date | None = None) -> list[models.ItemProducto]:
    """`fecha_por_defecto`: en deudas, el día de las líneas que no traen fecha (nunca futuro)."""
    lineas = []
    for n, i in enumerate(items, 1):
        descripcion = (i.descripcion or "").strip() or None
        producto = db.get(models.Producto, i.producto_id) if i.producto_id else None
        if i.producto_id and producto is None:
            raise HTTPException(400, f"Línea {n}: el producto {i.producto_id} no existe")
        if producto is None and not descripcion:
            raise HTTPException(400, f"Línea {n}: falta el producto o la descripción")
        if (i.cantidad or 0) < 1:
            raise HTTPException(400, f"Línea {n}: la cantidad tiene que ser al menos 1")
        if (i.precio_unitario or 0) < 0 and descripcion != AJUSTE:
            raise HTTPException(400, f"Línea {n}: el precio no puede ser negativo")
        fecha = getattr(i, "fecha", None) or fecha_por_defecto
        if fecha and fecha > date.today():
            raise HTTPException(400, f"Línea {n}: la fecha no puede ser futura")
        if not 0 <= (i.descuento or 0) <= 100:
            raise HTTPException(400, f"Línea {n}: el descuento va de 0 a 100 %")
        lineas.append(models.ItemProducto(
            producto_id=producto.id if producto else None,
            descripcion=descripcion or producto.nombre,
            cantidad=i.cantidad,
            precio_unitario=round(i.precio_unitario or 0, 2),
            descuento=i.descuento or 0,
            fecha=fecha,
        ))
    return lineas
