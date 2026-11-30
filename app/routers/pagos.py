"""Pagos a proveedores: a una factura o al proveedor ("a cuenta").

Cómo se aplica cada pago a las facturas (de la más vieja a la más nueva, sobrante a la
siguiente, saldo a favor) está en services/imputacion.py. En la caja, las métricas y el
historial cada pago cuenta UNA vez, por su monto.
"""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import caja, cobros, fechas, imputacion

router = APIRouter(prefix="/api/pagos", tags=["pagos"])


def sumar_pagos(pagos) -> dict:
    """Total, efectivo y transferencia de una lista de pagos (un mixto aporta a los dos)."""
    return {
        "total": round(sum(p.monto or 0 for p in pagos), 2),
        "efectivo": round(sum(p.monto_efectivo or 0 for p in pagos), 2),
        "transferencia": round(sum(p.monto_transferencia or 0 for p in pagos), 2),
        "cantidad": len(pagos),
    }


def aplicaciones_de(p: models.Pago) -> list[dict]:
    return [{"factura_id": a.factura_id, "monto": a.monto,
             "fecha_emision": a.factura.fecha_emision if a.factura else None,
             "total": a.factura.total if a.factura else None,
             "estado": a.factura.estado if a.factura else None}
            for a in sorted(p.aplicaciones, key=lambda a: (a.factura.fecha_emision, a.factura_id) if a.factura else (date.min, 0))]


def pago_dict(p: models.Pago, aviso: str | None = None) -> dict:
    return {
        "id": p.id, "proveedor_id": p.proveedor_id, "factura_id": p.factura_id,
        "aplicaciones": aplicaciones_de(p), "sin_aplicar": p.sin_aplicar,
        "fecha": p.fecha, "tipo": p.tipo, "monto": p.monto,
        "monto_efectivo": p.monto_efectivo or 0, "monto_transferencia": p.monto_transferencia or 0,
        "registrada_en": p.registrada_en, "aviso_cierre": aviso,
    }


def _proveedor_y_factura(db: Session, data: schemas.PagoCreate) -> tuple[int, models.Factura | None]:
    factura = None
    if data.factura_id is not None:
        factura = db.get(models.Factura, data.factura_id)
        if factura is None:
            raise HTTPException(404, "Factura no encontrada")
        if data.proveedor_id is not None and data.proveedor_id != factura.proveedor_id:
            raise HTTPException(400, "La factura es de otro proveedor")
        return factura.proveedor_id, factura
    if data.proveedor_id is None:
        raise HTTPException(400, "Elegí el proveedor (o la factura) del pago")
    if db.get(models.Proveedor, data.proveedor_id) is None:
        raise HTTPException(400, "El proveedor no existe")
    return data.proveedor_id, None


@router.get("", response_model=list[schemas.Pago])
def listar(factura_id: int | None = None, proveedor_id: int | None = None, db: Session = Depends(get_db)):
    """Pagos (los más nuevos primero). `factura_id`: los que se le aplicaron a esa factura."""
    query = db.query(models.Pago)
    if factura_id is not None:
        query = query.filter(models.Pago.aplicaciones.any(models.AplicacionPago.factura_id == factura_id))
    if proveedor_id is not None:
        query = query.filter(models.Pago.proveedor_id == proveedor_id)
    return [pago_dict(p) for p in query.order_by(models.Pago.fecha.desc(), models.Pago.id.desc()).all()]


@router.get("/simular")
def simular(monto: float, proveedor_id: int | None = None, factura_id: int | None = None,
            pago_id: int | None = None, db: Session = Depends(get_db)):
    """Antes de guardar: a qué facturas se aplicaría un pago de `monto` y cuánto quedaría a
    favor. No guarda nada. `pago_id`: si se está editando un pago."""
    prov_id, _f = _proveedor_y_factura(db, schemas.PagoCreate(proveedor_id=proveedor_id, factura_id=factura_id))
    return imputacion.simular(db, prov_id, monto, factura_id, sin_pago=pago_id)


@router.post("", response_model=schemas.Pago)
def crear(data: schemas.PagoCreate, db: Session = Depends(get_db)):
    """Registra un pago a un proveedor (efectivo, transferencia o mixto, igual que en
    Ventas), a una factura o al proveedor, y lo aplica a sus facturas."""
    prov_id, factura = _proveedor_y_factura(db, data)
    try:
        monto, efectivo, transferencia, tipo = cobros.monto_y_reparto(
            data.monto, data.monto_efectivo, data.monto_transferencia, data.tipo)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    try:
        cuando = fechas.momento(data.fecha, data.hora, ultimo=fechas.ultimo_de(db, models.Pago.fecha), que="un pago")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    pago = models.Pago(proveedor_id=prov_id, factura=factura, tipo=tipo, monto=monto, fecha=cuando,
                       monto_efectivo=efectivo, monto_transferencia=transferencia)
    db.add(pago)
    imputacion.acomodar(db, prov_id)
    aviso = caja.tocar_cierre(db, cuando)
    db.commit()
    db.refresh(pago)
    return pago_dict(pago, aviso)


@router.put("/{pago_id}", response_model=schemas.Pago)
def editar(pago_id: int, data: schemas.PagoUpdate, db: Session = Depends(get_db)):
    """Corrige un pago: monto y forma (si vienen) y/o el día y la hora en que se pagó.
    Sus aplicaciones se deshacen y se rehacen con el monto nuevo."""
    pago = db.get(models.Pago, pago_id)
    if pago is None:
        raise HTTPException(404, "Pago no encontrado")
    antes = pago.fecha
    if any(v is not None for v in (data.monto, data.monto_efectivo, data.monto_transferencia, data.tipo)):
        try:
            pago.monto, pago.monto_efectivo, pago.monto_transferencia, pago.tipo = cobros.monto_y_reparto(
                data.monto, data.monto_efectivo, data.monto_transferencia, data.tipo or pago.tipo)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
    try:
        pago.fecha = fechas.cambiar_momento(pago.fecha, data.fecha, data.hora,
                                            ultimo=fechas.ultimo_de(db, models.Pago.fecha), que="un pago")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    imputacion.deshacer_aplicaciones(pago)
    imputacion.acomodar(db, pago.proveedor_id)
    avisos = [a for f in {antes.date(), pago.fecha.date()} if (a := caja.tocar_cierre(db, f))]
    db.commit()
    db.refresh(pago)
    return pago_dict(pago, avisos[0] if avisos else None)


@router.get("/resumen")
def resumen(dias: int = 30, db: Session = Depends(get_db)):
    """Total pagado a proveedores en los últimos `dias`, por forma de pago."""
    desde = datetime.now() - timedelta(days=dias)
    pagos = db.query(models.Pago).filter(models.Pago.fecha >= desde).all()
    return {"dias": dias, **sumar_pagos(pagos)}


@router.get("/historial")
def historial(proveedor_id: int | None = None, desde: date | None = None, hasta: date | None = None,
              db: Session = Depends(get_db)):
    """Todos los pagos a proveedores, del más nuevo al más viejo, con su proveedor, su
    factura (si fue a una) y a qué facturas se aplicó. Filtros por proveedor y fechas
    (ambas inclusive). Cada pago cuenta una vez, por su monto."""
    query = db.query(models.Pago)
    if proveedor_id is not None:
        query = query.filter(models.Pago.proveedor_id == proveedor_id)
    if desde is not None:
        query = query.filter(models.Pago.fecha >= datetime.combine(desde, time.min))
    if hasta is not None:
        query = query.filter(models.Pago.fecha < datetime.combine(hasta + timedelta(days=1), time.min))
    pagos = query.order_by(models.Pago.fecha.desc(), models.Pago.id.desc()).all()
    filas = []
    for p in pagos:
        f = p.factura
        filas.append({
            **pago_dict(p),
            "factura": {"id": f.id, "fecha_emision": f.fecha_emision, "total": f.total, "estado": f.estado} if f else None,
            "proveedor": {"id": p.proveedor_id, "nombre": p.proveedor.nombre if p.proveedor else "?"},
        })
    return {"pagos": filas, **sumar_pagos(pagos)}


@router.delete("/{pago_id}")
def eliminar(pago_id: int, db: Session = Depends(get_db)):
    """Borra el pago: sus aplicaciones se deshacen (las facturas vuelven a deber eso, salvo
    que haya saldo a favor del proveedor para cubrirlas)."""
    pago = db.get(models.Pago, pago_id)
    if pago is None:
        raise HTTPException(404, "Pago no encontrado")
    prov_id = pago.proveedor_id
    aviso = caja.tocar_cierre(db, pago.fecha)
    imputacion.deshacer_aplicaciones(pago)
    if pago.factura is not None:
        pago.factura.pagos_directos.remove(pago)
    db.delete(pago)
    db.flush()
    imputacion.acomodar(db, prov_id)
    db.commit()
    return {"ok": True, "aviso_cierre": aviso}
