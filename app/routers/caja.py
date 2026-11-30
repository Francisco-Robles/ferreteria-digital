"""Caja: movimientos que no son ventas (fondo, ingresos, gastos, retiros, cambios de
dinero), categorías de gastos, efectivo en caja y cierres. Ver services/caja.py."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import caja, fechas, metricas

router = APIRouter(prefix="/api/caja", tags=["caja"])


# ---------------------------------------------------------------- categorías de gastos
@router.get("/categorias", response_model=list[schemas.CategoriaGasto])
def categorias(todas: bool = False, db: Session = Depends(get_db)):
    q = db.query(models.CategoriaGasto)
    if not todas:
        q = q.filter(models.CategoriaGasto.activa == True)  # noqa: E712
    return q.order_by(models.CategoriaGasto.id).all()


def _nombre_categoria(nombre: str | None) -> str:
    nombre = (nombre or "").strip()
    if not nombre:
        raise HTTPException(400, "Escribí el nombre de la categoría")
    return nombre


@router.post("/categorias", response_model=schemas.CategoriaGasto)
def crear_categoria(data: schemas.CategoriaGastoIn, db: Session = Depends(get_db)):
    nombre = _nombre_categoria(data.nombre)
    if db.query(models.CategoriaGasto).filter(models.CategoriaGasto.nombre == nombre).first():
        raise HTTPException(400, "Ya hay una categoría con ese nombre")
    c = models.CategoriaGasto(nombre=nombre, activa=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


@router.put("/categorias/{cat_id}", response_model=schemas.CategoriaGasto)
def editar_categoria(cat_id: int, data: schemas.CategoriaGastoIn, db: Session = Depends(get_db)):
    c = db.get(models.CategoriaGasto, cat_id)
    if c is None:
        raise HTTPException(404, "Categoría no encontrada")
    if data.nombre is not None:
        c.nombre = _nombre_categoria(data.nombre)
    if data.activa is not None:
        c.activa = data.activa
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Ya hay una categoría con ese nombre") from None
    db.refresh(c)
    return c


@router.delete("/categorias/{cat_id}")
def borrar_categoria(cat_id: int, db: Session = Depends(get_db)):
    """Si ya se usó en algún gasto no se borra: se desactiva (los gastos viejos la conservan)."""
    c = db.get(models.CategoriaGasto, cat_id)
    if c is None:
        raise HTTPException(404, "Categoría no encontrada")
    usada = db.query(models.MovimientoCaja).filter(models.MovimientoCaja.categoria_id == cat_id).first()
    if usada:
        c.activa = False
        db.commit()
        return {"ok": True, "desactivada": True}
    db.delete(c)
    db.commit()
    return {"ok": True, "desactivada": False}


# ---------------------------------------------------------------- movimientos
@router.get("/movimientos", response_model=list[schemas.MovimientoCaja])
def movimientos(dia: date | None = None, db: Session = Depends(get_db)):
    """Los movimientos de un día (hoy si no se dice), los más nuevos primero."""
    ini = datetime.combine(dia or date.today(), time.min)
    return list(reversed(caja.movimientos_entre(db, ini, ini + timedelta(days=1))))


def _aplicar(m: models.MovimientoCaja, data: schemas.MovimientoCajaIn, db: Session) -> None:
    try:
        caja.validar_movimiento(db, data.tipo, data.forma, data.monto, data.categoria_id)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    m.tipo, m.forma, m.monto = data.tipo, data.forma, round(data.monto, 2)
    m.categoria_id = data.categoria_id if data.tipo == "gasto" else None
    m.nota = (data.nota or "").strip() or None


@router.post("/movimientos", response_model=schemas.MovimientoCaja)
def crear_movimiento(data: schemas.MovimientoCajaIn, db: Session = Depends(get_db)):
    """Si llega otra vez la misma `clave` (doble toque, reintento), se devuelve el que ya estaba."""
    clave = (data.clave or "").strip() or None
    M = models.MovimientoCaja
    if clave and (ya := db.query(M).filter(M.clave_envio == clave).first()) is not None:
        return ya
    try:
        fecha = caja.fecha_de_movimiento(db, data.fecha, data.hora)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    m = M(fecha=fecha, clave_envio=clave)
    _aplicar(m, data, db)
    db.add(m)
    aviso = caja.tocar_cierre(db, fecha)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return db.query(M).filter(M.clave_envio == clave).one()
    db.refresh(m)
    m.aviso_cierre = aviso
    return m


@router.put("/movimientos/{mov_id}", response_model=schemas.MovimientoCaja)
def editar_movimiento(mov_id: int, data: schemas.MovimientoCajaIn, db: Session = Depends(get_db)):
    m = db.get(models.MovimientoCaja, mov_id)
    if m is None:
        raise HTTPException(404, "Movimiento no encontrado")
    _aplicar(m, data, db)
    antes = m.fecha
    try:   # cambiar el día o la hora (mismo día sin hora nueva: queda la que tenía)
        m.fecha = fechas.cambiar_momento(m.fecha, data.fecha, data.hora,
                                         ultimo=fechas.ultimo_de(db, models.MovimientoCaja.fecha), que="un movimiento")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    avisos = [a for f in {antes.date(), m.fecha.date()} if (a := caja.tocar_cierre(db, f))]
    db.commit()
    db.refresh(m)
    m.aviso_cierre = avisos[0] if avisos else None
    return m


@router.delete("/movimientos/{mov_id}")
def borrar_movimiento(mov_id: int, db: Session = Depends(get_db)):
    m = db.get(models.MovimientoCaja, mov_id)
    if m is None:
        raise HTTPException(404, "Movimiento no encontrado")
    aviso = caja.tocar_cierre(db, m.fecha)
    db.delete(m)
    db.commit()
    return {"ok": True, "aviso_cierre": aviso}


@router.get("/umbral")
def umbral(tipo: str = "gasto", db: Session = Depends(get_db)):
    """A partir de qué monto la pantalla pide confirmar un movimiento de este tipo."""
    return caja.umbral_movimiento(db, tipo)


# ---------------------------------------------------------------- el día: efectivo en caja y cierre
@router.get("/dia")
def dia_caja(dia: date | None = None, db: Session = Depends(get_db)):
    """Efectivo en caja (con su desglose), el cierre vigente del día y el fondo inicial
    sugerido por el último cierre anterior (si ese día todavía no tiene fondo cargado)."""
    dia = dia or date.today()
    g = metricas.ganancia_del_dia(db, dia)
    cierre = caja.cierre_vigente(db, dia)
    return {
        "fecha": dia.isoformat(),
        "efectivo_en_caja": g["efectivo_en_caja"],
        "desglose": g["desglose"],
        "cierre": schemas.CierreCaja.model_validate(cierre).model_dump() if cierre else None,
        "fondo_sugerido": caja.fondo_sugerido(db, dia),
    }


@router.post("/cierres", response_model=schemas.CierreCaja)
def cerrar_caja(data: schemas.CierreCajaIn, db: Session = Depends(get_db)):
    """Cierra la caja del día: el esperado lo calcula el sistema. Si ya estaba cerrada,
    el cierre anterior queda en el historial y este pasa a ser el vigente."""
    dia = data.dia or date.today()
    if dia > date.today():
        raise HTTPException(400, "No se puede cerrar la caja de un día que no llegó")
    if data.contado is None or data.contado < 0:
        raise HTTPException(400, "Escribí el efectivo contado")
    if (data.queda or 0) < 0:
        raise HTTPException(400, "Lo que queda en la caja no puede ser negativo")
    esperado = metricas.ganancia_del_dia(db, dia)["efectivo_en_caja"]
    for anterior in db.query(models.CierreCaja).filter(models.CierreCaja.dia == dia, models.CierreCaja.vigente == True):  # noqa: E712
        anterior.vigente = False
    c = models.CierreCaja(dia=dia, esperado=esperado, contado=round(data.contado, 2),
                          diferencia=round(data.contado - esperado, 2), queda=round(data.queda or 0, 2),
                          nota=(data.nota or "").strip() or None, vigente=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


@router.get("/cierres", response_model=list[schemas.CierreCaja])
def cierres(desde: date | None = None, hasta: date | None = None, todos: bool = False, db: Session = Depends(get_db)):
    """Historial de cierres (los más nuevos primero). Por defecto solo el vigente de cada
    día; con todos=true también los anteriores (cierres corregidos)."""
    C = models.CierreCaja
    q = db.query(C)
    if desde:
        q = q.filter(C.dia >= desde)
    if hasta:
        q = q.filter(C.dia <= hasta)
    if not todos:
        q = q.filter(C.vigente == True)  # noqa: E712
    return q.order_by(C.dia.desc(), C.creado.desc()).limit(200).all()
