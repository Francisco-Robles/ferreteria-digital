"""Separa las filas que leyó un parser en válidas y dudosas (iguales reglas para todos).

Una fila es dudosa si:
  - no tiene precio (precio 0 o vacío),
  - el nombre está vacío, es muy corto o no tiene letras,
  - el código tiene una forma rara (muy largo, símbolos, parece un precio...),
  - el código ya apareció antes en la lista con otro nombre o con otro precio,
  - el propio parser la marcó con un motivo (`duda`), por ejemplo un nombre
    que quedó sin precio en la misma fila.

Las filas repetidas exactamente iguales (mismo código, nombre y precio) no son
dudosas: se cuentan como duplicadas y se usa solo la primera.

Las dudosas NO se descartan: se devuelven aparte para revisarlas antes de importar.
"""
from __future__ import annotations

import re

from .base import norm

_LETRA = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
# Letras, números y lo que se usa en códigos de ferretería: - . / # + " (pulgada) ' * ,
_CODIGO_OK = re.compile(r"^\w[\w ./\-#+\"'*,]*$")
_PARECE_PRECIO = re.compile(r"^\$|^\d{1,3}(\.\d{3})+,\d{1,2}$|^\d+,\d{2}$")
LARGO_MAX_CODIGO = 25
LARGO_MIN_NOMBRE = 3


def codigo_raro(codigo) -> bool:
    c = str(codigo).strip()
    return (
        len(c) > LARGO_MAX_CODIGO
        or not _CODIGO_OK.match(c)
        or "  " in c
        or bool(_PARECE_PRECIO.match(c))
        or (len(c) == 1 and not c.isdigit())
    )


def motivos_de(fila: dict) -> list[str]:
    """Problemas propios de la fila (sin mirar el resto de la lista)."""
    motivos = []
    if fila.get("duda"):
        motivos.append(fila["duda"])
    nombre = (fila.get("nombre") or "").strip()
    if not nombre:
        motivos.append("nombre vacío")
    elif len(nombre) < LARGO_MIN_NOMBRE or not _LETRA.search(nombre):
        motivos.append("nombre muy corto o sin letras")
    if not fila.get("precio") or fila["precio"] <= 0:
        motivos.append("sin precio")
    if fila.get("codigo") and codigo_raro(fila["codigo"]):
        motivos.append("código raro")
    return motivos


def clasificar(filas: list[dict], codigo_por_categoria: bool = False) -> dict:
    """Devuelve {"validas": [...], "dudosas": [... con "motivo"], "duplicados": n}.

    `codigo_por_categoria`: el mismo código en categorías distintas son productos
    distintos (no es un código repetido)."""
    validas, dudosas = [], []
    duplicados = 0
    vistas = set()
    por_codigo: dict = {}

    for f in filas:
        nombre = (f.get("nombre") or "").strip()
        precio = round(f.get("precio") or 0, 2)
        codigo = f.get("codigo")
        if codigo and codigo_por_categoria:
            codigo = (codigo, norm(f.get("categoria")))

        exacta = (codigo, norm(nombre), precio)
        if exacta in vistas:
            duplicados += 1
            continue
        vistas.add(exacta)

        motivos = motivos_de(f)
        if codigo and nombre:
            previo = por_codigo.get(codigo)
            if previo is None:
                por_codigo[codigo] = (nombre, precio)
            elif norm(previo[0]) != norm(nombre):
                motivos.append(f"el código {f.get('codigo')} ya está en la lista como «{previo[0]}»")
            elif previo[1] != precio:
                motivos.append(f"el código {f.get('codigo')} aparece dos veces con distinto precio")

        if motivos:
            dudosas.append({**f, "motivo": "; ".join(motivos)})
        else:
            validas.append(f)

    return {"validas": validas, "dudosas": dudosas, "duplicados": duplicados}
