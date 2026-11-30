"""Adhesivos Cima (también Cima Plus y Cima Pro) — PDF de 18 páginas exportado de un sistema.

    Código | Descripcion | Medida | Bulto | Comercio S/IVA | Precio Sugerido | Precio Sugerido ONLINE | CodBarra
    Adhesivo de contacto                                                     ADHESIVOS CIMA      <- rubro (negrita)
    SBD TR PR 100 E | ADHESIVO DE CONTACTO ADHESIVOS CIMA | 100 ml | 12 | 7.399,90 | 11.906,44 | 15687,79 | 7793300708860
                    | TRANSPARENTE PRECISIÓN 100 ML ESTUCH                                     <- 2ª línea de la fila

PRECIO: se carga el PRECIO SUGERIDO DE VENTA (no "Comercio S/IVA" ni el "ONLINE").
Es una decisión del negocio para este proveedor. Formato argentino ("47.122,53").

- La fila empieza en la línea que tiene los precios; las líneas de abajo sin
  precios completan código, descripción, medida y bulto (cada columna por su x).
- El código puede tener espacios ("SBD TR PR 100 E") y a veces se pega a la
  descripción en el PDF ("SBD TR PR 100 EADHESIVO"): se separa por la posición
  de cada letra, no por espacios.
- Rubro (línea en negrita) -> categoría; la palabra de la derecha (ADHESIVOS CIMA,
  CIMA PLUS, CIMA PRO) -> marca.
- Si la descripción es solo una medida ('12"'), se le pone el rubro adelante ('Sierras 12"').
- Medida y bulto: la medida va al nombre si la descripción no la dice ya; el bulto
  (cantidad por caja) no se guarda: el precio es por unidad.
- El código de barras (EAN) queda en la fila como "codigo_barras" (el modelo
  Producto todavía no tiene dónde guardarlo).
"""
from __future__ import annotations

import re

from .base import Firma, Parser, Progreso, fila, norm, paginas_pdf, precio_de, texto

CONFIG = {
    "formato_numeros": "ar",
    "precio": "sugerido",   # columna que se carga: "sugerido" (no "comercio" ni "online")
    # Dónde empieza cada columna (x de la izquierda de los datos, en puntos del PDF).
    # Los títulos del PDF están centrados y no sirven para esto.
    "x_columnas": {"codigo": 0, "descripcion": 71.5, "medida": 228.0, "bulto": 278.0, "precios": 335.0},
    "x_marca_del_rubro": 400.0,  # en el rubro, lo que está más a la derecha es la marca
    "medida_en_nombre": True,
}

_PRECIO = re.compile(r"^\d{1,3}(?:\.\d{3})*,\d{2}$|^\d+,\d{2}$")
_EAN = re.compile(r"^\d{8,14}$")


def _columna(x: float, xs: dict) -> str:
    col = "codigo"
    for nombre, x0 in sorted(xs.items(), key=lambda kv: kv[1]):
        if x >= x0:
            col = nombre
    return col


def _columnas_de_precio(palabras: list) -> dict:
    """x del centro de cada columna de precio, según los títulos de la página."""
    cent = lambda w: (w["x0"] + w["x1"]) / 2  # noqa: E731
    sugeridos = [w for w in palabras if norm(w["text"]) == "sugerido"]
    comerci = [w for w in palabras if norm(w["text"]).startswith("comerci")]
    online = [w for w in palabras if norm(w["text"]) == "online"]
    barras = [w for w in palabras if norm(w["text"]) == "codbarra"]
    if not (sugeridos and comerci and online):
        return {}
    # "Precio Sugerido" (2 renglones: Precio / Sugerido) es el "Sugerido" que está debajo de un "Precio"
    # y no el de "Precio Sugerido ONLINE": se toma el más cercano a la izquierda del ONLINE.
    sug = min(sugeridos, key=lambda w: cent(w))
    cols = {"comercio": cent(comerci[0]), "sugerido": cent(sug), "online": cent(online[0])}
    if barras:
        cols["ean"] = cent(barras[0])
    return cols


def procesar_pagina(page, numero: int, config: dict) -> list:
    """Renglones de la página (datos simples): rubros, filas con precios y continuaciones."""
    xs = config["x_columnas"]
    palabras = page.extract_words(extra_attrs=["fontname"])
    cols_precio = _columnas_de_precio(palabras)
    # Renglones por altura
    renglones = []
    for w in sorted(palabras, key=lambda w: (w["top"], w["x0"])):
        if renglones and abs(w["top"] - renglones[-1][0]["top"]) <= 2.0:
            renglones[-1].append(w)
        else:
            renglones.append([w])
    # Las letras de cada renglón, para separar el código pegado a la descripción
    chars = sorted((c for c in page.chars if c["text"].strip()), key=lambda c: (c["top"], c["x0"]))

    out = []
    empezo = False
    for r in renglones:
        r.sort(key=lambda w: w["x0"])
        t = texto(" ".join(w["text"] for w in r)) or ""
        nt = norm(t)
        if not empezo:                       # encabezado de la página (fecha, títulos de columnas)
            if nt.startswith("os/iva") or "online" in nt:
                empezo = True
            continue
        if "pagina" in nt and " de " in nt:  # pie: "LBARRIENTOS Página 1 de 18"
            continue
        if all("bold" in w["fontname"].lower() for w in r):
            izq = [w["text"] for w in r if w["x0"] < config["x_marca_del_rubro"]]
            der = [w["text"] for w in r if w["x0"] >= config["x_marca_del_rubro"]]
            out.append({"tipo": "rubro", "texto": " ".join(izq), "marca": " ".join(der), "pagina": numero})
            continue
        celdas = {"codigo": "", "descripcion": "", "medida": "", "bulto": ""}
        alto = r[0]["top"]
        letras = sorted((c for c in chars if abs(c["top"] - alto) <= 2.0 and c["x0"] < xs["precios"]),
                        key=lambda c: c["x0"])
        prev = None
        for c in letras:
            col = _columna((c["x0"] + c["x1"]) / 2, xs)
            if prev is not None and (prev[0] != col or c["x0"] - prev[1] > 1.2):
                celdas[col] += " " if prev[0] == col else ""
            celdas[col] += c["text"]
            prev = (col, c["x1"])
        precios = {}
        ean = None
        for w in r:
            if w["x0"] < xs["precios"]:
                continue
            if _EAN.match(w["text"]) and (not cols_precio.get("ean") or w["x0"] > cols_precio["online"]):
                ean = w["text"]
            elif _PRECIO.match(w["text"]) and cols_precio:
                c = (w["x0"] + w["x1"]) / 2
                cual = min(("comercio", "sugerido", "online"), key=lambda k: abs(cols_precio[k] - c))
                precios[cual] = w["text"]
        out.append({"tipo": "fila" if precios else "sigue", "pagina": numero, "precios": precios,
                    "ean": ean, **{k: texto(v) or "" for k, v in celdas.items()}})
    return out


def _juntar(a: str, b: str) -> str:
    return texto(f"{a} {b}") or ""


def armar_filas(renglones: list, config: dict) -> list:
    resultado = []
    categoria, marca = None, None
    actual = None

    def cerrar():
        if not actual:
            return
        a = actual
        desc, medida = a["descripcion"], a["medida"]
        # Descripción que es solo una medida ('12"' en Sierras): se le pone el rubro adelante
        if categoria and len(re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]", desc)) < 3:
            desc = f"{categoria} {desc}".strip()
        nombre = desc
        if config["medida_en_nombre"] and medida and norm(medida).replace(" ", "") not in norm(desc).replace(" ", ""):
            nombre = f"{desc} {medida}"
        dudas = []
        if not a["precios"].get(config["precio"]):
            dudas.append(f"sin precio {config['precio']}")
        f = fila(nombre, precio_de(a["precios"].get(config["precio"]), config["formato_numeros"]),
                 codigo=a["codigo"] or None, categoria=categoria, marca=marca,
                 origen=f"pág. {a['pagina']}", duda="; ".join(dudas) or None)
        f["codigo_barras"] = a["ean"]
        resultado.append(f)

    for r in renglones:
        if r["tipo"] == "rubro":
            cerrar()
            actual = None
            categoria, marca = r["texto"] or None, (r["marca"].title() if r["marca"] else None)
        elif r["tipo"] == "fila":
            cerrar()
            actual = dict(r)
        elif actual:   # continuación de la fila de arriba
            for k in ("codigo", "descripcion", "medida", "bulto"):
                if r[k]:
                    actual[k] = _juntar(actual[k], r[k])
            actual["ean"] = actual["ean"] or r["ean"]
    cerrar()
    return resultado


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    paginas = paginas_pdf(contenido, procesar_pagina, config, progreso)
    return armar_filas([r for p in paginas for r in p], config)


PARSER = Parser(
    clave="adhesivos_cima",
    firma=Firma(
        tipo="pdf", archivo="«Listas de Precios» con «Precio Sugerido» y productos ADHESIVOS CIMA",
        textos=("Listas de Precios", "Precio Sugerido", "ADHESIVOS CIMA"), min_productos=200),
    nombre="Adhesivos Cima",
    descripcion=("Se carga el PRECIO SUGERIDO DE VENTA (no el de comercio). "
                 "PDF Código / Descripción / Medida / Bulto / precios / CodBarra, por rubros."),
    funcion=parsear,
    config=CONFIG,
    alias=("adhesivos cima", "cima"),
)
