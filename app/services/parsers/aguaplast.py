"""Aguaplast — PDF corto (tanques de polietileno y artículos varios).

    TANQUES DE POLIETILENO
    DIAMETRO ALTURA
    Tanque de 300 litros Bicapa 0,82 0,72 ………………………$.. 67700,00

- Arriba está el encabezado de la empresa (dirección, teléfono, "Lista 84"): se ignora.
- Cada producto es una descripción + puntos suspensivos + precio. Si el precio
  queda en la línea de abajo, se empareja con la descripción de arriba.
- Los títulos en mayúsculas (TANQUES DE POLIETILENO, ARTICULOS VARIOS...) son la categoría.
- Diámetro y altura (los números con coma al final) quedan dentro del nombre:
  "Tanque de 300 litros Bicapa (Ø 0,82 m x 0,72 m alto)".
"""
from __future__ import annotations

import io
import re


from .base import Firma, Parser, Progreso, a_float, fila, norm, texto, titulo

CONFIG = {
    "marca": "Aguaplast",
    "ignorar": ("diametro altura",),
    "dimensiones_en_nombre": True,
}

_PRECIO = re.compile(r"\$\s*[.·]*\s*(\d[\d.]*,\d{2})\s*$")
_RELLENO_FINAL = re.compile(r"[\s….·_]+$")
_DIMENSIONES = re.compile(r"\s(\d+,\d{1,2})(?:\s+(\d+,\d{1,2}))?$")


def _es_titulo(s: str) -> bool:
    letras = re.sub(r"[^A-Za-zÁÉÍÓÚÑáéíóúñ]", "", s)
    return len(letras) >= 4 and s == s.upper() and not re.search(r"\d", s)


def _nombre(desc: str, config: dict) -> str:
    desc = _RELLENO_FINAL.sub("", desc).strip()
    m = _DIMENSIONES.search(desc)
    if config["dimensiones_en_nombre"] and m and "diametro" not in norm(desc):
        base = desc[:m.start()].strip()
        if m.group(2):
            return f"{base} (Ø {m.group(1)} m x {m.group(2)} m alto)"
        return f"{base} (Ø {m.group(1)} m)"
    return desc


def parsear_lineas(lineas: list[tuple[int, str]], config: dict) -> list:
    """`lineas` = [(número de página, texto de la línea), ...]."""
    ignorar = tuple(norm(x) for x in config["ignorar"])
    resultado = []
    categoria = None
    empezo = False
    pendiente = None  # descripción que quedó sin precio, esperando la línea de abajo

    for pagina, linea in lineas:
        s = texto(linea)
        if not s or norm(s) in ignorar:
            continue
        m = _PRECIO.search(s)
        if m:
            empezo = True
            desc = _RELLENO_FINAL.sub("", s[:m.start()]).strip()
            if not desc and pendiente:              # el precio quedó en la línea de abajo
                desc, origen = pendiente
                pendiente = None
            else:
                origen = f"pág. {pagina}"
                if pendiente:                       # descripción anterior sin precio
                    resultado.append(fila(_nombre(pendiente[0], config), 0.0, marca=config["marca"],
                                          categoria=categoria, origen=pendiente[1],
                                          duda="descripción sin precio"))
                    pendiente = None
            resultado.append(fila(_nombre(desc, config), a_float(m.group(1)), marca=config["marca"],
                                  categoria=categoria, origen=origen,
                                  duda=None if desc else "precio sin descripción"))
        elif _es_titulo(s):
            categoria = titulo(s)
        elif empezo:
            if pendiente:
                resultado.append(fila(_nombre(pendiente[0], config), 0.0, marca=config["marca"],
                                      categoria=categoria, origen=pendiente[1],
                                      duda="descripción sin precio"))
            pendiente = (s, f"pág. {pagina}")
        # antes del primer producto: encabezado de la empresa, se ignora

    if pendiente:
        resultado.append(fila(_nombre(pendiente[0], config), 0.0, marca=config["marca"],
                              categoria=categoria, origen=pendiente[1], duda="descripción sin precio"))
    return resultado


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    lineas = []
    import pdfplumber  # pesado: se carga recién al leer un PDF
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        total = len(pdf.pages)
        for n, page in enumerate(pdf.pages, 1):
            lineas.extend((n, l) for l in (page.extract_text() or "").split("\n"))
            progreso(n, total, f"Página {n} de {total}")
    return parsear_lineas(lineas, config)


PARSER = Parser(
    clave="aguaplast",
    firma=Firma(
        tipo="pdf", archivo="«AGUAPLAST S.R.L. · FABRICA DE TANQUES» en la primera página",
        textos=("AGUAPLAST S.R.L.", "FABRICA DE TANQUES"), min_productos=20),
    nombre="Aguaplast",
    descripcion="PDF de tanques: descripción ……… $ precio, con títulos de sección.",
    funcion=parsear,
    config=CONFIG,
    alias=("aguaplast",),
)
