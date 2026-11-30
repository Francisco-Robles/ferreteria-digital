"""Fechas de lo que se registra con fecha propia (ventas, cobros, pagos, movimientos).

Se puede anotar algo que pasó otro día: la fecha cuenta para la caja, el resumen y las
métricas de ESE día. Aparte, cada registro guarda solo cuándo se cargó (`registrada_en`).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Callable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session


def momento(dia: Optional[date], hora: Optional[time] = None, *,
            ultimo: Optional[Callable[[date], Optional[datetime]]] = None, que: str = "esto") -> datetime:
    """Fecha y hora con la que se guarda algo.

    - Sin día ni hora: ahora.
    - Con hora: ese día a esa hora (nunca una hora que todavía no pasó).
    - Hoy sin hora: ahora. Un día anterior sin hora: un minuto después del último registro
      de ese día (`ultimo`), o a las 12:00 si no hubo ninguno.
    Nunca en el futuro: ValueError con el motivo."""
    ahora = datetime.now()
    if dia is None and hora is None:
        return ahora
    dia = dia or ahora.date()
    if dia > ahora.date():
        raise ValueError(f"No se puede registrar {que} en una fecha futura")
    if hora is not None:
        m = datetime.combine(dia, hora)
        if m > ahora + timedelta(minutes=1):
            raise ValueError(f"No se puede registrar {que} en una hora que todavía no pasó")
        return m
    if dia == ahora.date():
        return ahora
    u = ultimo(dia) if ultimo else None
    if u is None:
        return datetime.combine(dia, time(12, 0))
    if isinstance(u, str):
        u = datetime.fromisoformat(u)
    fin = datetime.combine(dia + timedelta(days=1), time.min)
    return min(u.replace(microsecond=0) + timedelta(minutes=1), fin - timedelta(seconds=1))


def ultimo_de(db: Session, columna) -> Callable[[date], Optional[datetime]]:
    """El último registro (por `columna`, una columna de fecha) de un día."""
    def buscar(dia: date):
        ini = datetime.combine(dia, time.min)
        return db.query(func.max(columna)).filter(columna >= ini, columna < ini + timedelta(days=1)).scalar()
    return buscar


def cambiar_momento(actual: datetime, dia: Optional[date], hora: Optional[time], **kw) -> datetime:
    """Al editar: el mismo día y sin hora nueva, se conserva la hora que tenía."""
    if dia is None and hora is None:
        return actual
    if hora is None and (dia is None or (actual is not None and dia == actual.date())):
        return actual
    return momento(dia or (actual.date() if actual else None), hora, **kw)
