"""Métricas de caja: lo vendido por día y por período, y lo pagado a proveedores.

(Ya no hay métricas de stock ni de productos más vendidos: las ventas se
anotan como texto libre y el stock se controla por fuera del sistema.)

Regla para todo lo que habla de CLIENTES (cantidad de clientes, promedio por
cliente, promedio por día, horas pico, días de la semana): los cobros de deudas
("Deuda + cliente") se registran como ventas pero no son clientes comprando, así
que se cuentan aparte. Los totales de plata que entró (total del día, formas de
pago, resultado de caja) sí los incluyen.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from .. import models
from . import caja

PERIODOS = (7, 30, 60, 100)
PERIODOS_ANALISIS = ("7", "30", "60", "100", "mes", "mes_pasado")
FORMAS = ("efectivo", "transferencia", "debito", "credito")
DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre")


def es_cobro_de_deuda(v: models.Venta) -> bool:
    """¿La venta es el cobro de una deuda? (marca propia; deuda_id por las dudas)."""
    return bool(v.es_cobro_deuda) or bool(v.deuda_id)


def _r(x: float) -> float:
    return round(x or 0, 2)


def _promedio(total: float, cantidad: int) -> float | None:
    return round(total / cantidad, 2) if cantidad else None


def _resumir_ventas(ventas: list[models.Venta]) -> dict:
    clientes = [v for v in ventas if not es_cobro_de_deuda(v)]
    cobros = [v for v in ventas if es_cobro_de_deuda(v)]
    total_clientes = sum(v.monto or 0 for v in clientes)
    return {
        # todo lo que entró (ventas + cobros de deudas), como siempre
        "cantidad_ventas": len(ventas),
        "total": _r(sum(v.monto or 0 for v in ventas)),
        "efectivo": _r(sum(v.monto_efectivo or 0 for v in ventas)),
        "transferencia": _r(sum(v.monto_transferencia or 0 for v in ventas)),
        "debito": _r(sum(v.monto_debito or 0 for v in ventas)),
        "credito": _r(sum(v.monto_credito or 0 for v in ventas)),
        # separado: clientes comprando vs. cobros de deudas
        "clientes": len(clientes),
        "ventas_total": _r(total_clientes),
        "cobros_cantidad": len(cobros),
        "cobros_total": _r(sum(v.monto or 0 for v in cobros)),
        "promedio_cliente": _promedio(total_clientes, len(clientes)),
    }


def _resumir_pagos(pagos: list[models.Pago]) -> dict:
    return {
        "total": _r(sum(p.monto or 0 for p in pagos)),
        "efectivo": _r(sum(p.monto_efectivo or 0 for p in pagos)),
        "transferencia": _r(sum(p.monto_transferencia or 0 for p in pagos)),
        "cantidad": len(pagos),
    }


def _ventas_entre(db: Session, desde: datetime, hasta: datetime) -> list[models.Venta]:
    return db.query(models.Venta).filter(models.Venta.fecha >= desde, models.Venta.fecha < hasta).all()


def _pagos_entre(db: Session, desde: datetime, hasta: datetime) -> list[models.Pago]:
    return db.query(models.Pago).filter(models.Pago.fecha >= desde, models.Pago.fecha < hasta).all()


def ganancia_del_dia(db: Session, dia: date | datetime | None = None) -> dict:
    """Resumen de un día (hoy si no se dice), separado por forma de pago.

    - `total`: todo lo que entró (ventas + cobros de deudas).
    - `clientes`, `ventas_total`, `promedio_cliente`: solo ventas (sin cobros de deudas).
    - `cobros_cantidad`, `cobros_total`: los cobros de deudas, aparte.
    - `pagos_proveedores`: lo pagado ese día a proveedores (total/efectivo/transferencia).
    - `efectivo_en_caja` ("Efectivo en caja"): fondo inicial + efectivo que entró
      (ventas, cobros, ingresos, cambios) − efectivo que salió (proveedores, gastos,
      retiros, cambios). Ver caja.py. `diferencia_efectivo` es el nombre viejo (mismo
      valor). Débito y crédito no entran a la caja.
    - `movimientos` y `desglose`: los movimientos de caja del día y cada concepto
      del efectivo y de las transferencias.
    """
    if dia is None:
        dia = date.today()
    if isinstance(dia, datetime):
        dia = dia.date()
    inicio = datetime.combine(dia, time.min)
    fin = inicio + timedelta(days=1)
    vendido = _resumir_ventas(_ventas_entre(db, inicio, fin))
    pagado = _resumir_pagos(_pagos_entre(db, inicio, fin))
    movs = caja.resumir_movimientos(caja.movimientos_entre(db, inicio, fin))
    desglose = caja.desglose(vendido, pagado, movs)
    return {
        "fecha": dia.isoformat(),
        "es_hoy": dia == date.today(),
        **vendido,
        "pagos_proveedores": pagado,
        # Efectivo que tiene que haber en la caja (fondo, ventas, movimientos y pagos: ver caja.py)
        "efectivo_en_caja": desglose["efectivo"]["total"],
        "diferencia_efectivo": desglose["efectivo"]["total"],   # nombre viejo, mismo valor
        "movimientos": movs,
        "desglose": desglose,
    }


def resumen_periodo(db: Session, dias: int) -> dict:
    """Ventas y pagos a proveedores de los últimos `dias` días."""
    desde = datetime.now() - timedelta(days=dias)
    ventas = db.query(models.Venta).filter(models.Venta.fecha >= desde).all()
    pagos = db.query(models.Pago).filter(models.Pago.fecha >= desde).all()
    return {
        "dias": dias,
        **_resumir_ventas(ventas),
        "pagos_proveedores": _r(sum(p.monto or 0 for p in pagos)),
    }


def resumen(db: Session) -> dict:
    """Resumen general para el panel de métricas."""
    return {
        "ganancia_hoy": ganancia_del_dia(db),
        "periodos": [resumen_periodo(db, d) for d in PERIODOS],
    }


# ======================================================================
#  Análisis de un período (pantalla Métricas)
# ======================================================================
def _fecha_corta(d: date) -> str:
    return d.strftime("%d/%m")


def _mes_anterior(d: date) -> date:
    """Primer día del mes anterior al de `d`."""
    return (d.replace(day=1) - timedelta(days=1)).replace(day=1)


def _fin_de_mes(d: date) -> date:
    siguiente = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return siguiente - timedelta(days=1)


def rango(periodo: str, hoy: date | None = None) -> dict:
    """Fechas del período (inclusive) y del período anterior con el que se compara."""
    hoy = hoy or date.today()
    periodo = str(periodo)
    if periodo in ("7", "30", "60", "100"):
        n = int(periodo)
        desde = hoy - timedelta(days=n - 1)
        return {"desde": desde, "hasta": hoy,
                "etiqueta": f"Últimos {n} días ({_fecha_corta(desde)} al {_fecha_corta(hoy)})",
                "ant_desde": desde - timedelta(days=n), "ant_hasta": desde - timedelta(days=1),
                "vs": f"vs. los {n} días anteriores"}
    if periodo == "mes":
        desde = hoy.replace(day=1)
        ant_desde = _mes_anterior(hoy)
        # los mismos días del mes anterior (1 al 17 contra 1 al 17)
        ant_hasta = min(ant_desde.replace(day=1) + timedelta(days=hoy.day - 1), _fin_de_mes(ant_desde))
        return {"desde": desde, "hasta": hoy, "etiqueta": f"Este mes ({MESES[hoy.month - 1]})",
                "ant_desde": ant_desde, "ant_hasta": ant_hasta,
                "vs": f"vs. los mismos días de {MESES[ant_desde.month - 1]}"}
    if periodo == "mes_pasado":
        desde = _mes_anterior(hoy)
        hasta = _fin_de_mes(desde)
        ant_desde = _mes_anterior(desde)
        return {"desde": desde, "hasta": hasta, "etiqueta": f"Mes pasado ({MESES[desde.month - 1]})",
                "ant_desde": ant_desde, "ant_hasta": _fin_de_mes(ant_desde),
                "vs": f"vs. {MESES[ant_desde.month - 1]}"}
    raise ValueError(f"Período no válido: {periodo} (usá 7, 30, 60, 100, mes o mes_pasado)")


def _por_dia(ventas, pagos, movs=()) -> dict[date, dict]:
    dias: dict[date, dict] = defaultdict(lambda: {"ventas": 0.0, "clientes": 0, "cobros": 0.0,
                                                  "cobros_cantidad": 0, "pagos": 0.0,
                                                  "gastos": 0.0, "ingresos": 0.0, "retiros": 0.0})
    for v in ventas:
        d = dias[v.fecha.date()]
        if es_cobro_de_deuda(v):
            d["cobros"] += v.monto or 0
            d["cobros_cantidad"] += 1
        else:
            d["ventas"] += v.monto or 0
            d["clientes"] += 1
    for p in pagos:
        dias[p.fecha.date()]["pagos"] += p.monto or 0
    for m in movs:   # gastos, ingresos varios y retiros (el fondo y los cambios no son resultado)
        clave = {"gasto": "gastos", "ingreso": "ingresos", "retiro": "retiros"}.get(m.tipo)
        if clave:
            dias[m.fecha.date()][clave] += m.monto or 0
    return dias


def _fila(fecha_desde: date, d: dict, **extra) -> dict:
    return {
        **extra,
        "ventas": _r(d["ventas"]), "clientes": d["clientes"],
        "cobros": _r(d["cobros"]), "cobros_cantidad": d["cobros_cantidad"],
        "pagos": _r(d["pagos"]), "gastos": _r(d["gastos"]), "ingresos": _r(d["ingresos"]),
        "retiros": _r(d["retiros"]),
        # ventas + cobros + ingresos varios − pagos a proveedores − gastos (sin retiros ni cambios)
        "resultado": _r(d["ventas"] + d["cobros"] + d["ingresos"] - d["pagos"] - d["gastos"]),
    }


def _totales(ventas, pagos, movs=()) -> dict:
    dias = _por_dia(ventas, pagos, movs)
    ventas_total = sum(d["ventas"] for d in dias.values())
    cobros_total = sum(d["cobros"] for d in dias.values())
    pagos_total = sum(d["pagos"] for d in dias.values())
    gastos_total = sum(d["gastos"] for d in dias.values())
    ingresos_total = sum(d["ingresos"] for d in dias.values())
    clientes = sum(d["clientes"] for d in dias.values())
    con_ventas = sum(1 for d in dias.values() if d["clientes"])
    return {
        "ventas": _r(ventas_total), "clientes": clientes,
        "cobros": _r(cobros_total), "cobros_cantidad": sum(d["cobros_cantidad"] for d in dias.values()),
        "pagos": _r(pagos_total), "gastos": _r(gastos_total), "ingresos": _r(ingresos_total),
        "retiros": _r(sum(d["retiros"] for d in dias.values())),
        "resultado": _r(ventas_total + cobros_total + ingresos_total - pagos_total - gastos_total),
        "ticket": _promedio(ventas_total, clientes),
        "dias_con_ventas": con_ventas,
        "promedio_dia": _promedio(ventas_total, con_ventas),
        "hay_datos": bool(ventas or pagos or movs),
    }


def _variacion(actual: float | None, anterior: float | None) -> float | None:
    """% de cambio. None si no hay con qué comparar (anterior 0 o sin dato)."""
    if actual is None or not anterior:
        return None
    return round((actual - anterior) / abs(anterior) * 100, 1)


def analisis(db: Session, periodo: str = "7", hoy: date | None = None) -> dict:
    """Todo lo de la pantalla Métricas para un período (ver PERIODOS_ANALISIS)."""
    R = rango(periodo, hoy)
    desde, hasta = R["desde"], R["hasta"]
    ini, fin = datetime.combine(desde, time.min), datetime.combine(hasta + timedelta(days=1), time.min)
    ventas = _ventas_entre(db, ini, fin)
    pagos = _pagos_entre(db, ini, fin)
    movs = caja.movimientos_entre(db, ini, fin)
    dias = _por_dia(ventas, pagos, movs)
    tot = _totales(ventas, pagos, movs)
    resumen_movs = caja.resumir_movimientos(movs)
    entradas = sum(v.monto or 0 for v in ventas)

    # --- resultado de caja por día (solo días con algún movimiento) y por semana (lunes a domingo)
    por_dia = [_fila(f, dias[f], fecha=f.isoformat(), dia_semana=DIAS_SEMANA[f.weekday()])
               for f in sorted(dias, reverse=True)]
    semanas: dict[date, dict] = {}
    for f, d in dias.items():
        lunes = f - timedelta(days=f.weekday())
        s = semanas.setdefault(lunes, {"ventas": 0.0, "clientes": 0, "cobros": 0.0, "cobros_cantidad": 0, "pagos": 0.0,
                                       "gastos": 0.0, "ingresos": 0.0, "retiros": 0.0})
        for k in s:
            s[k] += d[k]
    por_semana = []
    for lunes in sorted(semanas, reverse=True):
        domingo = lunes + timedelta(days=6)
        por_semana.append(_fila(lunes, semanas[lunes], desde=lunes.isoformat(), hasta=domingo.isoformat(),
                                parcial=lunes < desde or domingo > hasta))

    # --- días con ventas: mejor / peor y promedio por día de la semana
    con_ventas = {f: d for f, d in dias.items() if d["clientes"]}
    mejor = max(con_ventas.items(), key=lambda x: (x[1]["ventas"], x[0]), default=None)
    peor = min(con_ventas.items(), key=lambda x: (x[1]["ventas"], x[0]), default=None)
    semana = []
    for i, nombre in enumerate(DIAS_SEMANA):
        dd = [d for f, d in con_ventas.items() if f.weekday() == i]
        total = sum(d["ventas"] for d in dd)
        semana.append({"dia": i, "nombre": nombre, "dias": len(dd), "total": _r(total),
                       "promedio": _promedio(total, len(dd))})
    con_dato = [s for s in semana if s["promedio"] is not None]
    if con_dato:
        max(con_dato, key=lambda s: s["promedio"])["mejor"] = True
        if len(con_dato) > 1:
            min(con_dato, key=lambda s: s["promedio"])["peor"] = True

    # --- horas pico: promedio de lo vendido en cada hora (por día con ventas)
    por_hora: dict[int, list] = defaultdict(lambda: [0, 0.0])
    for v in ventas:
        if not es_cobro_de_deuda(v):
            por_hora[v.fecha.hour][0] += 1
            por_hora[v.fecha.hour][1] += v.monto or 0
    horas = []
    n_dias = len(con_ventas)
    if por_hora:
        for h in range(min(por_hora), max(por_hora) + 1):
            cant, total = por_hora.get(h, (0, 0.0))
            horas.append({"hora": h, "cantidad": cant, "total": _r(total),
                          "promedio": _promedio(total, n_dias) or 0.0,
                          "cantidad_promedio": round(cant / n_dias, 2) if n_dias else 0.0})

    # --- formas de pago (todo lo que entró: ventas y cobros de deudas)
    formas = []
    for f in FORMAS:
        total = sum(getattr(v, f"monto_{f}") or 0 for v in ventas)
        formas.append({"forma": f, "total": _r(total),
                       "porcentaje": round(total / entradas * 100, 1) if entradas else 0.0})

    # --- comparación con el período anterior
    a_ini = datetime.combine(R["ant_desde"], time.min)
    a_fin = datetime.combine(R["ant_hasta"] + timedelta(days=1), time.min)
    ant = _totales(_ventas_entre(db, a_ini, a_fin), _pagos_entre(db, a_ini, a_fin),
                   caja.movimientos_entre(db, a_ini, a_fin))
    comparacion = {
        "vs": R["vs"], "desde": R["ant_desde"].isoformat(), "hasta": R["ant_hasta"].isoformat(),
        "hay_datos": ant["hay_datos"],
        "anterior": {k: ant[k] for k in ("ventas", "ticket", "resultado", "clientes")},
        "variacion": {
            "ventas": _variacion(tot["ventas"], ant["ventas"]) if ant["hay_datos"] else None,
            "ticket": _variacion(tot["ticket"], ant["ticket"]) if ant["hay_datos"] else None,
            "resultado": _variacion(tot["resultado"], ant["resultado"]) if ant["hay_datos"] else None,
        },
    }

    return {
        "periodo": str(periodo), "etiqueta": R["etiqueta"],
        "desde": desde.isoformat(), "hasta": hasta.isoformat(), "dias": (hasta - desde).days + 1,
        "totales": {**tot, "entradas": _r(entradas)},
        "por_dia": por_dia,
        "por_semana": por_semana,
        "mejor_dia": {"fecha": mejor[0].isoformat(), "ventas": _r(mejor[1]["ventas"])} if mejor else None,
        "peor_dia": ({"fecha": peor[0].isoformat(), "ventas": _r(peor[1]["ventas"])}
                     if peor and len(con_ventas) > 1 else None),
        "dias_semana": semana,
        "horas": horas,
        "formas": formas,
        "comparacion": comparacion,
        # gastos del negocio por categoría; los retiros, aparte (no son gastos)
        "gastos": {"total": resumen_movs["gastos"]["total"], "por_categoria": resumen_movs["gastos_por_categoria"]},
        "retiros": resumen_movs["retiros"],
        "ingresos": resumen_movs["ingresos"],
    }


# ======================================================================
#  Detalle de un día (botón "Ver más detalle" del Inicio)
# ======================================================================
def _ventas_de_clientes_del_dia(db: Session, dia: date) -> list[models.Venta]:
    ini = datetime.combine(dia, time.min)
    return [v for v in _ventas_entre(db, ini, ini + timedelta(days=1)) if not es_cobro_de_deuda(v)]


def detalle_del_dia(db: Session, dia: date | datetime | None = None) -> dict:
    """Lo que no entra en el resumen del día: ticket promedio, ventas y cobros por
    separado, resultado de caja con la cuenta, formas de pago en %, comparación con
    el mismo día de la semana anterior y con el promedio de ese día en las últimas 4
    semanas, la venta más grande, la hora con más movimiento y las ventas sin detalle."""
    if dia is None:
        dia = date.today()
    if isinstance(dia, datetime):
        dia = dia.date()
    base = ganancia_del_dia(db, dia)
    clientes = _ventas_de_clientes_del_dia(db, dia)
    entro = base["total"]
    pagado = base["pagos_proveedores"]["total"]
    total_clientes = base["ventas_total"]
    ticket = base["promedio_cliente"]

    # --- comparación: mismo día de la semana anterior y promedio de las últimas 4
    def _dia(d: date) -> dict:
        vs = _ventas_de_clientes_del_dia(db, d)
        total = sum(v.monto or 0 for v in vs)
        return {"fecha": d.isoformat(), "ventas": _r(total), "clientes": len(vs),
                "ticket": _promedio(total, len(vs)), "hay_datos": bool(vs)}

    anterior = _dia(dia - timedelta(days=7))
    semanas = [_dia(dia - timedelta(days=7 * k)) for k in range(1, 5)]
    con_datos = [s for s in semanas if s["hay_datos"]]   # las semanas sin ventas ese día no cuentan
    suma = sum(s["ventas"] for s in con_datos)
    n_clientes = sum(s["clientes"] for s in con_datos)
    promedio4 = {"semanas": len(con_datos), "de": len(semanas), "hay_datos": bool(con_datos),
                 "ventas": _promedio(suma, len(con_datos)), "ticket": _promedio(suma, n_clientes)}

    def _var(ref: dict) -> dict:
        if not ref["hay_datos"]:
            return {"ventas": None, "ticket": None}
        return {"ventas": _variacion(total_clientes, ref["ventas"]), "ticket": _variacion(ticket, ref["ticket"])}

    # --- la venta más grande y la hora con más movimiento (solo ventas, sin cobros)
    mayor = max(clientes, key=lambda v: (v.monto or 0, v.fecha), default=None)
    por_hora: dict[int, list] = defaultdict(lambda: [0, 0.0])
    for v in clientes:
        por_hora[v.fecha.hour][0] += 1
        por_hora[v.fecha.hour][1] += v.monto or 0
    pico = max(por_hora.items(), key=lambda x: (x[1][0], x[1][1]), default=None)
    sin_detalle = [v for v in clientes if not (v.descripcion or "").strip()]

    return {
        "fecha": base["fecha"], "es_hoy": base["es_hoy"], "dia_semana": DIAS_SEMANA[dia.weekday()],
        "ventas": {"cantidad": base["clientes"], "total": total_clientes},
        "cobros": {"cantidad": base["cobros_cantidad"], "total": base["cobros_total"]},
        "ticket": ticket,
        "caja": {"entro": entro, "ingresos": base["movimientos"]["ingresos"]["total"], "pagado": pagado,
                 "gastos": base["movimientos"]["gastos"]["total"],
                 "resultado": caja.resultado(entro, base["movimientos"], pagado)},
        "desglose": base["desglose"],
        "efectivo_en_caja": base["efectivo_en_caja"],
        "movimientos": base["movimientos"],
        "formas": [{"forma": f, "total": base[f],
                    "porcentaje": round(base[f] / entro * 100, 1) if entro else 0.0} for f in FORMAS],
        "comparacion": {
            "semana_anterior": {**anterior, "variacion": _var(anterior)},
            "promedio_4_semanas": {**promedio4, "variacion": _var(promedio4)},
        },
        "venta_mayor": ({"id": mayor.id, "monto": _r(mayor.monto), "hora": mayor.fecha.strftime("%H:%M"),
                         "descripcion": (mayor.descripcion or "").strip() or None, "tipo_pago": mayor.tipo_pago}
                        if mayor else None),
        "hora_pico": {"hora": pico[0], "cantidad": pico[1][0], "total": _r(pico[1][1])} if pico else None,
        "sin_detalle": {"cantidad": len(sin_detalle), "total": _r(sum(v.monto or 0 for v in sin_detalle))},
    }
