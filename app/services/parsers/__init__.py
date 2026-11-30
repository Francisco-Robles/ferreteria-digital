"""Registro de parsers de listas de proveedores.

Cada módulo de esta carpeta que defina una variable `PARSER` (ver `base.Parser`)
se registra solo: para sumar un proveedor nuevo alcanza con copiar
`_plantilla.py` a `<proveedor>.py` y completarlo (ver README).

Qué parser se usa para un proveedor:
1. El elegido a mano en la ficha del proveedor (columna `proveedores.formato_lista`).
2. Si no hay, el que tenga una palabra de `alias` en el nombre del proveedor
   ("Pinturas Arco" -> pinturas_arco, "Catálogo Rivera" -> catalogo_rivera).
3. Si tampoco, el genérico.
(Esto último solo sirve para la migración que les asignó su formato a los proveedores
que ya existían: para IMPORTAR, cada proveedor tiene que tener su formato asignado
y el archivo tiene que cumplir la firma de ese formato. Ver firma.py.)

El lector genérico ya no se puede asignar ni usar para importar: queda como motor de
los formatos Mayorista Delta, Distri Sol y Distri Lima (que siempre lo usaron) y para probar
archivos nuevos al armar un formato.

El registro se arma recién la primera vez que se usa (no al arrancar el
programa) y los parsers cargan pdfplumber/openpyxl/xlrd recién al leer una
lista: así el servidor en reposo usa poca memoria. `PARSERS` y `GENERICO`
siguen estando como antes (se resuelven al pedirlos).
"""
from __future__ import annotations

import importlib
import pkgutil
import re

from .base import Parser, norm

_NO_SON_PARSERS = {"base", "validacion", "generico", "firma"}


def _descubrir() -> dict[str, Parser]:
    from .generico import PARSER as GENERICO

    parsers = {GENERICO.clave: GENERICO}
    for modulo in pkgutil.iter_modules(__path__):
        if modulo.name.startswith("_") or modulo.name in _NO_SON_PARSERS:
            continue
        p = getattr(importlib.import_module(f"{__name__}.{modulo.name}"), "PARSER", None)
        if isinstance(p, Parser):
            if p.clave in parsers:
                raise RuntimeError(f"Hay dos parsers con la clave «{p.clave}»")
            parsers[p.clave] = p
    return parsers


_registro: dict[str, Parser] | None = None


def _parsers() -> dict[str, Parser]:
    global _registro
    if _registro is None:
        _registro = _descubrir()
    return _registro


def _generico() -> Parser:
    return _parsers()["generico"]


def __getattr__(nombre: str):
    # `parsers.PARSERS` y `parsers.GENERICO` se arman al pedirlos (PEP 562)
    if nombre == "PARSERS":
        return _parsers()
    if nombre == "GENERICO":
        return _generico()
    raise AttributeError(f"module {__name__!r} has no attribute {nombre!r}")


def obtener(clave: str) -> Parser:
    try:
        return _parsers()[clave]
    except KeyError:
        raise ValueError(f"No existe el formato de lista «{clave}»") from None


def por_nombre_de_proveedor(nombre: str) -> Parser:
    palabras = f" {re.sub(r'[^a-z0-9]+', ' ', norm(nombre))} "
    for p in _parsers().values():
        if any(f" {norm(a)} " in palabras for a in p.alias):
            return p
    return _generico()


def para_proveedor(proveedor) -> Parser:
    """Parser a usar para un proveedor (objeto con `.formato_lista` y `.nombre`)."""
    elegido = getattr(proveedor, "formato_lista", None)
    if elegido and elegido in _parsers():
        return _parsers()[elegido]
    return por_nombre_de_proveedor(getattr(proveedor, "nombre", "") or "")


def asignables() -> dict[str, Parser]:
    """Formatos que se le pueden asignar a un proveedor (los que tienen firma)."""
    return {c: p for c, p in _parsers().items() if p.firma is not None}


def listar() -> list[dict]:
    """Para la pantalla: los formatos asignables, por nombre."""
    return [p.resumen() for p in sorted(asignables().values(), key=lambda p: norm(p.nombre))]
