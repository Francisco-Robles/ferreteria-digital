# Ferretería Digital

Sistema de mostrador para una ferretería y pinturería de barrio, hecho para reemplazar cuadernos y planillas sueltas. Lo desarrollé yo para el negocio familiar y se usa en el día a día.

> Este repositorio es una versión **sin datos reales**: no incluye la base del negocio, las listas de precios de los proveedores ni deudas o facturas. Para probarlo hay datos de ejemplo (`seed.py`).

## Qué resuelve

- **Ventas del día y caja:** registro de ventas con pago en efectivo, transferencia o mixto, movimientos de caja y resumen diario.
- **Listas de precios de proveedores:** importa listas en Excel y PDF, con un lector propio para cada formato, y muestra qué cambió cuando un proveedor manda una lista nueva.
- **Pedidos y faltantes:** lista de productos a reponer y armado de pedidos a proveedores, con descuentos.
- **Facturas y pagos a proveedores:** cuánto se le debe a cada uno y a qué factura se aplicó cada pago.
- **Deudas de clientes:** cuentas corrientes y cobros.
- **Métricas:** ventas por día, semana y hora, promedios y comparaciones.
- **Uso desde el celular:** se abre en la red WiFi del negocio con PIN (guardado con hash) y código QR.
- **Respaldos** automáticos de la base.

El stock se lleva por fuera del sistema (decisión de diseño del negocio).

## Tecnologías

- **Backend:** Python, FastAPI, SQLAlchemy
- **Base de datos:** SQLite
- **Frontend:** HTML, CSS y JavaScript, sin frameworks
- **Importación:** openpyxl, xlrd y pdfplumber
- **Escritorio:** pywebview (ventana nativa)
- **Tests:** `smoke_test.py` (API de punta a punta sobre una base temporal) y `test_parsers.py` (lectores de listas)

## Cómo probarlo

```bash
pip install -r requirements.txt
python seed.py          # carga proveedores, productos y ventas de ejemplo
python run.py           # ventana de escritorio
```

Para verlo solo en el navegador:

```bash
uvicorn app.main:app --reload
# http://127.0.0.1:8000
```

Tests:

```bash
python test_parsers.py
python smoke_test.py
```

## Estructura

```
app/
  routers/    # endpoints de la API (ventas, caja, proveedores, facturas, deudas, métricas...)
  services/   # lógica de negocio y lectores de listas (parsers/)
  models.py   # modelos SQLAlchemy
frontend/     # interfaz web
docs/MANUAL.md  # manual completo de uso y decisiones de diseño
```

## Documentación

El manual completo, con todas las secciones y las reglas del negocio, está en [`docs/MANUAL.md`](docs/MANUAL.md).
