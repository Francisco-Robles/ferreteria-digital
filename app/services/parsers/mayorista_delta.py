"""Mayorista Delta — PDF de ~117 páginas: CODIGO / DESCRIPCION / MARCA / PRECIO VENTA, un producto por renglón.

Se lee con la lógica del lector genérico, la misma que se usó siempre para esta
lista (sin cambios en lo que sale). Lo que agrega este formato es la FIRMA: si el
archivo no es esta lista, se rechaza antes de leerlo.
"""
from __future__ import annotations

from .base import Firma, Parser, Progreso
from .generico import parsear as _leer_generico


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    # el tipo ya lo controló la firma por el contenido: el nombre del archivo no importa
    return _leer_generico(contenido, "lista.pdf", config, progreso)


PARSER = Parser(
    clave="mayorista_delta",
    firma=Firma(
        tipo="pdf", archivo="CODIGO / DESCRIPCION / MARCA / PRECIO VENTA arriba de la primera página",
        textos=("CODIGO DESCRIPCION MARCA PRECIO VENTA",), min_productos=1000),
    nombre="Mayorista Delta",
    descripcion="PDF de ~117 páginas: CODIGO / DESCRIPCION / MARCA / PRECIO VENTA, un producto por renglón.",
    funcion=parsear,
    alias=("mayorista delta",),
)
