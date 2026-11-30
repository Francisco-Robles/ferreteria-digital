"""Modelos ORM (tablas de la base).

Diseño actual del sistema:
- NO hay control de stock ni productos propios del negocio: todos los
  `Producto` pertenecen a la lista de un `Proveedor`.
- Una `Venta` es un texto libre (qué se llevó el cliente) + monto + forma de pago.
- `ItemProducto` es una línea (producto + cantidad + precio) de un Pedido,
  una Factura o una Deuda.
- `InformeImportacion` / `CambioImportacion` guardan qué cambió cada vez que
  se vuelve a cargar la lista de un proveedor (nuevos, aumentos, bajas...).
- `Faltante` es un producto que falta en el local, con hasta 3 proveedores
  posibles a quienes pedirlo.
"""
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


class Categoria(Base):
    """Categoría de la lista de UN proveedor: cada proveedor agrupa sus productos a su
    manera, así que dos proveedores pueden tener una "Tuercas" cada uno (son distintas)."""
    __tablename__ = "categorias"
    __table_args__ = (UniqueConstraint("proveedor_id", "nombre", name="uq_categoria_proveedor_nombre"),)

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    proveedor_id = Column(Integer, ForeignKey("proveedores.id"), nullable=True, index=True)

    productos = relationship("Producto", back_populates="categoria")


class Proveedor(Base):
    __tablename__ = "proveedores"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False, index=True)
    contacto = Column(String, nullable=True)
    # Cómo se lee su lista (clave de app/services/parsers). Vacío = automático.
    formato_lista = Column(String, nullable=True)

    productos = relationship(
        "Producto", back_populates="proveedor", cascade="all, delete-orphan"
    )


class Producto(Base):
    """Producto de la lista de un proveedor."""

    __tablename__ = "productos"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False, index=True)
    marca = Column(String, index=True)
    categoria_id = Column(Integer, ForeignKey("categorias.id"), nullable=True)
    subcategoria = Column(String, nullable=True)
    precio = Column(Float, default=0)
    proveedor_id = Column(Integer, ForeignKey("proveedores.id"), nullable=True)
    descuento = Column(Float, default=0)  # % de descuento del proveedor
    codigo = Column(String, nullable=True)
    # A qué corresponde el precio: "unidad", "ciento", "kg", "caja x 12"... (vacío = por unidad)
    unidad = Column(String, nullable=True)

    categoria = relationship("Categoria", back_populates="productos")
    proveedor = relationship("Proveedor", back_populates="productos")


class Cliente(Base):
    __tablename__ = "clientes"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False, index=True)
    contacto = Column(String, nullable=True)


class ItemProducto(Base):
    """Una línea de un pedido, factura o deuda.

    Puede ser un producto de la lista de un proveedor (`producto_id`) o texto
    libre (`descripcion`), porque el cliente se lleva cosas que quizá no están
    en ninguna lista. Si tiene las dos cosas, `descripcion` es lo que se muestra.
    """

    __tablename__ = "items_producto"

    id = Column(Integer, primary_key=True, index=True)
    producto_id = Column(Integer, ForeignKey("productos.id"), nullable=True)
    descripcion = Column(String, nullable=True)
    cantidad = Column(Integer, default=1)
    precio_unitario = Column(Float, default=0)
    descuento = Column(Float, default=0)  # % de descuento sobre esta línea

    # Una línea pertenece a UNO de estos documentos
    pedido_id = Column(Integer, ForeignKey("pedidos.id"), nullable=True)
    factura_id = Column(Integer, ForeignKey("facturas.id"), nullable=True)
    deuda_id = Column(Integer, ForeignKey("deudas.id"), nullable=True)

    # Solo en deudas: el día que se lo llevó (una deuda se arma en varios días)
    fecha = Column(Date, nullable=True)
    # Solo en deudas: la línea ya se cobró (botón "Cobrar" por producto) y con qué venta
    pagado = Column(Boolean, default=False)
    venta_id = Column(Integer, ForeignKey("ventas.id"), nullable=True)

    producto = relationship("Producto")
    venta = relationship("Venta")

    @property
    def fecha_cobro(self):
        return self.venta.fecha if self.venta is not None else None


class Venta(Base):
    """Venta anotada a mano: qué se llevó + cuánto pagó + cómo pagó."""

    __tablename__ = "ventas"

    id = Column(Integer, primary_key=True, index=True)
    # Texto libre con lo que se llevó el cliente (o "Deuda + <cliente>" en un cobro)
    descripcion = Column(String, nullable=True)
    monto = Column(Float, default=0)
    fecha = Column(DateTime, default=datetime.now, index=True)
    # efectivo | transferencia | debito | credito | mixto (dos o más formas)
    tipo_pago = Column(String, default="efectivo")
    # Cuánto entró por cada forma (en una venta de una sola forma, todo va a esa)
    monto_efectivo = Column(Float, default=0)
    monto_transferencia = Column(Float, default=0)
    monto_debito = Column(Float, default=0)
    monto_credito = Column(Float, default=0)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True)
    # Si la venta es el cobro de una deuda ("Deuda + cliente"): de cuál. Borrar la
    # venta revierte ese cobro.
    deuda_id = Column(Integer, ForeignKey("deudas.id"), nullable=True)
    # Marca propia de "esto es un cobro de deuda, no un cliente comprando": no cuenta
    # para el promedio por cliente ni la cantidad de clientes. (Los cobros viejos no
    # tienen deuda_id: la migración los marcó por la descripción "Deuda + ...".)
    es_cobro_deuda = Column(Boolean, default=False)
    # Clave que manda la pantalla con cada envío: si llega dos veces la misma (doble
    # toque, reintento con conexión lenta), se registra una sola venta
    clave_envio = Column(String, nullable=True, unique=True)
    # Cuándo se CARGÓ (aparte de `fecha`, que es cuándo pasó: puede ser de otro día)
    registrada_en = Column(DateTime, default=datetime.now)

    cliente = relationship("Cliente")
    # Si es el cobro de un trabajo entero: cuánto fue a cada deuda
    repartos = relationship("CobroReparto", viewonly=True)

    @property
    def deshace_cobro(self) -> bool:
        """¿Borrarla revierte un cobro en alguna deuda?"""
        return bool(self.deuda_id) or bool(self.repartos)


class Deuda(Base):
    """Lo que un cliente se llevó sin pagar.

    - `total`: lo adeudado en total (productos + importe cargado sin detalle).
    - `cobrado`: suma de los cobros (cada cobro es además una Venta).
    - `monto`: el SALDO = total - cobrado (nunca negativo). Se recalcula en cada
      cambio; se mantiene como columna porque es lo que usa todo lo demás.
    Agregar o quitar productos mueve `total`; lo ya cobrado no se toca.
    """

    __tablename__ = "deudas"

    id = Column(Integer, primary_key=True, index=True)
    monto = Column(Float, default=0)  # saldo
    total = Column(Float, default=0)
    cobrado = Column(Float, default=0)
    nota = Column(String, nullable=True)  # texto corto: "paga el viernes"
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    estado = Column(Boolean, default=False)  # False = pendiente, True = pagada
    fecha = Column(DateTime, default=datetime.now)
    # Cuándo quedó saldada (el saldo llegó a 0). Se borra si vuelve a tener saldo.
    # Vacía en una pagada = "sin dato" (deudas viejas sin cobros vinculados).
    fecha_saldada = Column(DateTime, nullable=True)
    # "Trabajo / a nombre de": el mismo cliente fía para distintas obras ("Juancito", "Pepito")
    trabajo = Column(String, nullable=True)
    # Deuda vieja (del cuaderno) cargada con su saldo de hoy: lo pagado antes no son ventas
    anterior_al_sistema = Column(Boolean, default=False, server_default="0")
    registrada_en = Column(DateTime, default=datetime.now)   # cuándo se cargó

    cliente = relationship("Cliente")
    productos = relationship(
        "ItemProducto", cascade="all, delete-orphan", foreign_keys="ItemProducto.deuda_id"
    )
    # Cobros propios (ventas "Deuda + cliente" con deuda_id) y partes de cobros de un trabajo entero
    cobros_directos = relationship("Venta", foreign_keys="Venta.deuda_id", viewonly=True, order_by="Venta.fecha")
    repartos = relationship("CobroReparto", viewonly=True)

    @property
    def cobros(self) -> list[dict]:
        """Todos los cobros de la deuda, del más viejo al más nuevo (de un cobro de un
        trabajo entero, solo la parte que le tocó a esta deuda)."""
        lista = [{"id": v.id, "fecha": v.fecha, "monto": v.monto, "tipo_pago": v.tipo_pago,
                  "registrada_en": v.registrada_en, "compartido": False} for v in self.cobros_directos]
        lista += [{"id": r.venta.id, "fecha": r.venta.fecha, "monto": r.monto, "tipo_pago": r.venta.tipo_pago,
                   "registrada_en": r.venta.registrada_en, "compartido": True}
                  for r in self.repartos if r.venta is not None]
        return sorted(lista, key=lambda c: c["fecha"] or datetime.min)

    @property
    def dias_para_saldar(self):
        """Días corridos desde la deuda hasta que se saldó (0 = el mismo día)."""
        if not self.estado or self.fecha_saldada is None or self.fecha is None:
            return None
        return max(0, (self.fecha_saldada.date() - self.fecha.date()).days)

    @property
    def dias_abierta(self):
        """Antigüedad de una deuda pendiente, en días corridos."""
        if self.estado or self.fecha is None:
            return None
        return max(0, (date.today() - self.fecha.date()).days)


class Factura(Base):
    """Factura de compra a un proveedor."""

    __tablename__ = "facturas"

    id = Column(Integer, primary_key=True, index=True)
    proveedor_id = Column(Integer, ForeignKey("proveedores.id"))
    estado = Column(String, default="pendiente")  # pendiente | pagada | parcial
    fecha_emision = Column(Date, default=date.today)
    fecha_vencimiento = Column(Date, nullable=True)
    total = Column(Float, default=0)
    descuento = Column(Float, default=0)  # descuento general en PESOS (el importe que resulta)
    # Cómo se cargó el descuento general: "%" (sobre el subtotal de las líneas, después del
    # descuento de cada una) o "$" (un importe). `descuento_valor` es lo que se escribió.
    descuento_tipo = Column(String, default="%")
    descuento_valor = Column(Float, default=0)

    proveedor = relationship("Proveedor")
    productos = relationship(
        "ItemProducto", cascade="all, delete-orphan", foreign_keys="ItemProducto.factura_id"
    )
    # Pagos hechos A ESTA factura (el "+ Pago" de la factura). Lo que de verdad la paga son
    # las aplicaciones: de esos pagos y de pagos al proveedor (o sobrantes de otras facturas).
    pagos_directos = relationship("Pago", back_populates="factura")
    aplicaciones = relationship("AplicacionPago", back_populates="factura", cascade="all, delete-orphan")

    @property
    def pagado(self) -> float:
        return round(sum(a.monto or 0 for a in self.aplicaciones), 2)

    @property
    def saldo(self) -> float:
        return max(0.0, round((self.total or 0) - self.pagado, 2))


class Pago(Base):
    """Pago a un proveedor: a una factura (`factura_id`) o "a cuenta" del proveedor.
    Cuánto paga de cada factura lo dicen sus aplicaciones (ver services/imputacion.py);
    lo que no se aplicó a ninguna es saldo a favor del proveedor. En la caja y el
    historial cuenta una sola vez, por su `monto`."""
    __tablename__ = "pagos"

    id = Column(Integer, primary_key=True, index=True)
    proveedor_id = Column(Integer, ForeignKey("proveedores.id"), index=True)   # obligatorio (lo controla la API)
    factura_id = Column(Integer, ForeignKey("facturas.id"), nullable=True)     # None = pago al proveedor
    tipo = Column(String, default="efectivo")  # efectivo | transferencia | mixto
    monto = Column(Float, default=0)
    # Reparto del pago (como en Ventas): en un pago mixto van los dos
    monto_efectivo = Column(Float, default=0)
    monto_transferencia = Column(Float, default=0)
    fecha = Column(DateTime, default=datetime.now)           # cuándo se pagó (puede ser otro día)
    registrada_en = Column(DateTime, default=datetime.now)   # cuándo se cargó

    factura = relationship("Factura", back_populates="pagos_directos")
    proveedor = relationship("Proveedor")
    aplicaciones = relationship("AplicacionPago", back_populates="pago", cascade="all, delete-orphan")

    @property
    def aplicado(self) -> float:
        return round(sum(a.monto or 0 for a in self.aplicaciones), 2)

    @property
    def sin_aplicar(self) -> float:
        """Lo que todavía no pagó ninguna factura: saldo a favor del proveedor."""
        return max(0.0, round((self.monto or 0) - self.aplicado, 2))


class AplicacionPago(Base):
    """Cuánto de un pago se aplicó a una factura."""
    __tablename__ = "aplicaciones_pago"

    id = Column(Integer, primary_key=True, index=True)
    pago_id = Column(Integer, ForeignKey("pagos.id"), index=True, nullable=False)
    factura_id = Column(Integer, ForeignKey("facturas.id"), index=True, nullable=False)
    monto = Column(Float, nullable=False)

    pago = relationship("Pago", back_populates="aplicaciones")
    factura = relationship("Factura", back_populates="aplicaciones")


class Pedido(Base):
    """Pedido a un proveedor."""

    __tablename__ = "pedidos"

    id = Column(Integer, primary_key=True, index=True)
    proveedor_id = Column(Integer, ForeignKey("proveedores.id"))
    total = Column(Float, default=0)
    descuento = Column(Float, default=0)  # descuento ($) sobre el total del pedido
    fecha = Column(Date, default=date.today)
    estado = Column(String, default="pendiente")  # pendiente | recibido

    proveedor = relationship("Proveedor")
    productos = relationship(
        "ItemProducto", cascade="all, delete-orphan", foreign_keys="ItemProducto.pedido_id"
    )


# ---------------------------------------------------------------------------
# Informes de cambios al recargar la lista de un proveedor
# ---------------------------------------------------------------------------
class InformeImportacion(Base):
    """Resumen de una carga de lista: qué cambió respecto de lo que había."""

    __tablename__ = "informes_importacion"

    id = Column(Integer, primary_key=True, index=True)
    proveedor_id = Column(Integer, ForeignKey("proveedores.id"), index=True)
    fecha = Column(DateTime, default=datetime.now, index=True)
    archivo = Column(String, nullable=True)
    primera_carga = Column(Boolean, default=False)  # True = el proveedor no tenía lista
    # Si los cambios vinieron de una factura (alta/actualización de productos al guardarla)
    factura_id = Column(Integer, ForeignKey("facturas.id"), nullable=True)

    total_lista = Column(Integer, default=0)   # productos en el archivo
    nuevos = Column(Integer, default=0)
    aumentos = Column(Integer, default=0)
    bajas = Column(Integer, default=0)
    sin_cambios = Column(Integer, default=0)
    no_figuran = Column(Integer, default=0)    # estaban antes y no vienen en la lista nueva
    aumento_promedio = Column(Float, default=0)  # % promedio entre los que subieron
    baja_promedio = Column(Float, default=0)     # % promedio entre los que bajaron
    # Deshacer: la importación guardó lo necesario (ImportacionProducto) y si ya se deshizo
    con_respaldo = Column(Boolean, default=False)
    deshecho = Column(Boolean, default=False)
    deshecho_en = Column(DateTime, nullable=True)

    proveedor = relationship("Proveedor")


class ImportacionProducto(Base):
    """Para deshacer una importación: un producto que creó o que modificó (con sus
    valores de antes, en JSON)."""

    __tablename__ = "importacion_productos"

    id = Column(Integer, primary_key=True, index=True)
    informe_id = Column(Integer, ForeignKey("informes_importacion.id"), index=True, nullable=False)
    producto_id = Column(Integer, index=True, nullable=False)
    accion = Column(String, nullable=False)   # creado | modificado
    antes = Column(String, nullable=True)     # JSON con los campos que tocó la importación


class CambioImportacion(Base):
    """Una línea del informe: un producto nuevo, que subió, bajó o ya no figura."""

    __tablename__ = "cambios_importacion"

    id = Column(Integer, primary_key=True, index=True)
    informe_id = Column(Integer, ForeignKey("informes_importacion.id"), index=True)
    tipo = Column(String, index=True)  # nuevo | aumento | baja | no_figura
    nombre = Column(String)
    marca = Column(String, nullable=True)
    codigo = Column(String, nullable=True)
    precio_anterior = Column(Float, nullable=True)
    precio_nuevo = Column(Float, nullable=True)
    variacion = Column(Float, nullable=True)  # % de cambio de precio


# ---------------------------------------------------------------------------
# Faltantes (productos que hay que reponer; el stock se controla a mano)
# ---------------------------------------------------------------------------
faltante_proveedor = Table(
    "faltante_proveedor",
    Base.metadata,
    Column("faltante_id", Integer, ForeignKey("faltantes.id"), primary_key=True),
    Column("proveedor_id", Integer, ForeignKey("proveedores.id"), primary_key=True),
)


class Faltante(Base):
    __tablename__ = "faltantes"

    id = Column(Integer, primary_key=True, index=True)
    descripcion = Column(String, nullable=False)   # qué producto falta
    nota = Column(String, nullable=True)           # cantidad, medida, urgencia...
    fecha = Column(DateTime, default=datetime.now)
    estado = Column(String, default="pendiente")   # pendiente | pedido | entregado

    # Hasta 3 proveedores a los que se les puede pedir
    proveedores = relationship(
        "Proveedor", secondary=faltante_proveedor, backref="faltantes"
    )


# ---------------------------------------------------------------------------
# Precios de venta al público (listas propias del negocio: PPN, PVC, Fusion...)
# Nada que ver con las listas de los proveedores. Todo genérico y editable:
#   lista -> bloques (tablas) -> columnas (medidas) x filas (piezas) -> celdas (precio)
# Celda que no existe (o sin precio) = esa medida no existe.  Precio 0 = a definir.
# ---------------------------------------------------------------------------
class ListaPrecios(Base):
    __tablename__ = "listas_precios"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False, unique=True)
    orden = Column(Integer, default=0)
    nota = Column(String, nullable=True)
    actualizada = Column(DateTime, nullable=True)  # última modificación (cualquier cambio)
    # Las que crea seed_precios_venta.py llevan su nombre de origen ("PPN"...): así el
    # script las reconoce aunque se renombren. Las creadas a mano: NULL (no las toca).
    clave_seed = Column(String, nullable=True)

    bloques = relationship("BloquePrecios", back_populates="lista", cascade="all, delete-orphan",
                           order_by="BloquePrecios.orden")


class BloquePrecios(Base):
    """Una tabla de la lista ("Accesorios", "Reducciones", "Varios"...).
    Un bloque simple (cosas sueltas) es un bloque con una sola columna "Precio"."""

    __tablename__ = "bloques_precios"

    id = Column(Integer, primary_key=True, index=True)
    lista_id = Column(Integer, ForeignKey("listas_precios.id"), index=True, nullable=False)
    titulo = Column(String, nullable=False)
    encabezado_columnas = Column(String, nullable=True)  # ej. "Diámetro (mm)", "Pulgadas"
    orden = Column(Integer, default=0)

    lista = relationship("ListaPrecios", back_populates="bloques")
    columnas = relationship("ColumnaPrecios", back_populates="bloque", cascade="all, delete-orphan",
                            order_by="ColumnaPrecios.orden")
    filas = relationship("FilaPrecios", back_populates="bloque", cascade="all, delete-orphan",
                         order_by="FilaPrecios.orden")


class ColumnaPrecios(Base):
    __tablename__ = "columnas_precios"

    id = Column(Integer, primary_key=True, index=True)
    bloque_id = Column(Integer, ForeignKey("bloques_precios.id"), index=True, nullable=False)
    titulo = Column(String, nullable=False)  # "½", "40", "25 x 20", "largo", "Precio"
    orden = Column(Integer, default=0)

    bloque = relationship("BloquePrecios", back_populates="columnas")
    celdas = relationship("CeldaPrecios", back_populates="columna", cascade="all, delete-orphan")


class FilaPrecios(Base):
    __tablename__ = "filas_precios"

    id = Column(Integer, primary_key=True, index=True)
    bloque_id = Column(Integer, ForeignKey("bloques_precios.id"), index=True, nullable=False)
    nombre = Column(String, nullable=False)  # "Codo HH"
    nota = Column(String, nullable=True)
    orden = Column(Integer, default=0)

    bloque = relationship("BloquePrecios", back_populates="filas")
    celdas = relationship("CeldaPrecios", back_populates="fila", cascade="all, delete-orphan")


class CeldaPrecios(Base):
    __tablename__ = "celdas_precios"
    __table_args__ = (UniqueConstraint("fila_id", "columna_id", name="uq_celda_fila_columna"),)

    id = Column(Integer, primary_key=True, index=True)
    fila_id = Column(Integer, ForeignKey("filas_precios.id"), index=True, nullable=False)
    columna_id = Column(Integer, ForeignKey("columnas_precios.id"), index=True, nullable=False)
    precio = Column(Float, nullable=True)  # None = sin precio (no existe); 0 = a definir
    nota = Column(String, nullable=True)

    fila = relationship("FilaPrecios", back_populates="celdas")
    columna = relationship("ColumnaPrecios", back_populates="celdas")


class Ajuste(Base):
    """Configuración guardada en la base (clave -> valor). Por ahora: el PIN para
    entrar desde el celular (hasheado) y la clave con la que se firman las cookies."""
    __tablename__ = "ajustes"

    clave = Column(String, primary_key=True)
    valor = Column(String, nullable=True)


class Aviso(Base):
    """Nota de un día para otro ("📌 Avisos del día" en el Inicio): aparece desde
    `fecha_para` y sigue apareciendo hasta que se marca como hecha."""
    __tablename__ = "avisos"

    id = Column(Integer, primary_key=True, index=True)
    texto = Column(String, nullable=False)                 # hasta 300 caracteres
    fecha_para = Column(Date, nullable=False, index=True)  # el día en que tiene que aparecer
    hecho = Column(Boolean, default=False, index=True)
    creado = Column(DateTime, default=datetime.now)
    hecho_en = Column(DateTime, nullable=True)


# ---------------------------------------------------------------------------
# Caja: movimientos que no son ventas y cierres
# ---------------------------------------------------------------------------
class CategoriaGasto(Base):
    """Categorías de gastos del negocio (editables): Servicios, Flete, Limpieza..."""
    __tablename__ = "categorias_gasto"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False, unique=True)
    activa = Column(Boolean, default=True)   # una usada no se borra: se desactiva


class MovimientoCaja(Base):
    """Plata que entra o sale y NO es una venta (no suma a lo vendido ni a las métricas
    de ventas): fondo inicial, ingreso vario, gasto del negocio, retiro del dueño o
    cambio de dinero (efectivo por transferencia o al revés)."""
    __tablename__ = "movimientos_caja"

    id = Column(Integer, primary_key=True, index=True)
    fecha = Column(DateTime, default=datetime.now, index=True)
    tipo = Column(String, nullable=False, index=True)   # fondo | ingreso | gasto | retiro | cambio
    # efectivo | transferencia; en un cambio, el sentido: entra_efectivo ("me dio efectivo,
    # le transferí") o sale_efectivo ("me transfirió, le di efectivo")
    forma = Column(String, nullable=False)
    monto = Column(Float, nullable=False)
    categoria_id = Column(Integer, ForeignKey("categorias_gasto.id"), nullable=True)   # solo gastos
    nota = Column(String, nullable=True)
    clave_envio = Column(String, nullable=True, unique=True)   # contra el doble envío
    registrada_en = Column(DateTime, default=datetime.now)      # cuándo se cargó

    categoria = relationship("CategoriaGasto")


class CierreCaja(Base):
    """Cierre de caja de un día: efectivo esperado, contado, diferencia y lo que quedó
    en la caja para el día siguiente. Se puede volver a cerrar: queda el último como
    vigente y los anteriores en el historial."""
    __tablename__ = "cierres_caja"

    id = Column(Integer, primary_key=True, index=True)
    dia = Column(Date, nullable=False, index=True)
    esperado = Column(Float, nullable=False)
    contado = Column(Float, nullable=False)
    diferencia = Column(Float, nullable=False)    # contado - esperado (+ sobrante, - faltante)
    queda = Column(Float, default=0)              # lo que quedó en la caja (fondo propuesto para el día siguiente)
    nota = Column(String, nullable=True)
    creado = Column(DateTime, default=datetime.now)
    vigente = Column(Boolean, default=True)
    # Después de cerrar se registró algo de ese día (una venta, un cobro, un pago...):
    # el cierre quedó desactualizado hasta que se vuelva a cerrar
    desactualizado = Column(Boolean, default=False, server_default="0")


class CobroReparto(Base):
    """Parte de un cobro de un trabajo entero ("todo lo de Juancito") que fue a una deuda.
    El cobro es UNA venta "Deuda + cliente (trabajo)"; acá queda cuánto saldó de cada
    deuda, para poder revertirlo si se borra la venta."""
    __tablename__ = "cobros_repartidos"

    id = Column(Integer, primary_key=True, index=True)
    venta_id = Column(Integer, ForeignKey("ventas.id"), nullable=False, index=True)
    deuda_id = Column(Integer, ForeignKey("deudas.id"), nullable=False, index=True)
    monto = Column(Float, nullable=False)

    venta = relationship("Venta")
