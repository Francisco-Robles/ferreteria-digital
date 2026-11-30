"""Test rápido de la API.

Corre sobre una base TEMPORAL propia (nunca toca ferreteria.db):

    python smoke_test.py
"""
import io
import os
import tempfile

# Importante: definir la base temporal ANTES de importar la app
_tmpdir = tempfile.mkdtemp(prefix="ferreteria-test-")
os.environ["FERRETERIA_DB"] = os.path.join(_tmpdir, "test.db")

import openpyxl  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import parsers  # noqa: E402
from app.services.parsers import base as parsers_base  # noqa: E402
from app.services.parsers import generico  # noqa: E402

# Formato de prueba (con su firma, como los reales): Excel con Codigo / Descripcion /
# Marca / Precio en la fila 1. Cada proveedor del test tiene que tenerlo asignado.
parsers.PARSERS["prueba"] = parsers_base.Parser(
    "prueba", "Prueba", "solo tests",
    lambda contenido, filename, config, progreso: generico.parsear(contenido, "lista.xlsx", config, progreso),
    firma=parsers_base.Firma(tipo="xlsx", archivo="Codigo / Descripcion / Marca / Precio en la fila 1",
                             encabezado=("Codigo", "Descripcion", "Marca", "Precio"), fila=1, min_productos=1))


def desde_ip(ip):
    """La app vista como si la conexión viniera de esa IP (127.0.0.1 = esta PC,
    otra = un celular en la red). TestClient siempre dice "testclient"."""
    async def asgi(scope, receive, send):
        if scope["type"] == "http":
            scope = dict(scope, client=(ip, 50000))
        await app(scope, receive, send)
    return asgi


c = TestClient(desde_ip("127.0.0.1"))   # todo el test, como desde la PC
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def lista_xlsx(filas):
    """Arma un Excel de proveedor en memoria: (codigo, nombre, marca, precio)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Codigo", "Descripcion", "Marca", "Precio"])
    for fila in filas:
        ws.append(list(fila))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def importar(proveedor_id, filas, nombre="lista.xlsx", confirmar=False):
    r = c.post(
        "/api/importacion/importar",
        data={"proveedor_id": str(proveedor_id), "confirmar_coincidencia": "true" if confirmar else "false"},
        files={"archivo": (nombre, lista_xlsx(filas), XLSX)},
    )
    assert r.status_code == 200, r.text
    return r.json()


assert c.get("/api/health").json()["status"] == "ok"

# ---------------------------------------------------------------- proveedores
norte = c.post("/api/proveedores", json={"nombre": "Norte", "formato_lista": "prueba"}).json()
sur = c.post("/api/proveedores", json={"nombre": "Sur", "formato_lista": "prueba"}).json()
oeste = c.post("/api/proveedores", json={"nombre": "Oeste", "formato_lista": "prueba"}).json()
este = c.post("/api/proveedores", json={"nombre": "Este", "formato_lista": "prueba"}).json()

# ------------------------------------------------- importación + informe (3)
v1 = [
    ("A1", "Abrazadera a cremallera 12-22", "Perfecto", 1000),
    ("A2", "Martillo carpintero", "Stanley", 8000),
    ("A3", "Cinta aisladora 10m", "3M", 900),
    ("A4", "Pinza universal 8", "Bahco", 15000),
]
r = importar(norte["id"], v1, "norte-enero.xlsx")
assert r["creados"] == 4 and r["informe"]["primera_carga"] is True, r
print("primera carga OK:", r["creados"], "productos")

v2 = [
    ("A1", "Abrazadera a cremallera 12-22", "Perfecto", 1200),   # +20%
    ("A2", "Martillo carpintero", "Stanley", 7200),              # -10%
    ("A3", "Cinta aisladora 10m", "3M", 900),                    # igual
    ("A5", "Taladro percutor 650W", "Bosch", 90000),             # nuevo
]                                                                # A4 ya no figura
r = importar(norte["id"], v2, "norte-febrero.xlsx")
inf = r["informe"]
assert inf["primera_carga"] is False
assert (inf["nuevos"], inf["aumentos"], inf["bajas"], inf["sin_cambios"], inf["no_figuran"]) == (1, 1, 1, 1, 1), inf
assert inf["aumento_promedio"] == 20.0 and inf["baja_promedio"] == -10.0, inf
print("informe de cambios OK:", {k: inf[k] for k in ("nuevos", "aumentos", "bajas", "sin_cambios", "no_figuran")})

# El informe quedó guardado y se puede consultar
informes = c.get(f"/api/informes?proveedor_id={norte['id']}").json()
assert len(informes) == 2 and informes[0]["archivo"] == "norte-febrero.xlsx"
det = c.get(f"/api/informes/{inf['id']}/cambios")
assert det.headers["X-Total-Count"] == "4", det.headers
tipos = sorted(x["tipo"] for x in det.json())
assert tipos == ["aumento", "baja", "no_figura", "nuevo"], tipos
aum = c.get(f"/api/informes/{inf['id']}/cambios?tipo=aumento").json()
assert aum[0]["precio_anterior"] == 1000 and aum[0]["precio_nuevo"] == 1200 and aum[0]["variacion"] == 20.0
print("informe guardado y consultable OK")

# Los precios quedaron actualizados y lo que no figura NO se borró
prods = c.get(f"/api/productos?proveedor_id={norte['id']}").json()
precios = {p["codigo"]: p["precio"] for p in prods}
assert precios == {"A1": 1200, "A2": 7200, "A3": 900, "A4": 15000, "A5": 90000}, precios

# --------------------------------------------------------- búsqueda productos
importar(sur["id"], [("S1", "Abrazadera a cremallera 12-22", "Genérica", 950)])
r = c.get("/api/productos?q=abrazadera 12-22&limit=100")
assert r.headers["X-Total-Count"] == "2" and len(r.json()) == 2
# (las sugerencias de Faltantes ya no existen: el faltante es texto libre)
assert c.get("/api/productos/buscar-en-proveedores?q=12-22 abrazadera").status_code in (404, 405, 422)
print("búsqueda por palabras OK")

# ------------------------------------------------------------ ventas (texto)
venta = c.post("/api/ventas", json={
    "descripcion": "2 abrazaderas 12-22 y 1 cinta", "monto": 3500, "tipo_pago": "efectivo",
}).json()
assert venta["monto"] == 3500 and venta["monto_efectivo"] == 3500 and venta["tipo_pago"] == "efectivo"

mixta = c.post("/api/ventas", json={
    "descripcion": "Taladro", "monto": 100000, "monto_efectivo": 40000, "monto_transferencia": 60000,
}).json()
assert mixta["tipo_pago"] == "mixto" and mixta["monto_transferencia"] == 60000

assert c.post("/api/ventas", json={"descripcion": "algo", "monto": 0}).status_code == 400
assert c.post("/api/ventas", json={"monto": 0, "monto_efectivo": 0, "monto_transferencia": 0}).status_code == 400
assert c.post("/api/ventas", json={
    "descripcion": "x", "monto": 1000, "monto_efectivo": 100, "monto_transferencia": 100,
}).status_code == 400  # si viene el monto y no es la suma, es un error
# Venta solo con el monto (el detalle se completa después)
sin_detalle = c.post("/api/ventas", json={"descripcion": "  ", "monto": 700, "tipo_pago": "efectivo"}).json()
assert sin_detalle["descripcion"] is None and sin_detalle["monto"] == 700
completada = c.put(f"/api/ventas/{sin_detalle['id']}", json={"descripcion": "Tarugos x10", "monto": 700, "tipo_pago": "efectivo"}).json()
assert completada["descripcion"] == "Tarugos x10"
# Pago mixto: el monto es la suma de efectivo + transferencia (puede no venir)
suma = c.post("/api/ventas", json={"monto_efectivo": 1500, "monto_transferencia": 2500}).json()
assert (suma["monto"], suma["tipo_pago"], suma["descripcion"]) == (4000, "mixto", None), suma
c.delete(f"/api/ventas/{sin_detalle['id']}")
c.delete(f"/api/ventas/{suma['id']}")

editada = c.put(f"/api/ventas/{venta['id']}", json={
    "descripcion": "2 abrazaderas 12-22 (devolvió la cinta)", "monto": 2600, "tipo_pago": "transferencia",
}).json()
assert editada["monto"] == 2600 and editada["monto_efectivo"] == 0 and editada["monto_transferencia"] == 2600
# Sin centavos: los montos de venta se guardan en pesos enteros
redondeada = c.post("/api/ventas", json={"descripcion": "con centavos", "monto": 1999.6, "tipo_pago": "efectivo"}).json()
assert redondeada["monto"] == 2000 and redondeada["monto_efectivo"] == 2000, redondeada
c.delete(f"/api/ventas/{redondeada['id']}")
hoy = c.get("/api/ventas?hoy=true").json()
assert len(hoy) == 2
print("ventas como texto (alta, mixta, edición, validaciones) OK")

# ------------------------------------------------------------------ métricas
g = c.get("/api/metricas/ganancia-hoy").json()
assert (g["total"], g["efectivo"], g["transferencia"]) == (102600, 40000, 62600), g
m = c.get("/api/metricas/resumen").json()
assert [p["dias"] for p in m["periodos"]] == [7, 30, 60, 100] and m["periodos"][0]["total"] == 102600
print("métricas OK:", g["total"])

# ---------------------------------------------------------- deudas -> venta
cli = c.post("/api/clientes", json={"nombre": "Juan Pérez"}).json()
deuda = c.post("/api/deudas", json={"cliente_id": cli["id"], "monto": 5000}).json()
cobro = c.post(f"/api/deudas/{deuda['id']}/pagar", json={"monto": 2000, "tipo_pago": "efectivo"}).json()
assert cobro["descripcion"] == "Deuda + Juan Pérez" and cobro["monto"] == 2000
assert c.get("/api/metricas/ganancia-hoy").json()["total"] == 104600
print("cobro de deuda como venta OK")

# ----------------------------------------------------------------- faltantes
f1 = c.post("/api/faltantes", json={
    "descripcion": "Abrazadera 12-22", "nota": "x50", "proveedor_ids": [norte["id"], sur["id"]],
}).json()
assert [p["nombre"] for p in f1["proveedores"]] == ["Norte", "Sur"] and f1["estado"] == "pendiente"
f2 = c.post("/api/faltantes", json={"descripcion": "Caño PVC 110", "proveedor_ids": [sur["id"]]}).json()
f3 = c.post("/api/faltantes", json={"descripcion": "Tornillos 6x40"}).json()  # sin proveedor todavía
assert f3["proveedores"] == []
assert c.post("/api/faltantes", json={
    "descripcion": "x", "proveedor_ids": [norte["id"], sur["id"], oeste["id"], este["id"]],
}).status_code == 400  # más de 3
assert c.post("/api/faltantes", json={"descripcion": " "}).status_code == 400

assert len(c.get(f"/api/faltantes?proveedor_id={sur['id']}").json()) == 2
assert len(c.get(f"/api/faltantes?proveedor_id={norte['id']}").json()) == 1
f1 = c.put(f"/api/faltantes/{f1['id']}", json={
    "estado": "pedido", "proveedor_ids": [norte["id"], sur["id"], oeste["id"]],
}).json()
assert f1["estado"] == "pedido" and len(f1["proveedores"]) == 3
assert len(c.get("/api/faltantes?estado=pendiente").json()) == 2
c.delete(f"/api/faltantes/{f2['id']}")
assert len(c.get("/api/faltantes").json()) == 2
# pendiente -> pedido -> entregado; la vista por defecto oculta los entregados
f3 = c.put(f"/api/faltantes/{f3['id']}", json={"estado": "entregado"}).json()
assert f3["estado"] == "entregado"
visibles = c.get("/api/faltantes?ocultar_entregados=true").json()
assert [f["estado"] for f in visibles] == ["pedido"], visibles
assert len(c.get("/api/faltantes").json()) == 2
assert c.put(f"/api/faltantes/{f3['id']}", json={"estado": "cualquiera"}).status_code == 400
print("faltantes (hasta 3 proveedores, filtros, estados pendiente/pedido/entregado) OK")

# ------------------------------------------------------------------- pedidos
a1 = next(p for p in prods if p["codigo"] == "A1")
pedido = c.post("/api/pedidos", json={
    "proveedor_id": norte["id"], "descuento": 400,
    "items": [{"producto_id": a1["id"], "cantidad": 2, "precio_unitario": 1200, "descuento": 10}],
}).json()
assert pedido["total"] == 1760, pedido["total"]  # 2400 - 10% - 400
print("pedido con descuentos OK:", pedido["total"])

# ------------------------------------------- facturas / saldo por proveedor
fac = c.post("/api/facturas", json={"proveedor_id": sur["id"], "total": 10000}).json()
c.post("/api/pagos", json={"factura_id": fac["id"], "monto": 4000, "tipo": "transferencia"})
saldo = c.get("/api/facturas/deuda-por-proveedor").json()
assert saldo["total_general"] == 6000
assert c.get("/api/metricas/periodo?dias=7").json()["pagos_proveedores"] == 4000
print("facturas, pagos y saldo por proveedor OK")

# ------------------------------------- deudas: cliente nuevo + detalle de productos
# "+ Nuevo cliente" en el formulario de deuda usa el mismo endpoint de clientes
ana = c.post("/api/clientes", json={"nombre": "Ana Gómez", "contacto": "11-5555-0000"}).json()
assert any(x["id"] == ana["id"] for x in c.get("/api/clientes").json())
d = c.post("/api/deudas", json={"cliente_id": ana["id"], "monto": 1000}).json()
assert (d["total"], d["cobrado"], d["monto"], d["estado"]) == (1000, 0, 1000, False), d
assert c.post("/api/deudas", json={"cliente_id": 99999, "monto": 10}).status_code == 400
c.post(f"/api/deudas/{d['id']}/pagar", json={"monto": 600, "tipo_pago": "efectivo"})   # cobro parcial
a3 = next(p for p in prods if p["codigo"] == "A3")


def _sd(d):
    """La línea "Sin detalle" (el importe cargado sin detalle), como la manda el editor."""
    return [{"descripcion": x["descripcion"], "cantidad": x["cantidad"], "precio_unitario": x["precio_unitario"],
             "fecha": x["fecha"]} for x in d["productos"] if not x["pagado"] and x["descripcion"] == "Sin detalle"]


assert [(x["descripcion"], x["precio_unitario"]) for x in d["productos"]] == [("Sin detalle", 1000)]   # el monto es una línea
# Agregar: un producto de lista (precio cambiado a mano) + una línea de texto libre
d = c.put(f"/api/deudas/{d['id']}/productos", json={"items": _sd(d) + [
    {"producto_id": a3["id"], "cantidad": 2, "precio_unitario": 950},          # 1900
    {"descripcion": "3 m de cable 2,5", "cantidad": 1, "precio_unitario": 1500},
]}).json()
assert (d["total"], d["cobrado"], d["monto"]) == (4400, 600, 3800), d          # 1000 + 1900 + 1500
assert d["productos"][1]["descripcion"] == "Cinta aisladora 10m"               # nombre copiado de la lista
assert d["productos"][2]["producto_id"] is None and d["productos"][2]["descripcion"] == "3 m de cable 2,5"
# Editar (cantidad 2 -> 1) y quitar la línea de cable: el total baja eso, lo cobrado queda
d = c.put(f"/api/deudas/{d['id']}/productos", json={"items": _sd(d) + [
    {"producto_id": a3["id"], "descripcion": "Cinta aisladora 10m", "cantidad": 1, "precio_unitario": 950},
]}).json()
assert (d["total"], d["cobrado"], d["monto"]) == (1950, 600, 1350), d
# Quitar todo: queda solo el importe cargado sin detalle
d = c.put(f"/api/deudas/{d['id']}/productos", json={"items": _sd(d)}).json()
assert (d["total"], d["cobrado"], d["monto"]) == (1000, 600, 400), d
assert c.put(f"/api/deudas/{d['id']}/productos", json={"items": [{"cantidad": 1, "precio_unitario": 5}]}).status_code == 400
c.post(f"/api/deudas/{d['id']}/pagar", json={"monto": 400, "tipo_pago": "transferencia"})
d = c.get(f"/api/deudas/{d['id']}").json()
assert (d["monto"], d["cobrado"], d["estado"]) == (0, 1000, True), d
# Agregarle algo a una deuda pagada la vuelve a abrir
d = c.put(f"/api/deudas/{d['id']}/productos", json={"items": _sd(d) + [{"descripcion": "Pinza", "cantidad": 1, "precio_unitario": 700}]}).json()
assert (d["monto"], d["estado"]) == (700, False), d
# Deuda creada vacía (para cargar los productos después): pendiente, no "pagada"
vacia = c.post("/api/deudas", json={"cliente_id": ana["id"], "items": []}).json()
assert (vacia["total"], vacia["monto"], vacia["estado"]) == (0, 0, False), vacia
print("deudas: cliente nuevo, líneas de lista y texto libre, saldo = total - cobrado OK")

# ------------------------------- facturas: detalle, descuentos y lista que se arma sola
g_antes = c.get("/api/metricas/ganancia-hoy").json()
assert c.get(f"/api/productos?proveedor_id={oeste['id']}").json() == []       # Oeste no tiene lista
f_oeste = {"proveedor_id": oeste["id"], "descuento": 500, "fecha_vencimiento": "2026-12-01", "items": [
    {"descripcion": 'Llave francesa 10"', "codigo": "LF10", "cantidad": 2, "precio_unitario": 8000, "descuento": 10},  # 14400
    {"descripcion": "Teflón 3/4", "cantidad": 10, "precio_unitario": 300},                                          # 3000
]}
prev = c.post("/api/facturas/previsualizar", json=f_oeste).json()
assert (prev["subtotal"], prev["descuento"], prev["total"]) == (17400, 500, 16900), prev
assert [a["accion"] for a in prev["lineas"]] == ["nuevo", "nuevo"] and (prev["nuevos"], prev["actualizados"]) == (2, 0)
assert c.get(f"/api/productos?proveedor_id={oeste['id']}").json() == []       # previsualizar no guarda
fac2 = c.post("/api/facturas", json=f_oeste).json()
assert (fac2["total"], fac2["descuento"], fac2["estado"]) == (16900, 500, "pendiente"), fac2
assert all(i["producto_id"] for i in fac2["productos"])                         # líneas vinculadas a la lista
lista = {p["nombre"]: (p["codigo"], p["precio"]) for p in c.get(f"/api/productos?proveedor_id={oeste['id']}").json()}
assert lista == {'Llave francesa 10"': ("LF10", 8000), "Teflón 3/4": (None, 300)}, lista
# Factura de la semana siguiente: por código (aunque cambie el nombre) y por nombre normalizado
f_sem2 = {"proveedor_id": oeste["id"], "items": [
    {"descripcion": "LLAVE FRANCESA 10 pulgadas", "codigo": " lf10 ", "cantidad": 1, "precio_unitario": 8800},
    {"descripcion": "teflon  3/4", "cantidad": 5, "precio_unitario": 300},
    {"descripcion": "Cinta métrica 5 m", "cantidad": 1, "precio_unitario": 4000},
    {"descripcion": "Regalo sin cargo", "cantidad": 1, "precio_unitario": 0},
]}
prev = c.post("/api/facturas/previsualizar", json=f_sem2).json()
assert [a["accion"] for a in prev["lineas"]] == ["actualiza", "sin_cambios", "nuevo", "sin_precio"], prev["lineas"]
assert prev["lineas"][0]["precio_anterior"] == 8000 and prev["lineas"][0]["precio_nuevo"] == 8800
c.post("/api/facturas", json=f_sem2)
lista = {p["nombre"]: p["precio"] for p in c.get(f"/api/productos?proveedor_id={oeste['id']}").json()}
assert lista == {'Llave francesa 10"': 8800, "Teflón 3/4": 300, "Cinta métrica 5 m": 4000}, lista
# Un producto elegido de la lista con otro precio también actualiza la lista
s1 = c.get(f"/api/productos?proveedor_id={sur['id']}").json()[0]
prev = c.post("/api/facturas/previsualizar", json={"proveedor_id": sur["id"], "items": [
    {"producto_id": s1["id"], "cantidad": 1, "precio_unitario": 990}]}).json()
assert prev["lineas"][0]["accion"] == "actualiza" and prev["lineas"][0]["producto_id"] == s1["id"]
assert c.post("/api/facturas/previsualizar", json={"proveedor_id": sur["id"], "items": []}).status_code == 400
# Cada factura que cambió la lista dejó su informe en "Informes de listas" (el más nuevo primero)
inf_oeste = c.get(f"/api/informes?proveedor_id={oeste['id']}").json()
assert [i["archivo"] for i in inf_oeste] == [f"Factura #{fac2['id'] + 1}", f"Factura #{fac2['id']}"], inf_oeste
sem2 = inf_oeste[0]
assert (sem2["factura_id"], sem2["nuevos"], sem2["aumentos"], sem2["bajas"], sem2["sin_cambios"], sem2["aumento_promedio"]) == (
    fac2["id"] + 1, 1, 1, 0, 1, 10.0), sem2
cambios_sem2 = {x["tipo"]: x for x in c.get(f"/api/informes/{sem2['id']}/cambios").json()}
assert cambios_sem2["aumento"]["precio_anterior"] == 8000 and cambios_sem2["aumento"]["precio_nuevo"] == 8800
assert cambios_sem2["nuevo"]["nombre"] == "Cinta métrica 5 m"
assert inf_oeste[1]["nuevos"] == 2
print("facturas: descuento por línea y total, previsualización, alta/actualización en la lista e informe OK")

# ------------------------------------------------- pagos mixtos y edición de factura
pm = c.post("/api/pagos", json={"factura_id": fac2["id"], "monto": 16900,
                                "monto_efectivo": 10000, "monto_transferencia": 6900}).json()
assert (pm["tipo"], pm["monto_efectivo"], pm["monto_transferencia"]) == ("mixto", 10000, 6900), pm
assert c.get(f"/api/facturas/{fac2['id']}").json()["estado"] == "pagada"
assert c.post("/api/pagos", json={"factura_id": fac2["id"], "monto": 100,
                                  "monto_efectivo": 50, "monto_transferencia": 10}).status_code == 400
solo_ef = c.post("/api/pagos", json={"factura_id": fac["id"], "monto": 1000, "tipo": "efectivo"}).json()
assert (solo_ef["monto_efectivo"], solo_ef["monto_transferencia"]) == (1000, 0)
sin_monto = c.post("/api/pagos", json={"factura_id": fac["id"], "monto_efectivo": 300, "monto_transferencia": 200}).json()
assert (sin_monto["monto"], sin_monto["tipo"]) == (500, "mixto")
# Editar la factura (se agrega una línea): total recalculado y estado según lo pagado
f_edit = dict(f_oeste, items=f_oeste["items"] + [{"descripcion": "Teflón 3/4", "cantidad": 2, "precio_unitario": 300}])
fe = c.put(f"/api/facturas/{fac2['id']}", json=f_edit).json()
assert (fe["total"], fe["estado"], len(fe["productos"])) == (17500, "parcial", 3), fe
fe = c.put(f"/api/facturas/{fac2['id']}", json=dict(f_oeste, descuento=1100)).json()
assert (fe["total"], fe["estado"]) == (16300, "pagada"), fe
res = c.get("/api/pagos/resumen").json()
assert (res["total"], res["efectivo"], res["transferencia"]) == (22400, 11300, 11100), res
print("pagos efectivo/transferencia/mixto, edición de factura y resumen por forma OK")

# -------------------------------------------------------- historial de pagos
h = c.get("/api/pagos/historial").json()
assert h["cantidad"] == 4 and h["total"] == 22400 and h["pagos"][0]["id"] == sin_monto["id"]  # más nuevo primero
fila = next(p for p in h["pagos"] if p["id"] == pm["id"])
assert fila["proveedor"]["nombre"] == "Oeste" and fila["factura"]["id"] == fac2["id"] and fila["monto_efectivo"] == 10000
h = c.get(f"/api/pagos/historial?proveedor_id={oeste['id']}").json()
assert (h["cantidad"], h["total"], h["efectivo"], h["transferencia"]) == (1, 16900, 10000, 6900), h
from datetime import date, timedelta  # noqa: E402
hoy_s, manana = date.today().isoformat(), (date.today() + timedelta(days=1)).isoformat()
assert c.get(f"/api/pagos/historial?desde={hoy_s}&hasta={hoy_s}").json()["cantidad"] == 4
assert c.get(f"/api/pagos/historial?desde={manana}").json()["cantidad"] == 0
print("historial de pagos (orden, proveedor, factura, filtros y totales) OK")

# ------------------------------------------- resumen de hoy con pagos a proveedores
g = c.get("/api/metricas/ganancia-hoy").json()
assert g["total"] == g_antes["total"]                 # "Total del día" sigue siendo lo vendido
assert g["pagos_proveedores"] == {"total": 22400, "efectivo": 11300, "transferencia": 11100, "cantidad": 4}, g
assert g["diferencia_efectivo"] == round(g["efectivo"] - 11300, 2)
assert c.get("/api/metricas/resumen").json()["ganancia_hoy"]["pagos_proveedores"]["total"] == 22400
print("resumen de hoy: pagado a proveedores y diferencia de efectivo OK")

# ------------------------------------- migración: pagos y deudas de bases viejas
from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402
from app.main import _migrar_columnas  # noqa: E402

with engine.begin() as conn:
    conn.execute(text("INSERT INTO pagos (factura_id, tipo, monto, monto_efectivo, monto_transferencia, fecha) "
                      "VALUES (:f, 'transferencia', 777, 0, 0, '2020-01-01')"), {"f": fac["id"]})
    conn.execute(text("INSERT INTO deudas (cliente_id, monto, estado, fecha) VALUES (:c, 250, 0, '2020-01-01')"),
                 {"c": ana["id"]})
_migrar_columnas()
with engine.connect() as conn:
    assert conn.execute(text("SELECT monto_efectivo, monto_transferencia FROM pagos WHERE monto = 777")).one() == (0, 777)
    assert conn.execute(text("SELECT total, cobrado, monto FROM deudas WHERE monto = 250")).one() == (250, 0, 250)
print("migración de pagos (tipo -> campo) y deudas (saldo -> total) OK")

# Migración desde una base vieja de verdad (copia de seguridad del proyecto, si está):
# después de arrancar la app tienen que existir TODAS las columnas de los modelos.
import shutil  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402

_vieja = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ferreteria.backup-antes-de-importadores.db")
if os.path.exists(_vieja):
    _copia = os.path.join(_tmpdir, "vieja.db")
    shutil.copy2(_vieja, _copia)
    _chequeo = (
        "import app.main\n"
        "from sqlalchemy import inspect\n"
        "from app.database import Base, engine\n"
        "faltan = [f'{t.name}.{c.name}' for t in Base.metadata.sorted_tables\n"
        "          for c in t.columns if c.name not in {x['name'] for x in inspect(engine).get_columns(t.name)}]\n"
        "assert not faltan, faltan\n"
    )
    r = subprocess.run([sys.executable, "-c", _chequeo], cwd=os.path.dirname(os.path.abspath(__file__)),
                       env={**os.environ, "FERRETERIA_DB": _copia}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    print("migración de una base vieja real: están todas las columnas OK")

# ------------------------------------------------- precios de venta (listas del negocio)
import seed_precios_venta  # noqa: E402
from app.database import SessionLocal  # noqa: E402

_hay_excel = all((seed_precios_venta.CARPETA / h.archivo).exists() for h in seed_precios_venta.MAPEOS.values())
# Primero como antes de tener el Excel de Awaduct (lista vacía) ...
_mapeo_awaduct = seed_precios_venta.MAPEOS.pop("Awaduct")
_db = SessionLocal()
r1 = seed_precios_venta.cargar(_db, salida=lambda *_: None)
r2 = seed_precios_venta.cargar(_db, salida=lambda *_: None)   # segunda vez: no duplica
_db.close()
seed_precios_venta.MAPEOS["Awaduct"] = _mapeo_awaduct
listas = c.get("/api/precios-venta").json()
assert [l["nombre"] for l in listas] == ["PPN", "PVC", "Fusion", "Sigas", "Epoxi", "Awaduct"], listas
pv = {l["nombre"]: l for l in listas}
if _hay_excel:
    assert r1["cargadas"] == ["PPN", "PVC", "Fusion", "Sigas", "Epoxi"] and r2["cargadas"] == [], (r1, r2)
    assert r2["salteadas"] == ["PPN", "PVC", "Fusion", "Sigas", "Epoxi"]
    assert {n: l["precios"] for n, l in pv.items()} == {
        "PPN": 48, "PVC": 73, "Fusion": 87, "Sigas": 27, "Epoxi": 27, "Awaduct": 0}, pv
    assert any("«conexión tan ue» → «Conexión tanque»" in n for n in r1["normalizaciones"])
    pvc = c.get(f"/api/precios-venta/{pv['PVC']['id']}").json()
    acc = pvc["bloques"][0]
    col = {x["titulo"]: str(x["id"]) for x in acc["columnas"]}
    corta = next(f for f in acc["filas"] if f["nombre"] == "Curva 45° corta")
    assert corta["celdas"] == {col["110"]: {"precio": 2100, "nota": None}}, corta   # solo existe en 110
    assert [b["titulo"] for b in pvc["bloques"]] == ["Accesorios", "Ramales reducidos", "Cuplas reducidas",
                                                     "Piletas", "Varios", "Caños"]
    fus = c.get(f"/api/precios-venta/{pv['Fusion']['id']}").json()
    media = next(f for b in fus["bloques"] if b["titulo"] == "Caños" for f in b["filas"] if f["nombre"] == "Media tira")
    assert sorted(x["precio"] for x in media["celdas"].values()) == [0, 0, 0]          # 0 = a definir
    print("precios de venta: carga inicial idempotente y conteos (48/73/87/27/27/0) OK")
else:
    print("  (no están los Excel de listas-negocio/: se saltea el control de la carga inicial)")

# Awaduct vacía: bloque "Varios" con un clic (una sola vez) y una pieza suelta
aw = c.get(f"/api/precios-venta/{pv['Awaduct']['id']}").json()
assert aw["bloques"] == [] and aw["actualizada"] is None
aw = c.post(f"/api/precios-venta/{aw['id']}/varios").json()
aw = c.post(f"/api/precios-venta/{aw['id']}/varios").json()
assert [(b["titulo"], [x["titulo"] for x in b["columnas"]]) for b in aw["bloques"]] == [("Varios", ["Precio"])], aw
assert aw["actualizada"] is not None
varios = aw["bloques"][0]
aw = c.post(f"/api/precios-venta/bloques/{varios['id']}/filas", json={"nombre": "Portarreja 20x20"}).json()
porta = aw["bloques"][0]["filas"][0]
col_precio = varios["columnas"][0]["id"]
celda = lambda f, col, precio, **k: c.put("/api/precios-venta/celdas", json={"fila_id": f, "columna_id": col, "precio": precio, **k})  # noqa: E731
assert celda(porta["id"], col_precio, "1.700").json()["precio"] == 1700
assert celda(porta["id"], col_precio, "1700,50").json()["precio"] == 1700.5
assert celda(porta["id"], col_precio, 0).json()["precio"] == 0                       # a definir
assert celda(porta["id"], col_precio, "abc").status_code == 400
assert celda(porta["id"], col_precio, "2.350", nota="con tornillos", cambiar_nota=True).json() == {
    "fila_id": porta["id"], "columna_id": col_precio, "precio": 2350, "nota": "con tornillos",
    "actualizada": c.get(f"/api/precios-venta/{aw['id']}").json()["actualizada"]}
assert celda(porta["id"], col_precio, "").json()["nota"] == "con tornillos"          # sin precio pero con nota
assert celda(porta["id"], col_precio, None, nota="", cambiar_nota=True).json()["precio"] is None
assert c.get(f"/api/precios-venta/{aw['id']}").json()["bloques"][0]["filas"][0]["celdas"] == {}  # vacía = no existe
celda(porta["id"], col_precio, "2350")

# Bloque con columnas: agregar/renombrar/borrar columna, filas y bloque
aw = c.post(f"/api/precios-venta/{aw['id']}/bloques", json={
    "titulo": "Accesorios", "encabezado_columnas": "Diámetro (mm)", "columnas": ["40", "50", " "]}).json()
acc = aw["bloques"][1]
assert [x["titulo"] for x in acc["columnas"]] == ["40", "50"] and acc["encabezado_columnas"] == "Diámetro (mm)"
assert c.post(f"/api/precios-venta/{aw['id']}/bloques", json={"titulo": " "}).status_code == 400
aw = c.post(f"/api/precios-venta/bloques/{acc['id']}/columnas", json={"titulo": "160"}).json()
aw = c.post(f"/api/precios-venta/bloques/{acc['id']}/columnas", json={"titulo": "45", "posicion": 1}).json()
acc = aw["bloques"][1]
assert [x["titulo"] for x in acc["columnas"]] == ["40", "45", "50", "160"]
c160 = acc["columnas"][3]["id"]
aw = c.put(f"/api/precios-venta/columnas/{c160}", json={"titulo": "110"}).json()
aw = c.post(f"/api/precios-venta/bloques/{acc['id']}/filas", json={"nombre": "Codo"}).json()
aw = c.post(f"/api/precios-venta/bloques/{acc['id']}/filas", json={"nombre": "Cupla", "nota": "  "}).json()
codo, cupla = aw["bloques"][1]["filas"]
celda(codo["id"], c160, 4000)
celda(codo["id"], acc["columnas"][0]["id"], 500)
assert celda(codo["id"], col_precio, 1).status_code == 400                           # columna de otro bloque
aw = c.post(f"/api/precios-venta/filas/{cupla['id']}/mover", json={"direccion": "arriba"}).json()
assert [f["nombre"] for f in aw["bloques"][1]["filas"]] == ["Cupla", "Codo"]
aw = c.put(f"/api/precios-venta/filas/{codo['id']}", json={"nombre": "Codo HH", "nota": "gris"}).json()
assert (aw["bloques"][1]["filas"][1]["nombre"], aw["bloques"][1]["filas"][1]["nota"]) == ("Codo HH", "gris")
r = c.delete(f"/api/precios-venta/columnas/{c160}").json()
assert r["precios_borrados"] == 1 and [x["titulo"] for x in r["bloques"][1]["columnas"]] == ["40", "45", "50"]
r = c.delete(f"/api/precios-venta/filas/{codo['id']}").json()
assert r["precios_borrados"] == 1 and [f["nombre"] for f in r["bloques"][1]["filas"]] == ["Cupla"]
aw = c.post(f"/api/precios-venta/bloques/{acc['id']}/mover", json={"direccion": "arriba"}).json()
assert [b["titulo"] for b in aw["bloques"]] == ["Accesorios", "Varios"]
aw = c.put(f"/api/precios-venta/bloques/{acc['id']}", json={"titulo": "Accesorios Awaduct"}).json()
assert aw["bloques"][0]["titulo"] == "Accesorios Awaduct"
r = c.delete(f"/api/precios-venta/bloques/{varios['id']}").json()
assert r["precios_borrados"] == 1 and [b["titulo"] for b in r["bloques"]] == ["Accesorios Awaduct"]
assert c.get("/api/precios-venta/99999").status_code == 404
print("precios de venta: celdas (1.700 / 1700,50 / 0 / vacía / nota), filas, columnas, bloques y Varios OK")

# ... y cuando llega el Excel de Awaduct: --agregar-a suma sus bloques sin tocar lo cargado a mano
if _hay_excel:
    _db = SessionLocal()
    r3 = seed_precios_venta.cargar(_db, agregar_a="Awaduct", salida=lambda *_: None)
    r4 = seed_precios_venta.cargar(_db, agregar_a="Awaduct", salida=lambda *_: None)   # no duplica
    _db.close()
    assert r3["cargadas"] == ["Awaduct"] and r4["cargadas"] == [] and "Awaduct" in r4["salteadas"], (r3, r4)
    aw = c.get(f"/api/precios-venta/{pv['Awaduct']['id']}").json()
    assert [b["titulo"] for b in aw["bloques"]] == ["Accesorios Awaduct", "Caños", "Accesorios", "Ramales reducidos",
                                                    "Piletas", "Portarreja", "Varios"], aw["bloques"]
    assert next(l for l in c.get("/api/precios-venta").json() if l["nombre"] == "Awaduct")["precios"] == 54
    piletas = next(b for b in aw["bloques"] if b["titulo"] == "Piletas")
    assert [x["titulo"] for x in piletas["columnas"]] == ["4 entradas", "7 entradas"]
    varios = next(b for b in aw["bloques"] if b["titulo"] == "Varios")
    assert [(f["nombre"], [x["precio"] for x in f["celdas"].values()]) for f in varios["filas"]] == [
        ("Codo c/ acometida", [9600]), ("Codo c/ base", [7300]), ("Caño camara", [0]), ("Caño camara c/ antiplaga", [0])]
    print("precios de venta: Awaduct con --agregar-a (54 precios, sin duplicar) OK")

# ------------------------- deuda con nota y líneas al crear; cobro mixto (monto = suma)
dn = c.post("/api/deudas", json={"cliente_id": ana["id"], "nota": " paga el viernes ",
                                 "items": [{"descripcion": "Cinta aisladora", "cantidad": 2, "precio_unitario": 500}]}).json()
assert (dn["nota"], dn["monto"], dn["productos"][0]["descripcion"]) == ("paga el viernes", 1000, "Cinta aisladora"), dn
assert c.put(f"/api/deudas/{dn['id']}", json={"nota": "pagó la mitad"}).json()["nota"] == "pagó la mitad"
assert c.get("/api/deudas").json()[0]["nota"] == "pagó la mitad"
r = c.post(f"/api/deudas/{dn['id']}/pagar", json={"monto_efectivo": 900, "monto_transferencia": 200})
assert r.status_code == 400 and "supera el saldo" in r.json()["detail"], r.json()
v = c.post(f"/api/deudas/{dn['id']}/pagar", json={"monto_efectivo": 300, "monto_transferencia": 200}).json()
assert (v["monto"], v["tipo_pago"], v["monto_efectivo"], v["monto_transferencia"]) == (500, "mixto", 300, 200), v
assert c.get(f"/api/deudas/{dn['id']}").json()["monto"] == 500
assert c.post(f"/api/deudas/{dn['id']}/pagar", json={}).status_code == 400          # sin monto ni reparto
print("deudas: nota, líneas al crear y cobro mixto con tope del saldo OK")

# ------------------------------------- débito y tarjeta de crédito (solo clientes)
g0 = c.get("/api/metricas/ganancia-hoy").json()
r0 = c.get("/api/metricas/resumen").json()["periodos"][0]
deb = c.post("/api/ventas", json={"descripcion": "Llave francesa", "monto": 3000, "tipo_pago": "debito"}).json()
assert (deb["tipo_pago"], deb["monto_debito"], deb["monto_efectivo"], deb["monto_credito"]) == ("debito", 3000, 0, 0), deb
cre = c.post("/api/ventas", json={"descripcion": "Amoladora", "monto": 4500, "tipo_pago": "credito"}).json()
assert (cre["tipo_pago"], cre["monto_credito"]) == ("credito", 4500), cre
comb = c.post("/api/ventas", json={"monto_efectivo": 5000, "monto_debito": 3000}).json()   # monto = suma
assert (comb["monto"], comb["tipo_pago"], comb["monto_efectivo"], comb["monto_debito"]) == (8000, "mixto", 5000, 3000), comb
cuatro = c.post("/api/ventas", json={"monto": 10000, "monto_efectivo": 1000, "monto_transferencia": 2000,
                                     "monto_debito": 3000, "monto_credito": 4000}).json()
assert cuatro["tipo_pago"] == "mixto" and cuatro["monto_credito"] == 4000, cuatro
solo_cre = c.post("/api/ventas", json={"monto_credito": 2500}).json()      # un solo importe -> esa forma
assert (solo_cre["tipo_pago"], solo_cre["monto"]) == ("credito", 2500), solo_cre
r = c.post("/api/ventas", json={"monto": 9000, "monto_debito": 3000, "monto_credito": 4000})
assert r.status_code == 400 and "no coincide" in r.json()["detail"], r.json()
assert c.post("/api/ventas", json={"monto": 100, "tipo_pago": "cheque"}).status_code == 400
assert c.post("/api/ventas", json={"monto": 100, "tipo_pago": "mixto"}).status_code == 400   # mixto sin importes
# Editar una venta de débito a crédito mueve el importe de forma
ed_v = c.put(f"/api/ventas/{deb['id']}", json={"descripcion": "Llave francesa", "monto": 3000, "tipo_pago": "credito"}).json()
assert (ed_v["monto_debito"], ed_v["monto_credito"]) == (0, 3000), ed_v
g1 = c.get("/api/metricas/ganancia-hoy").json()
assert g1["debito"] - g0["debito"] == 3000 + 3000, g1                    # comb + cuatro (deb pasó a crédito)
assert g1["credito"] - g0["credito"] == 3000 + 4500 + 4000 + 2500, g1
assert g1["efectivo"] - g0["efectivo"] == 5000 + 1000, g1
assert g1["total"] - g0["total"] == 3000 + 4500 + 8000 + 10000 + 2500, g1
# La diferencia de efectivo en caja solo mira el efectivo (débito y crédito no entran a la caja)
assert g1["diferencia_efectivo"] - g0["diferencia_efectivo"] == 6000, g1
r1 = c.get("/api/metricas/resumen").json()["periodos"][0]
assert (r1["debito"] - r0["debito"], r1["credito"] - r0["credito"]) == (6000, 14000), r1
# Los pagos a proveedores siguen siendo solo efectivo / transferencia / mixto
for forma in ("debito", "credito"):
    r = c.post("/api/pagos", json={"factura_id": fac["id"], "monto": 100, "tipo": forma})
    assert r.status_code == 400 and "no válida" in r.json()["detail"], r.json()
for v in (deb, cre, comb, cuatro, solo_cre):
    c.delete(f"/api/ventas/{v['id']}")
print("débito y tarjeta de crédito: solas, combinadas, edición, resumen/métricas por forma; proveedores sin tarjeta OK")

# ------------------------------------- cobrar el total de una deuda con cada forma
for forma in ("efectivo", "transferencia", "debito", "credito"):
    dt = c.post("/api/deudas", json={"cliente_id": ana["id"], "monto": 1500}).json()
    v = c.post(f"/api/deudas/{dt['id']}/pagar", json={"monto": 1500, "tipo_pago": forma}).json()
    campo = {"efectivo": "monto_efectivo", "transferencia": "monto_transferencia",
             "debito": "monto_debito", "credito": "monto_credito"}[forma]
    assert (v["tipo_pago"], v[campo], v["deuda_id"], v["descripcion"]) == (forma, 1500, dt["id"], "Deuda + Ana Gómez"), v
    dt = c.get(f"/api/deudas/{dt['id']}").json()
    assert (dt["monto"], dt["cobrado"], dt["estado"]) == (0, 1500, True), dt
# Total en Mixto: los importes tienen que sumar el total ("falta cobrar" en la pantalla)
dt = c.post("/api/deudas", json={"cliente_id": ana["id"], "monto": 2000}).json()
r = c.post(f"/api/deudas/{dt['id']}/pagar", json={"monto": 2000, "monto_efectivo": 500, "monto_debito": 1000})
assert r.status_code == 400 and "no coincide" in r.json()["detail"], r.json()
assert c.get(f"/api/deudas/{dt['id']}").json()["cobrado"] == 0
v = c.post(f"/api/deudas/{dt['id']}/pagar", json={"monto": 2000, "monto_efectivo": 500, "monto_debito": 1000,
                                                  "monto_credito": 500}).json()
assert (v["tipo_pago"], v["monto"], v["monto_credito"]) == ("mixto", 2000, 500), v
assert c.get(f"/api/deudas/{dt['id']}").json()["estado"] is True
print("deudas: cobrar el total con cada forma y en mixto (los importes suman el total) OK")

# ------------------------------------- deudas: cobrar un producto, guardar y deshacer
pinturas_arco = c.post("/api/clientes", json={"nombre": "Pinturas Arco"}).json()
dp = c.post("/api/deudas", json={"cliente_id": pinturas_arco["id"], "items": [
    {"descripcion": "Llave 13", "cantidad": 2, "precio_unitario": 1000, "descuento": 10},   # 1800
    {"descripcion": "Tarugos", "cantidad": 1, "precio_unitario": 700},
    {"descripcion": "Taladro", "cantidad": 1, "precio_unitario": 5000},
]}).json()
llave, tarugos, taladro = [x["id"] for x in dp["productos"]]
assert dp["total"] == 7500 and not any(x["pagado"] for x in dp["productos"])
dp = c.post(f"/api/deudas/{dp['id']}/productos/{llave}/cobrar", json={"tipo_pago": "debito"}).json()
assert (dp["total"], dp["cobrado"], dp["monto"]) == (7500, 1800, 5700), dp
linea = next(x for x in dp["productos"] if x["id"] == llave)
assert linea["pagado"] and linea["venta_id"] and linea["fecha_cobro"], linea
vl = c.get(f"/api/ventas/{linea['venta_id']}").json()
assert (vl["descripcion"], vl["monto"], vl["monto_debito"], vl["deuda_id"]) == ("Deuda + Pinturas Arco", 1800, 1800, dp["id"]), vl
r = c.post(f"/api/deudas/{dp['id']}/productos/{llave}/cobrar", json={"tipo_pago": "efectivo"})
assert r.status_code == 400 and "ya está cobrado" in r.json()["detail"]
# Por producto también en mixto (importes = subtotal) y con validaciones
assert c.post(f"/api/deudas/{dp['id']}/productos/{tarugos}/cobrar", json={"monto_efectivo": 100}).status_code == 400
assert c.post(f"/api/deudas/{dp['id']}/productos/{tarugos}/cobrar", json={"monto": 500, "tipo_pago": "efectivo"}).status_code == 400
dp = c.post(f"/api/deudas/{dp['id']}/productos/{tarugos}/cobrar", json={"monto_efectivo": 300, "monto_credito": 400}).json()
assert (dp["cobrado"], dp["monto"]) == (2500, 5000), dp
# Un cobro por monto no marca líneas
c.post(f"/api/deudas/{dp['id']}/pagar", json={"monto": 1000, "tipo_pago": "efectivo"})
dp = c.get(f"/api/deudas/{dp['id']}").json()
assert (dp["cobrado"], dp["monto"]) == (3500, 4000) and [x["pagado"] for x in dp["productos"]] == [True, True, False], dp
# Si el producto supera el saldo, no se cobra
r = c.post(f"/api/deudas/{dp['id']}/productos/{taladro}/cobrar", json={"tipo_pago": "efectivo"})
assert r.status_code == 400 and "supera el saldo" in r.json()["detail"], r.json()
# "Guardar productos" (lo que manda el editor: solo las pendientes) conserva las cobradas
dp = c.put(f"/api/deudas/{dp['id']}/productos", json={"items": [
    {"descripcion": "Taladro", "cantidad": 1, "precio_unitario": 4000},
    {"descripcion": "Mechas", "cantidad": 1, "precio_unitario": 200},
]}).json()
assert [(x["id"] if x["pagado"] else None) for x in dp["productos"]][:2] == [llave, tarugos], dp
assert [x["descripcion"] for x in dp["productos"]] == ["Llave 13", "Tarugos", "Taladro", "Mechas"], dp
assert (dp["total"], dp["cobrado"], dp["monto"]) == (6700, 3500, 3200), dp
# Deshacer el cobro de un producto: se borra su venta, baja lo cobrado y la línea vuelve a pendiente
venta_tarugos = next(x["venta_id"] for x in dp["productos"] if x["id"] == tarugos)
dp = c.post(f"/api/deudas/{dp['id']}/productos/{tarugos}/deshacer").json()
assert (dp["cobrado"], dp["monto"]) == (2800, 3900), dp
assert not next(x for x in dp["productos"] if x["id"] == tarugos)["pagado"]
assert c.get(f"/api/ventas/{venta_tarugos}").status_code == 404
assert c.post(f"/api/deudas/{dp['id']}/productos/{tarugos}/deshacer").status_code == 400
# Al cobro de una deuda no se le cambia el monto desde Ventas (la forma de pago sí)
assert c.put(f"/api/ventas/{vl['id']}", json={"descripcion": "Deuda + Pinturas Arco", "monto": 1000, "tipo_pago": "debito"}).status_code == 400
assert c.put(f"/api/ventas/{vl['id']}", json={"descripcion": "Deuda + Pinturas Arco", "monto": 1800, "tipo_pago": "efectivo"}).status_code == 200
# Borrar desde Ventas la venta "Deuda + Pinturas Arco" de la llave revierte ese cobro
c.delete(f"/api/ventas/{vl['id']}")
dp = c.get(f"/api/deudas/{dp['id']}").json()
assert (dp["cobrado"], dp["monto"]) == (1000, 5700) and not any(x["pagado"] for x in dp["productos"]), dp
print("deudas: cobro por producto (saldo, cobrado, venta), guardar conservando cobradas, deshacer y borrar la venta OK")

# ------------------------------- productos: ordenar por precio (lo que hacía "Buscar en proveedores")
baratos = c.get("/api/productos?q=abrazadera 12-22&orden=precio").json()
caros = c.get("/api/productos?q=abrazadera 12-22&orden=-precio").json()
assert [p["proveedor"]["nombre"] for p in baratos] == ["Sur", "Norte"] and [p["proveedor"]["nombre"] for p in caros] == ["Norte", "Sur"]
assert c.get("/api/productos?orden=cualquiera").status_code == 400
print("productos ordenados por precio (más barato / más caro primero) OK")

# --------------------------- borrar proveedor limpia informes y asociaciones
c.delete(f"/api/pedidos/{pedido['id']}")
assert c.delete(f"/api/proveedores/{norte['id']}").json()["ok"]
assert c.get(f"/api/informes?proveedor_id={norte['id']}").json() == []
assert c.get(f"/api/informes/{inf['id']}/cambios").json() == []
f1 = next(f for f in c.get("/api/faltantes").json() if f["id"] == f1["id"])
assert sorted(p["nombre"] for p in f1["proveedores"]) == ["Oeste", "Sur"]
print("borrar proveedor limpia sus informes y faltantes OK")

# ------------------------------------------------- usar desde el celular: acceso con PIN
from app import acceso, models as _models  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.services import qr, red, respaldo  # noqa: E402

cel = TestClient(desde_ip("192.168.0.50"), follow_redirects=False)     # un celular en el WiFi
otro = TestClient(desde_ip("192.168.0.51"), follow_redirects=False)    # otro dispositivo
assert c.get("/api/health").json() == {"status": "ok", "app": "ferreteria-digital"}
# Sin PIN configurado: desde la red todo bloqueado (API y pantallas), con un mensaje que lo explica
r = cel.get("/api/ventas")
assert r.status_code == 401 and "bloqueado" in r.json()["detail"] and "Usar en el celular" in r.json()["detail"], r.json()
r = cel.get("/")
assert r.status_code == 303 and r.headers["location"] == "/pin.html"
assert cel.get("/app.js").status_code == 303 and cel.post("/api/ventas", json={"monto": 10}).status_code == 401
assert cel.get("/pin.html").status_code == 200 and cel.get("/icono-192.png").status_code == 200
assert cel.get("/manifest.json").json()["display"] == "standalone"
assert cel.get("/manifest.json").json()["name"] == "Solución Express"
for _img in ("/marca/logo.webp", "/marca/salpicadura-abajo.webp", "/marca/apple-touch-icon.png"):   # la pantalla del PIN las usa
    assert cel.get(_img).status_code == 200, _img
assert cel.get("/api/acceso/estado").json() == {"local": False, "pin_configurado": False, "autorizado": False}
assert cel.post("/api/acceso/entrar", json={"pin": "1234"}).status_code == 403
# Desde la PC (127.0.0.1) se entra directo, como siempre
assert c.get("/").status_code == 200 and c.get("/api/acceso/estado").json()["autorizado"] is True
# El PIN: de 4 a 6 números, solo desde la PC, guardado hasheado
for malo in ("123", "1234567", "12a4", "", "  "):
    assert c.post("/api/acceso/pin", json={"pin": malo}).status_code == 400, malo
assert cel.post("/api/acceso/pin", json={"pin": "4821"}).status_code == 401      # sin entrar, ni llega
assert c.post("/api/acceso/pin", json={"pin": "4821"}).json()["pin_configurado"] is True
with SessionLocal() as _db:
    guardado = _db.get(_models.Ajuste, "pin_hash").valor
assert guardado.startswith("pbkdf2_sha256$") and "4821" not in guardado
r = cel.get("/api/ventas")
assert r.status_code == 401 and "Ingresá el PIN" in r.json()["detail"]
assert cel.post("/api/acceso/entrar", json={"pin": "0000"}).status_code == 401
r = cel.post("/api/acceso/entrar", json={"pin": "4821"})
assert r.status_code == 200, r.text
galleta = r.headers["set-cookie"].lower()
assert acceso.COOKIE in galleta and "max-age=34560000" in galleta and "httponly" in galleta, galleta
# Con la cookie queda recordado: API y pantallas
assert cel.get("/api/ventas").status_code == 200 and cel.get("/").status_code == 200
assert cel.get("/api/acceso/estado").json()["autorizado"] is True
assert cel.post("/api/acceso/pin", json={"pin": "9999"}).status_code == 403      # el PIN se cambia solo desde la PC
assert cel.delete("/api/acceso/pin").status_code == 403
# Otro dispositivo sin cookie sigue afuera, y una cookie inventada no sirve
assert otro.get("/api/ventas").status_code == 401
otro.cookies.set(acceso.COOKIE, "f" * 64)
assert otro.get("/api/ventas").status_code == 401
# 5 PIN equivocados seguidos: hay que esperar (aunque después pongan el bueno)
for _ in range(5):
    assert otro.post("/api/acceso/entrar", json={"pin": "1111"}).status_code == 401
r = otro.post("/api/acceso/entrar", json={"pin": "4821"})
assert r.status_code == 429 and "Esperá" in r.json()["detail"], r.json()
# Cambiar el PIN desde la PC: los celulares que ya habían entrado lo tienen que poner de nuevo
c.post("/api/acceso/pin", json={"pin": "135790"})
assert cel.get("/api/ventas").status_code == 401
assert cel.post("/api/acceso/entrar", json={"pin": "135790"}).status_code == 200
assert cel.get("/api/ventas").status_code == 200
# Quitar el PIN vuelve a bloquear
assert c.delete("/api/acceso/pin").json()["pin_configurado"] is False
assert cel.get("/api/ventas").status_code == 401
c.post("/api/acceso/pin", json={"pin": "4821"})
assert cel.post("/api/acceso/entrar", json={"pin": "4821"}).status_code == 200
print("acceso desde el celular: bloqueado sin PIN, PIN de 4-6 números solo desde la PC, recordado, límite de intentos OK")

# PC y celular vendiendo a la vez: sin "database is locked"
import threading  # noqa: E402

g_antes = c.get("/api/metricas/ganancia-hoy").json()
errores, ids = [], []


def vender(cliente, n, monto):
    for _ in range(n):
        r = cliente.post("/api/ventas", json={"descripcion": "simultánea", "monto": monto, "tipo_pago": "efectivo"})
        if r.status_code != 200:
            errores.append(r.text)
        else:
            ids.append(r.json()["id"])
        cliente.get("/api/ventas?hoy=true")


hilos = [threading.Thread(target=vender, args=(TestClient(desde_ip("127.0.0.1")), 25, 100)),
         threading.Thread(target=vender, args=(cel, 25, 10))]
for h in hilos:
    h.start()
for h in hilos:
    h.join()
assert not errores, errores[:3]
assert c.get("/api/metricas/ganancia-hoy").json()["total"] - g_antes["total"] == 25 * 100 + 25 * 10
for i in ids:
    c.delete(f"/api/ventas/{i}")
print("PC y celular cargando ventas a la vez (50 ventas, sin errores de base bloqueada) OK")

# Dirección para el celular (pantalla "📱 Usar en el celular") y QR
red.ESTADO.update(puerto=8000, en_red=True)
d = c.get("/api/acceso/celular").json()
assert (d["puerto"], d["en_red"], d["local"], d["pin_configurado"]) == (8000, True, True, True), d
assert sum(x["principal"] for x in d["direcciones"]) == (1 if d["direcciones"] else 0)
for x in d["direcciones"]:
    assert x["url"] == f"http://{x['ip']}:8000" and not x["ip"].startswith(("127.", "169.254.")), x
    assert x["qr_svg"].startswith("<svg") and "<path" in x["qr_svg"]
assert cel.get("/api/acceso/celular").json()["local"] is False
red.ESTADO.update(puerto=None, en_red=None)
m = qr.generar("http://192.168.0.15:8000")
assert len(m) == 25 and all(m[0][:7]) and m[1][1:6] == [False] * 5 and m[len(m) - 8][8]   # versión 2, buscador, módulo oscuro
assert len(qr.generar("x" * 60)) == 33 and len(qr.generar("x" * 150)) == 49                 # versiones 4 y 8
assert qr.texto(m).count("\n") == 14
print("dirección para el celular con QR (" + (d["direcciones"][0]["url"] if d["direcciones"] else "sin red") + ") OK")

# Backups: API de backup de sqlite3, uno por día, se guardan los últimos 30
from datetime import date as _date  # noqa: E402
import sqlite3  # noqa: E402

carpeta_bk = os.path.join(_tmpdir, "backups")
for k in range(33):
    respaldo.hacer_backup(carpeta=carpeta_bk, dia=_date(2026, 1, 1) + timedelta(days=k))
copias = sorted(os.listdir(carpeta_bk))
assert len(copias) == 30 and copias[0] == "ferreteria-2026-01-04.db" and copias[-1] == "ferreteria-2026-02-02.db", copias
_con = sqlite3.connect(os.path.join(carpeta_bk, copias[-1]))
assert _con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
assert _con.execute("SELECT COUNT(*) FROM ventas").fetchone()[0] == len(c.get("/api/ventas").json())
_con.close()
respaldo.hacer_backup(carpeta=carpeta_bk, dia=_date(2026, 2, 2))          # el mismo día: se reemplaza, no se duplica
assert len(os.listdir(carpeta_bk)) == 30
print("backups diarios con la API de sqlite3 (se conservan 30) OK")

# Servidor liviano: pdfplumber, openpyxl, xlrd y los parsers NO se cargan al arrancar
import subprocess  # noqa: E402
import sys  # noqa: E402

_r = subprocess.run([sys.executable, "-c",
                     "import sys, app.main; print(','.join(m for m in ('pdfplumber', 'openpyxl', 'xlrd', "
                     "'app.services.parsers.generico', 'app.services.parsers.catalogo_rivera') if m in sys.modules))"],
                    capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__)))
assert _r.returncode == 0 and _r.stdout.strip() == "", (_r.stdout, _r.stderr[-500:])
print("arranque liviano: las librerías de importación se cargan recién al importar una lista OK")

# ------------------------------------------------- ventas por día (navegar días y anotar ventas olvidadas)
from datetime import datetime as _dt, time as _time  # noqa: E402

hoy_d = date.today()
assert c.post("/api/ventas", json={"monto": 100, "fecha": (hoy_d + timedelta(days=1)).isoformat()}).status_code == 400  # futuro no
dia_vacio = date(2022, 6, 15)
v1 = c.post("/api/ventas", json={"descripcion": "olvidada", "monto": 1500, "fecha": dia_vacio.isoformat()}).json()
assert v1["fecha"].startswith("2022-06-15T12:00"), v1                        # día sin ventas: a las 12:00
v2 = c.post("/api/ventas", json={"monto": 700, "tipo_pago": "debito", "fecha": dia_vacio.isoformat()}).json()
assert v2["fecha"].startswith("2022-06-15T12:01"), v2                        # un minuto después de la última del día
r = c.get("/api/ventas?dia=2022-06-15").json()
assert [x["id"] for x in r] == [v2["id"], v1["id"]], r                       # solo ese día, la más nueva primero
assert c.get("/api/ventas?dia=2022-06-16").json() == []
assert all(x["fecha"].startswith(hoy_d.isoformat()) for x in c.get("/api/ventas?hoy=true").json())
g = c.get("/api/metricas/dia?dia=2022-06-15").json()
assert (g["total"], g["clientes"], g["promedio_cliente"], g["debito"], g["es_hoy"]) == (2200, 2, 1100, 700, False), g
assert c.get("/api/metricas/ganancia-hoy?dia=2022-06-15").json()["total"] == 2200
assert c.get("/api/metricas/ganancia-hoy").json()["es_hoy"] is True
# editar y borrar una venta de un día anterior: igual que siempre (y no cambia de día)
e = c.put(f"/api/ventas/{v1['id']}", json={"descripcion": "olvidada (corregida)", "monto": 1600, "tipo_pago": "efectivo"}).json()
assert e["fecha"].startswith("2022-06-15") and e["monto"] == 1600, e
assert c.delete(f"/api/ventas/{v2['id']}").json()["ok"]
assert [x["id"] for x in c.get("/api/ventas?dia=2022-06-15").json()] == [v1["id"]]
c.delete(f"/api/ventas/{v1['id']}")
print("ventas por día: ?dia=, fecha opcional al crear (12:00 / última + 1 min, nunca futura), resumen del día OK")

# ------------------------------------------------- cobros de deudas aparte (promedio por cliente)
cli_p = c.post("/api/clientes", json={"nombre": "Promedio"}).json()
dp_ = c.post("/api/deudas", json={"cliente_id": cli_p["id"], "monto": 3000}).json()
cob = c.post(f"/api/deudas/{dp_['id']}/pagar", json={"monto": 3000, "tipo_pago": "efectivo"}).json()
assert cob["es_cobro_deuda"] is True and cob["deuda_id"] == dp_["id"], cob
assert c.post("/api/ventas", json={"monto": 50}).json()["es_cobro_deuda"] is False
g = c.get("/api/metricas/dia").json()
assert g["cobros_cantidad"] >= 1 and g["clientes"] == g["cantidad_ventas"] - g["cobros_cantidad"], g
assert g["total"] == round(g["ventas_total"] + g["cobros_total"], 2)        # el total sigue sumando todo
assert g["promedio_cliente"] == round(g["ventas_total"] / g["clientes"], 2)  # sin los cobros
print("cobros de deudas marcados y fuera del promedio por cliente (el total del día los sigue sumando) OK")

# Migración: las ventas viejas "Deuda + ..." (o con deuda_id) quedan marcadas como cobro de deuda
import sqlite3 as _sq  # noqa: E402

_mig = os.path.join(_tmpdir, "sin_marca.db")
_o = _sq.connect(os.environ["FERRETERIA_DB"]); _d = _sq.connect(_mig); _o.backup(_d); _o.close()
_d.execute("ALTER TABLE ventas DROP COLUMN es_cobro_deuda")
_d.execute("INSERT INTO ventas (descripcion, monto, fecha, tipo_pago) VALUES ('Deuda + Viejo', 900, '2021-01-05 10:00:00', 'efectivo')")
_d.execute("INSERT INTO ventas (descripcion, monto, fecha, tipo_pago, deuda_id) VALUES ('cobro', 400, '2021-01-05 11:00:00', 'efectivo', 1)")
_d.execute("INSERT INTO ventas (descripcion, monto, fecha, tipo_pago) VALUES ('Tornillos', 300, '2021-01-05 12:00:00', 'efectivo')")
_d.commit(); _d.close()
r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=os.path.dirname(os.path.abspath(__file__)),
                   env={**os.environ, "FERRETERIA_DB": _mig}, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-1500:]
_d = _sq.connect(_mig)
marcas = dict(_d.execute("SELECT descripcion, es_cobro_deuda FROM ventas WHERE fecha LIKE '2021-01-05%'").fetchall())
_d.close()
assert marcas == {"Deuda + Viejo": 1, "cobro": 1, "Tornillos": 0}, marcas
print("migración: cobros de deudas viejos marcados (por descripción o deuda_id) OK")

# ------------------------------------------------- métricas de un período (datos armados, verificables a mano)
from app.services import metricas as _met  # noqa: E402


def _venta(dia, hora, monto, forma="efectivo", cobro=False):
    with SessionLocal() as db:
        db.add(_models.Venta(descripcion="Deuda + X" if cobro else "m", monto=monto, tipo_pago=forma,
                             fecha=_dt.combine(dia, _time(*hora)), es_cobro_deuda=cobro,
                             **{f"monto_{forma}": monto}))
        db.commit()


D = lambda d: date(2021, 3, d)  # noqa: E731   lunes 8 a domingo 14 de marzo de 2021
_venta(D(8), (10, 15), 1000); _venta(D(8), (17, 40), 3000, "transferencia")           # lun: 4000, 2 clientes
_venta(D(9), (10, 30), 2000, "debito"); _venta(D(9), (15, 0), 500, cobro=True)       # mar: 2000 + cobro 500
_venta(D(11), (11, 0), 6000, "credito")                                              # jue: 6000
_venta(D(13), (10, 45), 1000); _venta(D(13), (10, 50), 1500)                         # sáb: 2500
_venta(D(3), (12, 0), 7000)                                                          # semana anterior: 7000
with SessionLocal() as db:   # pago grande el martes: ese día da negativo
    db.add(_models.Pago(factura_id=fac["id"], tipo="transferencia", monto=5000, monto_transferencia=5000,
                        fecha=_dt.combine(D(9), _time(11, 0))))
    db.commit()
with SessionLocal() as db:
    a = _met.analisis(db, "7", hoy=D(14))
t = a["totales"]
assert (a["desde"], a["hasta"], a["dias"]) == ("2021-03-08", "2021-03-14", 7)
assert (t["ventas"], t["clientes"], t["cobros"], t["cobros_cantidad"], t["pagos"]) == (14500, 6, 500, 1, 5000), t
assert t["resultado"] == 10000 and t["ticket"] == round(14500 / 6, 2) and t["entradas"] == 15000, t
assert (t["dias_con_ventas"], t["promedio_dia"]) == (4, 3625), t            # mié, vie y dom sin ventas no cuentan
por_dia = {f["fecha"]: f for f in a["por_dia"]}
assert list(por_dia) == ["2021-03-13", "2021-03-11", "2021-03-09", "2021-03-08"]    # solo días con movimiento
assert (por_dia["2021-03-09"]["ventas"], por_dia["2021-03-09"]["cobros"], por_dia["2021-03-09"]["pagos"],
        por_dia["2021-03-09"]["resultado"]) == (2000, 500, 5000, -2500)                # día negativo
assert len(a["por_semana"]) == 1 and a["por_semana"][0]["desde"] == "2021-03-08" and a["por_semana"][0]["resultado"] == 10000
assert not a["por_semana"][0]["parcial"]
assert a["mejor_dia"] == {"fecha": "2021-03-11", "ventas": 6000} and a["peor_dia"] == {"fecha": "2021-03-09", "ventas": 2000}
sem = {s_["nombre"]: s_ for s_ in a["dias_semana"]}
assert (sem["lunes"]["promedio"], sem["martes"]["promedio"], sem["jueves"]["promedio"], sem["sábado"]["promedio"]) == (4000, 2000, 6000, 2500)
assert sem["miércoles"]["promedio"] is None and sem["jueves"].get("mejor") and sem["martes"].get("peor")
horas = {h["hora"]: h for h in a["horas"]}
assert list(horas) == list(range(10, 18))                                    # de la primera a la última hora con ventas
assert (horas[10]["cantidad"], horas[10]["total"], horas[10]["promedio"]) == (4, 5500, 1375)
assert (horas[11]["promedio"], horas[17]["promedio"], horas[14]["promedio"]) == (1500, 750, 0)
formas = {f["forma"]: (f["total"], f["porcentaje"]) for f in a["formas"]}
assert formas == {"efectivo": (4000, 26.7), "transferencia": (3000, 20.0), "debito": (2000, 13.3), "credito": (6000, 40.0)}, formas
comp = a["comparacion"]
assert comp["hay_datos"] and comp["anterior"]["ventas"] == 7000 and comp["vs"] == "vs. los 7 días anteriores"
assert comp["variacion"] == {"ventas": 107.1, "ticket": -65.5, "resultado": 42.9}, comp["variacion"]
# sin datos para comparar (y sin divisiones por cero)
with SessionLocal() as db:
    a2 = _met.analisis(db, "7", hoy=D(7))                 # 1 al 7: solo la venta del 3; antes, nada
    vacio = _met.analisis(db, "30", hoy=date(2019, 1, 10))
    mes = _met.analisis(db, "mes", hoy=D(14))
    mes_p = _met.analisis(db, "mes_pasado", hoy=date(2021, 4, 5))
assert a2["comparacion"]["hay_datos"] is False and a2["comparacion"]["variacion"] == {"ventas": None, "ticket": None, "resultado": None}
assert a2["peor_dia"] is None and a2["mejor_dia"]["fecha"] == "2021-03-03"   # con un solo día no hay "peor"
assert vacio["totales"]["ticket"] is None and vacio["totales"]["promedio_dia"] is None and vacio["horas"] == []
assert vacio["mejor_dia"] is None and all(f["porcentaje"] == 0 for f in vacio["formas"]) and vacio["por_dia"] == []
assert (mes["desde"], mes["hasta"], mes["comparacion"]["desde"], mes["comparacion"]["hasta"]) == ("2021-03-01", "2021-03-14", "2021-02-01", "2021-02-14")
assert mes["totales"]["ventas"] == 21500
assert (mes_p["desde"], mes_p["hasta"], mes_p["etiqueta"]) == ("2021-03-01", "2021-03-31", "Mes pasado (marzo)")
assert c.get("/api/metricas/analisis?periodo=30").status_code == 200
assert c.get("/api/metricas/analisis?periodo=cualquiera").status_code == 400
print("métricas: resultado de caja por día/semana, promedios, mejor/peor día, día de la semana, horas, formas y comparación OK")

# ------------------------------------------------- limpiar_ventas_prueba.py
import limpiar_ventas_prueba as _limpiar  # noqa: E402
from pathlib import Path  # noqa: E402

cli_l = c.post("/api/clientes", json={"nombre": "Limpieza"}).json()
dl = c.post("/api/deudas", json={"cliente_id": cli_l["id"], "items": [
    {"descripcion": "Martillo", "cantidad": 1, "precio_unitario": 1000},
    {"descripcion": "Clavos", "cantidad": 1, "precio_unitario": 500}]}).json()
martillo = dl["productos"][0]["id"]
dl = c.post(f"/api/deudas/{dl['id']}/productos/{martillo}/cobrar", json={"tipo_pago": "efectivo"}).json()
vb = c.post(f"/api/deudas/{dl['id']}/pagar", json={"monto": 200, "tipo_pago": "efectivo"}).json()
va_id = next(x["venta_id"] for x in dl["productos"] if x["id"] == martillo)
vn = c.post("/api/ventas", json={"descripcion": "venta de prueba", "monto": 999}).json()
with SessionLocal() as db:     # cobro viejo, sin deuda_id
    vo = _models.Venta(descripcion="Deuda + Limpieza", monto=300, tipo_pago="efectivo", monto_efectivo=300, es_cobro_deuda=True)
    db.add(vo); db.commit(); vo_id = vo.id
    for i, vid in enumerate((va_id, vb["id"], vn["id"], vo_id)):   # las 4 pasan a ser "de prueba" (enero 2020)
        db.get(_models.Venta, vid).fecha = _dt(2020, 1, 10 + i, 9, 30)
    db.commit()
dl = c.get(f"/api/deudas/{dl['id']}").json()
assert (dl["total"], dl["cobrado"], dl["monto"]) == (1500, 1200, 300), dl
antes_ventas = len(c.get("/api/ventas").json())
antes_otros = (len(c.get("/api/facturas").json()), len(c.get("/api/pagos/historial").json()["pagos"]), len(c.get("/api/deudas").json()))
# El resumen no borra nada
with SessionLocal() as db:
    r = _limpiar.aplicar(db, _dt(2020, 2, 1))
    db.rollback()
assert (r["borrar_cantidad"], r["borrar_total"]) == (4, 1000 + 200 + 999 + 300), r
assert r["quedan_cantidad"] == antes_ventas - 4
assert sorted(x["id"] for x in r["cobros"]) == sorted([va_id, vb["id"], vo_id])
assert any("ninguna deuda cambia" in x["efecto"] for x in r["cobros"] if x["id"] == vo_id)
(d_ef,) = r["deudas"]
assert (d_ef["antes"]["cobrado"], d_ef["despues"]["cobrado"], d_ef["antes"]["saldo"], d_ef["despues"]["saldo"]) == (1200, 0, 300, 1500)
assert d_ef["antes"]["cobradas"] == ["Martillo"] and d_ef["despues"]["cobradas"] == []
texto = _limpiar.texto_resumen(r)
assert "4 ventas por $2.499" in texto and "vuelven a pendiente: Martillo" in texto, texto
assert len(c.get("/api/ventas").json()) == antes_ventas
# Sin fecha no corre; con fecha inválida tampoco; si se cancela, no borra nada
try:
    _limpiar.main([])
    raise AssertionError("tenía que exigir --antes-de")
except SystemExit as e:
    assert e.code == 2
assert _limpiar.main(["--antes-de", "17/11/2026"]) == 2
_limpiar.servidor_corriendo, _orig = (lambda *a, **k: None), _limpiar.servidor_corriendo   # (el test no depende de si la app está abierta)
import contextlib  # noqa: E402

with contextlib.redirect_stdout(io.StringIO()) as _salida:
    assert _limpiar.main(["--antes-de", "2020-02-01"], entrada=lambda _: "no") == 1
assert "Cancelado: no se borró nada" in _salida.getvalue()
assert len(c.get("/api/ventas").json()) == antes_ventas
# Con --si: backup en backups/ y se borran solo esas 4 ventas; la deuda queda consistente
with contextlib.redirect_stdout(io.StringIO()) as _salida:
    assert _limpiar.main(["--antes-de", "2020-02-01", "--si"]) == 0
assert "se borraron 4 ventas ($2.499)" in _salida.getvalue(), _salida.getvalue()
_limpiar.servidor_corriendo = _orig
assert len(c.get("/api/ventas").json()) == antes_ventas - 4
dl = c.get(f"/api/deudas/{dl['id']}").json()
assert (dl["total"], dl["cobrado"], dl["monto"]) == (1500, 0, 1500) and not any(x["pagado"] for x in dl["productos"]), dl
assert (len(c.get("/api/facturas").json()), len(c.get("/api/pagos/historial").json()["pagos"]), len(c.get("/api/deudas").json())) == antes_otros
_bk = os.path.join(os.path.dirname(os.environ["FERRETERIA_DB"]), "backups")
assert any(f.startswith("ferreteria-antes-de-limpiar-") for f in os.listdir(_bk)), os.listdir(_bk)
# Se niega con el programa abierto: puerto en uso o servidor.pid de un proceso vivo
import socket as _socket  # noqa: E402

with _socket.socket() as _srv:
    _srv.bind(("127.0.0.1", 0)); _srv.listen(1)
    assert "puerto" in (_limpiar.servidor_corriendo(puerto=_srv.getsockname()[1]) or "")
_libre = _limpiar_puerto = 0
with _socket.socket() as _x:
    _x.bind(("127.0.0.1", 0)); _libre = _x.getsockname()[1]
_pid = os.path.join(_tmpdir, "servidor.pid")
with open(_pid, "w") as f:
    f.write(str(os.getpid()))                                   # este mismo proceso: vivo
assert "servidor.pid" in (_limpiar.servidor_corriendo(puerto=_libre, archivo_pid=Path(_pid)) or "")
with open(_pid, "w") as f:
    f.write("999999")                                           # proceso que no existe: no frena
assert _limpiar.servidor_corriendo(puerto=_libre, archivo_pid=Path(_pid)) is None
print("limpiar_ventas_prueba: resumen sin borrar, BORRAR/--si, backup, deudas consistentes, frena con el programa abierto OK")

# ------------------------------------------------- detalle del día ("Ver más detalle")
def _v(dia, hora, monto, forma="efectivo", desc="m", cobro=False):
    with SessionLocal() as db:
        db.add(_models.Venta(descripcion=desc, monto=monto, tipo_pago=forma, fecha=_dt.combine(dia, _time(*hora)),
                             es_cobro_deuda=cobro, **{f"monto_{forma}": monto}))
        db.commit()


M = lambda m, d: date(2023, m, d)  # noqa: E731   martes 16/5/2023 y los martes anteriores
_v(M(5, 16), (9, 10), 1000); _v(M(5, 16), (9, 40), 3000, "transferencia", desc=None); _v(M(5, 16), (17, 5), 5000, "debito")
_v(M(5, 16), (10, 0), 2000, cobro=True, desc="Deuda + X")
with SessionLocal() as db:
    db.add(_models.Pago(factura_id=fac["id"], tipo="efectivo", monto=4000, monto_efectivo=4000, fecha=_dt.combine(M(5, 16), _time(12, 0))))
    db.commit()
_v(M(5, 9), (11, 0), 2000); _v(M(5, 9), (12, 0), 4000)       # martes anterior: 6000, 2 clientes
_v(M(4, 25), (11, 0), 12000)                                   # hace 3 semanas: 12000, 1 cliente (2/5 y 18/4 sin ventas)
d = c.get("/api/metricas/dia/detalle?dia=2023-05-16").json()
assert (d["dia_semana"], d["ventas"], d["cobros"], d["ticket"]) == ("martes", {"cantidad": 3, "total": 9000}, {"cantidad": 1, "total": 2000}, 3000), d
assert d["caja"] == {"entro": 11000, "ingresos": 0, "pagado": 4000, "gastos": 0, "resultado": 7000}, d["caja"]
assert {f["forma"]: f["porcentaje"] for f in d["formas"]} == {"efectivo": 27.3, "transferencia": 27.3, "debito": 45.5, "credito": 0.0}
sa, p4 = d["comparacion"]["semana_anterior"], d["comparacion"]["promedio_4_semanas"]
assert (sa["fecha"], sa["ventas"], sa["ticket"], sa["variacion"]) == ("2023-05-09", 6000, 3000, {"ventas": 50.0, "ticket": 0.0}), sa
assert (p4["semanas"], p4["de"], p4["ventas"], p4["ticket"]) == (2, 4, 9000, 6000), p4     # sin ventas esos martes: no cuentan
assert p4["variacion"] == {"ventas": 0.0, "ticket": -50.0}, p4
assert d["venta_mayor"]["monto"] == 5000 and d["venta_mayor"]["hora"] == "17:05"
assert d["hora_pico"] == {"hora": 9, "cantidad": 2, "total": 4000}
assert d["sin_detalle"] == {"cantidad": 1, "total": 3000}
# un día sin nada: sin errores ni divisiones por cero, y "sin datos para comparar"
d0 = c.get("/api/metricas/dia/detalle?dia=2023-05-17").json()
assert (d0["ticket"], d0["venta_mayor"], d0["hora_pico"], d0["caja"]["resultado"]) == (None, None, None, 0)
assert all(f["porcentaje"] == 0 for f in d0["formas"]) and d0["sin_detalle"] == {"cantidad": 0, "total": 0}
assert d0["comparacion"]["semana_anterior"]["hay_datos"] is False and d0["comparacion"]["promedio_4_semanas"]["hay_datos"] is False
assert d0["comparacion"]["semana_anterior"]["variacion"] == {"ventas": None, "ticket": None}
assert c.get("/api/metricas/dia/detalle").json()["es_hoy"] is True
# el resumen del día (las 8 cifras) no cambió
g = c.get("/api/metricas/dia?dia=2023-05-16").json()
assert (g["total"], g["clientes"], g["efectivo"], g["transferencia"], g["debito"], g["credito"]) == (11000, 3, 3000, 3000, 5000, 0), g
assert (g["pagos_proveedores"]["total"], g["diferencia_efectivo"]) == (4000, -1000), g
print("detalle del día: ticket, ventas y cobros aparte, caja, formas %, comparación con la semana anterior y 4 semanas, más grande, hora pico OK")

# ------------------------------------------------- 📌 avisos del día
_hoy, _manana = date.today(), date.today() + timedelta(days=1)
_ids = lambda ver, dia=None: [x["id"] for x in c.get(f"/api/avisos?ver={ver}" + (f"&dia={dia}" if dia else "")).json()]  # noqa: E731
av = c.post("/api/avisos", json={"texto": "  Llamar a Sanitarios Rio por el pedido  "}).json()
assert (av["texto"], av["fecha_para"], av["hecho"], av["hecho_en"]) == ("Llamar a Sanitarios Rio por el pedido", _manana.isoformat(), False, None), av
assert av["id"] not in _ids("hoy") and av["id"] in _ids("programados")          # para mañana: hoy no aparece...
assert av["id"] in _ids("hoy", _manana) and av["id"] not in _ids("programados", _manana)   # ...y mañana sí
bv = c.post("/api/avisos", json={"texto": "Juan pasa a buscar la manguera", "fecha_para": _hoy.isoformat()}).json()
assert bv["id"] in _ids("hoy")
assert bv["id"] in _ids("hoy", _hoy + timedelta(days=2))                       # pendiente de días anteriores: sigue apareciendo
assert c.post("/api/avisos", json={"texto": "   "}).status_code == 400
assert c.post("/api/avisos", json={"texto": "x" * 301}).status_code == 400
assert c.post("/api/avisos", json={"texto": "tarde", "fecha_para": (_hoy - timedelta(days=1)).isoformat()}).status_code == 400
# marcar hecho y deshacer
h = c.put(f"/api/avisos/{bv['id']}", json={"hecho": True}).json()
assert h["hecho"] and h["hecho_en"] and bv["id"] not in _ids("hoy") and bv["id"] in _ids("hechos")
h = c.put(f"/api/avisos/{bv['id']}", json={"hecho": False}).json()
assert not h["hecho"] and h["hecho_en"] is None and bv["id"] in _ids("hoy") and bv["id"] not in _ids("hechos")
# editar texto y fecha (pasar el de mañana a hoy); nunca a un día que ya pasó
e = c.put(f"/api/avisos/{av['id']}", json={"texto": "Llamar a Sanitarios Rio (urgente)", "fecha_para": _hoy.isoformat()}).json()
assert (e["texto"], e["fecha_para"]) == ("Llamar a Sanitarios Rio (urgente)", _hoy.isoformat()) and av["id"] in _ids("hoy")
assert c.put(f"/api/avisos/{av['id']}", json={"fecha_para": (_hoy - timedelta(days=3)).isoformat()}).status_code == 400
assert c.put(f"/api/avisos/{av['id']}", json={"texto": ""}).status_code == 400
assert {av["id"], bv["id"]} <= set(_ids("hoy"))                               # sin ver=, son los de hoy
# borrar
assert c.delete(f"/api/avisos/{av['id']}").json()["ok"]
assert av["id"] not in _ids("hoy") and c.delete(f"/api/avisos/{av['id']}").status_code == 404
assert c.get("/api/avisos?ver=cualquiera").status_code == 400
c.delete(f"/api/avisos/{bv['id']}")
# desde el celular también (con PIN)
assert cel.get("/api/avisos").status_code == 200
print("avisos del día: para mañana, pendientes que siguen, hecho/deshacer, editar fecha, borrar OK")

# ================================================= importador: firma, formato obligatorio, coincidencia
import json as _json  # noqa: E402

_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"


def _subir(ruta, prov_id, nombre, contenido, **extra):
    return c.post(ruta, data={"proveedor_id": str(prov_id), **extra}, files={"archivo": (nombre, contenido, XLSX)})


def _stream(ruta, prov_id, nombre, contenido, **extra):
    r = _subir(ruta, prov_id, nombre, contenido, **extra)
    assert r.status_code == 200, r.text
    return [_json.loads(x) for x in r.text.splitlines() if x.strip()]


def _otro_excel(titulos, filas):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(titulos)
    for f in filas:
        ws.append(list(f))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cant_informes(prov_id):
    return len(c.get(f"/api/informes?proveedor_id={prov_id}").json())


# Proveedor sin formato: no se importa ni se previsualiza
sinf = c.post("/api/proveedores", json={"nombre": "Ferretodo"}).json()
assert sinf["formato_lista"] in (None, "")
r = _subir("/api/importacion/importar", sinf["id"], "l.xlsx", lista_xlsx([("X1", "Algo", "M", 10)]))
assert r.status_code == 400 and r.json()["detail"].startswith("Primero elegí el formato de lista de Ferretodo en su ficha"), r.text
assert _subir("/api/importacion/previsualizar", sinf["id"], "l.xlsx", lista_xlsx([("X1", "Algo", "M", 10)])).status_code == 400
ult = _stream("/api/importacion/importar-stream", sinf["id"], "l.xlsx", lista_xlsx([("X1", "Algo", "M", 10)]))[-1]
assert "Primero elegí el formato" in ult["error"], ult
assert c.get(f"/api/importacion/formato-de-proveedor/{sinf['id']}").status_code == 400
assert c.get("/api/importacion/formatos-de-proveedores").json()[str(sinf["id"])] is None
# el lector genérico no se puede asignar; un formato inexistente tampoco
assert c.put(f"/api/proveedores/{sinf['id']}", json={"nombre": "Ferretodo", "formato_lista": "generico"}).status_code == 400
assert c.put(f"/api/proveedores/{sinf['id']}", json={"nombre": "Ferretodo", "formato_lista": "nada"}).status_code == 400
assert "generico" not in [f["clave"] for f in c.get("/api/importacion/formatos").json()]
assert c.get(f"/api/productos?proveedor_id={sinf['id']}").json() == []
print("proveedor sin formato: no se importa ('Primero elegí el formato…'), genérico no asignable OK")

# Archivo que no cumple la firma: rechazado al importar aunque no se haya previsualizado
prov = c.post("/api/proveedores", json={"nombre": "Centro", "formato_lista": "prueba"}).json()
assert c.get(f"/api/importacion/formato-de-proveedor/{prov['id']}").json()["espera"] == "Excel (.xlsx) · Codigo / Descripcion / Marca / Precio en la fila 1"
casos = {
    "pdf": ("lista.pdf", _PDF, "Este archivo es un PDF y la lista de Prueba se carga en Excel (.xlsx)."),
    "pdf renombrado": ("lista.xlsx", _PDF, "Este archivo es un PDF (aunque se llame «lista.xlsx») y la lista de Prueba se carga en Excel (.xlsx)."),
    "vacío": ("lista.xlsx", b"", "El archivo está vacío."),
    "dañado": ("lista.xlsx", b"PK\x03\x04" + b"\x00basura" * 50, "El archivo está dañado o incompleto"),
    "otra cosa": ("lista.xlsx", b"hola, esto es texto", "Este archivo no es un Excel ni un PDF"),
    "otro formato": ("lista.xlsx", _otro_excel(["Articulo", "Detalle", "Importe"], [("1", "x", 5)]), "Este archivo no tiene el formato de la lista de Prueba"),
}
for caso, (nombre, contenido, msg) in casos.items():
    for ruta in ("/api/importacion/importar", "/api/importacion/previsualizar"):
        r = _subir(ruta, prov["id"], nombre, contenido)
        assert r.status_code == 400 and msg in r.json()["detail"], (caso, ruta, r.text)
    for ruta in ("/api/importacion/importar-stream", "/api/importacion/previsualizar-stream"):
        ult = _stream(ruta, prov["id"], nombre, contenido)[-1]     # el stream no se corta: termina en {"error"}
        assert msg in ult.get("error", ""), (caso, ruta, ult)
assert _cant_informes(prov["id"]) == 0 and c.get(f"/api/productos?proveedor_id={prov['id']}").json() == []
print("firma: PDF a formato Excel, PDF renombrado .xlsx, vacío, dañado, otro formato -> rechazados sin guardar nada OK")

# Coincidencia con la lista actual
base10 = [(f"C{i}", f"Producto centro {i}", "M", 100 * i) for i in range(1, 11)]
assert importar(prov["id"], base10)["creados"] == 10                     # primera carga: no hay con qué comparar
prev = _subir("/api/importacion/previsualizar", prov["id"], "l.xlsx", lista_xlsx(base10[:9] + [("C99", "Otro", "M", 1)])).json()
assert prev["coincidencia"]["porcentaje"] == 90.0 and prev["coincidencia"]["baja"] is False, prev["coincidencia"]
ajena = [(f"Z{i}", f"Cosa ajena {i}", "M", 50) for i in range(1, 10)] + [("C1", "Producto centro 1", "M", 100)]
prev = _subir("/api/importacion/previsualizar", prov["id"], "l.xlsx", lista_xlsx(ajena)).json()
assert (prev["coincidencia"]["porcentaje"], prev["coincidencia"]["baja"], prev["coincidencia"]["umbral"]) == (10.0, True, 20.0)
r = _subir("/api/importacion/importar", prov["id"], "ajena.xlsx", lista_xlsx(ajena))
assert r.status_code == 400 and "coincide muy poco con la lista actual de Centro (10.0%" in r.json()["detail"], r.text
ult = _stream("/api/importacion/importar-stream", prov["id"], "ajena.xlsx", lista_xlsx(ajena))[-1]
assert "coincide muy poco" in ult["error"]
assert _cant_informes(prov["id"]) == 1 and len(c.get(f"/api/productos?proveedor_id={prov['id']}").json()) == 10
r = importar(prov["id"], ajena, "ajena.xlsx", confirmar=True)             # confirmado explícitamente: sí
assert r["creados"] == 9 and _cant_informes(prov["id"]) == 2
print("coincidencia: 90% normal, 10% < 20% frenado salvo confirmación explícita OK")

# ------------------------------------------------- deshacer una importación
dz = c.post("/api/proveedores", json={"nombre": "Deshacer SA", "formato_lista": "prueba"}).json()
i1 = importar(dz["id"], [("D1", "Llave 10", "M", 1000), ("D2", "Llave 12", "M", 1200), ("D3", "Llave 14", "M", 1400)], "uno.xlsx")["informe"]
i2 = importar(dz["id"], [("D1", "Llave 10", "M", 1100), ("D2", "Llave 12 mm", "N", 1300), ("D3", "Llave 14", "M", 1400),
                         ("D4", "Llave 17", "M", 1700), ("D5", "Llave 19", "M", 1900)], "dos.xlsx")["informe"]
_pz = lambda: {p["codigo"]: p for p in c.get(f"/api/productos?proveedor_id={dz['id']}").json()}  # noqa: E731
d5 = _pz()["D5"]
# D5 (creado por la segunda importación) ya se usó en una deuda: se conserva
cl = c.post("/api/clientes", json={"nombre": "Cliente deshacer"}).json()
dd = c.post("/api/deudas", json={"cliente_id": cl["id"], "items": [{"producto_id": d5["id"], "cantidad": 1, "precio_unitario": 1900}]}).json()
# solo la última se puede deshacer
e1, e2 = c.get(f"/api/informes/{i1['id']}").json(), c.get(f"/api/informes/{i2['id']}").json()
assert e1["puede_deshacer"] is False and "última" in e1["motivo_no_deshacer"] and e2["puede_deshacer"] is True, (e1, e2)
assert c.post(f"/api/informes/{i1['id']}/deshacer").status_code == 400
r = c.post(f"/api/informes/{i2['id']}/deshacer").json()
assert (r["borrados"], r["restaurados"], r["conservados"]) == (1, 2, 1) and r["conservados_nombres"] == ["Llave 19"], r
pz = _pz()
assert sorted(pz) == ["D1", "D2", "D3", "D5"], pz                                     # D4 borrado, D5 conservado
assert (pz["D1"]["precio"], pz["D2"]["precio"], pz["D2"]["nombre"], pz["D2"]["marca"]) == (1000, 1200, "Llave 12", "M")
assert c.get(f"/api/deudas/{dd['id']}").json()["productos"][0]["producto_id"] == d5["id"]
e2 = c.get(f"/api/informes/{i2['id']}").json()
assert e2["deshecho"] is True and e2["deshecho_en"] and e2["puede_deshacer"] is False
assert c.post(f"/api/informes/{i2['id']}/deshacer").status_code == 400               # dos veces no
assert c.get(f"/api/informes/{i1['id']}").json()["puede_deshacer"] is True            # ahora la primera es la última
r = c.post(f"/api/informes/{i1['id']}/deshacer").json()
assert (r["borrados"], r["restaurados"]) == (3, 0) and sorted(_pz()) == ["D5"], r
print("deshacer importación: creados borrados, modificados restaurados, solo la última, usado en deuda conservado OK")

# ================================================= caja: movimientos, efectivo en caja, resultado
DIA = "2023-06-06"
_dia = lambda: c.get(f"/api/metricas/dia?dia={DIA}").json()  # noqa: E731
_det = lambda: c.get(f"/api/metricas/dia/detalle?dia={DIA}").json()  # noqa: E731
cats = {x["nombre"]: x["id"] for x in c.get("/api/caja/categorias").json()}
assert list(cats) == ["Servicios (luz, gas, internet)", "Flete", "Limpieza", "Sueldos", "Impuestos", "Otro"], cats


def _mov(tipo, monto, forma="efectivo", **extra):
    r = c.post("/api/caja/movimientos", json={"tipo": tipo, "forma": forma, "monto": monto, "fecha": DIA, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _estado():
    g, d = _dia(), _det()
    return g["efectivo_en_caja"], d["caja"]["resultado"], g["total"], g["clientes"], d["desglose"]["transferencia"]["total"]


c.post("/api/ventas", json={"descripcion": "v", "monto": 5000, "tipo_pago": "efectivo", "fecha": DIA})
c.post("/api/ventas", json={"descripcion": "v", "monto": 3000, "tipo_pago": "transferencia", "fecha": DIA})
assert _estado() == (5000, 8000, 8000, 2, 3000)
pasos = [   # (movimiento, efectivo en caja, resultado, transferencias): las ventas (8000, 2) nunca cambian
    (("fondo", 10000), 15000, 8000, 3000),
    (("ingreso", 2000), 17000, 10000, 3000),
    (("ingreso", 1000, "transferencia"), 17000, 11000, 4000),
    (("gasto", 1500, "efectivo", {"categoria_id": cats["Flete"], "nota": "flete Sanitarios Rio"}), 15500, 9500, 4000),
    (("gasto", 500, "transferencia", {"categoria_id": cats["Servicios (luz, gas, internet)"]}), 15500, 9000, 3500),
    (("retiro", 4000), 11500, 9000, 3500),                                     # retiro: no toca el resultado
    (("cambio", 700, "entra_efectivo"), 12200, 9000, 2800),                   # me dio efectivo, le transferí
    (("cambio", 200, "sale_efectivo"), 12000, 9000, 3000),                    # me transfirió, le di efectivo
]
for mov, ef, res, tr in pasos:
    extra = mov[3] if len(mov) > 3 else {}
    m = _mov(mov[0], mov[1], mov[2] if len(mov) > 2 else "efectivo", **extra)
    assert _estado() == (ef, res, 8000, 2, tr), (mov, _estado())
g = _dia()
assert g["diferencia_efectivo"] == g["efectivo_en_caja"] == 12000                 # nombre viejo, mismo valor
conceptos = {x["concepto"]: x["monto"] for x in g["desglose"]["efectivo"]["conceptos"]}
assert conceptos == {"Fondo inicial": 10000, "Ventas en efectivo (con cobros de deudas)": 5000, "Ingresos varios": 2000,
                     "Pagos a proveedores": 0, "Gastos del negocio": -1500, "Retiros": -4000,
                     "Cambios: me dieron efectivo": 700, "Cambios: di efectivo": -200}, conceptos
assert _det()["caja"] == {"entro": 8000, "ingresos": 3000, "pagado": 0, "gastos": 2000, "resultado": 9000}
assert [x["tipo"] for x in c.get(f"/api/caja/movimientos?dia={DIA}").json()][0] == "cambio"   # más nuevos primero
assert c.get(f"/api/ventas?dia={DIA}").json().__len__() == 2                     # los movimientos no son ventas
# validaciones
for malo in [{"tipo": "gasto", "monto": 10}, {"tipo": "fondo", "forma": "transferencia", "monto": 10},
             {"tipo": "cambio", "forma": "efectivo", "monto": 10}, {"tipo": "ingreso", "monto": 0},
             {"tipo": "regalo", "monto": 10}, {"tipo": "retiro", "forma": "cheque", "monto": 10},
             {"tipo": "retiro", "monto": 10, "fecha": (date.today() + timedelta(days=1)).isoformat()}]:
    assert c.post("/api/caja/movimientos", json={"forma": "efectivo", **malo}).status_code == 400, malo
# editar y borrar
r = c.put(f"/api/caja/movimientos/{m['id']}", json={"tipo": "cambio", "forma": "sale_efectivo", "monto": 300}).json()
assert r["monto"] == 300 and _dia()["efectivo_en_caja"] == 11900
assert c.delete(f"/api/caja/movimientos/{m['id']}").json()["ok"] and _dia()["efectivo_en_caja"] == 12200
assert c.delete(f"/api/caja/movimientos/{m['id']}").status_code == 404
# métricas: gastos por categoría, retiros aparte
_hoy_s = date.today().isoformat()
for t, mto, ex in (("gasto", 1500, {"categoria_id": cats["Flete"]}), ("gasto", 500, {"categoria_id": cats["Limpieza"]}),
                   ("gasto", 300, {"categoria_id": cats["Flete"]}), ("retiro", 4000, {}), ("ingreso", 700, {})):
    c.post("/api/caja/movimientos", json={"tipo": t, "forma": "efectivo", "monto": mto, **ex})
a = c.get("/api/metricas/analisis?periodo=7").json()
assert a["gastos"]["total"] == 2300 and a["gastos"]["por_categoria"] == [{"categoria": "Flete", "total": 1800}, {"categoria": "Limpieza", "total": 500}], a["gastos"]
assert a["retiros"]["total"] == 4000 and a["ingresos"]["total"] == 700
t_ = a["totales"]
assert (t_["gastos"], t_["retiros"], t_["ingresos"]) == (2300, 4000, 700), t_
assert t_["resultado"] == round(t_["ventas"] + t_["cobros"] + 700 - t_["pagos"] - 2300, 2), t_      # el retiro no resta
assert c.get("/api/metricas/analisis?periodo=30").json()["retiros"]["total"] == 4000
# categorías: crear, renombrar; borrar una usada solo la desactiva
nc = c.post("/api/caja/categorias", json={"nombre": "Alarma"}).json()
assert c.post("/api/caja/categorias", json={"nombre": "Alarma"}).status_code == 400
assert c.put(f"/api/caja/categorias/{nc['id']}", json={"nombre": "Alarma y seguridad"}).json()["nombre"] == "Alarma y seguridad"
assert c.delete(f"/api/caja/categorias/{nc['id']}").json()["desactivada"] is False
assert c.delete(f"/api/caja/categorias/{cats['Flete']}").json()["desactivada"] is True
assert "Flete" not in [x["nombre"] for x in c.get("/api/caja/categorias").json()]
assert "Flete" in [x["nombre"] for x in c.get("/api/caja/categorias?todas=true").json()]
assert "Flete" in {x["categoria"] for x in c.get("/api/metricas/analisis?periodo=7").json()["gastos"]["por_categoria"]}  # los gastos viejos la conservan
c.put(f"/api/caja/categorias/{cats['Flete']}", json={"activa": True})
print("caja: fondo, ingresos, gastos por categoría, retiros y cambios en los dos sentidos -> efectivo en caja, resultado, ventas sin cambios OK")

# ------------------------------------------------- cierre de caja
assert c.get(f"/api/caja/dia?dia={DIA}").json()["cierre"] is None
k1 = c.post("/api/caja/cierres", json={"dia": DIA, "contado": 12700, "queda": 5000}).json()
assert (k1["esperado"], k1["contado"], k1["diferencia"]) == (12200, 12700, 500)            # sobrante
k2 = c.post("/api/caja/cierres", json={"dia": DIA, "contado": 12000, "queda": 8000, "nota": "recontado"}).json()
assert (k2["diferencia"], k2["queda"], k2["vigente"]) == (-200, 8000, True)               # faltante; el último vale
assert [x["id"] for x in c.get("/api/caja/cierres?desde=2023-06-01&hasta=2023-06-30").json()] == [k2["id"]]
assert [x["id"] for x in c.get("/api/caja/cierres?desde=2023-06-01&hasta=2023-06-30&todos=true").json()] == [k2["id"], k1["id"]]
assert c.get(f"/api/caja/dia?dia={DIA}").json()["cierre"]["id"] == k2["id"]
assert c.post("/api/caja/cierres", json={"dia": (date.today() + timedelta(days=1)).isoformat(), "contado": 1}).status_code == 400
assert c.post("/api/caja/cierres", json={"dia": DIA, "contado": -5}).status_code == 400
# el día siguiente: "¿Abrís con $8.000 de fondo?" y, cargado el fondo, ya no se propone
sig = c.get("/api/caja/dia?dia=2023-06-07").json()
assert sig["fondo_sugerido"] == {"monto": 8000, "del_dia": DIA, "cierre_id": k2["id"]}, sig
c.post("/api/caja/movimientos", json={"tipo": "fondo", "forma": "efectivo", "monto": 8000, "fecha": "2023-06-07"})
sig = c.get("/api/caja/dia?dia=2023-06-07").json()
assert sig["fondo_sugerido"] is None and sig["efectivo_en_caja"] == 8000
print("cierre de caja: sobrante, faltante, re-cierre (vale el último, historial), fondo propuesto al día siguiente OK")

# ================================================= sin cargas dobles
n0 = len(c.get("/api/ventas?dia=2023-06-08").json())
v1 = c.post("/api/ventas", json={"descripcion": "doble", "monto": 777, "tipo_pago": "efectivo", "fecha": "2023-06-08", "clave": "k-venta-1"}).json()
v2 = c.post("/api/ventas", json={"descripcion": "doble", "monto": 777, "tipo_pago": "efectivo", "fecha": "2023-06-08", "clave": "k-venta-1"}).json()
assert v1["id"] == v2["id"] and len(c.get("/api/ventas?dia=2023-06-08").json()) == n0 + 1
v3 = c.post("/api/ventas", json={"descripcion": "otra", "monto": 777, "tipo_pago": "efectivo", "fecha": "2023-06-08", "clave": "k-venta-2"}).json()
assert v3["id"] != v1["id"]
# deshacer la venta recién cargada (el toast "Deshacer")
assert c.delete(f"/api/ventas/{v3['id']}").json()["ok"] and c.get(f"/api/ventas/{v3['id']}").status_code == 404
# movimientos
m1 = _mov("ingreso", 50, clave="k-mov-1")
m2 = _mov("ingreso", 50, clave="k-mov-1")
assert m1["id"] == m2["id"] and len([x for x in c.get(f"/api/caja/movimientos?dia={DIA}").json() if x["id"] == m1["id"]]) == 1
# cobros de deudas (total y por producto)
cl2 = c.post("/api/clientes", json={"nombre": "Doble cobro"}).json()
dd = c.post("/api/deudas", json={"cliente_id": cl2["id"], "monto": 3000}).json()
p1 = c.post(f"/api/deudas/{dd['id']}/pagar", json={"monto": 1000, "tipo_pago": "efectivo", "clave": "k-cobro-1"}).json()
p2 = c.post(f"/api/deudas/{dd['id']}/pagar", json={"monto": 1000, "tipo_pago": "efectivo", "clave": "k-cobro-1"}).json()
assert p1["id"] == p2["id"] and c.get(f"/api/deudas/{dd['id']}").json()["monto"] == 2000
dp = c.post("/api/deudas", json={"cliente_id": cl2["id"], "items": [{"descripcion": "Pala", "cantidad": 1, "precio_unitario": 900}]}).json()
lid = dp["productos"][0]["id"]
r1 = c.post(f"/api/deudas/{dp['id']}/productos/{lid}/cobrar", json={"tipo_pago": "efectivo", "clave": "k-cobro-2"})
r2 = c.post(f"/api/deudas/{dp['id']}/productos/{lid}/cobrar", json={"tipo_pago": "efectivo", "clave": "k-cobro-2"})
assert r1.status_code == r2.status_code == 200 and r2.json()["cobrado"] == 900, r2.text
assert c.post(f"/api/deudas/{dp['id']}/productos/{lid}/cobrar", json={"tipo_pago": "efectivo", "clave": "k-otra"}).status_code == 400
# montos inusuales
u = c.get("/api/ventas/umbral").json()
assert u["umbral"] >= 50000, u
assert c.get("/api/caja/umbral?tipo=gasto").json()["umbral"] >= 100000
print("sin cargas dobles: misma clave = una venta / un movimiento / un cobro, deshacer venta, umbrales de monto inusual OK")

# ================================================= búsqueda de productos: el código NO se busca
bq = c.post("/api/proveedores", json={"nombre": "Grifería Test", "formato_lista": "prueba"}).json()
importar(bq["id"], [("2114", "Llave esférica 1/2", "FV", 1000), ("C-77", "Cabezal 2114", "Piazza", 2000),
                    ("9", "Flexible mallado", "Genérica", 500)], "griferia.xlsx")
_nombres = lambda url: sorted(p["nombre"] for p in c.get(url).json())  # noqa: E731
assert _nombres("/api/productos?q=2114") == ["Cabezal 2114"]                        # el de código 2114 no aparece
assert _nombres("/api/productos?q=cabezal 2114") == ["Cabezal 2114"]
assert _nombres("/api/productos?q=2114 cabezal") == ["Cabezal 2114"]
assert _nombres(f"/api/productos?q=C-77&proveedor_id={bq['id']}") == []             # código: tampoco
assert _nombres(f"/api/productos?q=piazza&proveedor_id={bq['id']}") == ["Cabezal 2114"]   # marca: sí
assert {p["codigo"] for p in c.get(f"/api/productos?proveedor_id={bq['id']}").json()} == {"2114", "C-77", "9"}   # se sigue mostrando
_inf = c.get(f"/api/informes?proveedor_id={bq['id']}").json()[0]
importar(bq["id"], [("2114", "Llave esférica 1/2", "FV", 1100), ("C-77", "Cabezal 2114", "Piazza", 2200)], "griferia2.xlsx")
_inf = c.get(f"/api/informes?proveedor_id={bq['id']}").json()[0]
assert [x["nombre"] for x in c.get(f"/api/informes/{_inf['id']}/cambios?tipo=aumento&q=2114").json()] == ["Cabezal 2114"]
print("búsqueda sin código: «2114» encuentra solo el que lo tiene en el nombre (Productos, Faltantes, informes) OK")

# ================================================= precios de venta: + Nueva lista, renombrar, mover, borrar
_pvn = lambda: [l["nombre"] for l in c.get("/api/precios-venta").json()]  # noqa: E731
antes = _pvn()
nl = c.post("/api/precios-venta", json={"nombre": "  Termofusión  "}).json()
assert (nl["nombre"], nl["bloques"], nl["clave_seed"]) == ("Termofusión", [], None) and _pvn() == antes + ["Termofusión"]
for repetido in ("termofusion", "TERMOFUSIÓN", "ppn", "  "):
    assert c.post("/api/precios-venta", json={"nombre": repetido}).status_code == 400, repetido
assert c.put(f"/api/precios-venta/{nl['id']}", json={"nombre": "Pvc"}).status_code == 400      # renombrar a otra existente
r = c.put(f"/api/precios-venta/{nl['id']}", json={"nombre": "Termo fusión"}).json()
assert r["nombre"] == "Termo fusión"
assert c.put(f"/api/precios-venta/{nl['id']}", json={"nombre": "termo fusion"}).json()["nombre"] == "termo fusion"  # la misma: sí
c.put(f"/api/precios-venta/{nl['id']}", json={"nombre": "Termo fusión"})
orden = [l["nombre"] for l in c.post(f"/api/precios-venta/{nl['id']}/mover", json={"direccion": "izquierda"}).json()]
assert orden == antes[:-1] + ["Termo fusión", antes[-1]], orden
orden = [l["nombre"] for l in c.post(f"/api/precios-venta/{nl['id']}/mover", json={"direccion": "derecha"}).json()]
assert orden == antes + ["Termo fusión"]
assert c.post(f"/api/precios-venta/{nl['id']}/mover", json={"direccion": "derecha"}).json()[-1]["nombre"] == "Termo fusión"  # ya está al final
primera = c.get("/api/precios-venta").json()[0]
assert [l["nombre"] for l in c.post(f"/api/precios-venta/{primera['id']}/mover", json={"direccion": "izquierda"}).json()][0] == primera["nombre"]
assert c.post(f"/api/precios-venta/{nl['id']}/mover", json={"direccion": "arriba-izq"}).status_code == 400
# con un bloque y precios, borrar exige el nombre escrito y dice cuántos precios se pierden
b = c.post(f"/api/precios-venta/{nl['id']}/varios").json()["bloques"][0]
c.post(f"/api/precios-venta/bloques/{b['id']}/filas", json={"nombre": "Codo 20"})
fila = c.get(f"/api/precios-venta/{nl['id']}").json()["bloques"][0]["filas"][0]
c.put("/api/precios-venta/celdas", json={"fila_id": fila["id"], "columna_id": b["columnas"][0]["id"], "precio": "1.500"})
assert c.delete(f"/api/precios-venta/{nl['id']}").status_code == 400
assert c.delete(f"/api/precios-venta/{nl['id']}?confirmar=Termo").status_code == 400
assert c.delete(f"/api/precios-venta/{nl['id']}?confirmar=termo fusion").json() == {"ok": True, "precios_borrados": 1}
assert _pvn() == antes and c.get(f"/api/precios-venta/{nl['id']}").status_code == 404
assert [l["orden"] for l in c.get("/api/precios-venta").json()] == list(range(len(antes)))
# el seed no duplica ni pisa: una suya renombrada, una a mano con el nombre viejo, una suya borrada
_lp = {l["nombre"]: l for l in c.get("/api/precios-venta").json()}
c.put(f"/api/precios-venta/{_lp['PVC']['id']}", json={"nombre": "PVC sanitario"})
mano = c.post("/api/precios-venta", json={"nombre": "PVC"}).json()                          # a mano, nombre libre
assert c.delete(f"/api/precios-venta/{_lp['Sigas']['id']}?confirmar=Sigas").json()["ok"]
_db = SessionLocal()
rs = seed_precios_venta.cargar(_db, salida=lambda *_: None)
_db.close()
assert sorted(_pvn()) == sorted([n for n in antes if n not in ("PVC", "Sigas")] + ["PVC sanitario", "PVC"]), _pvn()
assert c.get(f"/api/precios-venta/{mano['id']}").json()["bloques"] == []                  # la de a mano, intacta
assert "PVC" not in rs["cargadas"] and any("Sigas: se borró" in a for a in rs["avisos"]), rs
print("precios de venta: nueva lista (sin repetir nombre), renombrar, mover ← →, borrar con nombre; el seed no duplica ni pisa OK")

# ================================================= deudas: fecha en que se saldó y días que tardó
from datetime import datetime as _dtm  # noqa: E402


def _antiguar(deuda_id, dias):
    """La deuda pasa a ser de hace `dias` días (para medir cuánto tarda en pagarse)."""
    with SessionLocal() as db:
        d = db.get(_models.Deuda, deuda_id)
        d.fecha = _dtm.now() - timedelta(days=dias)
        for linea in d.productos:      # sus líneas también (la fecha de la deuda es la de la más vieja)
            linea.fecha = d.fecha.date()
        db.commit()


pp = c.post("/api/clientes", json={"nombre": "Paga en partes"}).json()
dp = c.post("/api/deudas", json={"cliente_id": pp["id"], "monto": 3000}).json()
assert (dp["fecha_saldada"], dp["dias_abierta"], dp["dias_para_saldar"]) == (None, 0, None)
_antiguar(dp["id"], 10)
c1 = c.post(f"/api/deudas/{dp['id']}/pagar", json={"monto": 1000, "tipo_pago": "efectivo"}).json()
d = c.get(f"/api/deudas/{dp['id']}").json()
assert (d["estado"], d["fecha_saldada"], d["dias_abierta"]) == (False, None, 10), d       # parcial: sigue pendiente
c2 = c.post(f"/api/deudas/{dp['id']}/pagar", json={"monto": 2000, "tipo_pago": "transferencia"}).json()
d = c.get(f"/api/deudas/{dp['id']}").json()
assert d["estado"] and d["fecha_saldada"][:10] == date.today().isoformat() and d["dias_para_saldar"] == 10, d
assert [x["monto"] for x in d["cobros"]] == [1000, 2000] and d["dias_abierta"] is None
# deshacer un cobro (borrar su venta): vuelve a pendiente y se borra la fecha
assert c.delete(f"/api/ventas/{c2['id']}").json()["ok"]
d = c.get(f"/api/deudas/{dp['id']}").json()
assert (d["estado"], d["fecha_saldada"], d["dias_para_saldar"], d["monto"]) == (False, None, None, 2000), d
c.post(f"/api/deudas/{dp['id']}/pagar", json={"monto": 2000, "tipo_pago": "efectivo"})
assert c.get(f"/api/deudas/{dp['id']}").json()["dias_para_saldar"] == 10
# agregar un producto a una saldada: vuelve a pendiente
d = c.put(f"/api/deudas/{dp['id']}/productos", json={"items": _sd(c.get(f"/api/deudas/{dp['id']}").json())
                                                     + [{"descripcion": "Pala", "cantidad": 1, "precio_unitario": 500}]}).json()
assert (d["estado"], d["fecha_saldada"]) == (False, None), d
# cobro por producto que la salda, y "Deshacer cobro" del producto
lin = next(x["id"] for x in d["productos"] if x["descripcion"] == "Pala")
d = c.post(f"/api/deudas/{dp['id']}/productos/{lin}/cobrar", json={"tipo_pago": "efectivo"}).json()
assert d["estado"] and d["fecha_saldada"] and d["dias_para_saldar"] == 10, d
d = c.post(f"/api/deudas/{dp['id']}/productos/{lin}/deshacer").json()
assert (d["estado"], d["fecha_saldada"]) == (False, None), d
c.post(f"/api/deudas/{dp['id']}/productos/{lin}/cobrar", json={"tipo_pago": "efectivo"})
# saldada el mismo día
mismo = c.post("/api/deudas", json={"cliente_id": pp["id"], "monto": 800}).json()
c.post(f"/api/deudas/{mismo['id']}/pagar", json={"monto": 800, "tipo_pago": "efectivo"})
assert c.get(f"/api/deudas/{mismo['id']}").json()["dias_para_saldar"] == 0
# marcar pagada / pendiente a mano también pone / saca la fecha
mano_d = c.post("/api/deudas", json={"cliente_id": pp["id"], "monto": 100}).json()
assert c.put(f"/api/deudas/{mano_d['id']}", json={"estado": True}).json()["fecha_saldada"]
assert c.put(f"/api/deudas/{mano_d['id']}", json={"estado": False}).json()["fecha_saldada"] is None
c.delete(f"/api/deudas/{mano_d['id']}")
print("deudas: se salda en partes (fecha y días), vuelve a pendiente al deshacer un cobro o agregar productos, el mismo día OK")

# Migración: las deudas ya pagadas toman la fecha de su último cobro; sin cobro asociado, "sin dato"
_mig2 = os.path.join(_tmpdir, "sin_fecha_saldada.db")
_o = _sq.connect(os.environ["FERRETERIA_DB"]); _d = _sq.connect(_mig2); _o.backup(_d); _o.close()
_d.execute("ALTER TABLE deudas DROP COLUMN fecha_saldada")
_d.execute("INSERT INTO deudas (id, monto, total, cobrado, cliente_id, estado, fecha) VALUES (9001, 0, 500, 500, 1, 1, '2021-03-01 10:00:00')")
_d.execute("INSERT INTO ventas (descripcion, monto, fecha, tipo_pago, deuda_id) VALUES ('Deuda + X', 200, '2021-03-04 09:00:00', 'efectivo', 9001)")
_d.execute("INSERT INTO ventas (descripcion, monto, fecha, tipo_pago, deuda_id) VALUES ('Deuda + X', 300, '2021-03-19 18:30:00', 'efectivo', 9001)")
_d.execute("INSERT INTO deudas (id, monto, total, cobrado, cliente_id, estado, fecha) VALUES (9002, 0, 700, 0, 1, 1, '2021-02-01 10:00:00')")
_d.execute("INSERT INTO deudas (id, monto, total, cobrado, cliente_id, estado, fecha) VALUES (9003, 900, 900, 0, 1, 0, '2021-02-01 10:00:00')")
_d.commit(); _d.close()
r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=os.path.dirname(os.path.abspath(__file__)),
                   env={**os.environ, "FERRETERIA_DB": _mig2}, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-1500:]
_d = _sq.connect(_mig2)
fs = dict(_d.execute("SELECT id, fecha_saldada FROM deudas WHERE id >= 9001").fetchall())
_d.close()
assert fs == {9001: "2021-03-19 18:30:00", 9002: None, 9003: None}, fs
print("migración: deudas pagadas con la fecha de su último cobro (18 días), sin cobro = sin dato OK")

# ================================================= clientes: cuánto debe y cuánto tarda en pagar
from app.services import clientes as _cli_svc  # noqa: E402

U = _cli_svc.DIAS_ALERTA
nada = c.post("/api/clientes", json={"nombre": "Sin deudas"}).json()
det = c.get(f"/api/clientes/{nada['id']}/detalle").json()
assert (det["debe"], det["abiertas"], det["deuda_mas_vieja_dias"], det["alerta"]) == (0, 0, None, False)
assert det["tarda"] == {"saldadas": 0, "promedio": None, "maximo": None, "en_semana": 0, "en_mes": 0, "mas_de_mes": 0,
                        "pocos_datos": True, "sin_dato": 0}, det["tarda"]
assert det["totales"] == {"fiado": 0, "pagado": 0, "deudas": 0, "pagos_en_partes": 0, "cobros": 0} and det["historial"] == []
assert det["compras"] == {"total": 0, "cantidad": 0, "ultima": None}
assert c.get("/api/clientes/99999/detalle").status_code == 404

una = c.post("/api/clientes", json={"nombre": "Una sola"}).json()
d1 = c.post("/api/deudas", json={"cliente_id": una["id"], "monto": 1000}).json()
_antiguar(d1["id"], 3)
c.post(f"/api/deudas/{d1['id']}/pagar", json={"monto": 1000, "tipo_pago": "efectivo"})
det = c.get(f"/api/clientes/{una['id']}/detalle").json()
assert (det["tarda"]["promedio"], det["tarda"]["maximo"], det["tarda"]["en_semana"], det["tarda"]["pocos_datos"]) == (3.0, 3, 1, True)
assert det["alerta"] is False and det["historial"][0]["dias_para_saldar"] == 3

lento = c.post("/api/clientes", json={"nombre": "Lento"}).json()
a = c.post("/api/deudas", json={"cliente_id": lento["id"], "monto": 2000}).json(); _antiguar(a["id"], 5)
c.post(f"/api/deudas/{a['id']}/pagar", json={"monto": 500, "tipo_pago": "efectivo"})
c.post(f"/api/deudas/{a['id']}/pagar", json={"monto": 1500, "tipo_pago": "efectivo"})        # en partes
b_ = c.post("/api/deudas", json={"cliente_id": lento["id"], "monto": 4000}).json(); _antiguar(b_["id"], 40)
c.post(f"/api/deudas/{b_['id']}/pagar", json={"monto": 4000, "tipo_pago": "transferencia"})
m_ = c.post("/api/deudas", json={"cliente_id": lento["id"], "monto": 3000}).json(); _antiguar(m_["id"], 20)
c.post(f"/api/deudas/{m_['id']}/pagar", json={"monto": 3000, "tipo_pago": "efectivo"})
ab = c.post("/api/deudas", json={"cliente_id": lento["id"], "monto": 1200}).json(); _antiguar(ab["id"], U + 5)
c.post(f"/api/deudas/{ab['id']}/pagar", json={"monto": 200, "tipo_pago": "efectivo"})          # sigue debiendo 1000
c.post("/api/ventas", json={"descripcion": "pintura", "monto": 7000, "tipo_pago": "efectivo", "cliente_id": lento["id"]})
det = c.get(f"/api/clientes/{lento['id']}/detalle").json()
assert (det["debe"], det["abiertas"], det["deuda_mas_vieja_dias"], det["alerta"]) == (1000, 1, U + 5, True), det
t = det["tarda"]
assert (t["saldadas"], t["promedio"], t["maximo"], t["en_semana"], t["en_mes"], t["mas_de_mes"], t["pocos_datos"]) == \
    (3, round((5 + 40 + 20) / 3, 1), 40, 1, 1, 1, False), t
assert det["totales"] == {"fiado": 10200, "pagado": 9200, "deudas": 4, "pagos_en_partes": 1, "cobros": 5}, det["totales"]
assert det["compras"]["total"] == 7000 and det["compras"]["cantidad"] == 1                    # los cobros no son compras
assert [(h["estado"], h["dias_para_saldar"], h["dias_abierta"]) for h in det["historial"]] == [
    ("pagada", 5, None), ("pagada", 20, None), ("pendiente", None, U + 5), ("pagada", 40, None)], det["historial"]
lista_c = {x["nombre"]: x for x in c.get("/api/clientes/resumen").json()["clientes"]}
assert c.get("/api/clientes/resumen").json()["umbral_dias"] == U
assert (lista_c["Lento"]["debe"], lista_c["Lento"]["tarda_promedio"], lista_c["Lento"]["alerta"]) == (1000, 21.7, True)
assert (lista_c["Sin deudas"]["debe"], lista_c["Sin deudas"]["tarda_promedio"], lista_c["Sin deudas"]["alerta"]) == (0, None, False)
assert (lista_c["Una sola"]["tarda_promedio"], lista_c["Una sola"]["alerta"]) == (3.0, False)
# alerta solo por tardar en promedio (sin nada abierto)
tarde = c.post("/api/clientes", json={"nombre": "Tarda mucho"}).json()
for dias in (U + 10, U + 20):
    x = c.post("/api/deudas", json={"cliente_id": tarde["id"], "monto": 100}).json(); _antiguar(x["id"], dias)
    c.post(f"/api/deudas/{x['id']}/pagar", json={"monto": 100, "tipo_pago": "efectivo"})
assert {y["nombre"]: y for y in c.get("/api/clientes/resumen").json()["clientes"]}["Tarda mucho"]["alerta"] is True
print("clientes: debe hoy, promedio/máximo/tramos de días, totales, pagos en partes, compras, alerta > 30 días OK")

# ================================================= categorías: cada proveedor tiene las suyas
pa = c.post("/api/proveedores", json={"nombre": "Cat A", "formato_lista": "prueba"}).json()
pb = c.post("/api/proveedores", json={"nombre": "Cat B", "formato_lista": "prueba"}).json()
ta = c.post("/api/categorias", json={"nombre": "Tuercas", "proveedor_id": pa["id"]}).json()
tb = c.post("/api/categorias", json={"nombre": "Tuercas", "proveedor_id": pb["id"]}).json()
assert ta["id"] != tb["id"] and (ta["proveedor_id"], tb["proveedor_id"]) == (pa["id"], pb["id"])   # mismo nombre, distintas
assert c.post("/api/categorias", json={"nombre": "Tuercas", "proveedor_id": pa["id"]}).json()["id"] == ta["id"]  # no duplica
assert c.post("/api/categorias", json={"nombre": "Suelta"}).status_code == 400                      # sin proveedor: no
assert [x["nombre"] for x in c.get(f"/api/categorias?proveedor_id={pa['id']}").json()] == ["Tuercas"]
assert c.post("/api/productos", json={"nombre": "Tuerca 1/4", "precio": 10, "proveedor_id": pa["id"], "categoria_id": tb["id"]}).status_code == 400
pr_a = c.post("/api/productos", json={"nombre": "Tuerca 1/4", "precio": 10, "proveedor_id": pa["id"], "categoria_id": ta["id"]}).json()
assert pr_a["categoria"]["id"] == ta["id"]
assert c.put(f"/api/productos/{pr_a['id']}", json={"categoria_id": tb["id"]}).status_code == 400
movido = c.put(f"/api/productos/{pr_a['id']}", json={"proveedor_id": pb["id"]}).json()             # cambia de proveedor:
assert movido["categoria_id"] is None                                                              # pierde la del anterior
assert [p_["nombre"] for p_ in c.get(f"/api/productos?categoria_id={tb['id']}").json()] == []
c.delete(f"/api/proveedores/{pa['id']}")
assert c.get(f"/api/categorias?proveedor_id={pa['id']}").json() == []                             # se van con el proveedor
print("categorías por proveedor: mismo nombre en dos proveedores son dos, no se cruzan, se van con el proveedor OK")

# Migración: la tabla vieja (nombre único, sin proveedor) se separa por proveedor
_mig3 = os.path.join(_tmpdir, "categorias_viejas.db")
_o = _sq.connect(os.environ["FERRETERIA_DB"]); _d = _sq.connect(_mig3); _o.backup(_d); _o.close()
_d.execute("DROP TABLE categorias")
_d.execute("CREATE TABLE categorias (id INTEGER NOT NULL, nombre VARCHAR NOT NULL, PRIMARY KEY (id), UNIQUE (nombre))")
_d.execute("UPDATE productos SET categoria_id = NULL")
_d.execute("INSERT INTO categorias (id, nombre) VALUES (501, 'Bulones'), (502, 'Arandelas'), (503, 'Sin uso')")
_pv = [r[0] for r in _d.execute("SELECT id FROM proveedores ORDER BY id LIMIT 2")]
_prods = {pv_: [r[0] for r in _d.execute("SELECT id FROM productos WHERE proveedor_id = ? LIMIT 3", (pv_,))] for pv_ in _pv}
if any(len(x) < 3 for x in _prods.values()):     # que haya productos en los dos proveedores
    for pv_ in _pv:
        for k in range(3):
            _d.execute("INSERT INTO productos (nombre, precio, proveedor_id) VALUES (?, 1, ?)", (f"mig {pv_} {k}", pv_))
    _prods = {pv_: [r[0] for r in _d.execute("SELECT id FROM productos WHERE proveedor_id = ? ORDER BY id DESC LIMIT 3", (pv_,))] for pv_ in _pv}
a_, b_ = _pv
_d.executemany("UPDATE productos SET categoria_id = 501 WHERE id = ?", [(i,) for i in _prods[a_]])      # 3 de A
_d.executemany("UPDATE productos SET categoria_id = 501 WHERE id = ?", [(i,) for i in _prods[b_][:1]])  # 1 de B
_d.executemany("UPDATE productos SET categoria_id = 502 WHERE id = ?", [(i,) for i in _prods[b_][1:]])  # 2 de B
_d.commit(); _d.close()
r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=os.path.dirname(os.path.abspath(__file__)),
                   env={**os.environ, "FERRETERIA_DB": _mig3}, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-1500:]
_d = _sq.connect(_mig3)
cats = _d.execute("SELECT id, nombre, proveedor_id FROM categorias ORDER BY id").fetchall()
prod_cat = dict(_d.execute("SELECT p.id, c.proveedor_id FROM productos p JOIN categorias c ON c.id = p.categoria_id").fetchall())
_cruzados = _d.execute("SELECT COUNT(*) FROM productos p JOIN categorias c ON c.id = p.categoria_id WHERE c.proveedor_id != p.proveedor_id").fetchone()[0]
_d.close()
assert (501, "Bulones", a_) in cats and (502, "Arandelas", b_) in cats, cats              # el que más la usa se queda con el id
assert [x for x in cats if x[1] == "Bulones" and x[2] == b_ and x[0] != 501], cats        # B tiene su propia "Bulones"
assert not [x for x in cats if x[1] == "Sin uso"] and _cruzados == 0 and len(prod_cat) == 6, (cats, prod_cat)
assert os.path.exists(_mig3.replace(".db", ".backup-antes-de-categorias-por-proveedor.db"))
print("migración: categorías compartidas separadas por proveedor (mismo id para el que más la usa), sin uso descartadas, backup OK")

# ================================================= deudas: la fecha se elige (se anota después) y se corrige
fe = c.post("/api/clientes", json={"nombre": "Fecha anterior"}).json()
hace5 = (date.today() - timedelta(days=5)).isoformat()
d5 = c.post("/api/deudas", json={"cliente_id": fe["id"], "monto": 1000, "fecha": hace5}).json()
assert d5["fecha"].startswith(hace5 + "T12:00") and d5["dias_abierta"] == 5, d5
assert c.post("/api/deudas", json={"cliente_id": fe["id"], "monto": 1, "fecha": (date.today() + timedelta(days=1)).isoformat()}).status_code == 400
dh = c.post("/api/deudas", json={"cliente_id": fe["id"], "monto": 1, "fecha": date.today().isoformat()}).json()
assert dh["dias_abierta"] == 0 and dh["fecha"][:10] == date.today().isoformat()
c.delete(f"/api/deudas/{dh['id']}")
hace8 = (date.today() - timedelta(days=8)).isoformat()
r = c.put(f"/api/deudas/{d5['id']}", json={"fecha": hace8}).json()                     # corregir el día
assert r["fecha"].startswith(hace8) and r["dias_abierta"] == 8, r
assert c.put(f"/api/deudas/{d5['id']}", json={"fecha": (date.today() + timedelta(days=2)).isoformat()}).status_code == 400
c.post(f"/api/deudas/{d5['id']}/pagar", json={"monto": 1000, "tipo_pago": "efectivo"})
assert c.get(f"/api/deudas/{d5['id']}").json()["dias_para_saldar"] == 8
r = c.put(f"/api/deudas/{d5['id']}", json={"fecha": (date.today() - timedelta(days=20)).isoformat()}).json()
assert r["dias_para_saldar"] == 20                                                      # la cuenta de días sigue a la fecha
assert c.put(f"/api/deudas/{d5['id']}", json={"fecha": date.today().isoformat()}).status_code == 200   # el mismo día del cobro: sí
dd_ = c.post("/api/deudas", json={"cliente_id": fe["id"], "monto": 500, "fecha": hace8}).json()
c.post(f"/api/deudas/{dd_['id']}/pagar", json={"monto": 100, "tipo_pago": "efectivo"})
with SessionLocal() as db:   # el cobro fue hace 3 días: la deuda no puede pasar a ser de después
    for v in db.get(_models.Deuda, dd_["id"]).cobros_directos:
        v.fecha = _dtm.now() - timedelta(days=3)
    db.commit()
r = c.put(f"/api/deudas/{dd_['id']}", json={"fecha": (date.today() - timedelta(days=1)).isoformat()})
assert r.status_code == 400 and "primer cobro" in r.json()["detail"], r.text
print("deudas: fecha elegida al anotarla (nunca futura), corregible, los días la siguen, no después del primer cobro OK")

# ================================================= precios de venta: borrar una lista vacía (confirmación común)
vac = c.post("/api/precios-venta", json={"nombre": "Pinturas"}).json()
assert c.delete(f"/api/precios-venta/{vac['id']}?confirmar=Pinturas").json() == {"ok": True, "precios_borrados": 0}
print("precios de venta: borrar una lista vacía OK")

# ================================================= deudas por trabajo ("a nombre de")
perez = c.post("/api/clientes", json={"nombre": "Pérez"}).json()
_dd = lambda **kw: c.post("/api/deudas", json={"cliente_id": perez["id"], **kw}).json()  # noqa: E731
j1 = _dd(monto=1000, trabajo="Juancito"); _antiguar(j1["id"], 10)
j2 = _dd(monto=1500, trabajo="  juáncito "); _antiguar(j2["id"], 5)               # otra forma de escribirlo
p1 = _dd(monto=700, trabajo="Pepito"); _antiguar(p1["id"], 8)
p2 = _dd(monto=400, trabajo="PEPITO"); _antiguar(p2["id"], 2)
s1 = _dd(monto=300)
assert (j1["trabajo"], j2["trabajo"], p2["trabajo"], s1["trabajo"]) == ("Juancito", "Juancito", "Pepito", None)
tr = c.get(f"/api/deudas/trabajos?cliente_id={perez['id']}").json()
assert [(t["trabajo"], t["deudas"], t["debe"]) for t in tr] == [("Juancito", 2, 2500), ("Pepito", 2, 1100)], tr
assert len(c.get(f"/api/deudas?cliente_id={perez['id']}&trabajo=JUANCITO").json()) == 2
assert [d["id"] for d in c.get(f"/api/deudas?cliente_id={perez['id']}&sin_trabajo=true").json()] == [s1["id"]]
assert c.put(f"/api/deudas/{s1['id']}", json={"trabajo": "pepíto"}).json()["trabajo"] == "Pepito"   # editar: también
c.put(f"/api/deudas/{s1['id']}", json={"trabajo": ""})
det = c.get(f"/api/clientes/{perez['id']}/detalle").json()
assert det["debe"] == 3900 and [(g["trabajo"], g["debe"], g["abiertas"]) for g in det["por_trabajo"]] == [
    ("Juancito", 2500, 2), ("Pepito", 1100, 2), (None, 300, 1)], det["por_trabajo"]
assert {h["trabajo"] for h in det["historial"]} == {"Juancito", "Pepito", None}
# cobrar todo Juancito de una vez: UNA venta repartida de la más vieja a la más nueva
n_ventas = len(c.get("/api/ventas").json())
vj = c.post("/api/deudas/cobrar-trabajo", json={"cliente_id": perez["id"], "trabajo": "juancito", "tipo_pago": "efectivo"}).json()
assert (vj["monto"], vj["descripcion"], vj["deuda_id"], vj["deshace_cobro"], vj["es_cobro_deuda"]) == \
    (2500, "Deuda + Pérez (Juancito)", None, True, True), vj
assert len(c.get("/api/ventas").json()) == n_ventas + 1
dj1, dj2 = c.get(f"/api/deudas/{j1['id']}").json(), c.get(f"/api/deudas/{j2['id']}").json()
assert (dj1["estado"], dj1["dias_para_saldar"], dj2["estado"], dj2["dias_para_saldar"]) == (True, 10, True, 5)
assert [(x["monto"], x["compartido"], x["id"]) for x in dj1["cobros"]] == [(1000, True, vj["id"])]
assert [x["monto"] for x in dj2["cobros"]] == [1500]
# parcial: 900 a Pepito salda la más vieja (700) y deja 200 en la otra
vp = c.post("/api/deudas/cobrar-trabajo", json={"cliente_id": perez["id"], "trabajo": "Pepito", "monto": 900, "tipo_pago": "transferencia"}).json()
assert (c.get(f"/api/deudas/{p1['id']}").json()["estado"], c.get(f"/api/deudas/{p2['id']}").json()["monto"]) == (True, 200)
assert c.post("/api/deudas/cobrar-trabajo", json={"cliente_id": perez["id"], "trabajo": "Pepito", "monto": 5000, "tipo_pago": "efectivo"}).status_code == 400
assert c.post("/api/deudas/cobrar-trabajo", json={"cliente_id": perez["id"], "trabajo": "Nadie", "tipo_pago": "efectivo"}).status_code == 400
assert c.put(f"/api/ventas/{vj['id']}", json={"monto": 100, "tipo_pago": "efectivo"}).status_code == 400   # no se le cambia el monto
det = c.get(f"/api/clientes/{perez['id']}/detalle").json()
assert det["tarda"]["saldadas"] == 3 and det["tarda"]["maximo"] == 10            # sigue siendo por cliente
assert det["totales"]["cobros"] == 4                                              # 2 + 2 partes de cobros repartidos
# borrar la venta del cobro de Juancito: vuelve todo a pendiente en las dos deudas
assert c.delete(f"/api/ventas/{vj['id']}").json()["ok"]
dj1, dj2 = c.get(f"/api/deudas/{j1['id']}").json(), c.get(f"/api/deudas/{j2['id']}").json()
assert (dj1["estado"], dj1["monto"], dj1["fecha_saldada"], dj2["monto"], dj2["cobros"]) == (False, 1000, None, 1500, [])
print("deudas por trabajo: mismo trabajo escrito distinto, filtro, saldo por trabajo, cobrar todo un trabajo en una venta repartida y deshacerlo OK")

# ================================================= fechas: lo que pasó otro día cuenta en ese día
_ayer = date.today() - timedelta(days=1)
_res = lambda d: c.get(f"/api/metricas/dia?dia={d.isoformat()}").json()  # noqa: E731
r_ayer0, r_hoy0 = _res(_ayer), _res(date.today())
fp = c.post("/api/facturas", json={"proveedor_id": sur["id"], "total": 50000}).json()
pg = c.post("/api/pagos", json={"factura_id": fp["id"], "monto": 3000, "tipo": "efectivo", "fecha": _ayer.isoformat(), "hora": "09:30"}).json()
assert pg["fecha"].startswith(f"{_ayer.isoformat()}T09:30") and pg["registrada_en"][:10] == date.today().isoformat(), pg
r_ayer1, r_hoy1 = _res(_ayer), _res(date.today())
assert r_ayer1["pagos_proveedores"]["total"] - r_ayer0["pagos_proveedores"]["total"] == 3000
assert r_ayer1["efectivo_en_caja"] - r_ayer0["efectivo_en_caja"] == -3000
assert r_hoy1["pagos_proveedores"] == r_hoy0["pagos_proveedores"] and r_hoy1["efectivo_en_caja"] == r_hoy0["efectivo_en_caja"]
hp = c.get(f"/api/pagos/historial?desde={_ayer.isoformat()}&hasta={_ayer.isoformat()}").json()
assert any(x["id"] == pg["id"] for x in hp["pagos"])
assert c.post("/api/pagos", json={"factura_id": fp["id"], "monto": 1, "tipo": "efectivo", "fecha": (date.today() + timedelta(days=1)).isoformat()}).status_code == 400
# editar el pago: otro día (sin hora: 12:00 o después del último pago de ese día) y el monto
pe = c.put(f"/api/pagos/{pg['id']}", json={"fecha": (date.today() - timedelta(days=2)).isoformat()}).json()
assert pe["fecha"][:10] == (date.today() - timedelta(days=2)).isoformat() and pe["monto"] == 3000
assert _res(_ayer)["pagos_proveedores"]["total"] == r_ayer0["pagos_proveedores"]["total"]           # salió de ayer
pe = c.put(f"/api/pagos/{pg['id']}", json={"monto": 3500, "tipo": "transferencia"}).json()
assert (pe["monto"], pe["monto_transferencia"], pe["fecha"][:10]) == (3500, 3500, (date.today() - timedelta(days=2)).isoformat())
assert c.put(f"/api/pagos/{pg['id']}", json={"fecha": (date.today() + timedelta(days=3)).isoformat()}).status_code == 400
# cobro de deuda con fecha de ayer
cf = c.post("/api/clientes", json={"nombre": "Cobro de ayer"}).json()
dc = c.post("/api/deudas", json={"cliente_id": cf["id"], "monto": 2000, "fecha": (date.today() - timedelta(days=3)).isoformat()}).json()
assert c.post(f"/api/deudas/{dc['id']}/pagar", json={"monto": 2000, "tipo_pago": "efectivo",
                                                   "fecha": (date.today() - timedelta(days=4)).isoformat()}).status_code == 400   # antes de la deuda: no
assert c.post(f"/api/deudas/{dc['id']}/pagar", json={"monto": 2000, "tipo_pago": "efectivo",
                                                   "fecha": (date.today() + timedelta(days=1)).isoformat()}).status_code == 400   # futuro: no
r_ayer0, r_hoy0 = _res(_ayer), _res(date.today())
vc = c.post(f"/api/deudas/{dc['id']}/pagar", json={"monto": 2000, "tipo_pago": "efectivo", "fecha": _ayer.isoformat()}).json()
assert vc["fecha"][:10] == _ayer.isoformat() and vc["registrada_en"][:10] == date.today().isoformat()
r_ayer1, r_hoy1 = _res(_ayer), _res(date.today())
assert (r_ayer1["cobros_total"] - r_ayer0["cobros_total"], r_ayer1["efectivo_en_caja"] - r_ayer0["efectivo_en_caja"]) == (2000, 2000)
assert (r_hoy1["cobros_total"], r_hoy1["efectivo_en_caja"]) == (r_hoy0["cobros_total"], r_hoy0["efectivo_en_caja"])
d_c = c.get(f"/api/deudas/{dc['id']}").json()
assert d_c["fecha_saldada"][:10] == _ayer.isoformat() and d_c["dias_para_saldar"] == 2       # saldada el día del cobro
# movimiento de caja con fecha y hora; editarle el día
mv = c.post("/api/caja/movimientos", json={"tipo": "ingreso", "forma": "efectivo", "monto": 100,
                                           "fecha": _ayer.isoformat(), "hora": "08:15"}).json()
assert mv["fecha"].startswith(f"{_ayer.isoformat()}T08:15") and mv["registrada_en"][:10] == date.today().isoformat()
mv2 = c.put(f"/api/caja/movimientos/{mv['id']}", json={"tipo": "ingreso", "forma": "efectivo", "monto": 100,
                                                       "fecha": _ayer.isoformat(), "hora": "18:40"}).json()
assert mv2["fecha"].startswith(f"{_ayer.isoformat()}T18:40")
assert c.post("/api/caja/movimientos", json={"tipo": "ingreso", "forma": "efectivo", "monto": 1,
                                              "fecha": (date.today() + timedelta(days=1)).isoformat()}).status_code == 400
print("fechas: pago a proveedor, cobro y movimiento de ayer cuentan ayer (no hoy), registrada_en = hoy, editar el día, futuro no OK")

# ================================================= cierre desactualizado
_dia_c = date.today() - timedelta(days=6)
k = c.post("/api/caja/cierres", json={"dia": _dia_c.isoformat(), "contado": 0, "queda": 0}).json()
assert k["desactualizado"] is False
pv_ = c.post("/api/pagos", json={"factura_id": fp["id"], "monto": 500, "tipo": "efectivo", "fecha": _dia_c.isoformat()}).json()
assert pv_["aviso_cierre"] and "ya estaba cerrada" in pv_["aviso_cierre"], pv_
_k = lambda: c.get(f"/api/caja/cierres?desde={_dia_c.isoformat()}&hasta={_dia_c.isoformat()}").json()[0]  # noqa: E731
assert _k()["desactualizado"] is True and c.get(f"/api/caja/dia?dia={_dia_c.isoformat()}").json()["cierre"]["desactualizado"] is True
k2 = c.post("/api/caja/cierres", json={"dia": _dia_c.isoformat(), "contado": 0, "queda": 0}).json()   # se vuelve a cerrar
assert k2["desactualizado"] is False and _k()["id"] == k2["id"]
v_ = c.post("/api/ventas", json={"monto": 100, "tipo_pago": "efectivo", "fecha": _dia_c.isoformat()}).json()
assert v_["aviso_cierre"] and _k()["desactualizado"] is True                      # una venta de ese día, también
c.post("/api/caja/cierres", json={"dia": _dia_c.isoformat(), "contado": 0, "queda": 0})
assert c.delete(f"/api/ventas/{v_['id']}").json()["aviso_cierre"] and _k()["desactualizado"] is True   # y borrarla
c.post("/api/caja/cierres", json={"dia": _dia_c.isoformat(), "contado": 0, "queda": 0})
assert c.get("/api/ventas").status_code == 200 and _k()["desactualizado"] is False
v_hoy = c.post("/api/ventas", json={"monto": 100, "tipo_pago": "efectivo"}).json()
assert v_hoy["aviso_cierre"] is None or "ya estaba cerrada" in v_hoy["aviso_cierre"]   # hoy: depende de si se cerró hoy
print("cierre desactualizado: pago/venta/borrado en un día cerrado avisan y lo marcan; al volver a cerrar se limpia OK")

# ================================================= deudas anteriores al sistema (las del cuaderno)
cu = c.post("/api/clientes", json={"nombre": "Del cuaderno"}).json()
n_ventas = len(c.get("/api/ventas").json())
hace60 = (date.today() - timedelta(days=60)).isoformat()
assert c.post("/api/deudas", json={"cliente_id": cu["id"], "monto": 5000, "anterior_al_sistema": True}).status_code == 400   # sin fecha
assert c.post("/api/deudas", json={"cliente_id": cu["id"], "monto": 0, "anterior_al_sistema": True, "fecha": hace60}).status_code == 400
vieja = c.post("/api/deudas", json={"cliente_id": cu["id"], "monto": 5000, "anterior_al_sistema": True, "fecha": hace60,
                                    "trabajo": "Obra calle 5", "nota": "del cuaderno"}).json()
assert (vieja["anterior_al_sistema"], vieja["total"], vieja["monto"], vieja["cobrado"], vieja["dias_abierta"]) == (True, 5000, 5000, 0, 60)
vieja2 = c.post("/api/deudas", json={"cliente_id": cu["id"], "anterior_al_sistema": True, "fecha": hace60,
                                     "items": [{"descripcion": "Caño 1/2", "cantidad": 2, "precio_unitario": 900}]}).json()
assert vieja2["total"] == 1800
assert len(c.get("/api/ventas").json()) == n_ventas                                # no generan ventas
c.post(f"/api/deudas/{vieja['id']}/pagar", json={"monto": 5000, "tipo_pago": "efectivo"})
dv = c.get(f"/api/deudas/{vieja['id']}").json()
assert (dv["estado"], dv["dias_para_saldar"]) == (True, 60)                        # tardó 60 días
assert c.get(f"/api/clientes/{cu['id']}/detalle").json()["historial"][0]["anterior_al_sistema"] in (True, False)
assert any(h["anterior_al_sistema"] for h in c.get(f"/api/clientes/{cu['id']}/detalle").json()["historial"])
print("deudas anteriores al sistema: fecha original obligatoria, saldo de hoy, no generan ventas, 'tardó 60 días' al saldarse OK")

# ================================================= base vieja migrada (sin las columnas nuevas) sin perder datos
_mig4 = os.path.join(_tmpdir, "sin_trabajos_ni_fechas.db")
_o = _sq.connect(os.environ["FERRETERIA_DB"]); _d = _sq.connect(_mig4); _o.backup(_d); _o.close()
_cuenta = {t: _d.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("ventas", "pagos", "movimientos_caja", "deudas", "cierres_caja")}
_fechas_v = dict(_d.execute("SELECT id, fecha FROM ventas").fetchall())
for tabla, cols in {"ventas": ["registrada_en"], "pagos": ["registrada_en"], "movimientos_caja": ["registrada_en"],
                    "deudas": ["registrada_en", "trabajo", "anterior_al_sistema"], "cierres_caja": ["desactualizado"]}.items():
    for col in cols:
        _d.execute(f"ALTER TABLE {tabla} DROP COLUMN {col}")
_d.execute("DROP TABLE cobros_repartidos")
_d.commit(); _d.close()
r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=os.path.dirname(os.path.abspath(__file__)),
                   env={**os.environ, "FERRETERIA_DB": _mig4}, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-1500:]
_d = _sq.connect(_mig4)
assert {t: _d.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in _cuenta} == _cuenta
assert dict(_d.execute("SELECT id, registrada_en FROM ventas").fetchall()) == _fechas_v          # = su fecha
assert _d.execute("SELECT COUNT(*) FROM deudas WHERE anterior_al_sistema != 0 OR trabajo IS NOT NULL").fetchone()[0] == 0
assert _d.execute("SELECT COUNT(*) FROM pagos WHERE registrada_en IS NULL OR registrada_en != fecha").fetchone()[0] == 0
assert _d.execute("SELECT COUNT(*) FROM cobros_repartidos").fetchone()[0] == 0
_d.close()
print("migración: base vieja sin trabajos ni registrada_en: columnas nuevas, registrada_en = fecha, nada perdido OK")

# ================================================= deudas que se arman en varios días (fecha por línea)
_dhace = lambda n: (date.today() - timedelta(days=n)).isoformat()  # noqa: E731
vd = c.post("/api/clientes", json={"nombre": "Varios días"}).json()
dv = c.post("/api/deudas", json={"cliente_id": vd["id"], "fecha": _dhace(3), "monto": 1000, "items": [
    {"descripcion": "Caño 1/2", "cantidad": 2, "precio_unitario": 500, "fecha": _dhace(2)},
    {"descripcion": "Codo 1/2", "cantidad": 1, "precio_unitario": 300}]}).json()     # sin fecha: la de la deuda
assert [(x["descripcion"], x["fecha"]) for x in dv["productos"]] == [
    ("Caño 1/2", _dhace(2)), ("Codo 1/2", _dhace(3)), ("Sin detalle", _dhace(3))], dv["productos"]
assert (dv["total"], dv["monto"], dv["fecha"][:10], dv["dias_abierta"]) == (2300, 2300, _dhace(3), 3)
# al día siguiente agrega más (lo que manda el editor: las que estaban + la nueva, que va con fecha de hoy)
_ed = lambda d: [{k: x[k] for k in ("descripcion", "cantidad", "precio_unitario", "descuento", "fecha")}  # noqa: E731
                 for x in d["productos"] if not x["pagado"]]
dv = c.put(f"/api/deudas/{dv['id']}/productos", json={"items": _ed(dv) + [{"descripcion": "Teflón", "cantidad": 1, "precio_unitario": 200}]}).json()
assert (dv["total"], dv["fecha"][:10], dv["productos"][-1]["fecha"]) == (2500, _dhace(3), date.today().isoformat())
assert c.put(f"/api/deudas/{dv['id']}/productos", json={"items": _ed(dv) + [
    {"descripcion": "X", "cantidad": 1, "precio_unitario": 1, "fecha": (date.today() + timedelta(days=1)).isoformat()}]}).status_code == 400
# la línea más vieja manda: si se corrige a hace 6 días, la deuda pasa a ser de hace 6 días
items = _ed(dv); items[1]["fecha"] = _dhace(6)
dv = c.put(f"/api/deudas/{dv['id']}/productos", json={"items": items}).json()
assert (dv["fecha"][:10], dv["dias_abierta"], dv["total"]) == (_dhace(6), 6, 2500)
assert c.put(f"/api/deudas/{dv['id']}", json={"fecha": _dhace(1)}).status_code == 400          # varios días: por línea
c.post(f"/api/deudas/{dv['id']}/pagar", json={"monto": 2500, "tipo_pago": "efectivo"})
assert c.get(f"/api/deudas/{dv['id']}").json()["dias_para_saldar"] == 6                      # tardó desde la más vieja
# una deuda de un solo día: cambiarle la fecha mueve todas sus líneas
d1 = c.post("/api/deudas", json={"cliente_id": vd["id"], "monto": 400, "items": [{"descripcion": "Llave", "cantidad": 1, "precio_unitario": 100}]}).json()
d1 = c.put(f"/api/deudas/{d1['id']}", json={"fecha": _dhace(4)}).json()
assert {x["fecha"] for x in d1["productos"]} == {_dhace(4)} and d1["dias_abierta"] == 4
# corregir el saldo a mano: una línea de ajuste (con la diferencia), los totales cuadran
d1 = c.put(f"/api/deudas/{d1['id']}", json={"monto": 300}).json()
assert (d1["monto"], d1["total"]) == (300, 300) and d1["productos"][-1]["descripcion"] == "Ajuste de saldo"
assert d1["productos"][-1]["precio_unitario"] == -200
d1 = c.put(f"/api/deudas/{d1['id']}/productos", json={"items": _ed(d1)}).json()               # se puede volver a guardar
assert d1["total"] == 300
# deuda del cuaderno con líneas de distintos días: la fecha es la de la más vieja
dc_ = c.post("/api/deudas", json={"cliente_id": vd["id"], "anterior_al_sistema": True, "fecha": _dhace(60), "monto": 800, "items": [
    {"descripcion": "Pintura", "cantidad": 1, "precio_unitario": 5000, "fecha": _dhace(70)}]}).json()
assert (dc_["fecha"][:10], dc_["dias_abierta"], dc_["total"]) == (_dhace(70), 70, 5800)
assert [(x["descripcion"], x["fecha"]) for x in dc_["productos"]] == [("Pintura", _dhace(70)), ("Sin detalle", _dhace(60))]
print("deudas en varios días: fecha por línea (hoy por defecto, nunca futuro), 'Sin detalle' es una línea, la fecha y los días salen de la más vieja OK")

# Migración: las líneas toman la fecha de su deuda y el importe sin detalle pasa a ser una línea
_mig5 = os.path.join(_tmpdir, "lineas_sin_fecha.db")
_o = _sq.connect(os.environ["FERRETERIA_DB"]); _d = _sq.connect(_mig5); _o.backup(_d); _o.close()
_d.execute("ALTER TABLE items_producto DROP COLUMN fecha")
_d.execute("INSERT INTO deudas (id, monto, total, cobrado, cliente_id, estado, fecha) VALUES (9101, 1500, 1500, 0, 1, 0, '2021-05-03 10:00:00')")
_d.execute("INSERT INTO items_producto (deuda_id, descripcion, cantidad, precio_unitario, descuento, pagado) VALUES (9101, 'Pala', 1, 500, 0, 0)")
_d.execute("INSERT INTO deudas (id, monto, total, cobrado, cliente_id, estado, fecha) VALUES (9102, 700, 700, 0, 1, 0, '2021-06-01 09:00:00')")
_d.execute("INSERT INTO deudas (id, monto, total, cobrado, cliente_id, estado, fecha) VALUES (9103, 50, 50, 0, 1, 0, '2021-07-01 09:00:00')")
_d.execute("INSERT INTO items_producto (deuda_id, descripcion, cantidad, precio_unitario, descuento, pagado) VALUES (9103, 'Grifo', 1, 80, 0, 0)")
_total_antes = dict(_d.execute("SELECT id, total FROM deudas").fetchall())
_d.commit(); _d.close()
r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=os.path.dirname(os.path.abspath(__file__)),
                   env={**os.environ, "FERRETERIA_DB": _mig5}, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-1500:]
_d = _sq.connect(_mig5)
lin = lambda i: _d.execute("SELECT descripcion, precio_unitario, fecha FROM items_producto WHERE deuda_id = ? ORDER BY id", (i,)).fetchall()  # noqa: E731
assert lin(9101) == [("Pala", 500, "2021-05-03"), ("Sin detalle", 1000, "2021-05-03")], lin(9101)
assert lin(9102) == [("Sin detalle", 700, "2021-06-01")], lin(9102)
assert lin(9103) == [("Grifo", 80, "2021-07-01"), ("Ajuste de saldo", -30, "2021-07-01")], lin(9103)
assert dict(_d.execute("SELECT id, total FROM deudas").fetchall()) == _total_antes                        # totales iguales
_dif = _d.execute("SELECT COUNT(*) FROM deudas d WHERE ABS(d.total - COALESCE((SELECT SUM(i.cantidad*i.precio_unitario*(1-COALESCE(i.descuento,0)/100.0)) "
                  "FROM items_producto i WHERE i.deuda_id = d.id), 0)) > 0.01").fetchone()[0]
assert _dif == 0                                                                  # en TODAS las deudas, total = líneas
assert _d.execute("SELECT COUNT(*) FROM items_producto WHERE deuda_id IS NOT NULL AND fecha IS NULL").fetchone()[0] == 0
_d.close()
print("migración: líneas con la fecha de su deuda, el sin detalle pasa a una línea, totales iguales OK")

# ================================================= buscador de deudas y cliente nuevo junto con la deuda
_cant_cli = lambda: len(c.get("/api/clientes").json())  # noqa: E731
jp = c.post("/api/clientes", json={"nombre": "José Pérez Ñandú"}).json()
mg = c.post("/api/clientes", json={"nombre": "MARÍA GÓMEZ"}).json()
c.post("/api/deudas", json={"cliente_id": jp["id"], "monto": 100, "trabajo": "Obra Ramón"})
c.post("/api/deudas", json={"cliente_id": mg["id"], "monto": 250})
c.post("/api/deudas", json={"cliente_id": mg["id"], "monto": 50, "trabajo": "Casa de la playa"})
_bq = lambda q, **f: c.get("/api/deudas", params={"q": q, **f}).json()  # noqa: E731
assert {d["cliente_id"] for d in _bq("jose perez")} == {jp["id"]}                  # sin acentos ni mayúsculas
assert {d["cliente_id"] for d in _bq("  JOSÉ   ñandu ")} == {jp["id"]}             # espacios, ñ y acentos al revés
assert [d["cliente_id"] for d in _bq("maria gomez")] == [mg["id"]] * 2 and len(_bq("GÓMEZ maría")) == 2
assert [d["trabajo"] for d in _bq("ramon")] == ["Obra Ramón"]                      # también por trabajo
assert [d["trabajo"] for d in _bq("gomez playa")] == ["Casa de la playa"]          # cliente + trabajo
assert _bq("nadie así") == []
# convive con los otros filtros (cliente, trabajo, sin trabajo, pendientes)
assert len(_bq("maria gomez", cliente_id=jp["id"])) == 0
assert [d["monto"] for d in _bq("maria gomez", sin_trabajo="true")] == [250]
assert [d["monto"] for d in _bq("maria gomez", trabajo="casa de la PLAYA")] == [50]
assert len(c.get("/api/deudas", params={"q": ""}).json()) == len(c.get("/api/deudas").json())   # vacío = todas

# deuda con un cliente que ya existe (como siempre)
n0 = _cant_cli()
d_ex = c.post("/api/deudas", json={"cliente_id": mg["id"], "monto": 10}).json()
assert d_ex["cliente"]["id"] == mg["id"] and _cant_cli() == n0
# deuda con un cliente nuevo: se crean los dos juntos (con contacto)
d_nu = c.post("/api/deudas", json={"cliente_nombre": "  Rubén   Ortiz ", "cliente_contacto": "351 555-1234", "monto": 700,
                                   "trabajo": "Galpón", "items": [{"descripcion": "Cemento", "cantidad": 2, "precio_unitario": 900}]})
assert d_nu.status_code == 200, d_nu.text
d_nu = d_nu.json()
assert d_nu["cliente"]["nombre"] == "Rubén Ortiz" and d_nu["total"] == 2500 and d_nu["trabajo"] == "Galpón"
assert _cant_cli() == n0 + 1
_ro = next(x for x in c.get("/api/clientes").json() if x["id"] == d_nu["cliente_id"])
assert _ro["contacto"] == "351 555-1234"
assert [d["id"] for d in _bq("ruben")] == [d_nu["id"]]
# el mismo nombre escrito distinto (sin acentos / mayúsculas) no duplica: usa el que ya existe
d_mismo = c.post("/api/deudas", json={"cliente_nombre": "ruben ORTIZ", "monto": 5}).json()
assert d_mismo["cliente_id"] == d_nu["cliente_id"] and _cant_cli() == n0 + 1
# error al guardar la deuda: no queda el cliente suelto
for malo in ({"cliente_nombre": "Fantasma Uno", "monto": -5},                                        # monto negativo
             {"cliente_nombre": "Fantasma Dos", "monto": 5, "fecha": (date.today() + timedelta(days=2)).isoformat()},  # fecha futura
             {"cliente_nombre": "Fantasma Tres", "items": [{"descripcion": "X", "cantidad": 1, "precio_unitario": 10,
                                                             "fecha": (date.today() + timedelta(days=1)).isoformat()}]},  # línea futura
             {"cliente_nombre": "Fantasma Cuatro", "items": [{"descripcion": "", "cantidad": 1, "precio_unitario": 10}]},   # línea vacía
             {"cliente_nombre": "Fantasma Cinco", "anterior_al_sistema": True, "fecha": _dhace(30)},       # cuaderno sin saldo
             {"cliente_nombre": "   "},                                                                    # sin nombre
             {"monto": 5}):                                                                                # ni id ni nombre
    r = c.post("/api/deudas", json=malo)
    assert r.status_code == 400, (malo, r.status_code, r.text)
assert _cant_cli() == n0 + 1
assert not [x for x in c.get("/api/clientes").json() if x["nombre"].startswith("Fantasma")]
assert c.post("/api/deudas", json={"cliente_id": 999999, "monto": 5}).status_code == 400
print("deudas: buscador (acentos, mayúsculas, trabajo, con los filtros), cliente existente, cliente nuevo junto con la deuda, sin duplicar por acentos y sin cliente suelto si falla OK")

# ================================================= pagos a proveedores: a una factura o al proveedor
_hace = lambda n: (date.today() - timedelta(days=n)).isoformat()  # noqa: E731
_fac = lambda prov, total, dias: c.post("/api/facturas", json={"proveedor_id": prov, "total": total, "fecha_emision": _hace(dias)}).json()  # noqa: E731
_f = lambda fid: c.get(f"/api/facturas/{fid}").json()  # noqa: E731
_est = lambda *fs: [(_f(x["id"])["estado"], _f(x["id"])["pagado"]) for x in fs]  # noqa: E731
_dpp = lambda prov: c.get(f"/api/facturas/deuda-por-proveedor?proveedor_id={prov}").json()  # noqa: E731
_pagos_hoy = lambda: c.get("/api/metricas/ganancia-hoy").json()["pagos_proveedores"]  # noqa: E731
caja0, hist0 = _pagos_hoy(), c.get("/api/pagos/historial").json()

# Pago a una factura mayor que su saldo: la cubre y el sobrante va a la pendiente MÁS VIEJA
pa = c.post("/api/proveedores", json={"nombre": "Pinturas Andes"}).json()
fa_vieja, fa_200, fa_nueva = _fac(pa["id"], 100000, 30), _fac(pa["id"], 200000, 20), _fac(pa["id"], 80000, 10)
p250 = c.post("/api/pagos", json={"factura_id": fa_200["id"], "monto": 250000, "tipo": "transferencia"}).json()
assert (p250["proveedor_id"], p250["factura_id"], p250["sin_aplicar"]) == (pa["id"], fa_200["id"], 0)
assert [(a["factura_id"], a["monto"]) for a in p250["aplicaciones"]] == [(fa_vieja["id"], 50000), (fa_200["id"], 200000)]
assert _est(fa_vieja, fa_200, fa_nueva) == [("parcial", 50000), ("pagada", 200000), ("pendiente", 0)]
f200 = _f(fa_200["id"])
assert [(x["monto"], x["pago"]["id"], x["pago"]["monto"]) for x in f200["aplicaciones"]] == [(200000, p250["id"], 250000)]
assert _dpp(pa["id"])["proveedores"][0]["saldo"] == 130000

# Pago al proveedor (sin factura): de la más vieja a la más nueva hasta agotar el monto
pb = c.post("/api/proveedores", json={"nombre": "Bulonera Sur"}).json()
g1, g2, g3 = _fac(pb["id"], 1000, 40), _fac(pb["id"], 2000, 30), _fac(pb["id"], 3000, 20)
assert c.post("/api/pagos", json={"monto": 10, "tipo": "efectivo"}).status_code == 400           # ni factura ni proveedor
assert c.post("/api/pagos", json={"proveedor_id": pa["id"], "factura_id": g1["id"], "monto": 10}).status_code == 400   # otro proveedor
sim = c.get("/api/pagos/simular", params={"proveedor_id": pb["id"], "monto": 3500}).json()          # previsualizar
assert [(a["factura_id"], a["monto"]) for a in sim["aplicaciones"]] == [(g1["id"], 1000), (g2["id"], 2000), (g3["id"], 500)] and sim["a_favor"] == 0
q3500 = c.post("/api/pagos", json={"proveedor_id": pb["id"], "monto": 3500, "tipo": "efectivo"}).json()
assert q3500["factura_id"] is None and [(a["factura_id"], a["monto"]) for a in q3500["aplicaciones"]] == \
    [(g1["id"], 1000), (g2["id"], 2000), (g3["id"], 500)]
assert _est(g1, g2, g3) == [("pagada", 1000), ("pagada", 2000), ("parcial", 500)]
# Sobra y no hay más pendientes: saldo a favor
q4000 = c.post("/api/pagos", json={"proveedor_id": pb["id"], "monto": 4000, "tipo": "transferencia"}).json()
assert (q4000["sin_aplicar"], [(a["factura_id"], a["monto"]) for a in q4000["aplicaciones"]]) == (1500, [(g3["id"], 2500)])
d_ = _dpp(pb["id"])["proveedores"][0]
assert (d_["saldo"], d_["facturas_pendientes"], d_["saldo_a_favor"]) == (0, 0, 1500), d_
# El saldo a favor se aplica a una factura cargada después
g4 = _fac(pb["id"], 2000, 0)
assert (g4["estado"], g4["pagado"], g4["saldo"]) == ("parcial", 1500, 500)
assert [(x["pago"]["id"], x["monto"]) for x in g4["aplicaciones"]] == [(q4000["id"], 1500)]
assert _dpp(pb["id"])["proveedores"][0]["saldo_a_favor"] == 0
# Borrar un pago: sus facturas vuelven a deber (lo de otros pagos no se toca)
r = c.delete(f"/api/pagos/{q3500['id']}")
assert r.status_code == 200
assert _est(g1, g2, g3, g4) == [("pendiente", 0), ("pendiente", 0), ("parcial", 2500), ("parcial", 1500)]
# Editar un pago: deshace y rehace sus aplicaciones (de la más vieja a la más nueva)
q4000 = c.put(f"/api/pagos/{q4000['id']}", json={"monto": 10000, "tipo": "transferencia"}).json()
assert [(a["factura_id"], a["monto"]) for a in q4000["aplicaciones"]] == \
    [(g1["id"], 1000), (g2["id"], 2000), (g3["id"], 3000), (g4["id"], 2000)] and q4000["sin_aplicar"] == 2000
assert _est(g1, g2, g3, g4) == [("pagada", 1000), ("pagada", 2000), ("pagada", 3000), ("pagada", 2000)]
# Bajar el total de una factura: lo de más vuelve al pago (queda a favor)
c.put(f"/api/facturas/{g4['id']}", json={"proveedor_id": pb["id"], "total": 1200, "fecha_emision": _hace(0)})
assert _f(g4["id"])["estado"] == "pagada" and _dpp(pb["id"])["proveedores"][0]["saldo_a_favor"] == 2800
# Borrar una factura: el pago NO se borra, lo que tenía aplicado queda a favor
c.delete(f"/api/facturas/{g3['id']}")
assert _dpp(pb["id"])["proveedores"][0]["saldo_a_favor"] == 5800
assert c.get(f"/api/pagos?proveedor_id={pb['id']}").json()[0]["monto"] == 10000
# Historial: cada pago con sus aplicaciones; la caja y el historial cuentan cada pago UNA vez, por su monto
h_ = c.get(f"/api/pagos/historial?proveedor_id={pb['id']}").json()
assert (h_["cantidad"], h_["total"], h_["transferencia"]) == (1, 10000, 10000), h_
assert h_["pagos"][0]["factura"] is None and h_["pagos"][0]["sin_aplicar"] == 5800
h_ = c.get(f"/api/pagos/historial?proveedor_id={pa['id']}").json()
assert h_["total"] == 250000 and len(h_["pagos"][0]["aplicaciones"]) == 2 and h_["pagos"][0]["factura"]["id"] == fa_200["id"]
caja1, hist1 = _pagos_hoy(), c.get("/api/pagos/historial").json()
assert round(caja1["total"] - caja0["total"], 2) == 260000, (caja0, caja1)            # 250.000 + 10.000 (el borrado no)
assert round(caja1["transferencia"] - caja0["transferencia"], 2) == 260000
assert (hist1["cantidad"] - hist0["cantidad"], round(hist1["total"] - hist0["total"], 2)) == (2, 260000)
print("pagos: sobrante a la siguiente más vieja, pago al proveedor repartido, saldo a favor a una factura nueva, borrar/editar rehace, la caja cuenta cada pago una vez OK")

# Facturas: filtro por proveedor y paginación (los totales son de todo lo filtrado)
pc = c.post("/api/proveedores", json={"nombre": "Corralón Paginado"}).json()
for i in range(53):
    _fac(pc["id"], 100, i % 20)
c.post("/api/pagos", json={"proveedor_id": pc["id"], "monto": 250, "tipo": "efectivo"})   # paga 2,5 facturas (las más viejas)
l1 = c.get("/api/facturas/listado", params={"proveedor_id": pc["id"]}).json()
l2 = c.get("/api/facturas/listado", params={"proveedor_id": pc["id"], "pagina": 2}).json()
assert (len(l1["facturas"]), len(l2["facturas"]), l1["total"], l1["paginas"], l2["pagina"]) == (50, 3, 53, 2, 2)
assert l1["adeudado"] == l2["adeudado"] == 53 * 100 - 250 and l1["con_saldo"] == 51
assert {f["proveedor_id"] for f in l1["facturas"] + l2["facturas"]} == {pc["id"]}
assert len({f["id"] for f in l1["facturas"] + l2["facturas"]}) == 53                  # sin repetir entre páginas
lp = c.get("/api/facturas/listado", params={"proveedor_id": pc["id"], "estado": "pagada"}).json()
assert (lp["total"], lp["paginas"], len(lp["facturas"]), lp["adeudado"]) == (2, 1, 2, 0)
assert c.get("/api/facturas/listado", params={"proveedor_id": pa["id"]}).json()["adeudado"] == 130000
assert c.get("/api/facturas/listado", params={"proveedor_id": pc["id"], "pagina": 99}).json()["pagina"] == 2   # se acomoda
todas = c.get("/api/facturas/listado").json()
assert todas["total"] == len(c.get("/api/facturas").json()) and len(todas["facturas"]) == 50
assert todas["adeudado"] == c.get("/api/facturas/deuda-por-proveedor").json()["total_general"]
print("facturas: filtro por proveedor, combinado con estado, paginación de a 50 con totales sobre todo lo filtrado OK")

# Faltantes: texto libre (sin sugerencias), filtro por proveedor y paginación
fz = c.post("/api/faltantes", json={"descripcion": "  algo que no está en ninguna lista  ", "proveedor_ids": [pc["id"]]}).json()
assert fz["descripcion"] == "algo que no está en ninguna lista"
for i in range(54):
    c.post("/api/faltantes", json={"descripcion": f"Faltante {i}", "proveedor_ids": [pc["id"]] if i % 2 == 0 else [pb["id"]]})
ff = lambda **p: c.get("/api/faltantes/listado", params=p).json()  # noqa: E731
r1, r2 = ff(proveedor_id=pc["id"]), ff(proveedor_id=pc["id"], pagina=2)
assert (r1["total"], len(r1["faltantes"]), r1["paginas"]) == (28, 28, 1)
assert all(pc["id"] in [p["id"] for p in f["proveedores"]] for f in r1["faltantes"])
assert r2["pagina"] == 1
tot = ff()
assert tot["total"] == len(c.get("/api/faltantes").json()) and len(tot["faltantes"]) == 50 and tot["paginas"] == 2
assert len(ff(pagina=2)["faltantes"]) == tot["total"] - 50
assert sum(tot["por_estado"].values()) == tot["total"]
c.put(f"/api/faltantes/{fz['id']}", json={"estado": "entregado"})
assert ff(proveedor_id=pc["id"], ocultar_entregados="true")["total"] == 27
assert ff(proveedor_id=pc["id"])["por_estado"]["entregado"] == 1
print("faltantes: texto libre sin sugerencias, filtro por proveedor, paginación de a 50 con los filtros OK")

# Migración: pagos viejos (uno por factura, sin proveedor) se aplican a su factura y el excedente sigue la regla
_mig6 = os.path.join(_tmpdir, "pagos_sin_aplicar.db")
_o = _sq.connect(os.environ["FERRETERIA_DB"]); _d = _sq.connect(_mig6); _o.backup(_d); _o.close()
_d.execute("DROP TABLE aplicaciones_pago")
# la tabla de pagos como era antes (sin proveedor_id): SQLite no deja sacar una columna con FK
_d.execute("DROP INDEX IF EXISTS ix_pagos_proveedor_id")
_d.execute("CREATE TABLE pagos_v (id INTEGER PRIMARY KEY, factura_id INTEGER REFERENCES facturas (id), tipo VARCHAR, monto FLOAT, "
           "monto_efectivo REAL DEFAULT 0, monto_transferencia REAL DEFAULT 0, fecha DATETIME, registrada_en DATETIME)")
_d.execute("INSERT INTO pagos_v SELECT id, factura_id, tipo, monto, monto_efectivo, monto_transferencia, fecha, registrada_en FROM pagos")
_d.execute("DROP TABLE pagos"); _d.execute("ALTER TABLE pagos_v RENAME TO pagos")
_d.execute("DELETE FROM ajustes WHERE clave = 'pagos_imputados'")
_d.execute("INSERT INTO proveedores (id, nombre) VALUES (9301, 'Viejo SA')")
for fid, total, dia in ((9311, 1000, "2021-01-05"), (9312, 500, "2021-02-05"), (9313, 300, "2021-03-05")):
    _d.execute("INSERT INTO facturas (id, proveedor_id, estado, fecha_emision, total, descuento) VALUES (?, 9301, 'pendiente', ?, ?, 0)", (fid, dia, total))
_d.execute("INSERT INTO pagos (factura_id, tipo, monto, monto_efectivo, monto_transferencia, fecha) VALUES (9311, 'efectivo', 400, 400, 0, '2021-01-10 10:00:00')")
_d.execute("INSERT INTO pagos (factura_id, tipo, monto, monto_efectivo, monto_transferencia, fecha) VALUES (9312, 'efectivo', 1200, 1200, 0, '2021-02-10 10:00:00')")  # 700 de más
_pagos_antes = _d.execute("SELECT COUNT(*), SUM(monto) FROM pagos").fetchone()
_d.commit(); _d.close()
r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=os.path.dirname(os.path.abspath(__file__)),
                   env={**os.environ, "FERRETERIA_DB": _mig6}, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-1500:]
_d = _sq.connect(_mig6)
assert _d.execute("SELECT COUNT(*), SUM(monto) FROM pagos").fetchone() == _pagos_antes                 # mismos pagos y montos
# (los pagos sin factura de esta base de prueba no existían en las bases viejas: todo pago era de una factura)
assert _d.execute("SELECT COUNT(*) FROM pagos WHERE proveedor_id IS NULL AND factura_id IS NOT NULL").fetchone()[0] == 0
apl = _d.execute("SELECT f.id, f.estado, (SELECT COALESCE(SUM(a.monto), 0) FROM aplicaciones_pago a WHERE a.factura_id = f.id) "
                 "FROM facturas f WHERE f.proveedor_id = 9301 ORDER BY f.id").fetchall()
assert apl == [(9311, "pagada", 1000), (9312, "pagada", 500), (9313, "parcial", 100)], apl   # 400 + 600 del excedente; 100 a la de marzo
_dif = _d.execute("SELECT COUNT(*) FROM facturas f WHERE ABS(f.total - (SELECT COALESCE(SUM(a.monto),0) FROM aplicaciones_pago a "
                  "WHERE a.factura_id = f.id)) < 0.01 AND f.estado != 'pagada'").fetchone()[0]
assert _dif == 0                                                                                       # estado según lo aplicado
_d.close()
print("migración: pagos viejos con proveedor y aplicados a su factura, el excedente a la siguiente más vieja, montos iguales OK")

# ================================================= descuento general de la factura en % o en $
pd_ = c.post("/api/proveedores", json={"nombre": "Descuentos SRL"}).json()
_lin = [{"descripcion": "Látex 20 l", "cantidad": 2, "precio_unitario": 50000},
        {"descripcion": "Rodillo", "cantidad": 1, "precio_unitario": 27777.78, "descuento": 10}]   # 25.000 con su 10 %
_fd = {"proveedor_id": pd_["id"], "items": _lin, "descuento_tipo": "%", "descuento_valor": 10}
prev = c.post("/api/facturas/previsualizar", json=_fd).json()
assert (prev["subtotal"], prev["descuento"], prev["total"], prev["descuento_tipo"]) == (125000, 12500, 112500, "%"), prev
f10 = c.post("/api/facturas", json=_fd).json()
assert (f10["total"], f10["descuento"], f10["descuento_tipo"], f10["descuento_valor"]) == (112500, 12500, "%", 10), f10
c.post("/api/pagos", json={"factura_id": f10["id"], "monto": 112500, "tipo": "transferencia"})
assert _f(f10["id"])["estado"] == "pagada"
# Cambian las líneas: el 10 % se recalcula solo (sobre el subtotal nuevo) y el saldo/estado cuadran
f10 = c.put(f"/api/facturas/{f10['id']}", json=dict(_fd, items=_lin + [{"descripcion": "Pincel", "cantidad": 1, "precio_unitario": 5000}])).json()
assert (f10["total"], f10["descuento"], f10["descuento_valor"]) == (117000, 13000, 10), f10
assert (f10["estado"], f10["pagado"], f10["saldo"]) == ("parcial", 112500, 4500)
# Pasarlo a $: el importe escrito
f10 = c.put(f"/api/facturas/{f10['id']}", json=dict(_fd, descuento_tipo="$", descuento_valor=30000)).json()
assert (f10["total"], f10["descuento"], f10["descuento_tipo"], f10["estado"]) == (95000, 30000, "$", "pagada"), f10
assert _dpp(pd_["id"])["proveedores"][0]["saldo_a_favor"] == 17500            # lo pagado de más queda a favor
assert c.post("/api/facturas", json=dict(_fd, descuento_valor=120)).status_code == 400
assert c.post("/api/facturas", json=dict(_fd, descuento_valor=-1)).status_code == 400
assert c.post("/api/facturas", json=dict(_fd, descuento_tipo="x")).status_code == 400
# Sin tipo (como antes): `descuento` es un importe en pesos
fv = c.post("/api/facturas", json={"proveedor_id": pd_["id"], "items": _lin, "descuento": 1000}).json()
assert (fv["total"], fv["descuento"], fv["descuento_tipo"], fv["descuento_valor"]) == (124000, 1000, "$", 1000), fv
print("facturas: descuento general en % (sobre el subtotal, se recalcula con las líneas) o en $, saldo y estado cuadran OK")

# Migración: las facturas viejas quedan con descuento en "$" (el importe que tenían) y el mismo total
_mig7 = os.path.join(_tmpdir, "facturas_sin_tipo_descuento.db")
_o = _sq.connect(os.environ["FERRETERIA_DB"]); _d = _sq.connect(_mig7); _o.backup(_d); _o.close()
_d.execute("ALTER TABLE facturas DROP COLUMN descuento_tipo")
_d.execute("ALTER TABLE facturas DROP COLUMN descuento_valor")
_d.execute("INSERT INTO facturas (id, proveedor_id, estado, fecha_emision, total, descuento) VALUES (9401, ?, 'pendiente', '2021-04-01', 16300, 1100)", (pd_["id"],))
_tot = dict(_d.execute("SELECT id, total FROM facturas").fetchall())
_d.commit(); _d.close()
r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=os.path.dirname(os.path.abspath(__file__)),
                   env={**os.environ, "FERRETERIA_DB": _mig7}, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-1500:]
_d = _sq.connect(_mig7)
assert _d.execute("SELECT descuento_tipo, descuento_valor, descuento, total FROM facturas WHERE id = 9401").fetchone() == ("$", 1100, 1100, 16300)
assert dict(_d.execute("SELECT id, total FROM facturas").fetchall()) == _tot                      # ningún total cambió
assert _d.execute("SELECT COUNT(*) FROM facturas WHERE descuento_tipo IS NULL OR descuento_valor IS NULL").fetchone()[0] == 0
_d.close()
print("migración: facturas viejas con descuento en $ (el mismo importe), totales iguales OK")

# Venta de monto alto: se guarda directo (la pantalla ya no pregunta «¿$X? Es bastante más que una venta normal»)
_umbral = c.get("/api/ventas/umbral").json()["umbral"]
_vg = c.post("/api/ventas", json={"descripcion": "Pedido grande", "monto": _umbral * 10, "tipo_pago": "transferencia"})
assert _vg.status_code == 200 and _vg.json()["monto"] == _umbral * 10
_js = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "app.js"), encoding="utf-8").read()
_ventas_js = _js[_js.index("views.ventas = async function"):_js.index("// Cambiar de día")]
assert "montoRaroConfirmado" not in _ventas_js and "/api/ventas/umbral" not in _js   # en Nueva venta no se pregunta
assert "montoRaroConfirmado(m, umbralesMov" in _js                                    # en movimientos de caja, sí
c.delete(f"/api/ventas/{_vg.json()['id']}")
print("venta de monto alto guardada sin confirmación (los movimientos de caja la siguen pidiendo) OK")

# ================================================= llevar facturas y pagos a otra base (la notebook)
_aqui = os.path.dirname(os.path.abspath(__file__))
_json_f = os.path.join(_tmpdir, "facturas-prueba.json")
_corre = lambda script, db, *a: subprocess.run([sys.executable, script, *a], cwd=_aqui, capture_output=True, encoding="utf-8",  # noqa: E731
                                              env={**os.environ, "FERRETERIA_DB": db, "PYTHONIOENCODING": "utf-8"})
r = _corre("exportar_facturas.py", os.environ["FERRETERIA_DB"], _json_f)
assert r.returncode == 0, r.stderr[-1500:]
_orig = _sq.connect(os.environ["FERRETERIA_DB"])
_q_fact = ("SELECT p.nombre, f.fecha_emision, f.total, f.descuento_tipo, f.descuento_valor, f.estado, "
           "ROUND(COALESCE((SELECT SUM(a.monto) FROM aplicaciones_pago a WHERE a.factura_id = f.id), 0), 2), "
           "(SELECT COUNT(*) FROM items_producto i WHERE i.factura_id = f.id) "
           "FROM facturas f JOIN proveedores p ON p.id = f.proveedor_id ORDER BY 1, 2, 3, 6, 7")
_q_pag = "SELECT p.nombre, g.fecha, g.monto, g.monto_efectivo, g.monto_transferencia FROM pagos g JOIN proveedores p ON p.id = g.proveedor_id ORDER BY 1, 2, 3"
_f_orig, _p_orig = _orig.execute(_q_fact).fetchall(), _orig.execute(_q_pag).fetchall()
_prods_orig = _orig.execute("SELECT COUNT(*) FROM productos").fetchone()[0]
_orig.close()
# a una base nueva (sin facturas ni pagos): quedan iguales, con su estado y lo aplicado de cada una
_dest = os.path.join(_tmpdir, "notebook.db")
r = _corre("importar_facturas.py", _dest, _json_f, "--si")
assert r.returncode == 0 and "Listo:" in r.stdout, (r.stdout[-1500:], r.stderr[-1500:])
_d = _sq.connect(_dest)
assert _d.execute(_q_fact).fetchall() == _f_orig
assert _d.execute(_q_pag).fetchall() == _p_orig
assert _d.execute("SELECT COUNT(*) FROM productos").fetchone()[0] == 0          # las listas no se tocan
assert _d.execute("SELECT COUNT(*) FROM ventas").fetchone()[0] == 0
_d.close()
assert any(f.startswith("ferreteria-antes-de-importar-facturas") for f in os.listdir(os.path.join(_tmpdir, "backups")))
# otra vez: no duplica nada
r = _corre("importar_facturas.py", _dest, _json_f, "--si")
assert r.returncode == 0 and "No hay nada para importar" in r.stdout, r.stdout[-800:]
_d = _sq.connect(_dest)
assert len(_d.execute(_q_fact).fetchall()) == len(_f_orig) and len(_d.execute(_q_pag).fetchall()) == len(_p_orig)
_d.close()
# archivo dañado: no cambia nada
_mal = os.path.join(_tmpdir, "facturas-mal.json")
_txt = open(_json_f, encoding="utf-8").read()
_i = _txt.index('"total": ', _txt.index('"facturas"'))
open(_mal, "w", encoding="utf-8").write(_txt[:_i] + '"total": 1' + _txt[_i + 9:])   # un total cambiado (el hash no coincide)
r = _corre("importar_facturas.py", _dest, _mal, "--si")
assert r.returncode == 1 and "dañado" in r.stdout
# en una base con una factura cargada a mano igual (mismo proveedor, fecha y total): no se duplica, el proveedor
# con otro nombre («Sur (Juan)» → «Sur») se reconoce, y la caja cerrada del día de un pago queda desactualizada
_dest2 = os.path.join(_tmpdir, "notebook2.db")
_o = _sq.connect(os.environ["FERRETERIA_DB"]); _d = _sq.connect(_dest2); _o.backup(_d); _o.close()
_d.execute("DELETE FROM aplicaciones_pago"); _d.execute("DELETE FROM pagos")
_igual = _d.execute("SELECT f.id FROM facturas f JOIN proveedores p ON p.id = f.proveedor_id WHERE p.nombre = 'Pinturas Andes' "
                    "ORDER BY f.fecha_emision LIMIT 1").fetchone()[0]
_d.execute("DELETE FROM items_producto WHERE factura_id IN (SELECT id FROM facturas WHERE id != ?)", (_igual,))
_d.execute("DELETE FROM facturas WHERE id != ?", (_igual,))
_d.execute("UPDATE facturas SET estado = 'pendiente'")
_d.execute("UPDATE proveedores SET nombre = 'Bulonera Sur (Juan)' WHERE nombre = 'Bulonera Sur'")
_d.execute("DELETE FROM cierres_caja")
_d.execute("INSERT INTO cierres_caja (dia, esperado, contado, diferencia, queda, creado, vigente, desactualizado) "
           "VALUES (?, 0, 0, 0, 0, ?, 1, 0)", (date.today().isoformat(), _dt.now().isoformat(sep=" ")))
_d.execute("DELETE FROM ajustes WHERE clave = 'facturas_importadas'")
_d.commit(); _d.close()
r = _corre("importar_facturas.py", _dest2, _json_f, "--si")
assert r.returncode == 0 and "Ya hay acá 1 factura(s) igual(es)" in r.stdout and "OJO" in r.stdout, r.stdout[-2000:]
assert "«Bulonera Sur» va al proveedor que acá se llama «Bulonera Sur (Juan)»" in r.stdout, r.stdout[-2000:]
_d = _sq.connect(_dest2)
assert _d.execute("SELECT COUNT(*) FROM proveedores WHERE nombre = 'Bulonera Sur'").fetchone()[0] == 0
assert _d.execute("SELECT COUNT(*) FROM facturas").fetchone()[0] == len(_f_orig)                 # la igual no se duplicó
assert _d.execute("SELECT estado FROM facturas WHERE id = ?", (_igual,)).fetchone()[0] == "parcial"  # y le llegó su pago
assert _d.execute("SELECT desactualizado FROM cierres_caja").fetchone()[0] == 1
assert len(_d.execute(_q_pag).fetchall()) == len(_p_orig)                                          # todos los pagos
_d.close()
print("facturas y pagos a otra base: exportar e importar iguales (estado y aplicado), sin duplicar, archivo dañado, factura ya cargada a mano, proveedor con otro nombre y cierre desactualizado OK")

print("\nSMOKE TEST OK  (base temporal:", os.environ["FERRETERIA_DB"] + ")")
