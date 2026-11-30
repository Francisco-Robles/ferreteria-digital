"""Piezas comunes a todos los parsers de listas de proveedores.

Un parser recibe el archivo (bytes) y devuelve una lista de filas con esta forma
(la misma que ya usaba el importador):

    {"nombre", "marca", "categoria", "subcategoria", "precio", "codigo", "descuento"}

y opcionalmente:

    "unidad"  -> a qué cantidad corresponde el precio ("unidad", "ciento", "kg"...)
    "origen"  -> dónde está la fila en el archivo ("fila 120", "pág. 3"), para revisar
    "duda"    -> motivo por el que el parser no está seguro de la fila

Los parsers NO deciden qué filas son dudosas por precio 0, nombre corto, etc.:
eso lo hace `validacion.clasificar()` igual para todos.
"""
from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Optional

# progreso(hecho, total, mensaje) — lo llaman los parsers lentos (PDF por página)
Progreso = Callable[[int, int, str], None]


def _nada(hecho: int, total: int, mensaje: str = "") -> None:
    pass


NOMBRE_TIPO = {"pdf": "PDF", "xlsx": "Excel (.xlsx)", "xls": "Excel viejo (.xls)"}


@dataclass(frozen=True)
class Firma:
    """Cómo es SIEMPRE el archivo de un proveedor (cada proveedor manda un único
    formato). Antes de leer la lista se controla que el archivo la cumpla; si no,
    se rechaza sin guardar nada (ver firma.py). Los textos se comparan sin
    mayúsculas ni acentos."""

    tipo: str                    # "pdf" | "xlsx" | "xls" (se mira el contenido, no la extensión)
    archivo: str                 # qué se espera, para mostrar: "hojas por rubro con 'Precio de lista'"
    textos: tuple = ()           # textos fijos que tienen que estar
    paginas: int = 1             # PDF: en cuántas de las primeras páginas se buscan los textos
    hojas: tuple = ()            # Excel: hojas que tienen que existir
    min_hojas: int = 1           # Excel: cantidad mínima de hojas
    hoja: Optional[str] = None   # Excel: dónde se buscan textos y títulos (None = la primera; "*" = alguna)
    encabezado: tuple = ()       # Excel: títulos de columna, en este orden, en una misma fila
    fila: Optional[int] = None   # Excel: fila de esos títulos (1 = la primera); None = en las primeras `filas`
    filas: int = 30              # Excel: cuántas filas de arriba se miran
    min_productos: int = 20      # productos reconocidos como mínimo (menos = archivo incompleto o equivocado)

    def resumen(self) -> str:
        return f"{NOMBRE_TIPO[self.tipo]} · {self.archivo}"


@dataclass(frozen=True)
class Parser:
    """Un formato de lista. Cada módulo de esta carpeta define un `PARSER`."""

    clave: str                      # identificador estable, se guarda en proveedores.formato_lista
    nombre: str                     # lo que se muestra en pantalla
    descripcion: str                # qué archivo espera
    funcion: Callable[[bytes, str, dict, Progreso], list]
    config: dict = field(default_factory=dict)
    # Palabras que, si aparecen en el nombre del proveedor, eligen este parser solo
    alias: tuple = ()
    # True si en esta lista el código NO alcanza para identificar un producto porque
    # se repite en distintas categorías (hojas) con productos distintos (ej. Bulones Sur).
    # Entonces la validación y el importador usan código + categoría.
    codigo_por_categoria: bool = False
    # Cómo es el archivo (tipo, hojas, títulos, textos fijos). Sin firma, el formato
    # no se puede asignar a un proveedor ni usar para importar.
    firma: Optional[Firma] = None

    def parsear(self, contenido: bytes, filename: str, progreso: Optional[Progreso] = None) -> list:
        return self.funcion(contenido, filename, self.config, progreso or _nada)

    def resumen(self) -> dict:
        return {"clave": self.clave, "nombre": self.nombre, "descripcion": self.descripcion,
                "tipo": self.firma.tipo if self.firma else None,
                "espera": self.firma.resumen() if self.firma else None}


# ---------------------------------------------------------------------------
# Filas
# ---------------------------------------------------------------------------
def fila(nombre, precio, *, codigo=None, marca=None, categoria=None, subcategoria=None,
         descuento=0.0, unidad=None, origen=None, duda=None) -> dict:
    """Arma una fila con la forma que espera el importador."""
    return {
        "nombre": texto(nombre) or "",
        "marca": texto(marca),
        "categoria": texto(categoria),
        "subcategoria": texto(subcategoria),
        "precio": precio if isinstance(precio, float) else a_float(precio),
        "codigo": codigo_texto(codigo),
        "descuento": float(descuento or 0),
        "unidad": texto(unidad),
        "origen": origen,
        "duda": duda,
    }


# ---------------------------------------------------------------------------
# Texto y números
# ---------------------------------------------------------------------------
# Ligaduras tipográficas que traen algunos PDF ("Escoﬁnas" -> "Escofinas")
_LIGADURAS = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"})


def texto(valor) -> Optional[str]:
    """Texto limpio (espacios colapsados, sin ligaduras) o None si está vacío."""
    if valor is None:
        return None
    s = re.sub(r"\s+", " ", str(valor).translate(_LIGADURAS)).strip()
    return s or None


_PREFIJO_CODIGO = re.compile(r"^(?:cod(?:igo)?|código)\s*[:.]\s*", re.IGNORECASE)


def codigo_texto(valor) -> Optional[str]:
    """Código como texto. 2523.0 (número de Excel) -> '2523'; 'COD: MCC-EG' -> 'MCC-EG'."""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    s = texto(valor)
    return _PREFIJO_CODIGO.sub("", s) or None if s else None


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm(s) -> str:
    """Para comparar: minúsculas, sin acentos, espacios colapsados."""
    return re.sub(r"\s+", " ", sin_acentos(str(s or "")).lower()).strip()


def titulo(s: str) -> str:
    """'ELECTRODO SIDERAL' -> 'Electrodo Sideral' (palabras cortas en minúscula)."""
    palabras = []
    for i, p in enumerate(texto(s).split(" ")):
        if i and len(p) <= 2 and p.isalpha():
            palabras.append(p.lower())
        else:
            palabras.append(p[:1].upper() + p[1:].lower())
    return " ".join(palabras)


def a_float(valor) -> float:
    """Convierte un precio a float. Acepta números y textos como '$ 13.142,77',
    '372,79', '1500' o con espacios metidos ('$ 1 .8 5 1 ,6 9')."""
    if valor is None or valor == "":
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor)
    s = re.sub(r"\s+", "", str(valor)).replace("$", "")
    if "," in s and "." in s:          # 1.234,56 -> 1234.56
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return float(s) if s not in ("", ".", "-") else 0.0
    except ValueError:
        return 0.0


def a_float_us(valor) -> float:
    """Como `a_float`, pero para listas con formato de EE.UU.: coma de miles y
    punto decimal. '$ 1,217' -> 1217, '$ 4,222.00' -> 4222.0, '$ 36,400' -> 36400.
    (`a_float` leería esos mismos textos como 1.217 y 4.222.)"""
    if valor is None or valor == "":
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor)
    s = re.sub(r"\s+", "", str(valor)).replace("$", "").replace(",", "")
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return float(s) if s not in ("", ".", "-") else 0.0
    except ValueError:
        return 0.0


# Formato de los números de cada lista: cada parser declara el suyo en CONFIG["formato_numeros"]
FORMATOS_NUMERO = {
    "ar": a_float,      # 1.234,56 (punto de miles, coma decimal) — el de casi todas las listas
    "us": a_float_us,   # 1,234.56 (coma de miles, punto decimal)
}


def precio_de(valor, formato: str = "ar") -> float:
    """Precio según el formato de números de la lista ("ar" o "us")."""
    return FORMATOS_NUMERO[formato](valor)


# ---------------------------------------------------------------------------
# PDF página por página (con varios procesos si el archivo es largo)
# ---------------------------------------------------------------------------
def _paginas_en_rango(ruta: str, desde: int, hasta: int, procesar, config: dict) -> list:
    """(Corre en otro proceso.) Aplica `procesar` a las páginas [desde, hasta)."""
    import pdfplumber

    with pdfplumber.open(ruta) as pdf:
        return [(i, procesar(pdf.pages[i], i + 1, config)) for i in range(desde, hasta)]


def paginas_pdf(contenido: bytes, procesar, config: dict, progreso: Progreso) -> list:
    """Devuelve [procesar(pagina, numero, config) por cada página], en orden.

    `procesar` tiene que ser una función de nivel de módulo (se manda a otros
    procesos) y devolver datos simples (listas, dicts, textos, números).
    Si el PDF tiene muchas páginas usa varios procesos (CONFIG "procesos",
    "paralelo_desde_paginas", "paginas_por_tarea"; la variable de entorno
    FERRETERIA_PROCESOS manda). Si no se puede, lo hace de a una página."""
    import os
    import tempfile
    from concurrent.futures import ProcessPoolExecutor, as_completed

    import pdfplumber

    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        total = len(pdf.pages)
        procesos = int(os.environ.get("FERRETERIA_PROCESOS", config.get("procesos", 1)))
        if procesos > 1 and total >= config.get("paralelo_desde_paginas", 12):
            tam = config.get("paginas_por_tarea", 5)
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(contenido)
                ruta = tmp.name
            try:
                paginas = [None] * total
                hechas = 0
                with ProcessPoolExecutor(max_workers=min(procesos, -(-total // tam))) as ex:
                    tareas = [ex.submit(_paginas_en_rango, ruta, a, min(a + tam, total), procesar, config)
                              for a in range(0, total, tam)]
                    for t in as_completed(tareas):
                        for i, res in t.result():
                            paginas[i] = res
                            hechas += 1
                        progreso(hechas, total, f"Página {hechas} de {total}")
                return paginas
            except Exception:
                pass  # sin varios procesos (p. ej. desde un script sin __main__): de a una
            finally:
                try:
                    os.remove(ruta)
                except OSError:
                    pass
        paginas = []
        for i, page in enumerate(pdf.pages):
            paginas.append(procesar(page, i + 1, config))
            progreso(i + 1, total, f"Página {i + 1} de {total}")
        return paginas


def renglones_de_palabras(palabras: list, tolerancia: float = 2.5) -> list[list]:
    """Agrupa palabras (dicts con x0, x1, top) en renglones visuales, de arriba a
    abajo y cada renglón ordenado de izquierda a derecha."""
    out = []
    for w in sorted(palabras, key=lambda w: (w["top"], w["x0"])):
        if out and abs(w["top"] - out[-1][0]["top"]) <= tolerancia:
            out[-1].append(w)
        else:
            out.append([w])
    return [sorted(r, key=lambda w: w["x0"]) for r in out]


# ---------------------------------------------------------------------------
# Planillas (.xlsx con openpyxl, .xls viejo con xlrd)
# ---------------------------------------------------------------------------
_FIRMA_XLS = b"\xd0\xcf\x11\xe0"  # archivos .xls (formato OLE2 de Excel 97-2003)


def es_xls(contenido: bytes, filename: str = "") -> bool:
    return contenido[:4] == _FIRMA_XLS or (filename.lower().endswith(".xls") and contenido[:2] != b"PK")


def leer_hojas(contenido: bytes, filename: str = "") -> dict:
    """Todas las hojas de una planilla: {nombre_hoja: [[celdas], ...]}.
    Celdas vacías = None; números enteros de .xls vuelven como int."""
    if es_xls(contenido, filename):
        import xlrd

        libro = xlrd.open_workbook(file_contents=contenido)
        hojas = {}
        for hoja in libro.sheets():
            filas = []
            for i in range(hoja.nrows):
                fila_ = []
                for celda in hoja.row(i):
                    v = celda.value
                    if celda.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK) or v == "":
                        v = None
                    elif celda.ctype == xlrd.XL_CELL_NUMBER and float(v).is_integer():
                        v = int(v)
                    fila_.append(v)
                filas.append(fila_)
            hojas[hoja.name] = filas
        return hojas

    import openpyxl

    libro = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True, read_only=True)
    try:
        return {ws.title: [list(f) for f in ws.iter_rows(values_only=True)] for ws in libro.worksheets}
    finally:
        libro.close()


def leer_hoja(contenido: bytes, filename: str = "", hoja=None) -> list:
    """Una hoja por nombre (o índice). Sin `hoja`, la primera."""
    hojas = leer_hojas(contenido, filename)
    if not hojas:
        return []
    if hoja is None:
        return next(iter(hojas.values()))
    if isinstance(hoja, int):
        return list(hojas.values())[hoja]
    for nombre, filas in hojas.items():
        if norm(nombre) == norm(hoja):
            return filas
    raise ValueError(f"La planilla no tiene la hoja «{hoja}» (tiene: {', '.join(hojas)})")


def buscar_encabezado(filas: list, columnas: dict, max_filas: int = 60):
    """Busca la fila de títulos. `columnas` = {campo: [títulos posibles]}.
    Devuelve (índice_fila, {campo: índice_columna}) o (None, {}) si no la encuentra.
    Requiere que estén todos los campos pedidos."""
    for i, f in enumerate(filas[:max_filas]):
        celdas = [norm(c) for c in f]
        mapa = {}
        for campo, opciones in columnas.items():
            opciones = [norm(o) for o in opciones]
            for j, c in enumerate(celdas):
                if c and c in opciones and j not in mapa.values():
                    mapa[campo] = j
                    break
        if len(mapa) == len(columnas):
            return i, mapa
    return None, {}
