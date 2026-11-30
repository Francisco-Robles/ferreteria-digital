"""Listas de precios de venta al público (las del negocio, no las de proveedores).

Estructura: lista -> bloques -> (columnas x filas) -> celdas.
- Celda que no existe (o sin precio) = esa medida no existe ("—").
- Precio 0 = precio a definir.

Acá están también las piezas para cargar una lista desde un Excel con un mapeo
explícito de celdas (lo usa `seed_precios_venta.py`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Union

from sqlalchemy.orm import Session

from .. import models


# ---------------------------------------------------------------------------
# Precios escritos a mano
# ---------------------------------------------------------------------------
def parsear_precio(valor) -> Optional[float]:
    """'1700', '1.700', '1700,50', '1.700,50', '$ 1.700' -> número. Vacío -> None.
    Un punto seguido de grupos de 3 cifras es separador de miles ('1.700' = 1700);
    si no, es decimal ('1700.5'). Lanza ValueError si no es un precio."""
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        if valor < 0:
            raise ValueError("El precio no puede ser negativo")
        return float(valor)
    s = re.sub(r"[\s$]", "", str(valor))
    if s == "":
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        raise ValueError(f"«{valor}» no es un precio")
    return float(s)


# Las listas que crea seed_precios_venta.py (y su orden de pestañas al cargarlas)
LISTAS_SEED = ["PPN", "PVC", "Fusion", "Sigas", "Epoxi", "Awaduct"]
# En `ajustes`: claves de listas del seed que se borraron a mano (el seed no las recrea)
AJUSTE_BORRADAS = "precios_venta_borradas"


def tocar(lista: models.ListaPrecios) -> None:
    """Marca la lista como modificada ahora."""
    lista.actualizada = datetime.now()


def precios_en(celdas) -> int:
    """Cuántas celdas tienen precio (incluidos los 0 "a definir")."""
    return sum(1 for c in celdas if c.precio is not None)


def lista_completa(lista: models.ListaPrecios) -> dict:
    """Toda la lista en una sola respuesta: bloques, columnas, filas y celdas."""
    return {
        "id": lista.id, "nombre": lista.nombre, "orden": lista.orden, "nota": lista.nota,
        "actualizada": lista.actualizada, "clave_seed": lista.clave_seed,
        "bloques": [{
            "id": b.id, "titulo": b.titulo, "encabezado_columnas": b.encabezado_columnas, "orden": b.orden,
            "columnas": [{"id": c.id, "titulo": c.titulo, "orden": c.orden} for c in b.columnas],
            "filas": [{
                "id": f.id, "nombre": f.nombre, "nota": f.nota, "orden": f.orden,
                "celdas": {str(c.columna_id): {"precio": c.precio, "nota": c.nota} for c in f.celdas},
            } for f in b.filas],
        } for b in lista.bloques],
    }


def renumerar(items) -> None:
    for i, x in enumerate(sorted(items, key=lambda x: (x.orden or 0, x.id or 0))):
        x.orden = i


def mover(items, item, direccion: str) -> bool:
    """Sube o baja `item` un lugar entre `items` (por `orden`). False si ya está en la punta."""
    renumerar(items)
    ordenados = sorted(items, key=lambda x: x.orden)
    i = ordenados.index(item)
    j = i - 1 if direccion == "arriba" else i + 1
    if j < 0 or j >= len(ordenados):
        return False
    ordenados[i].orden, ordenados[j].orden = ordenados[j].orden, ordenados[i].orden
    return True


def nuevo_bloque(lista: models.ListaPrecios, titulo: str, columnas: list[str],
                 encabezado: Optional[str] = None) -> models.BloquePrecios:
    """Agrega un bloque al final. Sin columnas = bloque simple ("Precio")."""
    bloque = models.BloquePrecios(
        titulo=titulo, encabezado_columnas=encabezado or None,
        orden=max([b.orden or 0 for b in lista.bloques], default=-1) + 1,
    )
    bloque.columnas = [models.ColumnaPrecios(titulo=t, orden=i) for i, t in enumerate(columnas or ["Precio"])]
    lista.bloques.append(bloque)
    return bloque


# ---------------------------------------------------------------------------
# Carga desde Excel con mapeo explícito de celdas (sin heurísticas)
# ---------------------------------------------------------------------------
Precio = Union[str, float, int, None]   # "B13" = leer esa celda; número = valor fijo; None = vacía


@dataclass
class Fila:
    """Una fila con nombre dado a mano. `precios` = rango ("B34:F34", alineado con
    las columnas del bloque) o {título_columna: celda o valor}."""
    nombre: str
    precios: Union[str, dict] = field(default_factory=dict)
    nota: Optional[str] = None
    # Texto que tiene que tener una celda del original (control al cargar), ej. {"G7": "corta 2100"}
    controlar: dict = field(default_factory=dict)


@dataclass
class Celda:
    """Un título que se lee de una celda suelta del original: Celda("B16")."""
    ref: str


@dataclass
class Bloque:
    """`columnas` = rango con los títulos ("B2:C2") o lista de títulos (texto fijo
    o `Celda("B16")` para leerlo de una celda suelta, ej. columnas no contiguas).
    `filas` = rangos "A3:C12" (1ª columna = nombre, el resto = precios) y/o `Fila(...)`."""
    titulo: str
    columnas: Union[str, list]
    filas: list
    encabezado: Optional[str] = None


@dataclass
class Hoja:
    archivo: str
    hoja: str
    bloques: list
    # Correcciones de errores evidentes del original: {texto original (sin espacios de
    # más): texto corregido}. Valen para nombres de filas y títulos de columnas.
    correcciones: dict = field(default_factory=dict)


def _celdas_de_rango(rango: str) -> list[list[str]]:
    from openpyxl.utils import range_boundaries, get_column_letter

    c1, f1, c2, f2 = range_boundaries(rango)
    return [[f"{get_column_letter(c)}{f}" for c in range(c1, c2 + 1)] for f in range(f1, f2 + 1)]


class _Lector:
    """Lee celdas de una hoja y anota cada normalización que hace."""

    def __init__(self, ws, lista: str, correcciones: dict, registro: list):
        self.ws, self.lista, self.correcciones, self.registro = ws, lista, correcciones, registro

    def valor(self, celda: str):
        return self.ws[celda].value

    def texto(self, celda: str, donde: str) -> str:
        crudo = self.valor(celda)
        original = "" if crudo is None else (str(int(crudo)) if isinstance(crudo, float) and crudo.is_integer() else str(crudo))
        limpio = original.strip()
        if limpio != original:
            self.registro.append(f"{self.lista} · {donde} {celda}: espacios de más «{original}» → «{limpio}»")
        corregido = self.correcciones.get(limpio, limpio)
        if corregido != limpio:
            self.registro.append(f"{self.lista} · {donde} {celda}: «{limpio}» → «{corregido}»")
        return corregido

    def precio(self, ref: Precio) -> Optional[float]:
        if ref is None:
            return None
        if isinstance(ref, (int, float)):
            return float(ref)
        v = self.valor(ref)
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if not isinstance(v, (int, float)):
            raise ValueError(f"{self.lista}: la celda {ref} no es un precio ({v!r})")
        return float(v)


def cargar_hoja(db: Session, lista: models.ListaPrecios, wb, mapeo: Hoja, registro: list) -> None:
    """Agrega a `lista` los bloques del mapeo leyendo el libro `wb` (openpyxl)."""
    ws = wb[mapeo.hoja]
    lector = _Lector(ws, lista.nombre, mapeo.correcciones, registro)
    for b in mapeo.bloques:
        if isinstance(b.columnas, str):
            titulos = [lector.texto(c, f"{b.titulo}, columna") for c in _celdas_de_rango(b.columnas)[0]]
        else:
            titulos = [lector.texto(t.ref, f"{b.titulo}, columna") if isinstance(t, Celda) else t
                       for t in b.columnas]
        bloque = nuevo_bloque(lista, b.titulo, titulos, b.encabezado)
        db.flush()
        cols = bloque.columnas
        por_titulo = {c.titulo: c for c in cols}
        orden = 0
        for item in b.filas:
            if isinstance(item, str):                       # rango: nombre + precios
                for celdas in _celdas_de_rango(item):
                    nombre = lector.texto(celdas[0], f"{b.titulo}, fila")
                    precios = [lector.precio(c) for c in celdas[1:]]
                    _agregar_fila(bloque, nombre, None, list(zip(cols, precios)), orden)
                    orden += 1
            else:                                            # Fila(nombre, precios)
                for celda, esperado in item.controlar.items():
                    real = str(lector.valor(celda) or "").strip()
                    if real != esperado:
                        raise ValueError(f"{lista.nombre}: se esperaba «{esperado}» en {celda} y hay «{real}»")
                if isinstance(item.precios, str):
                    precios = [lector.precio(c) for c in _celdas_de_rango(item.precios)[0]]
                    pares = list(zip(cols, precios))
                else:
                    pares = [(por_titulo[t], lector.precio(ref)) for t, ref in item.precios.items()]
                _agregar_fila(bloque, item.nombre, item.nota, pares, orden)
                orden += 1


def _agregar_fila(bloque, nombre, nota, pares, orden) -> None:
    fila = models.FilaPrecios(nombre=nombre, nota=nota, orden=orden)
    fila.celdas = [models.CeldaPrecios(columna_id=col.id, precio=p) for col, p in pares if p is not None]
    bloque.filas.append(fila)
