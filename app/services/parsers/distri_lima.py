"""Distri Lima — PDF «CATALOGO DE ARTICULOS»: [código] descripción, marca y $ precio.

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
    clave="distri_lima",
    firma=Firma(
        tipo="pdf", archivo="«CATALOGO DE ARTICULOS» con Descripcion / Marca / Precio",
        textos=("CATALOGO DE ARTICULOS", "Descripcion Marca Precio"), min_productos=200),
    nombre="Distri Lima",
    descripcion="PDF «CATALOGO DE ARTICULOS»: [código] descripción, marca y $ precio.",
    funcion=parsear,
    alias=("distri lima", "lima"),
)
