"""Bulones Sur — Excel con una hoja por rubro (Autoperforantes, Fix, Drywall, ...).

Cada hoja:
- fila 1: "BULONES SUR" y la aclaración de la UNIDAD del precio, que cambia por hoja:
  "*Precios por 100 unidades." -> "x 100 u", "*Precios por kilo." -> "kg",
  "*Precios por unidad." -> "unidad". Se guarda en `unidad` de cada producto.
  Si una hoja no la trae, sus filas quedan para revisar.
- fila 6 (aprox.): Código | Descripción | Precio de lista | Descuento | Precio neto.
  Las columnas NO están siempre en el mismo lugar (en algunas hojas la tabla empieza
  una columna más a la derecha y en Autoperforantes el texto está una columna a la
  derecha del título "Descripción"): se detectan por los títulos y por dónde está
  el texto de verdad en cada hoja.
- Precio = "Precio de lista" (redondeado a centavos: viene con decimales de cálculo); descuento = "Descuento" como % (0.23 -> 23). "Precio neto"
  no se carga: la app aplica sola el descuento del producto. Sí se usa de control: si no
  da lista − descuento, la fila queda para revisar.
- Categoría = nombre de la hoja. "Sábana" (vacía) se ignora; las imágenes también.
- IMPORTANTE: el mismo código aparece en hojas distintas con productos distintos
  (ej. 100069 en Fix y en Drywall). El código no identifica el producto: se usa
  código + categoría (`codigo_por_categoria=True`), en la validación y al importar.
"""
from __future__ import annotations

from .base import (
    Firma,
    Parser, Progreso, a_float, buscar_encabezado, codigo_texto, fila, leer_hojas, norm, texto,
)

CONFIG = {
    "ignorar_hojas": ("sabana",),
    "columnas": {
        "codigo": ("codigo", "código"),
        "nombre": ("descripcion", "descripción"),
        "precio": ("precio de lista",),
        "descuento": ("descuento",),
    },
    # Aclaración de la unidad (fila 1): texto que contiene -> unidad que se guarda
    "unidades": (("100 unidades", "x 100 u"), ("kilo", "kg"), ("por unidad", "unidad")),
    "filas_aclaracion": 5,     # dónde buscar la aclaración (primeras filas de la hoja)
    "decimales": 2,            # los precios vienen con decimales de cálculo (470437.0163...): a centavos
    "tolerancia_neto": 0.005,  # control: el "Precio neto" de la lista tiene que dar lista − descuento
}


def unidad_de_hoja(filas: list, config: dict):
    """Unidad del precio según la aclaración de arriba de la hoja (o None)."""
    for f in filas[:config["filas_aclaracion"]]:
        for c in f:
            t = norm(c)
            if "precios por" in t:
                for clave, unidad in config["unidades"]:
                    if clave in t:
                        return unidad
    return None


def _columna_de_texto(filas: list, desde: int, cols: dict) -> int:
    """La columna donde está de verdad la descripción: la del título o la de al lado
    (Autoperforantes tiene el texto una columna a la derecha del título)."""
    j = cols["nombre"]
    candidatas = [j, j + 1] if j + 1 < cols["precio"] else [j]

    def textos(k):
        return sum(1 for f in filas[desde:desde + 200]
                   if k < len(f) and isinstance(f[k], str) and f[k].strip())
    return max(candidatas, key=textos)


def _descuento(valor) -> float:
    d = a_float(valor)
    if 0 < d <= 1:          # viene como fracción: 0.23 = 23 %
        d *= 100
    return round(d, 2)


def parsear_hoja(nombre_hoja: str, filas: list, config: dict) -> list:
    categoria = texto(nombre_hoja)
    i_enc, cols = buscar_encabezado(filas, config["columnas"], max_filas=20)
    if i_enc is None:
        return []
    unidad = unidad_de_hoja(filas, config)
    duda_hoja = None if unidad else "la hoja no dice la unidad del precio (por 100, por kilo...)"
    j_nombre = _columna_de_texto(filas, i_enc + 1, cols)
    # "Precio neto" no se carga, pero sirve de control: tiene que dar lista - descuento
    j_neto = next((j for j, c in enumerate(filas[i_enc]) if norm(c) == "precio neto"), None)
    resultado = []
    for n, f in enumerate(filas[i_enc + 1:], i_enc + 2):
        celda = lambda j: f[j] if j < len(f) else None  # noqa: E731
        codigo, nombre, precio = celda(cols["codigo"]), celda(j_nombre), celda(cols["precio"])
        if all(v is None or (isinstance(v, str) and not v.strip()) for v in (codigo, nombre, precio)):
            continue
        lista, descuento = a_float(precio), _descuento(celda(cols["descuento"]))
        dudas = [duda_hoja] if duda_hoja else []
        neto = celda(j_neto) if j_neto is not None else None
        if isinstance(neto, (int, float)) and lista > 0:
            esperado = lista * (1 - descuento / 100)
            if abs(neto - esperado) > max(1.0, esperado * config["tolerancia_neto"]):
                dudas.append(f"el precio neto de la lista ({neto:.2f}) no da lista − {descuento:g} % ({esperado:.2f})")
        resultado.append(fila(
            nombre, round(lista, config["decimales"]), codigo=codigo_texto(codigo), categoria=categoria,
            descuento=descuento, unidad=unidad,
            origen=f"hoja {categoria}, fila {n}", duda="; ".join(dudas) or None,
        ))
    return resultado


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    hojas = leer_hojas(contenido, filename)
    ignorar = tuple(norm(h) for h in config["ignorar_hojas"])
    resultado = []
    for k, (nombre, filas) in enumerate(hojas.items(), 1):
        if norm(nombre) not in ignorar:
            resultado += parsear_hoja(nombre, filas, config)
        progreso(k, len(hojas), f"Hoja {k} de {len(hojas)}")
    return resultado


PARSER = Parser(
    clave="bulones_sur",
    firma=Firma(
        tipo="xlsx", archivo="hojas por rubro (Autoperforantes, Fix, Drywall…) con «BULONES SUR» arriba y «Precio de lista»",
        hojas=("Autoperforantes", "Fix", "Drywall", "Tuercas", "Arandelas"), hoja="Autoperforantes",
        textos=("BULONES SUR",), encabezado=("Código", "Descripción", "Precio de lista"), filas=12, min_productos=500),
    nombre="Bulones Sur",
    descripcion=("Excel con una hoja por rubro; la unidad del precio (x 100 u, kg, unidad) sale de cada hoja. "
                 "Precio de lista + descuento %. El código se repite entre hojas: se identifica con la categoría."),
    funcion=parsear,
    config=CONFIG,
    alias=("bulones sur",),
    codigo_por_categoria=True,
)
