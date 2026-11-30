"""Borra las ventas de PRUEBA (las anteriores a una fecha) de la base.

    python limpiar_ventas_prueba.py --antes-de 2026-11-17

1. Muestra un resumen SIN borrar nada: cuántas ventas se borran (total y fechas),
   cuántas quedan (las de esa fecha en adelante: total, primera y última) y, aparte,
   los cobros de deudas que hay entre las que se borran y qué pasa con cada deuda.
2. Pide confirmación escribiendo BORRAR (con --si no la pide: para tests).
3. Hace un backup de la base en backups/ (API de backup de sqlite3) y recién ahí borra.

Solo borra VENTAS. Si una era el cobro de una deuda, el cobro se deshace igual que
cuando se borra esa venta desde la app (la deuda vuelve a deber ese monto y, si
había cobrado un producto, la línea vuelve a pendiente). No toca nada más.

Se niega a correr con el programa abierto (servidor en el puerto o servidor.pid).

Opciones:  --si           no pedir confirmación
           --db RUTA      otra base (por ejemplo una copia, para probar)
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
from datetime import date, datetime
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
ARCHIVO_PID = CARPETA / "servidor.pid"


# ------------------------------------------------------------------ formato
def pesos(n: float) -> str:
    return "$" + f"{round(n or 0):,}".replace(",", ".")


def fecha_hora(d: datetime | None) -> str:
    return d.strftime("%d/%m/%Y %H:%M") if d else "—"


def _decir(msg: str = "") -> None:
    """print que no falla en una consola de Windows sin UTF-8 (las flechas → se ven como ?)."""
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(msg.encode(enc, "replace").decode(enc), flush=True)


# ------------------------------------------------------------------ ¿está abierto el programa?
def _proceso_vivo(pid: int) -> bool:
    """Sin os.kill: en Windows os.kill(pid, 0) TERMINA el proceso."""
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            codigo = ctypes.c_ulong()
            k32.GetExitCodeProcess(h, ctypes.byref(codigo))
            return codigo.value == 259             # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def servidor_corriendo(puerto: int | None = None, archivo_pid: Path = ARCHIVO_PID) -> str | None:
    """Motivo por el que parece que el programa está abierto, o None."""
    puerto = puerto or int(os.environ.get("FERRETERIA_PUERTO") or 8000)
    try:
        with socket.create_connection(("127.0.0.1", puerto), timeout=0.5):
            return f"hay un programa usando el puerto {puerto} (el servidor de la ferretería)"
    except OSError:
        pass
    if archivo_pid.exists():
        try:
            pid = int(archivo_pid.read_text().strip())
        except ValueError:
            pid = 0
        if pid and _proceso_vivo(pid):
            return f"el modo servidor está corriendo (servidor.pid, proceso {pid})"
    return None


# ------------------------------------------------------------------ la limpieza
def _foto_deuda(d) -> dict:
    return {
        "cliente": d.cliente.nombre if d.cliente else "?",
        "total": d.total or 0, "cobrado": d.cobrado or 0, "saldo": d.monto or 0, "pagada": bool(d.estado),
        "cobradas": sorted((l.descripcion or "?") for l in d.productos if l.pagado),
    }


def es_cobro_de_deuda(v) -> bool:
    return bool(getattr(v, "es_cobro_deuda", False)) or bool(v.deuda_id) or (v.descripcion or "").startswith("Deuda + ")


def aplicar(db, limite: datetime) -> dict:
    """Deshace los cobros y borra las ventas anteriores a `limite` en la sesión `db`
    SIN hacer commit (para el resumen se hace rollback; para borrar, commit).
    Devuelve el resumen de lo que se hizo."""
    from sqlalchemy import func

    from app import models
    from app.routers.deudas import revertir_cobro

    V = models.Venta
    borrar = db.query(V).filter(V.fecha < limite).order_by(V.fecha).all()
    quedan = db.query(V).filter(V.fecha >= limite).order_by(V.fecha).all()
    r = {
        "limite": limite,
        "borrar_cantidad": len(borrar),
        "borrar_total": round(sum(v.monto or 0 for v in borrar), 2),
        "borrar_desde": borrar[0].fecha if borrar else None,
        "borrar_hasta": borrar[-1].fecha if borrar else None,
        "borrar_por_dia": [],
        "quedan_cantidad": len(quedan),
        "quedan_total": round(sum(v.monto or 0 for v in quedan), 2),
        "quedan_primera": quedan[0].fecha if quedan else None,
        "quedan_ultima": quedan[-1].fecha if quedan else None,
        "cobros": [],
        "deudas": [],
        "lineas_sueltas": 0,
    }
    if borrar:
        dias = (db.query(func.date(V.fecha), func.count(V.id), func.sum(V.monto))
                .filter(V.fecha < limite).group_by(func.date(V.fecha)).order_by(func.date(V.fecha)).all())
        r["borrar_por_dia"] = [(d, n, t or 0) for d, n, t in dias]

    cobros = [v for v in borrar if es_cobro_de_deuda(v)]
    ids_deudas = sorted({v.deuda_id for v in cobros if v.deuda_id})
    antes = {i: _foto_deuda(d) for i in ids_deudas if (d := db.get(models.Deuda, i)) is not None}
    for v in cobros:
        if not v.deuda_id:
            efecto = ("no está vinculado a ninguna deuda (cobro anotado antes de que la app guardara "
                      "de qué deuda era): ninguna deuda cambia")
        elif v.deuda_id not in antes:
            efecto = f"la deuda #{v.deuda_id} ya no existe: ninguna deuda cambia"
        else:
            efecto = f"se deshace en la deuda #{v.deuda_id} de {antes[v.deuda_id]['cliente']}"
        r["cobros"].append({"id": v.id, "fecha": v.fecha, "monto": v.monto or 0,
                            "descripcion": v.descripcion or "", "deuda_id": v.deuda_id, "efecto": efecto})

    # La misma lógica que la app al borrar una venta (DELETE /api/ventas/{id})
    ids_ventas = [v.id for v in borrar]
    for v in borrar:
        revertir_cobro(db, v)
        db.delete(v)
    db.flush()
    # Por las dudas: ninguna línea de deuda puede quedar apuntando a una venta borrada
    if ids_ventas:
        sueltas = db.query(models.ItemProducto).filter(models.ItemProducto.venta_id.in_(ids_ventas)).all()
        for linea in sueltas:
            linea.pagado, linea.venta_id = False, None
        r["lineas_sueltas"] = len(sueltas)
        db.flush()

    for i, a in antes.items():
        d = db.get(models.Deuda, i)
        r["deudas"].append({"id": i, "antes": a, "despues": _foto_deuda(d)})
    return r


def texto_resumen(r: dict) -> str:
    L = []
    lim = r["limite"].strftime("%d/%m/%Y")
    L.append(f"VENTAS DE PRUEBA (anteriores al {lim}) — se borrarían:")
    if not r["borrar_cantidad"]:
        L.append("  ninguna: no hay ventas anteriores a esa fecha.")
    else:
        L.append(f"  {r['borrar_cantidad']} ventas por {pesos(r['borrar_total'])}, "
                 f"del {fecha_hora(r['borrar_desde'])} al {fecha_hora(r['borrar_hasta'])}")
        for d, n, t in r["borrar_por_dia"]:
            L.append(f"    {datetime.fromisoformat(str(d)).strftime('%d/%m/%Y')}: {n} venta(s), {pesos(t)}")
    L.append("")
    L.append(f"VENTAS QUE QUEDAN (del {lim} en adelante, las reales):")
    if not r["quedan_cantidad"]:
        L.append("  ninguna")
    else:
        L.append(f"  {r['quedan_cantidad']} ventas por {pesos(r['quedan_total'])}")
        L.append(f"  primera: {fecha_hora(r['quedan_primera'])} · última: {fecha_hora(r['quedan_ultima'])}")
    L.append("")
    L.append("COBROS DE DEUDAS entre las que se borran:")
    if not r["cobros"]:
        L.append("  ninguno")
    for c in r["cobros"]:
        L.append(f"  - venta #{c['id']} del {fecha_hora(c['fecha'])}, {pesos(c['monto'])}, «{c['descripcion']}»: {c['efecto']}")
    for d in r["deudas"]:
        a, b = d["antes"], d["despues"]
        estado = lambda x: "pagada" if x["pagada"] else "pendiente"  # noqa: E731
        L.append(f"  Deuda #{d['id']} de {a['cliente']}: cobrado {pesos(a['cobrado'])} → {pesos(b['cobrado'])}, "
                 f"saldo {pesos(a['saldo'])} → {pesos(b['saldo'])} ({estado(a)} → {estado(b)})")
        vuelven = sorted(set(a["cobradas"]) - set(b["cobradas"]))
        if vuelven:
            L.append(f"    vuelven a pendiente: {', '.join(vuelven)}")
    if r["lineas_sueltas"]:
        L.append(f"  (además se liberan {r['lineas_sueltas']} línea(s) de deuda que apuntaban a esas ventas)")
    L.append("")
    L.append("No se toca nada más: deudas (salvo lo de arriba), facturas, pagos, productos, faltantes, precios.")
    return "\n".join(L)


# ------------------------------------------------------------------ main
def main(argv: list | None = None, entrada=input) -> int:
    ap = argparse.ArgumentParser(description="Borra las ventas de prueba anteriores a una fecha.")
    ap.add_argument("--antes-de", required=True, metavar="AAAA-MM-DD",
                    help="se borran las ventas ANTERIORES a esta fecha (esa fecha no se toca)")
    ap.add_argument("--si", action="store_true", help="no pedir confirmación")
    ap.add_argument("--db", help="otra base (por ejemplo una copia para probar)")
    args = ap.parse_args(argv)
    try:
        dia = date.fromisoformat(args.antes_de)
    except ValueError:
        _decir(f"Fecha inválida: {args.antes_de} (tiene que ser AAAA-MM-DD, por ejemplo 2026-11-17)")
        return 2
    motivo = servidor_corriendo()
    if motivo:
        _decir(f"NO SE HIZO NADA: el programa está abierto ({motivo}).\n"
               "Cerrá el programa (o ejecutá detener-servidor.bat) y volvé a correr este script.")
        return 3
    if args.db:
        if not Path(args.db).exists():
            _decir(f"No existe la base {args.db}")
            return 2
        os.environ["FERRETERIA_DB"] = str(Path(args.db).resolve())

    import app.main  # noqa: F401  (las mismas migraciones que hace el programa al abrir)
    from app.database import DB_PATH, SessionLocal
    from app.services import respaldo

    limite = datetime.combine(dia, datetime.min.time())
    _decir(f"Base: {DB_PATH}\n")
    with SessionLocal() as db:
        r = aplicar(db, limite)
        db.rollback()                      # el resumen no borra nada
    _decir(texto_resumen(r))
    if not r["borrar_cantidad"]:
        return 0
    if not args.si:
        _decir("")
        if entrada("Para borrar estas ventas escribí BORRAR (cualquier otra cosa cancela): ").strip() != "BORRAR":
            _decir("Cancelado: no se borró nada.")
            return 1

    copia = respaldo.copiar_base(DB_PATH, respaldo.carpeta_backups(DB_PATH)
                                 / f"ferreteria-antes-de-limpiar-{datetime.now():%Y-%m-%d_%H-%M-%S}.db")
    _decir(f"\nBackup hecho: {copia}")
    with SessionLocal() as db:
        hecho = aplicar(db, limite)
        db.commit()
    from app import models
    with SessionLocal() as db:
        quedan = db.query(models.Venta).all()
    _decir(f"Listo: se borraron {hecho['borrar_cantidad']} ventas ({pesos(hecho['borrar_total'])}).\n"
           f"Quedan {len(quedan)} ventas por {pesos(sum(v.monto or 0 for v in quedan))}.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.exit(main())
