"""Helpers de cálculo de totales con descuentos y de reparto del pago.

Se usan tanto en ventas como en pedidos/deudas para no repetir la lógica.
"""
from __future__ import annotations

from typing import Iterable, Optional


def subtotal_linea(cantidad: int, precio_unitario: float, descuento_pct: float = 0) -> float:
    """Subtotal de una línea aplicando su descuento porcentual."""
    bruto = (cantidad or 0) * (precio_unitario or 0)
    return bruto * (1 - (descuento_pct or 0) / 100)


def total_items(items: Iterable, descuento_total: float = 0) -> float:
    """Suma de líneas (con sus % de descuento) menos un descuento en $ sobre el total.

    `items` puede ser modelos ORM o schemas: se leen los atributos
    cantidad / precio_unitario / descuento.
    """
    bruto = sum(
        subtotal_linea(
            getattr(i, "cantidad", 0),
            getattr(i, "precio_unitario", 0),
            getattr(i, "descuento", 0) or 0,
        )
        for i in items
    )
    return max(0.0, round(bruto - (descuento_total or 0), 2))


def _pesos(x: float) -> str:
    return "$" + f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# Formas de pago. Los clientes pagan con cualquiera de las 4; a los proveedores se
# les paga solo en efectivo o por transferencia.
FORMAS_CLIENTES = ("efectivo", "transferencia", "debito", "credito")
FORMAS_PROVEEDORES = ("efectivo", "transferencia")
NOMBRE_FORMA = {"efectivo": "efectivo", "transferencia": "transferencia",
                "debito": "débito", "credito": "tarjeta de crédito"}


def repartir(
    monto: Optional[float],
    importes: dict,
    tipo: Optional[str],
    formas: tuple = FORMAS_CLIENTES,
    enteros: bool = False,
) -> tuple[float, dict, str]:
    """Monto y reparto de un cobro o pago entre las formas habilitadas.

    - `importes` = {forma: importe o None}. Si viene alguno: el monto es la SUMA
      (el monto puede no venir; si viene y no coincide, es un error). El tipo es
      la forma que tiene importe o "mixto" si hay dos o más.
    - Si no viene ninguno: se usa `monto` y va todo a `tipo` (efectivo por defecto).
    `enteros`: redondea a pesos enteros (las ventas no usan centavos).
    Devuelve (monto, {forma: importe} con todas las `formas`, tipo). ValueError con el motivo.
    """
    r = (lambda x: float(round(x))) if enteros else (lambda x: round(x, 2))
    if tipo not in (None, "", "mixto", *formas):
        raise ValueError(f"Forma de pago no válida acá: {tipo}")
    extra = [f for f, v in importes.items() if v is not None and f not in formas]
    if extra:
        raise ValueError(f"Forma de pago no válida acá: {', '.join(extra)}")
    if any(importes.get(f) is not None for f in formas):
        if any((importes.get(f) or 0) < 0 for f in formas):
            raise ValueError("Los importes de cada forma de pago no pueden ser negativos")
        partes = {f: r(importes.get(f) or 0) for f in formas}
        suma = r(sum(partes.values()))
        if monto is not None and abs(r(monto) - suma) > 0.01:
            raise ValueError(f"La suma de las formas de pago ({_pesos(suma)}) no coincide con el monto ({_pesos(r(monto))})")
        if suma <= 0:
            raise ValueError("El monto debe ser mayor a 0")
        con_importe = [f for f in formas if partes[f] > 0]
        return suma, partes, (con_importe[0] if len(con_importe) == 1 else "mixto")
    if tipo == "mixto":
        raise ValueError("En un pago mixto hay que decir cuánto va por cada forma")
    if monto is None or r(monto) <= 0:
        raise ValueError("El monto debe ser mayor a 0")
    m = r(monto)
    tipo = tipo or "efectivo"
    return m, {f: (m if f == tipo else 0.0) for f in formas}, tipo


def monto_y_reparto(
    monto: Optional[float],
    efectivo: Optional[float],
    transferencia: Optional[float],
    tipo: Optional[str],
    enteros: bool = False,
) -> tuple[float, float, float, str]:
    """Versión para pagos a proveedores (solo efectivo y transferencia).
    Devuelve (monto, efectivo, transferencia, tipo)."""
    m, partes, t = repartir(monto, {"efectivo": efectivo, "transferencia": transferencia}, tipo,
                            FORMAS_PROVEEDORES, enteros)
    return m, partes["efectivo"], partes["transferencia"], t
