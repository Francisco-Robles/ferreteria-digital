"""Facturas de compra a proveedores.

Lo pagado de cada factura y su estado (pendiente / parcial / pagada) salen de las
aplicaciones de los pagos (ver services/imputacion.py).
"""
import math

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import cobros, imputacion
from ..services.facturas import registrar_informe, sincronizar_lista
from ..services.lineas import armar_lineas

router = APIRouter(prefix="/api/facturas", tags=["facturas"])

POR_PAGINA = 50


def _descuento(data: schemas.FacturaCreate) -> tuple[str, float]:
    """(tipo, valor) del descuento general. Sin tipo: el `descuento` de siempre, en pesos."""
    tipo = data.descuento_tipo
    if tipo is None:
        return "$", round(data.descuento or 0, 2)
    if tipo not in ("%", "$"):
        raise HTTPException(400, "El descuento es en % o en $")
    valor = round(data.descuento_valor or 0, 2)
    if valor < 0:
        raise HTTPException(400, "El descuento no puede ser negativo")
    if tipo == "%" and valor > 100:
        raise HTTPException(400, "El descuento no puede ser más del 100 %")
    return tipo, valor


def _armar(db: Session, data: schemas.FacturaCreate):
    """Valida y arma líneas + total. El total sale de las líneas (con sus % de descuento)
    menos el descuento general: en % se calcula sobre ese subtotal; en $ es el importe. Sin
    líneas, se usa el total a mano. Devuelve (líneas, total, (tipo, valor, pesos))."""
    if db.get(models.Proveedor, data.proveedor_id) is None:
        raise HTTPException(400, "El proveedor no existe")
    tipo, valor = _descuento(data)
    if tipo == "$" and valor < 0:
        raise HTTPException(400, "El descuento no puede ser negativo")
    lineas = armar_lineas(db, data.items)
    if lineas:
        subtotal = round(sum(cobros.subtotal_linea(l.cantidad, l.precio_unitario, l.descuento) for l in lineas), 2)
        pesos = round(subtotal * valor / 100, 2) if tipo == "%" else valor
        total = cobros.total_items(lineas, pesos)
    else:
        if not data.total or data.total <= 0:
            raise HTTPException(400, "Cargá los productos de la factura o su total")
        total = round(data.total, 2)
        pesos = 0.0 if tipo == "%" else valor   # sin líneas no hay sobre qué calcular el %
    return lineas, total, (tipo, valor, pesos)


def _poner_descuento(factura: models.Factura, desc: tuple) -> None:
    factura.descuento_tipo, factura.descuento_valor, factura.descuento = desc


def _resumen_previa(lineas, total, descuento, acciones) -> dict:
    subtotal = round(sum(cobros.subtotal_linea(l.cantidad, l.precio_unitario, l.descuento) for l in lineas), 2)
    return {
        "subtotal": subtotal, "descuento": round(descuento or 0, 2), "total": total,
        "lineas": acciones,
        "nuevos": sum(1 for a in acciones if a["accion"] == "nuevo"),
        "actualizados": sum(1 for a in acciones if a["accion"] == "actualiza"),
    }


def _query(db: Session, proveedor_id: int | None, estado: str | None):
    query = db.query(models.Factura)
    if proveedor_id is not None:
        query = query.filter(models.Factura.proveedor_id == proveedor_id)
    if estado == "con_saldo":
        query = query.filter(models.Factura.estado != "pagada")
    elif estado:
        query = query.filter(models.Factura.estado == estado)
    return query


@router.get("", response_model=list[schemas.Factura])
def listar(proveedor_id: int | None = None, estado: str | None = None, db: Session = Depends(get_db)):
    """Todas las facturas (sin paginar). `estado`: pendiente | parcial | pagada | con_saldo."""
    return _query(db, proveedor_id, estado).order_by(models.Factura.fecha_emision.desc(), models.Factura.id.desc()).all()


@router.get("/listado")
def listado(proveedor_id: int | None = None, estado: str | None = None, pagina: int = 1,
            por_pagina: int = POR_PAGINA, db: Session = Depends(get_db)):
    """La lista de la pantalla, de a `por_pagina` (50), con los filtros. Los totales
    (cantidad, lo adeudado, el saldo a favor) son de TODO lo filtrado, no solo de la página."""
    por_pagina = max(1, min(por_pagina, 200))
    query = _query(db, proveedor_id, estado)
    total = query.count()
    paginas = max(1, math.ceil(total / por_pagina))
    pagina = max(1, min(pagina, paginas))
    filas = (query.order_by(models.Factura.fecha_emision.desc(), models.Factura.id.desc())
             .offset((pagina - 1) * por_pagina).limit(por_pagina).all())
    todas = query.all()
    adeudado = round(sum(f.saldo for f in todas), 2)
    a_favor = (imputacion.saldo_a_favor(db, proveedor_id) if proveedor_id is not None
               else round(sum(p.sin_aplicar for p in db.query(models.Pago).all()), 2))
    return {
        "facturas": [schemas.Factura.model_validate(f) for f in filas],
        "total": total, "pagina": pagina, "paginas": paginas, "por_pagina": por_pagina,
        "adeudado": adeudado, "con_saldo": sum(1 for f in todas if f.saldo > imputacion.CENTAVO),
        "saldo_a_favor": a_favor,
    }


@router.get("/deuda-por-proveedor")
def deuda_por_proveedor(proveedor_id: int | None = None, db: Session = Depends(get_db)):
    """Cuánto se le debe hoy a cada proveedor (lo que les falta pagar a sus facturas) y el
    saldo a favor que tiene cada uno (pagos que sobraron). Con `proveedor_id`, solo ese."""
    q = db.query(models.Factura)
    qp = db.query(models.Pago)
    if proveedor_id is not None:
        q = q.filter(models.Factura.proveedor_id == proveedor_id)
        qp = qp.filter(models.Pago.proveedor_id == proveedor_id)
    acumulado: dict[int, dict] = {}

    def entrada(pid):
        if pid not in acumulado:
            prov = db.get(models.Proveedor, pid) if pid is not None else None
            acumulado[pid] = {"proveedor_id": pid, "proveedor": prov.nombre if prov else "?",
                              "saldo": 0.0, "facturas_pendientes": 0, "saldo_a_favor": 0.0}
        return acumulado[pid]

    for f in q.all():
        if f.saldo > imputacion.CENTAVO:
            e = entrada(f.proveedor_id)
            e["saldo"] = round(e["saldo"] + f.saldo, 2)
            e["facturas_pendientes"] += 1
    for p in qp.all():
        if p.sin_aplicar > imputacion.CENTAVO and p.proveedor_id is not None:
            e = entrada(p.proveedor_id)
            e["saldo_a_favor"] = round(e["saldo_a_favor"] + p.sin_aplicar, 2)
    resultado = sorted(acumulado.values(), key=lambda x: (-x["saldo"], -x["saldo_a_favor"], x["proveedor"]))
    return {"total_general": round(sum(e["saldo"] for e in resultado), 2),
            "total_a_favor": round(sum(e["saldo_a_favor"] for e in resultado), 2),
            "proveedores": resultado}


@router.post("/previsualizar")
def previsualizar(data: schemas.FacturaCreate, db: Session = Depends(get_db)):
    """Total de la factura y qué productos de la lista del proveedor se van a
    crear o actualizar al guardarla. No guarda nada."""
    lineas, total, desc = _armar(db, data)
    acciones = sincronizar_lista(db, data.proveedor_id, data.items, lineas, aplicar=False)
    r = _resumen_previa(lineas, total, desc[2], acciones)
    r["descuento_tipo"], r["descuento_valor"] = desc[0], desc[1]
    return r


@router.get("/{factura_id}", response_model=schemas.Factura)
def obtener(factura_id: int, db: Session = Depends(get_db)):
    factura = db.get(models.Factura, factura_id)
    if factura is None:
        raise HTTPException(404, "Factura no encontrada")
    return factura


@router.post("", response_model=schemas.Factura)
def crear(data: schemas.FacturaCreate, db: Session = Depends(get_db)):
    """Factura nueva. Si el proveedor tiene saldo a favor, se le aplica sola."""
    lineas, total, desc = _armar(db, data)
    factura = models.Factura(
        proveedor_id=data.proveedor_id,
        fecha_vencimiento=data.fecha_vencimiento,
        total=total,
    )
    _poner_descuento(factura, desc)
    if data.fecha_emision:
        factura.fecha_emision = data.fecha_emision
    acciones = sincronizar_lista(db, data.proveedor_id, data.items, lineas, aplicar=True)
    factura.productos = lineas
    db.add(factura)
    db.flush()  # para tener el id de la factura en el informe
    registrar_informe(db, factura, acciones)
    imputacion.acomodar(db, factura.proveedor_id)
    db.commit()
    db.refresh(factura)
    return factura


@router.put("/{factura_id}", response_model=schemas.Factura)
def editar(factura_id: int, data: schemas.FacturaCreate, db: Session = Depends(get_db)):
    """Reemplaza el detalle de la factura y recalcula el total. Si el total baja de lo ya
    aplicado, lo de más vuelve a sus pagos (pasa a otras facturas o queda a favor); si sube,
    el saldo a favor del proveedor (si hay) la cubre."""
    factura = db.get(models.Factura, factura_id)
    if factura is None:
        raise HTTPException(404, "Factura no encontrada")
    lineas, total, desc = _armar(db, data)
    acciones = sincronizar_lista(db, data.proveedor_id, data.items, lineas, aplicar=True)
    prov_antes = factura.proveedor_id
    if prov_antes != data.proveedor_id:
        # Cambió de proveedor: lo que tenía aplicado era plata del otro proveedor
        for ap in list(factura.aplicaciones):
            imputacion.quitar_aplicacion(ap)
        for p in list(factura.pagos_directos):
            p.factura = None
    factura.proveedor_id = data.proveedor_id
    factura.fecha_vencimiento = data.fecha_vencimiento
    if data.fecha_emision:
        factura.fecha_emision = data.fecha_emision
    _poner_descuento(factura, desc)
    factura.productos = lineas
    factura.total = total
    registrar_informe(db, factura, acciones)
    imputacion.acomodar(db, prov_antes)
    if prov_antes != factura.proveedor_id:
        imputacion.acomodar(db, factura.proveedor_id)
    db.commit()
    db.refresh(factura)
    return factura


@router.delete("/{factura_id}")
def eliminar(factura_id: int, db: Session = Depends(get_db)):
    """Borra la factura. Los pagos NO se borran (la plata salió igual): lo que tenía
    aplicado vuelve a sus pagos y pasa a otras facturas pendientes o queda a favor."""
    factura = db.get(models.Factura, factura_id)
    if factura is None:
        raise HTTPException(404, "Factura no encontrada")
    prov_id = factura.proveedor_id
    for ap in list(factura.aplicaciones):
        imputacion.quitar_aplicacion(ap)
    for p in list(factura.pagos_directos):
        p.factura = None
    db.delete(factura)
    db.flush()
    imputacion.acomodar(db, prov_id)
    db.commit()
    return {"ok": True, "saldo_a_favor": imputacion.saldo_a_favor(db, prov_id) if prov_id else 0}
