from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import caja, cobros, fechas
from .deudas import revertir_cobro

router = APIRouter(prefix="/api/ventas", tags=["ventas"])


def _aplicar(venta: models.Venta, data: schemas.VentaCreate) -> None:
    """Valida y vuelca los datos de la venta (texto, monto y reparto del pago).

    El detalle ("¿qué se llevó?") es opcional: se puede cargar solo el monto y
    completarlo después. En un pago mixto el monto es la suma de efectivo y
    transferencia. El negocio no usa centavos: todo en pesos enteros."""
    descripcion = (data.descripcion or "").strip() or None
    try:
        monto, partes, tipo = cobros.repartir(data.monto, data.importes(), data.tipo_pago, enteros=True)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    if venta.deuda_id and venta.id and abs(monto - (venta.monto or 0)) > 0.005:
        raise HTTPException(400, "Esta venta es el cobro de una deuda: no se le cambia el monto. "
                                 "Para corregirlo, deshacé el cobro desde la deuda (o borrá esta venta).")

    venta.descripcion = descripcion
    venta.monto = monto
    venta.cliente_id = data.cliente_id
    venta.monto_efectivo = partes["efectivo"]
    venta.monto_transferencia = partes["transferencia"]
    venta.monto_debito = partes["debito"]
    venta.monto_credito = partes["credito"]
    venta.tipo_pago = tipo


def fecha_de_venta(db: Session, dia: date | None) -> datetime:
    """Fecha y hora con la que se guarda una venta nueva.

    Hoy (o sin día): la hora actual. Un día anterior (venta que se olvidó anotar):
    un minuto después de la última venta de ese día, así queda dentro del horario
    en que se vendió y aparece primera en la lista de ese día; si ese día no tuvo
    ventas, a las 12:00. Nunca una fecha futura (usa la fecha de la PC)."""
    try:
        return fechas.momento(dia, None, ultimo=fechas.ultimo_de(db, models.Venta.fecha), que="ventas")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.get("", response_model=list[schemas.Venta])
def listar(hoy: bool = False, dia: date | None = None, db: Session = Depends(get_db)):
    """Lista ventas (las más nuevas primero). Con dia=AAAA-MM-DD, solo las de ese
    día; con hoy=true, las de hoy (fecha local de la PC)."""
    query = db.query(models.Venta)
    if hoy and dia is None:
        dia = date.today()
    if dia is not None:
        inicio = datetime.combine(dia, time.min)
        query = query.filter(models.Venta.fecha >= inicio, models.Venta.fecha < inicio + timedelta(days=1))
    return query.order_by(models.Venta.fecha.desc()).all()


@router.get("/umbral")
def umbral(db: Session = Depends(get_db)):
    """Monto a partir del cual la pantalla pide confirmar una venta ("¿$150.000? Es
    bastante más que una venta normal"): 5 veces el ticket promedio de los últimos 30
    días (sin cobros de deudas), nunca menos de $50.000; con menos de 20 ventas, $150.000."""
    desde = datetime.now() - timedelta(days=30)
    V = models.Venta
    montos = [m for (m,) in db.query(V.monto).filter(
        V.fecha >= desde, (V.es_cobro_deuda.is_(None)) | (V.es_cobro_deuda == False), V.deuda_id.is_(None))]  # noqa: E712
    if len(montos) < 20:
        return {"umbral": 150000.0, "ticket": None, "ventas": len(montos)}
    ticket = sum(montos) / len(montos)
    return {"umbral": round(max(5 * ticket, 50000.0), 2), "ticket": round(ticket, 2), "ventas": len(montos)}


@router.get("/{venta_id}", response_model=schemas.Venta)
def obtener(venta_id: int, db: Session = Depends(get_db)):
    venta = db.get(models.Venta, venta_id)
    if venta is None:
        raise HTTPException(404, "Venta no encontrada")
    return venta


@router.post("", response_model=schemas.Venta)
def crear(data: schemas.VentaCreate, db: Session = Depends(get_db)):
    """Registra la venta. Si llega otra vez la misma `clave` (doble toque, reintento con
    conexión lenta), no se registra de nuevo: se devuelve la que ya estaba."""
    clave = (data.clave or "").strip() or None
    if clave:
        ya = db.query(models.Venta).filter(models.Venta.clave_envio == clave).first()
        if ya is not None:
            return ya
    venta = models.Venta(fecha=fecha_de_venta(db, data.fecha), clave_envio=clave)
    _aplicar(venta, data)
    db.add(venta)
    aviso = caja.tocar_cierre(db, venta.fecha)
    try:
        db.commit()
    except IntegrityError:          # dos envíos con la misma clave al mismo tiempo
        db.rollback()
        return db.query(models.Venta).filter(models.Venta.clave_envio == clave).one()
    db.refresh(venta)
    venta.aviso_cierre = aviso
    return venta


@router.put("/{venta_id}", response_model=schemas.Venta)
def editar(venta_id: int, data: schemas.VentaCreate, db: Session = Depends(get_db)):
    """Corrige una venta (devolución, cambio, descuento): texto, monto y pago."""
    venta = db.get(models.Venta, venta_id)
    if venta is None:
        raise HTTPException(404, "Venta no encontrada")
    antes = venta.monto or 0
    _aplicar(venta, data)
    if venta.repartos and abs((venta.monto or 0) - antes) > 0.005:
        db.rollback()
        raise HTTPException(400, "Esta venta es el cobro de un trabajo entero: no se le cambia el monto. "
                                 "Para corregirlo, borrala y volvé a cobrar.")
    aviso = caja.tocar_cierre(db, venta.fecha)
    db.commit()
    db.refresh(venta)
    venta.aviso_cierre = aviso
    return venta


@router.delete("/{venta_id}")
def eliminar(venta_id: int, db: Session = Depends(get_db)):
    """Borra una venta. Si era el cobro de una deuda, el cobro se revierte: la deuda
    vuelve a deber ese monto y, si había cobrado un producto, la línea vuelve a pendiente."""
    venta = db.get(models.Venta, venta_id)
    if venta is None:
        raise HTTPException(404, "Venta no encontrada")
    aviso = caja.tocar_cierre(db, venta.fecha)
    revertir_cobro(db, venta)
    db.delete(venta)
    db.commit()
    return {"ok": True, "aviso_cierre": aviso}
