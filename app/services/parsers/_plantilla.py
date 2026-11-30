"""PLANTILLA para sumar el parser de un proveedor nuevo.

1. Copiá este archivo a `app/services/parsers/<proveedor>.py` (sin "_" adelante:
   los archivos que empiezan con "_" no se registran).
2. Cambiá CONFIG, `parsear()` y el PARSER de abajo.
3. Listo: se registra solo. Para usarlo, elegilo en la ficha del proveedor
   ("Formato de lista") o poné una palabra del nombre del proveedor en `alias`.
4. Probalo con la previsualización y sumá un test chico en test_parsers.py.

Reglas:
- Devolvé una lista de `fila(...)` (ver base.py). El precio va tal cual viene
  en la lista (las listas ya traen el IVA incluido).
- No descartes filas dudosas (precio 0, nombre raro): devolvelas igual. La
  validación común las separa para revisarlas. Si el parser sabe que algo está
  mal (ej. un nombre sin precio), pasalo en `duda="..."`.
- Poné `origen` ("fila 120", "pág. 3") para poder encontrar la fila en el archivo.
- Si el archivo es lento de leer (PDF largo), llamá a `progreso(hecho, total, mensaje)`.

Ejemplo: Excel con títulos CODIGO / DESCRIPCION / PRECIO en alguna fila.
"""
from __future__ import annotations

from .base import Firma, Parser, Progreso, a_float, buscar_encabezado, fila, leer_hoja

CONFIG = {
    "hoja": None,  # nombre de la hoja (o None = la primera)
    "columnas": {   # títulos posibles de cada columna
        "codigo": ("codigo", "código"),
        "nombre": ("descripcion", "descripción", "producto"),
        "precio": ("precio",),
    },
}


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    filas = leer_hoja(contenido, filename, config["hoja"])
    i_enc, cols = buscar_encabezado(filas, config["columnas"])
    if i_enc is None:
        raise ValueError("No encontré los títulos de la lista")
    resultado = []
    for n, f in enumerate(filas[i_enc + 1:], i_enc + 2):
        celda = lambda campo: f[cols[campo]] if cols[campo] < len(f) else None  # noqa: E731
        if celda("nombre") in (None, "") and celda("precio") in (None, ""):
            continue
        resultado.append(fila(celda("nombre"), a_float(celda("precio")),
                              codigo=celda("codigo"), origen=f"fila {n}"))
    return resultado


# Para activarlo: renombrá esta variable a PARSER (en la copia, no acá).
PARSER_DE_EJEMPLO = Parser(
    clave="ejemplo",                 # identificador único, sin espacios
    nombre="Proveedor de ejemplo",   # lo que se ve en pantalla
    descripcion="Excel con CODIGO / DESCRIPCION / PRECIO.",
    funcion=parsear,
    config=CONFIG,
    alias=("ejemplo",),              # palabras del nombre del proveedor que lo eligen solo
    # Firma OBLIGATORIA (sin firma el formato no se puede asignar ni importar): lo que
    # tiene que tener el archivo para aceptarlo. Se controla antes de leerlo (ver firma.py).
    firma=Firma(
        tipo="xlsx",                 # "pdf" | "xlsx" | "xls" (se mira el contenido, no la extensión)
        archivo="CODIGO / DESCRIPCION / PRECIO en la fila 1",   # se muestra en "Archivo que se espera"
        encabezado=("CODIGO", "DESCRIPCION", "PRECIO"), fila=1,  # títulos (en orden) y su fila
        # hojas=("Hoja1",), textos=("NOMBRE DEL PROVEEDOR",), paginas=2 (PDF), ...
        min_productos=20,            # menos productos reconocidos = archivo incompleto o equivocado
    ),
)
