"""Distribuidora Trebol — Excel por secciones.

- Arriba hay una portada (título, teléfono, lista de marcas con viñetas "•Aliafor").
- La fila de títulos CODIGO / DESCRIPCION / PRECIO no está en la fila 1 (y se
  puede repetir más abajo).
- Cada sección empieza con un título suelto en una celda: ALIAFOR, HAMILTON,
  PEGALO, GRIFERIAS, ELECTRODO SIDERAL, VENENOS, ...

Si el título de la sección es una de las marcas de la portada, va como marca;
si no, va como categoría (y si menciona una marca, también se completa la marca:
"ELECTRODO SIDERAL" -> categoría Electrodo Sideral, marca Sideral).
Los precios vienen con muchos decimales: se redondean a 2.
"""
from __future__ import annotations

import re

from .base import Firma, Parser, Progreso, a_float, buscar_encabezado, fila, leer_hoja, norm, texto, titulo

CONFIG = {
    "hoja": None,
    "columnas": {
        "codigo": ("codigo", "código"),
        "nombre": ("descripcion", "descripción"),
        "precio": ("precio",),
    },
    "decimales": 2,
    # Viñetas de la portada que no son marcas
    "no_son_marca": ("importados",),
}


def _marcas_de_portada(filas: list, hasta: int, no_son: tuple) -> list[str]:
    marcas = []
    for f in filas[:hasta]:
        for c in f:
            if isinstance(c, str) and c.strip().startswith("•"):
                for parte in c.strip().lstrip("•").split("/"):
                    m = texto(parte)
                    if m and norm(m) not in no_son:
                        marcas.append(m)
    return marcas


def _marca_en(seccion: str, marcas: list[str]):
    palabras = set(norm(seccion).split())
    for m in marcas:
        if set(norm(m).split()) <= palabras:
            return m
    return None


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    filas = leer_hoja(contenido, filename, config["hoja"])
    i_enc, cols = buscar_encabezado(filas, config["columnas"])
    if i_enc is None:
        raise ValueError("No encontré los títulos CODIGO / DESCRIPCION / PRECIO en la lista de Distribuidora Trebol")
    marcas = _marcas_de_portada(filas, i_enc, tuple(norm(x) for x in config["no_son_marca"]))

    resultado = []
    categoria, marca = None, None
    total = len(filas)
    for n, f in enumerate(filas, 1):
        # Ojo: el primer título de sección (ALIAFOR) está arriba de la fila de títulos
        celdas =[(j, c) for j, c in enumerate(f) if c not in (None, "") and str(c).strip()]
        if not celdas:
            continue
        valores = [norm(c) for _, c in celdas]
        # Fila de títulos (puede repetirse)
        if norm(f[cols["nombre"]] if cols["nombre"] < len(f) else "") in config["columnas"]["nombre"]:
            continue
        celda = lambda campo: f[cols[campo]] if cols[campo] < len(f) else None  # noqa: E731
        nombre, precio = celda("nombre"), celda("precio")
        tiene_precio = isinstance(precio, (int, float)) or bool(
            isinstance(precio, str) and re.search(r"\d", precio))

        # Título de sección: una sola celda de texto, sin precio
        if len(celdas) == 1 and isinstance(celdas[0][1], str) and not tiene_precio:
            if any(v.startswith("•") or "tel" in v or "lista" in v or "precios sujetos" in v for v in valores):
                continue
            seccion = texto(celdas[0][1])
            marca_seccion = _marca_en(seccion, marcas)
            if marca_seccion and norm(marca_seccion) == norm(seccion):
                categoria, marca = None, marca_seccion          # ALIAFOR -> marca
            else:
                categoria, marca = titulo(seccion), marca_seccion  # ELECTRODO SIDERAL
            continue
        if n <= i_enc + 1:
            continue  # portada
        if nombre in (None, "") and not tiene_precio:
            continue

        resultado.append(fila(
            nombre, round(a_float(precio), config["decimales"]),
            codigo=celda("codigo"), marca=marca, categoria=categoria,
            origen=f"fila {n}",
        ))
        if n % 200 == 0:
            progreso(n, total, f"Fila {n} de {total}")
    return resultado


PARSER = Parser(
    clave="trebol",
    firma=Firma(
        tipo="xlsx", archivo="«Precios sujetos a variacion sin previo aviso» arriba y CODIGO / DESCRIPCION / PRECIO en la fila 10",
        textos=("Precios sujetos a variacion sin previo aviso", "Aliafor", "Hamilton"),
        encabezado=("CODIGO", "DESCRIPCION", "PRECIO"), fila=10, filas=12, min_productos=200),
    nombre="Distribuidora Trebol",
    descripcion="Excel por secciones (ALIAFOR, HAMILTON, ...) con CODIGO / DESCRIPCION / PRECIO.",
    funcion=parsear,
    config=CONFIG,
    alias=("trebol",),
)
