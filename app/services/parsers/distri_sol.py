"""Distri Sol — Excel sábana: Referencia interna / Nombre / Marca / Precio de venta con impuestos (fila 1).

Se lee con la lógica del lector genérico, la misma que se usó siempre para esta
lista (sin cambios en lo que sale). Lo que agrega este formato es la FIRMA: si el
archivo no es esta lista, se rechaza antes de leerlo.
"""
from __future__ import annotations

from .base import Firma, Parser, Progreso
from .generico import parsear as _leer_generico


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    # el tipo ya lo controló la firma por el contenido: el nombre del archivo no importa
    return _leer_generico(contenido, "lista.xlsx", config, progreso)


PARSER = Parser(
    clave="distri_sol",
    firma=Firma(
        tipo="xlsx", archivo="Referencia interna / Nombre / Marca / Precio de venta con impuestos en la fila 1",
        encabezado=("Referencia interna", "Nombre", "Marca", "Precio de venta con impuestos"), fila=1, min_productos=500),
    nombre="Distri Sol",
    descripcion="Excel sábana: Referencia interna / Nombre / Marca / Precio de venta con impuestos (fila 1).",
    funcion=parsear,
    alias=("distri sol",),
)
