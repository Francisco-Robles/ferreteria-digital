"""Pinturas Arco — Excel con la lista en DOS bloques lado a lado.

    | Código | Producto | Precio |   | Código | Producto | Precio |

Se leen todos los bloques que tengan los títulos Código/Producto/Precio (hoy son
dos). Primero el bloque de la izquierda de arriba a abajo, después el siguiente.
Muchos productos vienen con precio 0: quedan como filas dudosas.
"""
from __future__ import annotations

from .base import Firma, Parser, Progreso, a_float, fila, leer_hoja, norm

CONFIG = {
    "hoja": None,  # None = la primera hoja
    "titulos": {
        "codigo": ("codigo", "código", "cod"),
        "nombre": ("producto", "descripcion", "descripción"),
        "precio": ("precio",),
    },
}


def _bloques(encabezado: list, titulos: dict) -> list[tuple[int, int, int]]:
    """Columnas (código, nombre, precio) de cada bloque, buscando los títulos
    seguidos en la fila de encabezado."""
    celdas = [norm(c) for c in encabezado]
    es = lambda j, campo: j < len(celdas) and celdas[j] in [norm(t) for t in titulos[campo]]  # noqa: E731
    bloques = []
    for j in range(len(celdas)):
        if es(j, "codigo") and es(j + 1, "nombre") and es(j + 2, "precio"):
            bloques.append((j, j + 1, j + 2))
    return bloques


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    filas = leer_hoja(contenido, filename, config["hoja"])
    for i, f in enumerate(filas[:30]):
        bloques = _bloques(f, config["titulos"])
        if bloques:
            inicio = i + 1
            break
    else:
        raise ValueError("No encontré los títulos Código / Producto / Precio en la lista de Pinturas Arco")

    lados = ["izq", "der"] + [f"bloque {k}" for k in range(3, len(bloques) + 1)]
    resultado = []
    for k, (ic, inom, ip) in enumerate(bloques):
        for n, f in enumerate(filas[inicio:], inicio + 1):
            celda = lambda j: f[j] if j < len(f) else None  # noqa: E731
            codigo, nombre, precio = celda(ic), celda(inom), celda(ip)
            if all(v in (None, "") for v in (codigo, nombre, precio)):
                continue
            resultado.append(fila(nombre, a_float(precio), codigo=codigo,
                                  origen=f"fila {n} ({lados[k]})"))
        progreso(k + 1, len(bloques), f"Bloque {k + 1} de {len(bloques)}")
    return resultado


PARSER = Parser(
    clave="pinturas_arco",
    firma=Firma(
        tipo="xlsx", archivo="una hoja con dos bloques Código / Producto / Precio lado a lado (títulos en la fila 2)",
        encabezado=("Código", "Producto", "Precio", "Código", "Producto", "Precio"), fila=2, min_productos=200),
    nombre="Pinturas Arco",
    descripcion="Excel con dos bloques Código/Producto/Precio lado a lado.",
    funcion=parsear,
    config=CONFIG,
    alias=("pinturas arco", "arco"),
)
