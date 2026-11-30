"""Carga datos de ejemplo para probar el sistema en una base NUEVA.

    python seed.py

Crea dos proveedores con una lista corta cada uno, un par de ventas y un
faltante. No lo corras sobre la base real del negocio: mezclaría datos de
ejemplo con los verdaderos.
"""
from datetime import datetime, timedelta

from app import models
from app.database import Base, SessionLocal, engine

Base.metadata.create_all(bind=engine)
db = SessionLocal()

if db.query(models.Proveedor).count() or db.query(models.Venta).count():
    db.close()
    raise SystemExit("La base ya tiene datos: no se cargan ejemplos encima.")

norte = models.Proveedor(nombre="Distribuidora Norte", contacto="011-4444-1111")
sur = models.Proveedor(nombre="Mayorista Sur", contacto="011-5555-2222")
db.add_all([norte, sur])
db.flush()

LISTAS = {
    norte: [
        ("N-100", "Martillo carpintero 20 oz", "Stanley", 8500),
        ("N-101", "Taladro percutor 650W", "Bosch", 92000),
        ("N-102", "Abrazadera a cremallera 12-22", "Perfecto", 580),
        ("N-103", "Cinta aisladora 10 m negra", "3M", 950),
    ],
    sur: [
        ("S-200", "Martillo carpintero 20 oz", "Bahco", 8100),
        ("S-201", "Taladro percutor 650W", "Black+Decker", 88500),
        ("S-202", "Abrazadera a cremallera 12-22", "Genérica", 540),
        ("S-203", "Caño PVC 110 mm x 4 m", "Tigre", 14200),
    ],
}
for proveedor, productos in LISTAS.items():
    for codigo, nombre, marca, precio in productos:
        db.add(models.Producto(
            codigo=codigo, nombre=nombre, marca=marca, precio=precio, proveedor_id=proveedor.id,
        ))

ahora = datetime.now()
db.add_all([
    models.Venta(descripcion="2 abrazaderas 12-22 y 1 cinta aisladora", monto=2500,
                 tipo_pago="efectivo", monto_efectivo=2500, fecha=ahora - timedelta(hours=2)),
    models.Venta(descripcion="Taladro percutor", monto=120000, tipo_pago="mixto",
                 monto_efectivo=50000, monto_transferencia=70000, fecha=ahora - timedelta(hours=1)),
    models.Venta(descripcion="3 m de caño PVC 110", monto=14000, tipo_pago="transferencia",
                 monto_transferencia=14000, fecha=ahora - timedelta(days=1)),
])

db.add(models.Faltante(descripcion="Abrazadera 12-22", nota="x50", proveedores=[norte, sur]))

db.commit()
db.close()
print("Datos de ejemplo cargados OK")
