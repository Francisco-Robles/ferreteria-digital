"""Imputación de los pagos a proveedores a sus facturas.

Un pago es a una factura o al proveedor ("a cuenta"). Cuánto paga de cada factura lo dicen
sus aplicaciones (`AplicacionPago`), y el estado de cada factura sale de lo aplicado.

Regla:
- un pago a una factura cubre primero esa factura; el sobrante sigue como un pago al proveedor;
- un pago al proveedor se aplica a sus facturas pendientes de la MÁS VIEJA a la más nueva
  (por fecha de emisión) hasta agotar el monto;
- si sobra y no hay más pendientes, queda como SALDO A FAVOR del proveedor: se aplica solo a
  las facturas que se carguen después (o a las que vuelvan a tener saldo).

Siempre vale: un proveedor no tiene a la vez saldo a favor y facturas pendientes.

`acomodar(db, proveedor_id)` deja todo eso al día y se llama después de cualquier cambio
(pago nuevo, editado o borrado; factura nueva, editada o borrada). Lo que ya estaba aplicado
no se mueve, salvo que una factura haya quedado con más aplicado que su total (se le saca
lo de más, empezando por los pagos más nuevos) o que se rehagan las de un pago editado.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .. import models

CENTAVO = 0.005


def _r(x: float) -> float:
    return round(x or 0, 2)


def quitar_aplicacion(ap: models.AplicacionPago) -> None:
    """Saca una aplicación de los dos lados (pago y factura): se borra al guardar."""
    if ap.pago is not None and ap in ap.pago.aplicaciones:
        ap.pago.aplicaciones.remove(ap)
    if ap.factura is not None and ap in ap.factura.aplicaciones:
        ap.factura.aplicaciones.remove(ap)


def deshacer_aplicaciones(pago: models.Pago) -> None:
    for ap in list(pago.aplicaciones):
        quitar_aplicacion(ap)


def _aplicar(db: Session, pago: models.Pago, factura: models.Factura, monto: float) -> None:
    for ap in pago.aplicaciones:        # mismo pago y misma factura: se suma a la que hay
        if ap.factura is factura:
            ap.monto = _r(ap.monto + monto)
            return
    db.add(models.AplicacionPago(pago=pago, factura=factura, monto=_r(monto)))


def pendientes(db: Session, proveedor_id: int) -> list[models.Factura]:
    """Facturas con saldo del proveedor, de la más vieja a la más nueva."""
    facturas = (db.query(models.Factura).filter(models.Factura.proveedor_id == proveedor_id)
                .order_by(models.Factura.fecha_emision, models.Factura.id).all())
    return [f for f in facturas if f.saldo > CENTAVO]


def repartir(db: Session, pago: models.Pago) -> None:
    """Aplica lo que le queda sin aplicar a un pago: su factura primero, después las
    pendientes del proveedor de la más vieja a la más nueva. Lo que sobra queda a favor."""
    resto = pago.sin_aplicar
    if resto <= CENTAVO:
        return
    destinos = []
    f0 = pago.factura
    if f0 is not None and f0.proveedor_id == pago.proveedor_id:
        destinos.append(f0)
    destinos += [f for f in pendientes(db, pago.proveedor_id) if f is not f0]
    for f in destinos:
        if resto <= CENTAVO:
            break
        m = min(resto, f.saldo)
        if m > CENTAVO:
            _aplicar(db, pago, f, m)
            resto = _r(resto - m)


def estado_factura(f: models.Factura) -> str:
    pagado = f.pagado
    if pagado <= CENTAVO:
        return "pendiente"
    return "pagada" if pagado >= _r(f.total) - CENTAVO else "parcial"


def acomodar(db: Session, proveedor_id: int | None) -> None:
    """Deja las aplicaciones de un proveedor al día (ver la regla arriba) y el estado de
    cada una de sus facturas."""
    if proveedor_id is None:
        return
    db.flush()
    facturas = (db.query(models.Factura).filter(models.Factura.proveedor_id == proveedor_id)
                .order_by(models.Factura.fecha_emision, models.Factura.id).all())
    # 1) Ninguna factura con más aplicado que su total (por ej. si se le bajó el total):
    #    se saca lo de más, empezando por los pagos más nuevos. Y nada aplicado de otro proveedor.
    for f in facturas:
        for ap in list(f.aplicaciones):
            if ap.pago is None or ap.pago.proveedor_id != proveedor_id:
                quitar_aplicacion(ap)
        exceso = _r(f.pagado - (f.total or 0))
        if exceso > CENTAVO:
            for ap in sorted(f.aplicaciones, key=lambda a: (a.pago.fecha, a.pago.id), reverse=True):
                if exceso <= CENTAVO:
                    break
                saco = min(exceso, ap.monto)
                ap.monto = _r(ap.monto - saco)
                exceso = _r(exceso - saco)
                if ap.monto <= CENTAVO:
                    quitar_aplicacion(ap)
    # 2) Lo que sobra de cada pago (el más viejo primero) va a las facturas pendientes.
    pagos = (db.query(models.Pago).filter(models.Pago.proveedor_id == proveedor_id)
             .order_by(models.Pago.fecha, models.Pago.id).all())
    for p in pagos:
        repartir(db, p)
    # 3) Estado de cada factura según lo aplicado
    for f in facturas:
        f.estado = estado_factura(f)


def saldo_a_favor(db: Session, proveedor_id: int) -> float:
    pagos = db.query(models.Pago).filter(models.Pago.proveedor_id == proveedor_id).all()
    return _r(sum(p.sin_aplicar for p in pagos))


def simular(db: Session, proveedor_id: int, monto: float, factura_id: int | None = None,
            sin_pago: int | None = None) -> dict:
    """Qué pasaría con un pago de `monto` (sin guardar nada): a qué facturas se aplica y
    cuánto queda a favor. `sin_pago`: un pago que se está editando (sus aplicaciones
    cuentan como libres)."""
    facturas = (db.query(models.Factura).filter(models.Factura.proveedor_id == proveedor_id)
                .order_by(models.Factura.fecha_emision, models.Factura.id).all())
    def saldo(f):
        libre = sum(a.monto for a in f.aplicaciones if sin_pago is not None and a.pago_id == sin_pago)
        return max(0.0, _r(f.saldo + libre))
    orden = [f for f in facturas if f.id == factura_id] + [f for f in facturas if f.id != factura_id]
    resto, aplica = _r(monto), []
    for f in orden:
        if resto <= CENTAVO:
            break
        s = saldo(f)
        if s <= CENTAVO:
            continue
        m = min(resto, s)
        aplica.append({"factura_id": f.id, "fecha_emision": f.fecha_emision, "total": f.total, "saldo": s,
                       "monto": _r(m), "la_cubre": m >= s - CENTAVO})
        resto = _r(resto - m)
    return {"aplicaciones": aplica, "a_favor": max(0.0, resto)}
