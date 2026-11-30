"""Esquemas Pydantic para validar la entrada y dar forma a la salida de la API."""
from __future__ import annotations

from datetime import date, datetime, time
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, field_validator


# ---------- Categoria ----------
class CategoriaBase(BaseModel):
    nombre: str


class CategoriaCreate(CategoriaBase):
    proveedor_id: Optional[int] = None   # obligatorio: las categorías son de cada proveedor


class Categoria(CategoriaBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proveedor_id: Optional[int] = None


# ---------- Proveedor ----------
class ProveedorBase(BaseModel):
    nombre: str
    contacto: Optional[str] = None
    formato_lista: Optional[str] = None  # clave del parser de su lista (vacío = automático)


class ProveedorCreate(ProveedorBase):
    pass


class Proveedor(ProveedorBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# ---------- Producto ----------
class ProductoBase(BaseModel):
    nombre: str
    marca: Optional[str] = None
    categoria_id: Optional[int] = None
    subcategoria: Optional[str] = None
    precio: float = 0
    proveedor_id: Optional[int] = None
    descuento: float = 0
    codigo: Optional[str] = None
    unidad: Optional[str] = None  # a qué corresponde el precio: unidad, ciento, kg...


class ProductoCreate(ProductoBase):
    pass


class ProductoUpdate(BaseModel):
    nombre: Optional[str] = None
    marca: Optional[str] = None
    categoria_id: Optional[int] = None
    subcategoria: Optional[str] = None
    precio: Optional[float] = None
    proveedor_id: Optional[int] = None
    descuento: Optional[float] = None
    unidad: Optional[str] = None
    codigo: Optional[str] = None


class Producto(ProductoBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    categoria: Optional[Categoria] = None
    proveedor: Optional[Proveedor] = None


# ---------- Cliente ----------
class ClienteBase(BaseModel):
    nombre: str
    contacto: Optional[str] = None


class ClienteCreate(ClienteBase):
    pass


class Cliente(ClienteBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# ---------- ItemProducto ----------
class ItemProductoBase(BaseModel):
    """Una línea: producto de una lista (`producto_id`) y/o texto libre (`descripcion`)."""
    producto_id: Optional[int] = None
    descripcion: Optional[str] = None
    cantidad: int = 1
    precio_unitario: float = 0
    descuento: float = 0  # % de descuento sobre esta línea
    fecha: Optional[date] = None  # solo en deudas: el día que se lo llevó (hoy si no viene)


class ItemProductoIn(ItemProductoBase):
    # Solo en facturas: código del producto en la lista del proveedor (para encontrarlo
    # o darlo de alta). No se guarda en la línea: queda en el Producto.
    codigo: Optional[str] = None


class ItemProducto(ItemProductoBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    producto: Optional[Producto] = None
    # Solo en deudas: cobrada con el botón "Cobrar" del producto
    pagado: bool = False
    venta_id: Optional[int] = None
    fecha_cobro: Optional[datetime] = None


# ---------- Venta ----------
class PagoCliente(BaseModel):
    """Forma de pago de un cliente: efectivo, transferencia, débito, tarjeta de
    crédito o mixto. Con importes por forma (monto_efectivo, monto_transferencia,
    monto_debito, monto_credito) el monto es la suma y puede omitirse; si no, va
    todo el monto a `tipo_pago`."""
    monto: Optional[float] = None
    tipo_pago: Optional[str] = None  # efectivo | transferencia | debito | credito
    monto_efectivo: Optional[float] = None
    monto_transferencia: Optional[float] = None
    monto_debito: Optional[float] = None
    monto_credito: Optional[float] = None

    def importes(self) -> dict:
        return {"efectivo": self.monto_efectivo, "transferencia": self.monto_transferencia,
                "debito": self.monto_debito, "credito": self.monto_credito}


class VentaCreate(PagoCliente):
    """Venta anotada a mano: texto con lo que se llevó (opcional: se puede
    completar después) + monto + forma de pago. `fecha` (opcional, solo al crear):
    para anotar una venta olvidada de un día anterior; nunca una fecha futura."""
    descripcion: Optional[str] = None
    cliente_id: Optional[int] = None
    fecha: Optional[date] = None
    clave: Optional[str] = None     # la manda la pantalla: dos envíos con la misma clave = una sola venta


class Venta(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    descripcion: Optional[str] = None
    monto: float
    fecha: datetime
    tipo_pago: str
    monto_efectivo: float = 0
    monto_transferencia: float = 0
    monto_debito: float = 0
    monto_credito: float = 0
    cliente_id: Optional[int] = None
    cliente: Optional[Cliente] = None
    deuda_id: Optional[int] = None  # si es el cobro de una deuda
    es_cobro_deuda: bool = False    # cobro de deuda (no es un cliente comprando)
    deshace_cobro: bool = False     # borrarla revierte un cobro en alguna deuda
    registrada_en: Optional[datetime] = None   # cuándo se cargó
    aviso_cierre: Optional[str] = None         # "la caja de ese día ya estaba cerrada..."


# ---------- Deuda ----------
class DeudaCreate(BaseModel):
    # Un cliente que ya existe (`cliente_id`) o uno nuevo (`cliente_nombre`, y su contacto
    # opcional): el cliente nuevo se crea junto con la deuda (si la deuda falla, no queda).
    cliente_id: Optional[int] = None
    cliente_nombre: Optional[str] = None
    cliente_contacto: Optional[str] = None
    items: List[ItemProductoBase] = []
    # Importe sin detalle (lo de siempre: "me debe $5000"). Se suma a los items.
    monto: Optional[float] = None
    nota: Optional[str] = None  # texto corto: "paga el viernes"
    fecha: Optional[date] = None  # el día que se la llevó (hoy si no viene; nunca futuro)
    trabajo: Optional[str] = None  # "Trabajo / a nombre de" (Juancito, la obra de la calle 5...)
    # Deuda vieja (del cuaderno): fecha original y el SALDO de hoy; lo pagado antes no son ventas
    anterior_al_sistema: bool = False


class DeudaUpdate(BaseModel):
    estado: Optional[bool] = None
    monto: Optional[float] = None  # nuevo SALDO (corrige el total, no lo cobrado)
    nota: Optional[str] = None     # vacía = sin nota
    fecha: Optional[date] = None   # corregir el día de la deuda
    trabajo: Optional[str] = None  # vacío = sin trabajo


class DeudaProductos(BaseModel):
    """Reemplaza las líneas de una deuda. La diferencia de valor sube o baja el total."""
    items: List[ItemProductoBase] = []


class DeudaPago(PagoCliente):
    """Cobro (total o parcial) de una deuda, o de un producto de la deuda. Genera
    una venta "Deuda + cliente". En un cobro por producto el monto es el subtotal
    de la línea (si viene, tiene que coincidir). `clave`: contra el doble envío.
    `fecha` y `hora` (opcional): cuándo se cobró, si fue otro día (nunca futuro)."""
    clave: Optional[str] = None
    fecha: Optional[date] = None
    hora: Optional[time] = None


class CobroTrabajo(DeudaPago):
    """Cobrar lo pendiente de un trabajo de un cliente de una vez (sin monto: todo)."""
    cliente_id: int
    trabajo: Optional[str] = None   # vacío = las deudas sin trabajo


class CobroDeuda(BaseModel):
    """Un cobro de la deuda (la venta "Deuda + cliente")."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    fecha: datetime
    monto: float
    tipo_pago: Optional[str] = None
    registrada_en: Optional[datetime] = None
    compartido: bool = False   # parte de un cobro de un trabajo entero


class Deuda(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    monto: float          # saldo
    total: float = 0      # lo adeudado en total
    cobrado: float = 0    # lo cobrado hasta ahora
    nota: Optional[str] = None
    estado: bool
    fecha: datetime
    fecha_saldada: Optional[datetime] = None   # cuándo quedó en 0 (None en una pagada = sin dato)
    dias_para_saldar: Optional[int] = None     # días corridos hasta saldarla (0 = el mismo día)
    dias_abierta: Optional[int] = None         # antigüedad de una pendiente
    trabajo: Optional[str] = None
    anterior_al_sistema: bool = False
    registrada_en: Optional[datetime] = None
    aviso_cierre: Optional[str] = None

    @field_validator("anterior_al_sistema", mode="before")
    @classmethod
    def _vacio_es_no(cls, v):   # deudas cargadas antes de existir la columna
        return bool(v)
    cliente_id: int
    cliente: Optional[Cliente] = None
    productos: List[ItemProducto] = []
    cobros: List[CobroDeuda] = []


# ---------- Pago ----------
class PagoCreate(BaseModel):
    """Pago a un proveedor. Como en Ventas: con monto_efectivo/monto_transferencia
    es un pago mixto (el monto puede omitirse: es la suma); si no, va todo según `tipo`.
    A una factura (`factura_id`) o al proveedor (`proveedor_id`, sin factura): ver
    services/imputacion.py para cómo se aplica."""
    factura_id: Optional[int] = None
    proveedor_id: Optional[int] = None
    monto: Optional[float] = None
    tipo: Optional[str] = None  # efectivo | transferencia
    monto_efectivo: Optional[float] = None
    monto_transferencia: Optional[float] = None
    fecha: Optional[date] = None   # cuándo se pagó, si fue otro día (nunca futuro)
    hora: Optional[time] = None


class PagoUpdate(BaseModel):
    """Corregir un pago: monto/forma (como al crearlo) y/o fecha y hora."""
    monto: Optional[float] = None
    tipo: Optional[str] = None
    monto_efectivo: Optional[float] = None
    monto_transferencia: Optional[float] = None
    fecha: Optional[date] = None
    hora: Optional[time] = None


class AplicacionDePago(BaseModel):
    """En un pago: cuánto se aplicó a cada factura."""
    factura_id: int
    monto: float
    fecha_emision: Optional[date] = None
    total: Optional[float] = None
    estado: Optional[str] = None


class Pago(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proveedor_id: Optional[int] = None
    factura_id: Optional[int] = None   # None = pago al proveedor (a cuenta)
    aplicaciones: List[AplicacionDePago] = []
    sin_aplicar: float = 0             # lo que quedó a favor del proveedor
    fecha: datetime
    tipo: str = "efectivo"  # efectivo | transferencia | mixto
    monto: float
    monto_efectivo: float = 0
    monto_transferencia: float = 0
    registrada_en: Optional[datetime] = None
    aviso_cierre: Optional[str] = None


# ---------- Factura ----------
class FacturaCreate(BaseModel):
    proveedor_id: int
    fecha_vencimiento: Optional[date] = None
    fecha_emision: Optional[date] = None
    items: List[ItemProductoIn] = []
    # Descuento general: `descuento_tipo` "%" (sobre el subtotal de las líneas) o "$", y su
    # `descuento_valor`. Sin tipo (clientes viejos): `descuento` es un importe en pesos.
    descuento_tipo: Optional[str] = None
    descuento_valor: Optional[float] = None
    descuento: float = 0
    # Solo se usa si la factura no tiene líneas (total cargado a mano)
    total: Optional[float] = None


class Factura(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proveedor_id: int
    estado: str
    fecha_emision: date
    fecha_vencimiento: Optional[date] = None
    total: float
    descuento: float = 0              # en pesos
    descuento_tipo: str = "$"         # "%" o "$"
    descuento_valor: float = 0        # lo que se escribió (10 = 10 % o $10)
    proveedor: Optional[Proveedor] = None
    productos: List[ItemProducto] = []
    pagado: float = 0                 # lo aplicado (de cualquier pago)
    saldo: float = 0
    aplicaciones: List["AplicacionEnFactura"] = []


class PagoBreve(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    factura_id: Optional[int] = None
    fecha: datetime
    tipo: str = "efectivo"
    monto: float
    monto_efectivo: float = 0
    monto_transferencia: float = 0
    registrada_en: Optional[datetime] = None


class AplicacionEnFactura(BaseModel):
    """En una factura: cuánto le aplicó cada pago (y el pago entero)."""
    model_config = ConfigDict(from_attributes=True)
    monto: float
    pago: PagoBreve


Factura.model_rebuild()


# ---------- Pedido ----------
class PedidoCreate(BaseModel):
    proveedor_id: int
    items: List[ItemProductoBase] = []
    descuento: float = 0  # descuento ($) sobre el total del pedido
    total: Optional[float] = None


class PedidoUpdate(BaseModel):
    estado: Optional[str] = None


class Pedido(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proveedor_id: int
    total: float
    descuento: float = 0
    fecha: date
    estado: str
    proveedor: Optional[Proveedor] = None
    productos: List[ItemProducto] = []


# ---------- Informes de importación ----------
class InformeImportacion(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proveedor_id: int
    fecha: datetime
    archivo: Optional[str] = None
    primera_carga: bool = False
    factura_id: Optional[int] = None  # informe generado por una factura
    total_lista: int = 0
    nuevos: int = 0
    aumentos: int = 0
    bajas: int = 0
    sin_cambios: int = 0
    no_figuran: int = 0
    aumento_promedio: float = 0
    baja_promedio: float = 0
    proveedor: Optional[Proveedor] = None
    con_respaldo: bool = False
    deshecho: bool = False
    deshecho_en: Optional[datetime] = None
    # solo en el detalle (GET /api/informes/{id})
    puede_deshacer: Optional[bool] = None
    motivo_no_deshacer: Optional[str] = None


class CambioImportacion(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tipo: str  # nuevo | aumento | baja | no_figura
    nombre: str
    marca: Optional[str] = None
    codigo: Optional[str] = None
    precio_anterior: Optional[float] = None
    precio_nuevo: Optional[float] = None
    variacion: Optional[float] = None


# ---------- Faltantes ----------
class FaltanteCreate(BaseModel):
    descripcion: str
    nota: Optional[str] = None
    proveedor_ids: List[int] = []  # hasta 3


class FaltanteUpdate(BaseModel):
    descripcion: Optional[str] = None
    nota: Optional[str] = None
    estado: Optional[str] = None  # pendiente | pedido | entregado
    proveedor_ids: Optional[List[int]] = None


class Faltante(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    descripcion: str
    nota: Optional[str] = None
    fecha: datetime
    estado: str
    proveedores: List[Proveedor] = []


# ---------- Avisos del día ----------
class AvisoCreate(BaseModel):
    texto: str
    fecha_para: Optional[date] = None   # si no viene: mañana


class AvisoUpdate(BaseModel):
    texto: Optional[str] = None
    fecha_para: Optional[date] = None
    hecho: Optional[bool] = None        # True = hecho; False = deshacer


class Aviso(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    texto: str
    fecha_para: date
    hecho: bool = False
    creado: datetime
    hecho_en: Optional[datetime] = None


# ---------- Caja: movimientos y cierres ----------
class CategoriaGastoIn(BaseModel):
    nombre: Optional[str] = None
    activa: Optional[bool] = None


class CategoriaGasto(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nombre: str
    activa: bool = True


class MovimientoCajaIn(BaseModel):
    """tipo: fondo | ingreso | gasto | retiro | cambio. forma: efectivo | transferencia
    (en un cambio: entra_efectivo | sale_efectivo). `fecha` (solo al crear) para cargar
    algo de un día anterior. `clave`: contra el doble envío."""
    tipo: str
    forma: str = "efectivo"
    monto: float
    categoria_id: Optional[int] = None
    nota: Optional[str] = None
    fecha: Optional[date] = None
    hora: Optional[time] = None    # opcional: a qué hora fue
    clave: Optional[str] = None


class MovimientoCaja(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    fecha: datetime
    tipo: str
    forma: str
    monto: float
    categoria_id: Optional[int] = None
    categoria: Optional[CategoriaGasto] = None
    nota: Optional[str] = None
    registrada_en: Optional[datetime] = None
    aviso_cierre: Optional[str] = None


class CierreCajaIn(BaseModel):
    dia: Optional[date] = None      # hoy si no viene
    contado: float
    queda: float = 0                # lo que queda en la caja para el día siguiente
    nota: Optional[str] = None


class CierreCaja(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    dia: date
    esperado: float
    contado: float
    diferencia: float
    queda: float = 0
    nota: Optional[str] = None
    creado: datetime
    vigente: bool = True
    desactualizado: bool = False   # después de cerrar se registró algo de ese día

    @field_validator("desactualizado", mode="before")
    @classmethod
    def _vacio_es_no(cls, v):
        return bool(v)
