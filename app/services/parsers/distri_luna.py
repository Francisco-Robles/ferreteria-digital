"""Distri Luna — "Lista imágenes": una hoja con nombre (columna B) y precio (columna C).

- Las fotos pegadas en la hoja se ignoran.
- Arriba hay títulos sueltos en la columna A ("DISTRI LUNA", "LISTA IMÁGENES 2026"): se ignoran.
- Una fila con nombre y SIN precio es un título de sección ("NUEVOS PRODUCTOS"): es
  la categoría de los productos que siguen. Lo anterior al primer título queda sin
  categoría. Un título sin productos debajo (ej. "ANDINA" al final) no se carga y
  queda avisado en "para revisar".
- No hay códigos, marca ni unidad: el nombre ya trae la presentación ("ACEITE PINTOR 1L").
  No se intenta sacar marca ni unidad.
- Precios tal cual vienen.
- Cualquier otra celda con algo escrito al lado de un producto (ej. "2882*60" en G92)
  no se usa y queda avisada en "para revisar" con su fila (sin nombre: nunca se importa).
"""
from __future__ import annotations

from .base import Firma, Parser, Progreso, fila, leer_hoja, texto, titulo

CONFIG = {
    "hoja": None,              # la primera
    "columna_nombre": 1,       # B
    "columna_precio": 2,       # C
}


def _letra(j: int) -> str:
    return chr(ord("A") + j)


def _aviso(celda: str, n: int, motivo: str) -> dict:
    """Fila de aviso para "para revisar": sin nombre (nunca se importa) y con la
    celda como código, para que dos avisos no se tomen como filas repetidas."""
    return fila("", 0.0, codigo=celda, origen=f"fila {n}", duda=motivo)


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    filas = leer_hoja(contenido, filename, config["hoja"])
    jn, jp = config["columna_nombre"], config["columna_precio"]
    resultado = []
    categoria = None
    seccion_pendiente = None   # (nombre, fila) de un título que todavía no tuvo productos
    empezo = False
    for n, f in enumerate(filas, 1):
        celda = lambda j: f[j] if j < len(f) else None  # noqa: E731
        nombre, precio = texto(celda(jn)), celda(jp)
        sueltas = [(j, c) for j, c in enumerate(f) if j not in (jn, jp) and c is not None and str(c).strip()]
        tiene_precio = isinstance(precio, (int, float)) or bool(texto(precio))
        if nombre and not tiene_precio:            # título de sección
            if seccion_pendiente:
                resultado.append(_aviso(f"B{seccion_pendiente[1]}", seccion_pendiente[1],
                                        f"sección «{seccion_pendiente[0]}» sin productos debajo: no se carga"))
            seccion_pendiente = (nombre, n)
            categoria = titulo(nombre)
            continue
        if nombre:
            empezo = True
            seccion_pendiente = None
            precio_num = float(precio) if isinstance(precio, (int, float)) else 0.0
            duda = None if isinstance(precio, (int, float)) else f"precio no numérico: «{precio}»"
            resultado.append(fila(nombre, precio_num, categoria=categoria, origen=f"fila {n}", duda=duda))
        # Celdas sueltas (fuera de nombre/precio) una vez empezada la lista: avisarlas
        if empezo or nombre:
            for j, c in sueltas:
                resultado.append(_aviso(f"{_letra(j)}{n}", n,
                                        f"celda suelta {_letra(j)}{n} «{texto(c)}» (al lado de {nombre or '—'}): no se usa"))
    if seccion_pendiente:
        resultado.append(_aviso(f"B{seccion_pendiente[1]}", seccion_pendiente[1],
                                f"sección «{seccion_pendiente[0]}» sin productos debajo: no se carga"))
    progreso(1, 1, "Hoja leída")
    return resultado


PARSER = Parser(
    clave="distri_luna",
    firma=Firma(
        tipo="xlsx", archivo="«DISTRI LUNA» y «LISTA IMÁGENES» arriba; nombre (columna B) y precio (C)",
        textos=("DISTRI LUNA", "LISTA IMÁGENES"), filas=6, min_productos=100),
    nombre="Distri Luna",
    descripcion="Excel con nombre (B) y precio (C); filas sin precio = título de sección (categoría). Sin códigos.",
    funcion=parsear,
    config=CONFIG,
    alias=("distri luna", "luna"),
)
