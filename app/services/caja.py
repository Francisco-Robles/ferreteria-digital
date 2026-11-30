"""Caja: movimientos que no son ventas, efectivo en caja y cierres.

Ninguno de estos movimientos es una venta: no suman al total vendido, ni a la
cantidad de ventas, ni al ticket promedio, ni a las métricas de ventas.

Efectivo en caja (lo que tiene que haber en el cajón) =
    fondo inicial + ventas en efectivo (incluidos cobros de deudas) + ingresos en efectivo
    − pagos a proveedores en efectivo − gastos en efectivo − retiros en efectivo
    + cambios donde entró efectivo − cambios donde salió efectivo

Resultado de caja = ventas + cobros de deudas + ingresos varios − pagos a proveedores
    − gastos del negocio. Los retiros (plata que saca el dueño) y los cambios de
    dinero NO lo afectan; el fondo inicial tampoco (no es plata nueva).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from .. import models
from . import fechas

TIPOS = {"fondo": "Fondo inicial", "ingreso": "Ingreso", "gasto": "Gasto", "retiro": "Retiro", "cambio": "Cambio de dinero"}
FORMAS = ("efectivo", "transferencia")
SENTIDOS = {"entra_efectivo": "Me dio efectivo, le transferí", "sale_efectivo": "Me transfirió, le di efectivo"}


def _r(x: float) -> float:
    return round(x or 0, 2)


def movimientos_entre(db: Session, desde: datetime, hasta: datetime) -> list[models.MovimientoCaja]:
    M = models.MovimientoCaja
    return db.query(M).filter(M.fecha >= desde, M.fecha < hasta).order_by(M.fecha).all()


def resumir_movimientos(movs: list) -> dict:
    """Totales por tipo y forma (y gastos por categoría)."""
    r = {"fondo": 0.0,
         "ingresos": {"efectivo": 0.0, "transferencia": 0.0},
         "gastos": {"efectivo": 0.0, "transferencia": 0.0},
         "retiros": {"efectivo": 0.0, "transferencia": 0.0},
         "cambios": {"entra_efectivo": 0.0, "sale_efectivo": 0.0}}
    por_cat: dict[str, float] = defaultdict(float)
    for m in movs:
        monto = m.monto or 0
        if m.tipo == "fondo":
            r["fondo"] += monto
        elif m.tipo == "cambio":
            r["cambios"][m.forma] += monto
        else:
            r[{"ingreso": "ingresos", "gasto": "gastos", "retiro": "retiros"}[m.tipo]][m.forma] += monto
            if m.tipo == "gasto":
                por_cat[m.categoria.nombre if m.categoria else "Sin categoría"] += monto
    for k in ("ingresos", "gastos", "retiros"):
        r[k] = {f: _r(v) for f, v in r[k].items()}
        r[k]["total"] = _r(sum(r[k].values()))
    r["fondo"] = _r(r["fondo"])
    r["cambios"] = {s: _r(v) for s, v in r["cambios"].items()}
    r["gastos_por_categoria"] = [{"categoria": c, "total": _r(t)} for c, t in sorted(por_cat.items(), key=lambda x: -x[1])]
    return r


def desglose(vendido: dict, pagado: dict, movs: dict) -> dict:
    """Cada concepto con su monto, para el efectivo y para las transferencias del día."""
    ef = [
        ("Fondo inicial", movs["fondo"]),
        ("Ventas en efectivo (con cobros de deudas)", vendido["efectivo"]),
        ("Ingresos varios", movs["ingresos"]["efectivo"]),
        ("Pagos a proveedores", -pagado["efectivo"]),
        ("Gastos del negocio", -movs["gastos"]["efectivo"]),
        ("Retiros", -movs["retiros"]["efectivo"]),
        ("Cambios: me dieron efectivo", movs["cambios"]["entra_efectivo"]),
        ("Cambios: di efectivo", -movs["cambios"]["sale_efectivo"]),
    ]
    tr = [
        ("Ventas por transferencia (con cobros de deudas)", vendido["transferencia"]),
        ("Ingresos varios", movs["ingresos"]["transferencia"]),
        ("Pagos a proveedores", -pagado["transferencia"]),
        ("Gastos del negocio", -movs["gastos"]["transferencia"]),
        ("Retiros", -movs["retiros"]["transferencia"]),
        ("Cambios: me transfirieron", movs["cambios"]["sale_efectivo"]),
        ("Cambios: transferí", -movs["cambios"]["entra_efectivo"]),
    ]
    armar = lambda filas: {"conceptos": [{"concepto": c, "monto": _r(m)} for c, m in filas],  # noqa: E731
                           "total": _r(sum(m for _, m in filas))}
    return {"efectivo": armar(ef), "transferencia": armar(tr)}


def resultado(entro_ventas: float, movs: dict, pagado_total: float) -> float:
    """Ventas y cobros + ingresos varios − pagos a proveedores − gastos (sin retiros ni cambios)."""
    return _r(entro_ventas + movs["ingresos"]["total"] - pagado_total - movs["gastos"]["total"])


# ---------------------------------------------------------------- fecha de un movimiento
def fecha_de_movimiento(db: Session, dia: date | None, hora: time | None = None) -> datetime:
    """Hoy: la hora actual. Un día anterior (algo que se olvidó cargar): a la hora que se
    diga o, sin hora, un minuto después del último movimiento de ese día (o a las 12:00).
    Nunca en el futuro."""
    return fechas.momento(dia, hora, ultimo=fechas.ultimo_de(db, models.MovimientoCaja.fecha),
                          que="un movimiento")


def tocar_cierre(db: Session, fecha) -> str | None:
    """Se registró (o cambió o se borró) algo de un día que ya tenía la caja cerrada: el
    cierre vigente de ese día queda marcado como desactualizado. Devuelve el aviso."""
    if fecha is None:
        return None
    if isinstance(fecha, str):
        fecha = datetime.fromisoformat(fecha)
    dia = fecha.date() if isinstance(fecha, datetime) else fecha
    c = cierre_vigente(db, dia)
    if c is None:
        return None
    c.desactualizado = True
    return (f"La caja del {dia:%d/%m/%Y} ya estaba cerrada: el cierre quedó desactualizado. "
            "Volvé a cerrarla para que cuente esto.")


def validar_movimiento(db: Session, tipo: str, forma: str, monto: float, categoria_id: int | None) -> None:
    if tipo not in TIPOS:
        raise ValueError("Tipo de movimiento no válido")
    if monto is None or monto <= 0:
        raise ValueError("El monto tiene que ser mayor a 0")
    if tipo == "cambio":
        if forma not in SENTIDOS:
            raise ValueError("Elegí el sentido del cambio de dinero")
    elif tipo == "fondo":
        if forma != "efectivo":
            raise ValueError("El fondo inicial es en efectivo")
    elif forma not in FORMAS:
        raise ValueError("Elegí efectivo o transferencia")
    if tipo == "gasto":
        if not categoria_id or db.get(models.CategoriaGasto, categoria_id) is None:
            raise ValueError("Elegí la categoría del gasto")


# ---------------------------------------------------------------- cierres
def cierre_vigente(db: Session, dia: date) -> models.CierreCaja | None:
    C = models.CierreCaja
    return db.query(C).filter(C.dia == dia, C.vigente == True).order_by(C.creado.desc()).first()  # noqa: E712


def fondo_sugerido(db: Session, dia: date) -> dict | None:
    """Al abrir un día: lo que quedó en la caja según el último cierre anterior, si
    todavía no se cargó el fondo inicial de ese día."""
    ini = datetime.combine(dia, time.min)
    if any(m.tipo == "fondo" for m in movimientos_entre(db, ini, ini + timedelta(days=1))):
        return None
    C = models.CierreCaja
    ultimo = (db.query(C).filter(C.dia < dia, C.vigente == True)  # noqa: E712
              .order_by(C.dia.desc(), C.creado.desc()).first())
    if ultimo is None or not ultimo.queda:
        return None
    return {"monto": _r(ultimo.queda), "del_dia": ultimo.dia.isoformat(), "cierre_id": ultimo.id}


# ---------------------------------------------------------------- monto inusual
def umbral_movimiento(db: Session, tipo: str) -> dict:
    """Más que esto pide confirmación: 5 veces el promedio de ese tipo de movimiento
    en los últimos 60 días (mínimo $100.000); con menos de 3 datos, $300.000."""
    M = models.MovimientoCaja
    desde = datetime.now() - timedelta(days=60)
    montos = [m for (m,) in db.query(M.monto).filter(M.tipo == tipo, M.fecha >= desde)]
    if len(montos) < 3:
        return {"umbral": 300000.0, "base": None, "datos": len(montos)}
    prom = sum(montos) / len(montos)
    return {"umbral": _r(max(5 * prom, 100000.0)), "base": _r(prom), "datos": len(montos)}
