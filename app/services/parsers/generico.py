"""Parser genérico: el que se usa cuando un proveedor no tiene uno propio.

Es exactamente la lógica que tenía el importador antes de los parsers por
proveedor (la usan Mayorista Delta, Distri Sol y Distri Lima). NO cambiar su salida sin
volver a verificar esas listas.

- Excel: la fila 1 es el encabezado y las columnas se reconocen por su título.
- PDF con tablas "reales": se usan las tablas detectadas.
- PDF de solo texto en columnas: línea por línea. Ejemplos reales:
      [4005] ADHESIVO CONTACTO X 1000 CC. GALI $ 13.142,77   -> [cod] DESC MARCA $ precio
      9624 ABRAZADERA 10-12 T/T (GAS) PERFECTO $ 372,79       -> cod DESC MARCA $ precio
"""
from __future__ import annotations

import io
import re
from typing import List, Optional


from .base import Parser, Progreso, es_xls, leer_hoja

# Sinónimos de encabezados que solemos encontrar en las listas (para Excel/tablas)
ALIASES = {
    "nombre": ["nombre", "producto", "descripcion", "descripción", "detalle", "articulo", "artículo"],
    "marca": ["marca", "fabricante"],
    "categoria": ["categoria", "categoría", "rubro"],
    "subcategoria": ["subcategoria", "subcategoría", "subrubro"],
    "precio": ["precio", "precio venta", "precio unitario", "precio lista", "precio de venta", "importe", "valor", "p. unit", "costo"],
    "codigo": ["codigo", "código", "cod", "sku", "ean", "art", "referencia interna", "referencia", "ref."],
    "descuento": ["descuento", "desc", "bonificacion", "bonificación"],
}

# Precio al final de la línea: admite $ opcional y formato 13.142,77 / 372,79 / 1500
_PRECIO_FIN_RE = re.compile(r"(?:\$\s*)?(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+,\d{1,2}|\d+)\s*$")
# Código al inicio: [4005] o un número de 2+ dígitos seguido de espacio
_CODIGO_BRACKET_RE = re.compile(r"^\s*\[([^\]]+)\]\s+(.+)$")
_CODIGO_NUM_RE = re.compile(r"^\s*([A-Za-z]?\d{2,})\s+(.+)$")
# Palabras que indican encabezado/título (se ignoran esas líneas)
_RUIDO = ("catalogo", "catálogo", "lista de precios", "descripcion marca", "codigo descripcion",
          "precio venta", "pagina", "página", "hoja")


def _normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", str(texto).strip().lower())


def _to_float(valor) -> float:
    if valor is None:
        return 0.0
    s = str(valor).replace("$", "").replace(" ", "")
    if "," in s and "." in s:          # 1.234,56 -> 1234.56
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return float(s) if s not in ("", ".", "-") else 0.0
    except ValueError:
        return 0.0


# ---------------------------------------------------------------------------
# Excel / tablas (filas → dicts por encabezado)
# ---------------------------------------------------------------------------
def _mapear_columnas(encabezados: List[str]) -> dict:
    mapa: dict[str, int] = {}
    for idx, raw in enumerate(encabezados):
        h = _normalizar(raw or "")
        for campo, sinonimos in ALIASES.items():
            if campo in mapa:
                continue
            if any(h == s or s in h for s in sinonimos):
                mapa[campo] = idx
                break
    return mapa


def _dicts_desde_filas(filas: List[List]) -> List[dict]:
    filas = [f for f in filas if f and any(c not in (None, "") for c in f)]
    if not filas:
        return []
    encabezados = [str(c) if c is not None else "" for c in filas[0]]
    mapa = _mapear_columnas(encabezados)
    if "nombre" not in mapa:
        mapa["nombre"] = 0
    if "precio" not in mapa and len(encabezados) > 1:
        mapa["precio"] = 1

    productos = []
    for fila in filas[1:]:
        def celda(campo):
            idx = mapa.get(campo)
            if idx is None or idx >= len(fila):
                return None
            return fila[idx]

        nombre = celda("nombre")
        if not nombre or str(nombre).strip() == "":
            continue
        productos.append({
            "nombre": str(nombre).strip(),
            "marca": str(celda("marca")).strip() if celda("marca") else None,
            "categoria": str(celda("categoria")).strip() if celda("categoria") else None,
            "subcategoria": str(celda("subcategoria")).strip() if celda("subcategoria") else None,
            "precio": _to_float(celda("precio")),
            "codigo": str(celda("codigo")).strip() if celda("codigo") else None,
            "descuento": _to_float(celda("descuento")),
        })
    return productos


def _filas_desde_excel(contenido: bytes, filename: str) -> List[List]:
    if es_xls(contenido, filename):
        return leer_hoja(contenido, filename)  # .xls viejo (xlrd), primera hoja
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True)
    ws = wb.active
    return [list(fila) for fila in ws.iter_rows(values_only=True)]


def _tablas_desde_pdf(pdf, progreso: Progreso) -> List[List]:
    filas: List[List] = []
    total = len(pdf.pages)
    for n, page in enumerate(pdf.pages, 1):
        for tabla in page.extract_tables() or []:
            filas.extend(tabla)
        progreso(n, total * 2, f"Buscando tablas: página {n} de {total}")
    return filas


# ---------------------------------------------------------------------------
# PDF de solo texto (línea por línea)
# ---------------------------------------------------------------------------
def _lineas_desde_pdf(pdf, progreso: Progreso) -> List[str]:
    lineas: List[str] = []
    total = len(pdf.pages)
    for n, page in enumerate(pdf.pages, 1):
        texto = page.extract_text() or ""
        lineas.extend(texto.split("\n"))
        progreso(total + n, total * 2, f"Leyendo texto: página {n} de {total}")
    return lineas


def _parsear_linea(linea: str, has_marca: bool, has_codigo: bool) -> Optional[dict]:
    s = linea.strip()
    if len(s) < 4:
        return None
    low = s.lower()
    if any(k in low for k in _RUIDO):
        return None

    # 1) Precio al final
    m = _PRECIO_FIN_RE.search(s)
    if not m:
        return None
    precio = _to_float(m.group(1))
    if precio <= 0:
        return None
    resto = s[:m.start()].strip().rstrip("$").strip()
    if not resto:
        return None

    # 2) Código al inicio ([xxx] siempre; número solo si la lista tiene columna código)
    codigo = None
    cm = _CODIGO_BRACKET_RE.match(resto)
    if cm:
        codigo, resto = cm.group(1).strip(), cm.group(2).strip()
    elif has_codigo:
        cm = _CODIGO_NUM_RE.match(resto)
        if cm:
            codigo, resto = cm.group(1).strip(), cm.group(2).strip()

    # 3) Marca = último token (solo si la lista tiene columna marca)
    marca = None
    if has_marca:
        partes = resto.rsplit(" ", 1)
        if len(partes) == 2 and len(partes[1]) >= 2:
            resto, marca = partes[0].strip(), partes[1].strip()

    nombre = resto.strip()
    # Descarta líneas basura (deben tener al menos una letra y algo de largo)
    if len(nombre) < 3 or not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]", nombre):
        return None

    return {
        "nombre": nombre, "marca": marca, "categoria": None, "subcategoria": None,
        "precio": precio, "codigo": codigo, "descuento": 0.0,
    }


def _dicts_desde_pdf_texto(lineas: List[str]) -> List[dict]:
    cabeceras = " ".join(lineas[:40]).lower()
    has_marca = "marca" in cabeceras or "fabricante" in cabeceras
    has_codigo = bool(re.search(r"\bcod(igo)?\b", cabeceras)) or "sku" in cabeceras

    productos = []
    for linea in lineas:
        p = _parsear_linea(linea, has_marca, has_codigo)
        if p:
            productos.append(p)
    return productos


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> List[dict]:
    nombre = filename.lower()
    if nombre.endswith((".xlsx", ".xlsm", ".xls")):
        return _dicts_desde_filas(_filas_desde_excel(contenido, filename))
    if nombre.endswith(".pdf"):
        import pdfplumber  # pesado: se carga recién al leer un PDF
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            # Primero intentamos con tablas reales; si no hay, parseamos el texto.
            filas = _tablas_desde_pdf(pdf, progreso)
            productos = _dicts_desde_filas(filas) if len(filas) > 1 else []
            if not productos:
                productos = _dicts_desde_pdf_texto(_lineas_desde_pdf(pdf, progreso))
        return productos
    raise ValueError("Formato no soportado. Usá .xlsx, .xls o .pdf")


PARSER = Parser(
    clave="generico",
    nombre="Genérico",
    descripcion="Excel con títulos en la fila 1, o PDF con una línea por producto "
                "(se usa cuando el proveedor no tiene un formato propio).",
    funcion=parsear,
)
