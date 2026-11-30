"""Métricas de deudas por cliente: cuánto debe, cuánto tarda en pagar y totales.

Para ver de un vistazo a quién conviene fiarle. Todo en días CORRIDOS, desde la
fecha de la deuda hasta la fecha en que quedó saldada (0 = el mismo día). Solo
cuentan las deudas saldadas que tienen esa fecha (las viejas sin dato no).
"""
from __future__ import annotations

from collections import Counter
from datetime import date

from sqlalchemy.orm import Session

from .. import models
from .parsers.base import norm

# Umbral de alerta (único lugar): más de esto en promedio para pagar, o una deuda
# abierta con más de esto, y el cliente lleva la etiqueta "tarda en pagar".
DIAS_ALERTA = 30
# Tramos de "cuánto tardó": hasta una semana, hasta un mes, más de un mes
DIAS_SEMANA, DIAS_MES = 7, 30


def _r(x) -> float:
    return round(x or 0, 2)


def _ventas_por_deuda(db: Session, deuda_ids: list[int]) -> Counter:
    """Cantidad de cobros de cada deuda (para "cuántas veces pagó en partes")."""
    if not deuda_ids:
        return Counter()
    V, R = models.Venta, models.CobroReparto
    cuenta = Counter(d for (d,) in db.query(V.deuda_id).filter(V.deuda_id.in_(deuda_ids)))
    cuenta.update(d for (d,) in db.query(R.deuda_id).filter(R.deuda_id.in_(deuda_ids)))   # cobros de un trabajo entero
    return cuenta


def por_trabajo(deudas: list) -> list[dict]:
    """Lo que debe por cada trabajo ("a nombre de"), con las deudas sin trabajo aparte."""
    grupos: dict[str, dict] = {}
    for d in sorted(deudas, key=lambda d: d.fecha):
        k = norm(d.trabajo or "")
        g = grupos.setdefault(k, {"trabajo": d.trabajo or None, "deudas": 0, "abiertas": 0, "debe": 0.0, "total": 0.0})
        g["deudas"] += 1
        g["total"] = _r(g["total"] + (d.total or 0))
        if not d.estado:
            g["abiertas"] += 1
            g["debe"] = _r(g["debe"] + (d.monto or 0))
    return sorted(grupos.values(), key=lambda g: (g["trabajo"] is None, -g["debe"], norm(g["trabajo"] or "")))


def resumen_deudas(deudas: list, hoy: date | None = None) -> dict:
    """Lo que debe hoy y cuánto tarda en pagar, a partir de las deudas de UN cliente."""
    hoy = hoy or date.today()
    abiertas = [d for d in deudas if not d.estado]
    mas_vieja = max(((hoy - d.fecha.date()).days for d in abiertas if d.fecha), default=None)
    dias = [d.dias_para_saldar for d in deudas if d.dias_para_saldar is not None]
    n = len(dias)
    promedio = round(sum(dias) / n, 1) if n else None
    alerta = bool((promedio is not None and promedio > DIAS_ALERTA) or (mas_vieja is not None and mas_vieja > DIAS_ALERTA))
    return {
        "debe": _r(sum(d.monto or 0 for d in abiertas)),
        "abiertas": len(abiertas),
        "deuda_mas_vieja_dias": mas_vieja,
        "tarda": {
            "saldadas": n,
            "promedio": promedio,
            "maximo": max(dias) if n else None,
            "en_semana": sum(1 for x in dias if x <= DIAS_SEMANA),
            "en_mes": sum(1 for x in dias if DIAS_SEMANA < x <= DIAS_MES),
            "mas_de_mes": sum(1 for x in dias if x > DIAS_MES),
            "pocos_datos": n < 2,
            "sin_dato": sum(1 for d in deudas if d.estado and d.fecha_saldada is None),
        },
        "alerta": alerta,
        "umbral_dias": DIAS_ALERTA,
    }


def lista(db: Session) -> list[dict]:
    """Para la lista de Clientes: cada uno con lo que debe y cuánto tarda en pagar."""
    por_cliente: dict[int, list] = {}
    for d in db.query(models.Deuda).all():
        por_cliente.setdefault(d.cliente_id, []).append(d)
    hoy = date.today()
    salida = []
    for c in db.query(models.Cliente).order_by(models.Cliente.nombre).all():
        r = resumen_deudas(por_cliente.get(c.id, []), hoy)
        salida.append({
            "id": c.id, "nombre": c.nombre, "contacto": c.contacto,
            "debe": r["debe"], "abiertas": r["abiertas"], "deuda_mas_vieja_dias": r["deuda_mas_vieja_dias"],
            "tarda_promedio": r["tarda"]["promedio"], "saldadas": r["tarda"]["saldadas"],
            "deudas": len(por_cliente.get(c.id, [])), "alerta": r["alerta"],
        })
    return salida


def detalle(db: Session, cliente: models.Cliente) -> dict:
    """Detalle de un cliente: deuda de hoy, cuánto tarda, totales, historial y compras."""
    deudas = (db.query(models.Deuda).filter(models.Deuda.cliente_id == cliente.id)
              .order_by(models.Deuda.fecha.desc()).all())
    r = resumen_deudas(deudas)
    cobros = _ventas_por_deuda(db, [d.id for d in deudas])
    V = models.Venta
    compras = (db.query(V).filter(V.cliente_id == cliente.id, V.deuda_id.is_(None),
                                  (V.es_cobro_deuda.is_(None)) | (V.es_cobro_deuda == False))  # noqa: E712
               .all())
    return {
        "id": cliente.id, "nombre": cliente.nombre, "contacto": cliente.contacto,
        **r,
        "por_trabajo": por_trabajo(deudas),
        "totales": {
            "fiado": _r(sum(d.total or 0 for d in deudas)),
            "pagado": _r(sum(d.cobrado or 0 for d in deudas)),
            "deudas": len(deudas),
            "pagos_en_partes": sum(1 for d in deudas if cobros[d.id] >= 2),
            "cobros": sum(cobros.values()),
        },
        "historial": [{
            "id": d.id, "fecha": d.fecha, "total": _r(d.total), "saldo": _r(d.monto), "cobrado": _r(d.cobrado),
            "estado": "pagada" if d.estado else "pendiente", "fecha_saldada": d.fecha_saldada,
            "dias_para_saldar": d.dias_para_saldar, "dias_abierta": d.dias_abierta,
            "cobros": cobros[d.id], "nota": d.nota, "trabajo": d.trabajo,
            "anterior_al_sistema": bool(d.anterior_al_sistema),
        } for d in deudas],
        "compras": {
            "total": _r(sum(v.monto or 0 for v in compras)),
            "cantidad": len(compras),
            "ultima": max((v.fecha for v in compras), default=None),
        },
    }
