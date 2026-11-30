"""Ferretera Centro — "Lista Ferretera" (PDF sábana exportado de Excel, ~225 páginas).

    CÓDIGO | TÍTULO | PRECIO LISTA            (encabezado repetido en cada página)
    AC1040   Aceitera Aceitodo Multiuso Hogar - 100 Cm3        $ 947
    8525     Llave De Golpe Estriada Recta 34mm Bremen®        $ 26,985

- Un producto por renglón. El código es alfanumérico (AC1040) o numérico (8525).
- Precios en formato de EE.UU., sin decimales: "$ 1,217" = 1217 pesos.
- Los títulos largos se meten debajo de la columna de precio; por eso no se usa
  el texto plano del PDF (mezcla letras de las dos columnas) sino la posición y
  el orden de dibujo de cada carácter: el código, el título y el precio son tres
  tiras de texto separadas.
- La marca sale del "®" ("Bremen®" -> Bremen) cuando es una de las marcas de
  CONFIG["marcas"] (las que la lista usa siempre igual). Si no hay ®, se usa
  igual si el título nombra una de esas marcas. El ® se saca del nombre.
"""
from __future__ import annotations

import re

from .base import Firma, Parser, Progreso, fila, norm, paginas_pdf, precio_de, texto

CONFIG = {
    "formato_numeros": "us",
    # Marcas con ® en la lista (clave sin acentos y en minúscula -> cómo se guarda)
    "marcas": {"bremen": "Bremen", "wembley": "Wembley"},
    "tolerancia_y": 2.0,          # diferencia de altura entre código, título y precio de un renglón
    "separacion_max": 3.0,        # más que esto entre letras = otra tira de texto (otra columna)
    "procesos": 8,
    "paralelo_desde_paginas": 12,
    "paginas_por_tarea": 15,
}

_PRECIO = re.compile(r"^\$\s*\d[\d,]*(?:\.\d+)?$")
_PRECIO_AL_FINAL = re.compile(r"^(.*\S)\s*(\$\s*\d[\d,]*(?:\.\d+)?)$")
_REGISTRADA =re.compile(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)\s*®")


def tiras(chars: list, separacion_max: float) -> list[dict]:
    """Caracteres consecutivos (en el orden en que están dibujados) que siguen
    en el mismo renglón -> una tira de texto con su posición."""
    out, cur = [], None
    for c in chars:
        if cur and abs(c["top"] - cur["top"]) < 1.5 and -1.5 < c["x0"] - cur["x1"] < separacion_max:
            cur["texto"] += c["text"]
            cur["x1"] = c["x1"]
            continue
        if cur:
            out.append(cur)
        cur = {"texto": c["text"], "x0": c["x0"], "x1": c["x1"], "top": c["top"]}
    if cur:
        out.append(cur)
    for t in out:
        t["texto"] = texto(t["texto"]) or ""
    return [t for t in out if t["texto"]]


def marca_y_nombre(titulo: str, marcas: dict) -> tuple:
    """('Llave 34mm Bremen®', ...) -> ('Bremen', 'Llave 34mm Bremen')."""
    marca = None
    for m in _REGISTRADA.finditer(titulo):
        if norm(m.group(1)) in marcas:
            marca = marcas[norm(m.group(1))]
            break
    nombre = texto(re.sub(r"\s*®", "", titulo)) or ""
    if marca is None:
        palabras = set(re.findall(r"[a-z]+", norm(nombre)))
        marca = next((v for k, v in marcas.items() if k in palabras), None)
    return marca, nombre


def renglon_a_fila(partes: list[dict], numero: int, config: dict):
    """Las tiras de un renglón -> fila (o None si es el encabezado)."""
    textos = " ".join(p["texto"] for p in partes)
    if norm(textos).startswith("codigo") and "titulo" in norm(textos):
        return None
    # Título largo que termina pegado al "$" del precio: "... Entrada De Aire$ 21,440"
    separadas = []
    for p in partes:
        m = _PRECIO_AL_FINAL.match(p["texto"])
        if m and not _PRECIO.match(p["texto"]):
            separadas += [{**p, "texto": m.group(1)}, {**p, "texto": m.group(2), "x0": p["x1"]}]
        else:
            separadas.append(p)
    partes = separadas
    precios = [p for p in partes if _PRECIO.match(p["texto"])]
    resto = sorted((p for p in partes if p not in precios), key=lambda p: p["x0"])
    if not resto and not precios:
        return None
    dudas = []
    codigo = resto[0]["texto"] if len(resto) >= 2 else None
    titulo = " ".join(p["texto"] for p in (resto[1:] if codigo else resto))
    if not codigo:
        dudas.append("renglón sin código")
    if not precios:
        dudas.append("renglón sin precio")
    elif len(precios) > 1:
        dudas.append("más de un precio en el renglón")
    precio = precio_de(precios[-1]["texto"], config["formato_numeros"]) if precios else 0.0
    marca, nombre = marca_y_nombre(titulo, config["marcas"])
    return fila(nombre, precio, codigo=codigo, marca=marca, origen=f"pág. {numero}",
                duda="; ".join(dudas) or None)


def procesar_pagina(page, numero: int, config: dict) -> list:
    partes = tiras(page.chars, config["separacion_max"])
    renglones = []
    for p in sorted(partes, key=lambda p: (p["top"], p["x0"])):
        if renglones and abs(p["top"] - renglones[-1][0]["top"]) <= config["tolerancia_y"]:
            renglones[-1].append(p)
        else:
            renglones.append([p])
    filas = (renglon_a_fila(r, numero, config) for r in renglones)
    return [f for f in filas if f]


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    return [f for pagina in paginas_pdf(contenido, procesar_pagina, config, progreso) for f in pagina]


PARSER = Parser(
    clave="ferretera_centro",
    firma=Firma(
        tipo="pdf", archivo="sábana con CÓDIGO / TÍTULO / PRECIO LISTA arriba de cada página",
        textos=("CÓDIGO TÍTULO PRECIO LISTA",), paginas=2, min_productos=1000),
    nombre="Ferretera Centro",
    descripcion="PDF sábana CÓDIGO / TÍTULO / PRECIO LISTA; precios con coma de miles ($ 1,217 = 1217).",
    funcion=parsear,
    config=CONFIG,
    alias=("ferretera centro",),
)
