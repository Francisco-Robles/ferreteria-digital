"""Electro Andina — Excel viejo (.xls) con varias hojas.

Solo se lee la hoja "PRECIO POR ARTICULO" ("HACER PEDIDO" y "HACER PEDIDO POR
BULTO" son plantillas vacías). La fila de títulos está más abajo (fila 17):

    (código) | CANTIDAD | SINONIMO | ALTERNATIVO | DESCRIPCION | ADICIONAL |
    LISTA +IVA | LISTA | BULTO +IVA | BULTO/DIST | CXB | DISPONIBILIDAD

- La primera columna (sin título) es el código del artículo (ej. 28ABR0010).
- Precio: solo "LISTA +IVA" (ya trae el IVA). Se ignoran LISTA, BULTO +IVA y BULTO/DIST.
- ADICIONAL es la marca (B. JACK, POWER, VERSA MAX...). "NACIONAL" es el origen,
  no una marca: en ese caso la marca queda vacía.
"""
from __future__ import annotations

from .base import Firma, Parser, Progreso, a_float, buscar_encabezado, fila, leer_hoja, norm

CONFIG = {
    "hoja": "PRECIO POR ARTICULO",
    "columnas": {
        "nombre": ("descripcion", "descripción"),
        "precio": ("lista +iva",),
        "marca": ("adicional",),
    },
    "columna_codigo": 0,
    # Valores de ADICIONAL que indican origen y no marca
    "no_son_marca": ("nacional", "importado"),
    # Mismas marcas escritas distinto
    "unificar_marcas": {"b. jack": "BLACK JACK", "b jack": "BLACK JACK"},
}


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    filas = leer_hoja(contenido, filename, config["hoja"])
    i_enc, cols = buscar_encabezado(filas, config["columnas"])
    if i_enc is None:
        raise ValueError("No encontré los títulos DESCRIPCION / LISTA +IVA en la hoja "
                         f"«{config['hoja']}» de la lista de Electro Andina")
    ic = config["columna_codigo"]
    resultado = []
    total = len(filas)
    for n, f in enumerate(filas[i_enc + 1:], i_enc + 2):
        celda = lambda j: f[j] if j < len(f) else None  # noqa: E731
        codigo, nombre, precio = celda(ic), celda(cols["nombre"]), celda(cols["precio"])
        if all(v in (None, "") for v in (codigo, nombre, precio)):
            continue
        marca = celda(cols["marca"])
        if marca is not None:
            m = norm(marca)
            marca = None if m in config["no_son_marca"] else config["unificar_marcas"].get(m, str(marca).strip())
        resultado.append(fila(nombre, a_float(precio), codigo=codigo, marca=marca, origen=f"fila {n}"))
        if n % 500 == 0:
            progreso(n, total, f"Fila {n} de {total}")
    return resultado


PARSER = Parser(
    clave="electro_andina",
    firma=Firma(
        tipo="xls", archivo="hoja «PRECIO POR ARTICULO» con SINONIMO / DESCRIPCION / ADICIONAL / LISTA +IVA en la fila 17",
        hojas=("PRECIO POR ARTICULO",), hoja="PRECIO POR ARTICULO",
        encabezado=("SINONIMO", "DESCRIPCION", "ADICIONAL", "LISTA +IVA"), fila=17, min_productos=500),
    nombre="Electro Andina",
    descripcion="Excel .xls, hoja PRECIO POR ARTICULO, precio de la columna LISTA +IVA.",
    funcion=parsear,
    config=CONFIG,
    alias=("electro andina", "andina"),
)
