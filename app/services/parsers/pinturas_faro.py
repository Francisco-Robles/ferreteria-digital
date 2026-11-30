"""Pinturas Faro (pinturería) — PDF corto (4 páginas) armado como matriz.

    LATEX FARO-TEX                 1Lt         4Lts        10Lts       20Lts     <- título de sección + tamaños
    LATEX INTERIOR PROFESIONAL     $ 4,222.00  $ 10,949.00 $ 23,461.00 $ 43,796.00
    FINO A LA CAL                              $ 2,029.00  $ 3,472.00  $ 8,966.00   <- celdas vacías

- Cada fila es un producto y cada precio es una variante por tamaño:
  nombre = producto + tamaño ("LATEX INTERIOR PROFESIONAL 4Lts").
  El tamaño de cada precio se busca por su posición x contra las columnas del
  encabezado de su sección (por eso las celdas vacías no corren los precios).
- Los títulos de sección están en Helvetica-Bold y pasan a ser la categoría
  ("LATEX FARO-TEX", "RODILLOS by EL GALGO"). "by X" se usa como marca.
- Nombres en varias líneas (listas de colores, "GRUPO 1"): las líneas sin precio
  se juntan con la línea del precio que viene abajo.
- Producto con sus propios tamaños en negrita a la derecha y los precios en la
  línea de abajo ("KIT PARCHE   1/4KG 1/2KG" / "$ 15,414.00 $ 20,887.00"): esos
  precios se alinean con los tamaños de ese producto, no con los de la sección.
  Si una línea de precios no tiene nombre arriba, el producto es el título de la sección.
- Si el nombre es solo una lista de colores ("ROJO-AMARILLO", "NEGRO-VERDE CLA/OSC-...")
  o un "GRUPO n", se le pone adelante el título de la sección
  ("ENTONADORES by CIBEL NEGRO-VERDE ..."), si no quedarían nombres iguales.
- Si el nombre ya dice la cantidad ("CAL STA ELENA x20 kg"), no se le agrega el tamaño.
- Sin códigos. Precios en formato de EE.UU. ("$ 4,222.00", "$ 36,400").
"""
from __future__ import annotations

import re

from .base import Firma, Parser, Progreso, fila, norm, paginas_pdf, precio_de, renglones_de_palabras, texto, titulo

CONFIG = {
    "formato_numeros": "us",
    "fuente_titulos": "helvetica-bold",
    "separacion_columnas": 6.0,    # más espacio que esto entre palabras de un renglón = otra columna
    "distancia_max_columna": 40.0,  # un precio más lejos que esto de toda columna queda dudoso
    # Tamaños que no se agregan al nombre (el precio es por unidad)
    "tamanos_sin_nombre": ("unidad",),
    # Renglones que no son productos (se buscan dentro del texto, sin acentos)
    "ignorar": ("lista nº", "lista n°", "liquidacion total"),
    # Palabras de colores: un nombre hecho solo de estas lleva adelante el título de la sección
    "colores": (
        "negro", "negra", "blanco", "blanca", "rojo", "roja", "verde", "azul", "amarillo", "naranja",
        "marron", "gris", "celeste", "rosa", "violeta", "bermellon", "ocre", "siena", "cedro", "caoba",
        "nogal", "viraro", "wengue", "roble", "algarrobo", "petiribi", "tabaco", "marfil", "durazno",
        "crema", "cuero", "beige", "arena", "ingles", "cla", "osc", "c", "o", "color", "colores",
        "brillante", "mate", "satinado",
    ),
}

_NUMERO = re.compile(r"^\$?\d[\d,]*(?:\.\d+)?$")
_YA_DICE_CANTIDAD = re.compile(r"\bx\s*\d", re.IGNORECASE)
_MARCA_BY = re.compile(r"\bby\s+(.+)$", re.IGNORECASE)


def _es_negrita(w: dict) -> bool:
    return "bold" in w.get("fontname", "").lower()


def _segmentos(palabras: list, separacion: float) -> list[dict]:
    """Palabras de un renglón -> tramos de texto separados por espacios grandes."""
    out = []
    for w in palabras:
        if out and w["x0"] - out[-1]["x1"] <= separacion:
            out[-1]["texto"] += " " + w["text"]
            out[-1]["x1"] = w["x1"]
            out[-1]["negrita"] = out[-1]["negrita"] and _es_negrita(w)
        else:
            out.append({"texto": w["text"], "x0": w["x0"], "x1": w["x1"], "negrita": _es_negrita(w)})
    return out


def es_lista_de_colores(nombre: str, colores) -> bool:
    palabras = [p for p in re.split(r"[\s\-/,.]+", norm(nombre)) if p]
    return bool(palabras) and all(p in colores for p in palabras)


def _precios(palabras: list) -> tuple[list, list]:
    """Separa los precios ("$" + número) del resto de las palabras.
    Devuelve ([(centro_x, texto_precio)], palabras_sin_precio)."""
    precios, resto = [], []
    i = 0
    while i < len(palabras):
        w = palabras[i]
        if w["text"] == "$" and i + 1 < len(palabras) and _NUMERO.match(palabras[i + 1]["text"]):
            n = palabras[i + 1]
            precios.append(((w["x0"] + n["x1"]) / 2, n["text"]))
            i += 2
            continue
        if w["text"].startswith("$") and _NUMERO.match(w["text"]):
            precios.append(((w["x0"] + w["x1"]) / 2, w["text"]))
        else:
            resto.append(w)
        i += 1
    return precios, resto


def procesar_pagina(page, numero: int, config: dict) -> list:
    """Renglones de la página: [{"tipo": "titulo"|"producto", ...}] (datos simples)."""
    palabras = page.extract_words(extra_attrs=["fontname", "size"])
    out = []
    for r in renglones_de_palabras(palabras, 3.0):
        texto_r = texto(" ".join(w["text"] for w in r))
        if any(norm(i) in norm(texto_r) for i in config["ignorar"]):
            continue
        precios, resto = _precios(r)
        segs = _segmentos(resto, config["separacion_columnas"]) if resto else []
        tamanos = [((s["x0"] + s["x1"]) / 2, s["texto"]) for s in segs[1:]]
        if segs and config["fuente_titulos"] in resto[0]["fontname"].lower() and not precios:
            out.append({"tipo": "titulo", "texto": segs[0]["texto"], "pagina": numero, "tamanos": tamanos})
        elif not precios and len(segs) > 1 and all(s["negrita"] for s in segs[1:]):
            # "KIT PARCHE      1/4KG 1/2KG": producto con sus propios tamaños (precios abajo)
            out.append({"tipo": "producto", "texto": segs[0]["texto"], "precios": [],
                        "tamanos": tamanos, "pagina": numero})
        else:
            out.append({"tipo": "producto", "texto": texto(" ".join(w["text"] for w in resto)) or "",
                        "precios": precios, "pagina": numero})
    return out


def _nombre_con_tamano(nombre: str, tamano, config: dict) -> str:
    if not tamano or norm(tamano) in config["tamanos_sin_nombre"] or _YA_DICE_CANTIDAD.search(nombre):
        return nombre
    return f"{nombre} {tamano}"


def armar_filas(renglones: list, config: dict) -> list:
    resultado = []
    seccion, tamanos_seccion, marca = None, [], None
    pendiente = []   # líneas de nombre que esperan su precio
    tamanos_producto = []  # tamaños propios del producto pendiente ("KIT PARCHE 1/4KG 1/2KG")

    def cerrar_pendiente():
        if pendiente:
            resultado.append(fila(" ".join(t for t, _ in pendiente), 0.0, categoria=seccion, marca=marca,
                                  origen=f"pág. {pendiente[0][1]}", duda="nombre sin precio"))
            pendiente.clear()

    for r in renglones:
        if r["tipo"] == "titulo":
            cerrar_pendiente()
            tamanos_producto = []
            seccion, tamanos_seccion = r["texto"], r["tamanos"]
            m = _MARCA_BY.search(seccion)
            marca = titulo(m.group(1)) if m else None
            continue
        if not r["precios"]:
            if r.get("tamanos"):
                cerrar_pendiente()
                tamanos_producto = r["tamanos"]
            if r["texto"]:
                pendiente.append((r["texto"], r["pagina"]))
            continue
        # Renglón con precios: el nombre es lo pendiente + lo de este renglón;
        # si no hay nada, el producto es el título de la sección.
        partes = [t for t, _ in pendiente] + ([r["texto"]] if r["texto"] else [])
        nombre = " ".join(partes)
        if not nombre:
            nombre = seccion or ""
        elif seccion and (es_lista_de_colores(nombre, config["colores"]) or norm(nombre).startswith("grupo ")):
            nombre = f"{seccion} {nombre}"
        origen = f"pág. {pendiente[0][1] if pendiente else r['pagina']}"
        pendiente.clear()
        tamanos = tamanos_producto or tamanos_seccion
        tamanos_producto = []
        for x, valor in r["precios"]:
            duda = None
            tamano = None
            if tamanos:
                dist, tamano = min((abs(x - cx), t) for cx, t in tamanos)
                if dist > config["distancia_max_columna"]:
                    duda, tamano = "precio fuera de las columnas de tamaño", None
            elif len(r["precios"]) > 1:
                duda = "varios precios y la sección no tiene tamaños"
            resultado.append(fila(_nombre_con_tamano(nombre, tamano, config),
                                  precio_de(valor, config["formato_numeros"]),
                                  categoria=seccion, marca=marca, origen=origen, duda=duda))
    cerrar_pendiente()
    return resultado


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    paginas = paginas_pdf(contenido, procesar_pagina, config, progreso)
    return armar_filas([r for p in paginas for r in p], config)


PARSER = Parser(
    clave="pinturas_faro",
    firma=Firma(
        tipo="pdf", archivo="«FARO-TEX» en la primera página; matriz producto × tamaño",
        textos=("FARO-TEX",), min_productos=100),
    nombre="Pinturas Faro",
    descripcion="PDF en matriz (producto × tamaño): una variante por precio; precios $ 4,222.00 (coma de miles).",
    funcion=parsear,
    config=CONFIG,
    alias=("pinturas faro", "farotex"),
)
