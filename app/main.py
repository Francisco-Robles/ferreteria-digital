"""Aplicación FastAPI: API REST + servir el frontend estático.

Al iniciar crea las tablas en SQLite si no existen y migra bases viejas.
Las conexiones que no vienen de esta PC (el celular) pasan por el PIN (ver acceso.py).
"""
import shutil
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import models  # noqa: F401  (registra los modelos en Base)
from .acceso import AccesoMiddleware
from .acceso import router as acceso_router
from .database import DB_PATH, Base, engine
from .routers import (
    avisos,
    caja,
    categorias,
    clientes,
    deudas,
    faltantes,
    facturas,
    importacion,
    informes,
    metricas,
    pagos,
    pedidos,
    precios_venta,
    productos,
    proveedores,
    ventas,
)

# Crea las tablas si no existen
Base.metadata.create_all(bind=engine)


def _columnas(conn, tabla: str) -> set[str]:
    return {row[1] for row in conn.execute(text(f"PRAGMA table_info({tabla})"))}


def _migrar_columnas() -> None:
    """Agrega columnas nuevas a bases ya existentes (SQLite no lo hace solo)
    y rellena el pago efectivo/transferencia de las ventas viejas."""
    nuevas_columnas = {
        "items_producto": {"descuento": "REAL DEFAULT 0", "descripcion": "TEXT",
                           "pagado": "BOOLEAN DEFAULT 0", "venta_id": "INTEGER", "fecha": "DATE"},
        "ventas": {
            "descripcion": "TEXT",
            "monto_efectivo": "REAL DEFAULT 0",
            "monto_transferencia": "REAL DEFAULT 0",
            "monto_debito": "REAL DEFAULT 0",
            "monto_credito": "REAL DEFAULT 0",
            "deuda_id": "INTEGER",
            "es_cobro_deuda": "BOOLEAN DEFAULT 0",
            "clave_envio": "TEXT",
            "registrada_en": "DATETIME",
        },
        "pedidos": {"descuento": "REAL DEFAULT 0"},
        "productos": {"unidad": "TEXT"},
        "proveedores": {"formato_lista": "TEXT"},
        "facturas": {"descuento": "REAL DEFAULT 0", "descuento_tipo": "TEXT", "descuento_valor": "REAL"},
        "informes_importacion": {"factura_id": "INTEGER", "con_respaldo": "BOOLEAN DEFAULT 0",
                                 "deshecho": "BOOLEAN DEFAULT 0", "deshecho_en": "DATETIME"},
        "deudas": {"total": "REAL", "cobrado": "REAL", "nota": "TEXT", "fecha_saldada": "DATETIME",
                   "trabajo": "TEXT", "anterior_al_sistema": "BOOLEAN DEFAULT 0", "registrada_en": "DATETIME"},
        "movimientos_caja": {"registrada_en": "DATETIME"},
        "cierres_caja": {"desactualizado": "BOOLEAN DEFAULT 0"},
        "listas_precios": {"clave_seed": "TEXT"},
        "pagos": {"monto_efectivo": "REAL DEFAULT 0", "monto_transferencia": "REAL DEFAULT 0",
                  "registrada_en": "DATETIME", "proveedor_id": "INTEGER"},
    }
    with engine.begin() as conn:
        agregadas = set()
        for tabla, columnas in nuevas_columnas.items():
            existentes = _columnas(conn, tabla)
            for col, definicion in columnas.items():
                if col not in existentes:
                    conn.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {col} {definicion}"))
                    agregadas.add((tabla, col))

        # Clave contra el doble envío: única (las ventas viejas quedan sin clave)
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ux_ventas_clave_envio ON ventas (clave_envio)"))
        # Categorías de gastos de arranque (se pueden editar)
        # (una sola vez: si después se borran, no vuelven a aparecer)
        if conn.execute(text("SELECT COUNT(*) FROM ajustes WHERE clave = 'categorias_gasto'")).scalar() == 0:
            if conn.execute(text("SELECT COUNT(*) FROM categorias_gasto")).scalar() == 0:
                for nombre in ("Servicios (luz, gas, internet)", "Flete", "Limpieza", "Sueldos", "Impuestos", "Otro"):
                    conn.execute(text("INSERT INTO categorias_gasto (nombre, activa) VALUES (:n, 1)"), {"n": nombre})
            conn.execute(text("INSERT INTO ajustes (clave, valor) VALUES ('categorias_gasto', '1')"))

        # Cobros de deudas: la primera vez se marcan los que ya había (los de antes
        # de deuda_id solo se reconocen por la descripción "Deuda + <cliente>").
        # Una sola vez: después la marca la pone el cobro mismo.
        if ("ventas", "es_cobro_deuda") in agregadas:
            conn.execute(text(
                "UPDATE ventas SET es_cobro_deuda = 1 "
                "WHERE deuda_id IS NOT NULL OR descripcion LIKE 'Deuda + %'"
            ))

        # Backfill: ventas viejas tenían solo tipo_pago; repartimos el monto
        conn.execute(text(
            "UPDATE ventas SET monto_efectivo = monto "
            "WHERE tipo_pago = 'efectivo' AND monto_efectivo = 0 AND monto_transferencia = 0"
        ))
        conn.execute(text(
            "UPDATE ventas SET monto_transferencia = monto "
            "WHERE tipo_pago = 'transferencia' AND monto_efectivo = 0 AND monto_transferencia = 0"
        ))

        # Descuento general de las facturas: las que ya había quedan en "$" con el importe que
        # tenían (su total no cambia). Las nuevas eligen "%" o "$".
        conn.execute(text(
            "UPDATE facturas SET descuento_tipo = '$', descuento_valor = COALESCE(descuento, 0) "
            "WHERE descuento_tipo IS NULL"
        ))

        # Pagos a proveedores viejos: solo tenían tipo; el monto va al campo de su tipo
        conn.execute(text(
            "UPDATE pagos SET monto_efectivo = monto "
            "WHERE tipo = 'efectivo' AND monto_efectivo = 0 AND monto_transferencia = 0"
        ))
        conn.execute(text(
            "UPDATE pagos SET monto_transferencia = monto "
            "WHERE tipo = 'transferencia' AND monto_efectivo = 0 AND monto_transferencia = 0"
        ))

        # Deudas ya pagadas: la fecha en que se saldaron es la del último cobro que se
        # les puede asociar (la venta del cobro, por deuda_id). Si no hay, queda vacía
        # ("sin dato"). Una sola vez: después la pone el cobro mismo.
        if ("deudas", "fecha_saldada") in agregadas:
            conn.execute(text(
                "UPDATE deudas SET fecha_saldada = "
                "(SELECT MAX(v.fecha) FROM ventas v WHERE v.deuda_id = deudas.id) WHERE estado = 1"
            ))
        # Listas de precios de venta que ya había: las del seed llevan su nombre de origen
        # (así el seed las reconoce aunque se renombren y no las duplica)
        if ("listas_precios", "clave_seed") in agregadas:
            from .services.precios_venta import LISTAS_SEED
            for nombre in LISTAS_SEED:
                conn.execute(text("UPDATE listas_precios SET clave_seed = :n WHERE nombre = :n"), {"n": nombre})

        # Cuándo se cargó cada cosa: lo que ya había se completa con su fecha
        for tabla in ("ventas", "pagos", "movimientos_caja", "deudas"):
            conn.execute(text(f"UPDATE {tabla} SET registrada_en = fecha WHERE registrada_en IS NULL"))

        # Deudas viejas: solo tenían el saldo. Lo cobrado antes no está vinculado a
        # la deuda, así que se toma el saldo actual como total y cobrado = 0.
        conn.execute(text("UPDATE deudas SET total = monto, cobrado = 0 WHERE total IS NULL"))
        conn.execute(text("UPDATE deudas SET cobrado = 0 WHERE cobrado IS NULL"))

        # Fecha por línea de deuda (una deuda se arma en varios días). Una sola vez:
        # - las líneas que ya había toman la fecha de su deuda;
        # - el importe cargado sin detalle (lo que el total tenía de más que las líneas) pasa
        #   a ser una línea "Sin detalle" con la fecha de la deuda: los totales no cambian.
        if ("items_producto", "fecha") in agregadas:
            conn.execute(text(
                "UPDATE items_producto SET fecha = (SELECT date(d.fecha) FROM deudas d WHERE d.id = items_producto.deuda_id) "
                "WHERE deuda_id IS NOT NULL"
            ))
            filas = conn.execute(text(
                "SELECT d.id, d.total, date(d.fecha), COALESCE((SELECT SUM(i.cantidad * i.precio_unitario * "
                "(1 - COALESCE(i.descuento, 0) / 100.0)) FROM items_producto i WHERE i.deuda_id = d.id), 0) FROM deudas d"
            )).all()
            from .services.lineas import AJUSTE, SIN_DETALLE
            for deuda_id, total, dia, en_lineas in filas:
                diferencia = round((total or 0) - (en_lineas or 0), 2)
                if abs(diferencia) >= 0.01:
                    conn.execute(text(
                        "INSERT INTO items_producto (deuda_id, descripcion, cantidad, precio_unitario, descuento, pagado, fecha) "
                        "VALUES (:d, :desc, 1, :p, 0, 0, :f)"),
                        {"d": deuda_id, "desc": SIN_DETALLE if diferencia > 0 else AJUSTE, "p": diferencia, "f": dia})


def _migrar_sin_stock() -> None:
    """Pasa una base de la versión "con stock" al modelo actual.

    - Las ventas que tenían ítems conservan su detalle convertido a texto.
    - Se eliminan los productos propios del negocio (tipo='sistema').
    - Se quitan las columnas de stock de la tabla de productos.

    Corre una sola vez (detecta la base vieja por la columna `tipo`) y antes
    de tocar nada deja una copia de seguridad del archivo de la base.
    """
    with engine.connect() as conn:
        cols_productos = _columnas(conn, "productos")
        cols_items = _columnas(conn, "items_producto")
    viejas = [c for c in ("tipo", "stock", "imagen") if c in cols_productos]
    if not viejas:
        return

    backup = DB_PATH.with_name(DB_PATH.stem + ".backup-antes-de-quitar-stock.db")
    if DB_PATH.exists() and not backup.exists():
        shutil.copy2(DB_PATH, backup)

    with engine.begin() as conn:
        if "venta_id" in cols_items:
            filas = conn.execute(text(
                "SELECT i.venta_id, COALESCE(p.nombre, '(producto eliminado)'), i.cantidad "
                "FROM items_producto i LEFT JOIN productos p ON p.id = i.producto_id "
                "WHERE i.venta_id IS NOT NULL ORDER BY i.venta_id, i.id"
            )).all()
            detalle: dict[int, list[str]] = {}
            for venta_id, nombre, cantidad in filas:
                detalle.setdefault(venta_id, []).append(
                    f"{nombre} x{cantidad}" if cantidad and cantidad != 1 else nombre
                )
            for venta_id, partes in detalle.items():
                conn.execute(
                    text("UPDATE ventas SET descripcion = :d "
                         "WHERE id = :id AND (descripcion IS NULL OR descripcion = '')"),
                    {"d": ", ".join(partes), "id": venta_id},
                )
            conn.execute(text("DELETE FROM items_producto WHERE venta_id IS NOT NULL"))

        if "tipo" in cols_productos:
            # Productos propios: se van, salvo que algún pedido/factura/deuda los use
            conn.execute(text(
                "DELETE FROM productos WHERE tipo = 'sistema' AND id NOT IN "
                "(SELECT producto_id FROM items_producto WHERE producto_id IS NOT NULL)"
            ))
            conn.execute(text("DROP INDEX IF EXISTS ix_productos_tipo"))

        for col in viejas:
            conn.execute(text(f"ALTER TABLE productos DROP COLUMN {col}"))


def _categorias_por_proveedor() -> None:
    """Una sola vez: las categorías pasan a ser de cada proveedor.

    Antes eran una sola lista para todos (nombre único): "Tuercas" de Bulones Sur y "Tuercas" de
    Rivera eran la misma. Ahora cada categoría tiene `proveedor_id`. SQLite no deja quitar
    el UNIQUE del nombre, así que se rearma SOLO esa tabla (los productos no se tocan,
    salvo el `categoria_id` de los que comparten nombre con otro proveedor):
    - cada categoría queda del proveedor que más productos tiene en ella (mismo id);
    - para cada otro proveedor que la usaba se crea su propia copia y sus productos pasan ahí;
    - las que no usa ningún producto se descartan.
    Antes de tocar nada deja una copia del archivo de la base."""
    with engine.connect() as conn:
        if "proveedor_id" in _columnas(conn, "categorias"):
            return
    backup = DB_PATH.with_name(DB_PATH.stem + ".backup-antes-de-categorias-por-proveedor.db")
    if DB_PATH.exists() and not backup.exists():
        import sqlite3

        origen, copia = sqlite3.connect(DB_PATH), sqlite3.connect(backup)
        try:
            origen.backup(copia)
        finally:
            origen.close()
            copia.close()
    with engine.begin() as conn:
        usos = conn.execute(text(
            "SELECT c.id, c.nombre, p.proveedor_id, COUNT(*) AS n FROM categorias c "
            "JOIN productos p ON p.categoria_id = c.id GROUP BY c.id, p.proveedor_id "
            "ORDER BY c.id, n DESC, p.proveedor_id"
        )).all()
        conn.execute(text("DROP TABLE IF EXISTS categorias_nueva"))
        conn.execute(text(
            "CREATE TABLE categorias_nueva (id INTEGER NOT NULL PRIMARY KEY, nombre VARCHAR NOT NULL, "
            "proveedor_id INTEGER REFERENCES proveedores (id), "
            "CONSTRAINT uq_categoria_proveedor_nombre UNIQUE (proveedor_id, nombre))"
        ))
        vistas = set()
        copias = []   # (id viejo, nombre, proveedor) que necesitan una categoría nueva
        for cat_id, nombre, prov_id, _n in usos:
            if cat_id not in vistas:          # el proveedor con más productos se queda con el id
                vistas.add(cat_id)
                conn.execute(text("INSERT INTO categorias_nueva (id, nombre, proveedor_id) VALUES (:i, :n, :p)"),
                             {"i": cat_id, "n": nombre, "p": prov_id})
            else:
                copias.append((cat_id, nombre, prov_id))
        for cat_id, nombre, prov_id in copias:
            nuevo = conn.execute(text("INSERT INTO categorias_nueva (nombre, proveedor_id) VALUES (:n, :p)"),
                                 {"n": nombre, "p": prov_id}).lastrowid
            conn.execute(text("UPDATE productos SET categoria_id = :nuevo WHERE categoria_id = :viejo AND proveedor_id = :p"),
                         {"nuevo": nuevo, "viejo": cat_id, "p": prov_id})
        conn.execute(text("DROP TABLE categorias"))
        conn.execute(text("ALTER TABLE categorias_nueva RENAME TO categorias"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_categorias_id ON categorias (id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_categorias_proveedor_id ON categorias (proveedor_id)"))


def _imputar_pagos_viejos() -> None:
    """Una sola vez: los pagos pasan a tener proveedor y aplicaciones.

    Antes cada pago era de UNA factura y la pagaba entero. Ahora cada pago tiene su
    proveedor (el de su factura) y se aplica a su factura; si alguno superaba lo que le
    faltaba a la factura, el excedente sigue la regla de siempre: a las facturas pendientes
    de ese proveedor de la más vieja a la más nueva y, si no hay, queda como saldo a favor.
    Los montos de los pagos no cambian (la caja y el historial cuentan igual).
    Se marca como hecho en `ajustes`."""
    from sqlalchemy.orm import Session

    from .services import imputacion

    with Session(engine) as db:
        if db.get(models.Ajuste, "pagos_imputados") is not None:
            return
        db.execute(text(
            "UPDATE pagos SET proveedor_id = (SELECT f.proveedor_id FROM facturas f WHERE f.id = pagos.factura_id) "
            "WHERE proveedor_id IS NULL AND factura_id IS NOT NULL"
        ))
        provs = {p for (p,) in db.execute(text("SELECT DISTINCT proveedor_id FROM pagos WHERE proveedor_id IS NOT NULL"))}
        provs |= {p for (p,) in db.execute(text("SELECT DISTINCT proveedor_id FROM facturas WHERE proveedor_id IS NOT NULL"))}
        for prov_id in sorted(provs):
            imputacion.acomodar(db, prov_id)
        db.add(models.Ajuste(clave="pagos_imputados", valor="1"))
        db.commit()


def _asignar_formatos() -> None:
    """Una sola vez: cada proveedor queda con su formato de lista FIJO.

    Antes, si un proveedor no tenía formato elegido, se usaba el que coincidía con su
    nombre (alias) o el lector genérico. Ahora el formato es obligatorio: a los que
    ya existían se les asigna el que se venía usando (Mayorista Delta, Distri Sol y Distri Lima,
    que usaban el genérico, pasan a sus formatos propios). Los que no
    coinciden con ninguno quedan sin formato y hay que elegírselo en su ficha.
    Se marca como hecho en `ajustes` para no volver a correr."""
    from sqlalchemy.orm import Session

    with Session(engine) as db:
        if db.get(models.Ajuste, "formatos_asignados") is not None:
            return
        sin_formato = db.query(models.Proveedor).filter(models.Proveedor.formato_lista.is_(None)).all()
        if sin_formato:
            from .services import parsers   # recién acá: si no hay nada que asignar, no se cargan

            for prov in sin_formato:
                p = parsers.por_nombre_de_proveedor(prov.nombre or "")
                if p.firma is not None:
                    prov.formato_lista = p.clave
        db.add(models.Ajuste(clave="formatos_asignados", valor="1"))
        db.commit()


_migrar_columnas()
_categorias_por_proveedor()
_migrar_sin_stock()
_asignar_formatos()
_imputar_pagos_viejos()

app = FastAPI(title="Solución Express", version="0.2.0")

# Routers de la API
app.include_router(productos.router)
app.include_router(proveedores.router)
app.include_router(clientes.router)
app.include_router(categorias.router)
app.include_router(ventas.router)
app.include_router(deudas.router)
app.include_router(facturas.router)
app.include_router(pagos.router)
app.include_router(pedidos.router)
app.include_router(metricas.router)
app.include_router(importacion.router)
app.include_router(informes.router)
app.include_router(faltantes.router)
app.include_router(precios_venta.router)
app.include_router(acceso_router)
app.include_router(avisos.router)
app.include_router(caja.router)

# PIN para los que entran desde otra IP (el celular); desde esta PC, directo
app.add_middleware(AccesoMiddleware)


@app.get("/api/health")
def health():
    # "app" permite a run.py darse cuenta de que el puerto ya lo usa este mismo programa
    return {"status": "ok", "app": "ferreteria-digital"}


class FrontendSinCache(StaticFiles):
    """Archivos del frontend con "no-cache": el navegador (sobre todo el del celular)
    pregunta siempre si cambiaron, así después de actualizar el programa nadie se
    queda con un app.js o styles.css viejo. Si no cambiaron, la respuesta es un
    304 vacío: en la red local no se nota."""

    async def get_response(self, path, scope):
        respuesta = await super().get_response(path, scope)
        respuesta.headers["Cache-Control"] = "no-cache"
        return respuesta


# Frontend estático (debe ir al final para no tapar las rutas /api)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", FrontendSinCache(directory=FRONTEND_DIR, html=True), name="frontend")
