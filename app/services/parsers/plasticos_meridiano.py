"""Plásticos Meridiano — Excel con una hoja por rubro (58 hojas).

- La hoja INDICE se ignora. Las otras son rubros: "REDECO (1)", "PVC ACCESORIOS (2)"...
  Categoría = nombre de la hoja sin el "(n)".
- En cada hoja: una fila " ATRAS " (botón para volver al índice), y después
  secciones con un título en una celda sola ("LLAVES ESFERICAS FUSIÓN REDECO")
  seguido del encabezado CÓDIGO / DESCRIPCIÓN / UNIDAD MED. / PRECIO.
  Subcategoría = título de la sección.
- UNIDAD MED. va a `unidad` ("CU" = cada uno -> "unidad").
- Precios con 4 decimales (17271.6126): se redondean a 2.
- Algunos códigos vienen como texto con espacios al final ("VEMM63000       ").
"""
from __future__ import annotations

import re

from .base import Firma, Parser, Progreso, buscar_encabezado, codigo_texto, fila, leer_hojas, norm, precio_de, texto, titulo

CONFIG = {
    "formato_numeros": "ar",          # solo se usa si algún precio viene como texto
    "ignorar_hojas": ("indice",),
    "ignorar_textos": ("atras",),
    "columnas": {
        "codigo": ("codigo", "código"),
        "nombre": ("descripcion", "descripción"),
        "unidad": ("unidad med.", "unidad med", "unidad"),
        "precio": ("precio",),
    },
    "decimales": 2,
    # Unidades de la columna UNIDAD MED. (las que no estén acá se guardan en minúscula)
    "unidades": {"cu": "unidad", "c/u": "unidad", "un": "unidad", "mt": "metro", "mts": "metro",
                 "kg": "kg", "jgo": "juego", "par": "par", "rollo": "rollo", "caja": "caja"},
}

_NUMERO_DE_HOJA = re.compile(r"\s*\(\d+\)\s*$")


def _unidad(valor, unidades: dict):
    u = texto(valor)
    if not u:
        return None
    return unidades.get(norm(u), u.lower())


def _precio(valor, config: dict) -> float:
    if isinstance(valor, (int, float)):
        p = float(valor)
    else:
        p = precio_de(valor, config["formato_numeros"])
    return round(p, config["decimales"])


def parsear_hoja(nombre_hoja: str, filas: list, config: dict) -> list:
    categoria = titulo(_NUMERO_DE_HOJA.sub("", nombre_hoja))
    ignorar = tuple(norm(t) for t in config["ignorar_textos"])
    resultado = []
    cols = None          # columnas del último encabezado visto
    seccion = None
    for n, f in enumerate(filas, 1):
        celdas = [(j, c) for j, c in enumerate(f) if c is not None and str(c).strip()]
        if not celdas:
            continue
        # ¿Encabezado CÓDIGO / DESCRIPCIÓN / ...? (se repite en cada sección)
        _, mapa = buscar_encabezado([f], config["columnas"], max_filas=1)
        if mapa:
            cols = mapa
            continue
        if len(celdas) == 1 and isinstance(celdas[0][1], str):
            t = texto(celdas[0][1])
            if norm(t) in ignorar:
                continue
            seccion = titulo(t)             # título de sección
            continue
        if cols is None:
            continue                         # antes del primer encabezado
        celda = lambda campo: f[cols[campo]] if cols[campo] < len(f) else None  # noqa: E731
        nombre, precio = celda("nombre"), celda("precio")
        if nombre in (None, "") and precio in (None, ""):
            continue
        resultado.append(fila(
            nombre, _precio(precio, config),
            codigo=codigo_texto(celda("codigo")), categoria=categoria, subcategoria=seccion,
            unidad=_unidad(celda("unidad"), config["unidades"]),
            origen=f"hoja {nombre_hoja}, fila {n}",
        ))
    return resultado


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    hojas = leer_hojas(contenido, filename)
    ignorar = tuple(norm(h) for h in config["ignorar_hojas"])
    resultado = []
    total = len(hojas)
    for k, (nombre, filas) in enumerate(hojas.items(), 1):
        if norm(nombre) not in ignorar:
            resultado += parsear_hoja(nombre, filas, config)
        progreso(k, total, f"Hoja {k} de {total}")
    return resultado


PARSER = Parser(
    clave="plasticos_meridiano",
    firma=Firma(
        tipo="xlsx", archivo="hoja INDICE + una hoja por rubro con CÓDIGO / DESCRIPCIÓN / UNIDAD MED. / PRECIO",
        hojas=("INDICE",), min_hojas=20, hoja="*",
        encabezado=("Código", "Descripción", "Unidad med.", "Precio"), filas=12, min_productos=500),
    nombre="Plásticos Meridiano",
    descripcion="Excel con una hoja por rubro (se ignora INDICE); secciones con CÓDIGO / DESCRIPCIÓN / UNIDAD MED. / PRECIO.",
    funcion=parsear,
    config=CONFIG,
    alias=("plasticos meridiano", "meridiano"),
)
