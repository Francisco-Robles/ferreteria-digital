"""Control de que un archivo sea la lista de ESE proveedor, antes de leerla.

Regla del negocio: cada proveedor manda siempre la misma lista, con el mismo
formato. Si llega cualquier otra cosa (otra lista, un PDF en vez del Excel, un
archivo dañado), se rechaza con un mensaje claro y NO se guarda nada. No hay
"importar igual".

1. El tipo se mira en el CONTENIDO (un PDF renombrado a .xlsx también se rechaza).
2. Después, la firma del formato (ver base.Firma): hojas, títulos de columna y su
   fila, textos fijos del encabezado.
3. Después de leer, un mínimo de productos reconocidos (`chequear_cantidad`).
"""
from __future__ import annotations

import hashlib
import io
import threading
import zipfile
from collections import OrderedDict

from .base import NOMBRE_TIPO, Firma, norm


class ArchivoRechazado(ValueError):
    """El archivo no es la lista que corresponde (o no se puede abrir)."""


UN_TIPO = {"pdf": "un PDF", "xlsx": "un Excel (.xlsx)", "xls": "un Excel viejo (.xls)"}
_EXTENSIONES = {"pdf": (".pdf",), "xlsx": (".xlsx", ".xlsm"), "xls": (".xls",)}
_PAGINAS_VISTAZO = 4    # páginas de un PDF que se leen para buscar los textos fijos
_FILAS_VISTAZO = 40     # filas de cada hoja que se leen para buscar títulos y textos


def tipo_de_contenido(contenido: bytes) -> str:
    """pdf | xlsx | xls | protegido | danado | vacio | otro (según los bytes, no el nombre)."""
    if not contenido or not contenido.strip():
        return "vacio"
    if b"%PDF-" in contenido[:1024]:
        return "pdf"
    if contenido[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(contenido)) as z:
                nombres = set(z.namelist())
        except zipfile.BadZipFile:
            return "danado"
        return "xlsx" if "xl/workbook.xml" in nombres else "otro"
    if contenido[:4] == b"\xd0\xcf\x11\xe0":
        # Un .xlsx con contraseña se guarda como contenedor OLE con "EncryptedPackage"
        return "protegido" if "EncryptedPackage".encode("utf-16-le") in contenido else "xls"
    return "otro"


# ---------------------------------------------------------------- vistazo (con caché)
_CACHE: OrderedDict = OrderedDict()
_LOCK = threading.Lock()


def _celda(v) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return norm(v) if v is not None else ""


def vistazo(contenido: bytes, tipo: str) -> dict:
    """Lo mínimo para controlar la firma: texto de las primeras páginas (PDF) o
    nombres de hojas y sus primeras filas (Excel), ya normalizado."""
    clave = (hashlib.sha1(contenido).hexdigest(), tipo)
    with _LOCK:
        if clave in _CACHE:
            return _CACHE[clave]
    if tipo == "pdf":
        try:
            import pdfplumber
            with pdfplumber.open(io.BytesIO(contenido)) as pdf:
                paginas = [norm(pdf.pages[i].extract_text() or "") for i in range(min(_PAGINAS_VISTAZO, len(pdf.pages)))]
        except Exception:
            raise ArchivoRechazado("No se pudo abrir el PDF: está dañado, incompleto o protegido con contraseña.") from None
        res = {"paginas": paginas}
    else:
        try:
            hojas = {}
            if tipo == "xls":
                import xlrd
                libro = xlrd.open_workbook(file_contents=contenido, on_demand=True)
                for i in range(libro.nsheets):
                    h = libro.sheet_by_index(i)
                    hojas[h.name] = [[_celda(c.value) for c in h.row(r)] for r in range(min(_FILAS_VISTAZO, h.nrows))]
                libro.release_resources()
            else:
                import openpyxl
                libro = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
                try:
                    for ws in libro.worksheets:
                        hojas[ws.title] = [[_celda(c) for c in f] for f in ws.iter_rows(max_row=_FILAS_VISTAZO, values_only=True)]
                finally:
                    libro.close()
        except ArchivoRechazado:
            raise
        except Exception:
            raise ArchivoRechazado("No se pudo abrir la planilla: está dañada, incompleta o protegida con contraseña.") from None
        res = {"hojas": hojas}
    with _LOCK:
        _CACHE[clave] = res
        while len(_CACHE) > 16:
            _CACHE.popitem(last=False)
    return res


# ---------------------------------------------------------------- control de la firma
def _y(cosas: list) -> str:
    return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + " y " + cosas[-1]


def _tiene_titulos(fila: list, titulos: tuple) -> bool:
    """Los títulos, en ese orden, entre las celdas no vacías de la fila."""
    celdas = [c for c in fila if c]
    i = 0
    for t in (norm(x) for x in titulos):
        while i < len(celdas) and celdas[i] != t:
            i += 1
        if i == len(celdas):
            return False
        i += 1
    return True


def _hoja_cumple(filas: list, f: Firma) -> bool:
    arriba = filas[: f.filas]
    for t in f.textos:
        if not any(norm(t) in c for fila in arriba for c in fila):
            return False
    if f.encabezado:
        if f.fila is not None:
            return len(filas) >= f.fila and _tiene_titulos(filas[f.fila - 1], f.encabezado)
        return any(_tiene_titulos(fila, f.encabezado) for fila in arriba)
    return True


def _que_falta_en_hoja(f: Firma) -> str:
    partes = []
    if f.textos:
        partes.append(("el texto " if len(f.textos) == 1 else "los textos ") + _y([f"«{t}»" for t in f.textos]))
    if f.encabezado:
        donde = f" en la fila {f.fila}" if f.fila else ""
        partes.append(f"los títulos «{' · '.join(f.encabezado)}»{donde}")
    hoja = "" if f.hoja in (None, "*") else f" de la hoja «{f.hoja}»"
    return " ni ".join(partes) + hoja


def validar(parser, filename: str, contenido: bytes) -> None:
    """Rechaza (ArchivoRechazado) el archivo si no es la lista del formato `parser`."""
    f: Firma | None = parser.firma
    nombre = parser.nombre
    if f is None:
        raise ArchivoRechazado(f"El formato «{nombre}» no se usa para importar listas de proveedores.")
    tipo = tipo_de_contenido(contenido)
    esperado = NOMBRE_TIPO[f.tipo]
    if tipo == "vacio":
        raise ArchivoRechazado("El archivo está vacío.")
    if tipo == "protegido":
        raise ArchivoRechazado("El archivo está protegido con contraseña: abrilo en Excel, quitale la contraseña, "
                               "guardalo y volvé a probar.")
    if tipo == "danado":
        raise ArchivoRechazado("El archivo está dañado o incompleto: no se puede abrir.")
    if tipo == "otro":
        raise ArchivoRechazado(f"Este archivo no es un Excel ni un PDF. La lista de {nombre} se carga en {esperado}.")
    if tipo != f.tipo:
        disfrazado = (filename or "").lower().endswith(tuple(e for k, es in _EXTENSIONES.items() if k != tipo for e in es))
        aunque = f" (aunque se llame «{filename}»)" if disfrazado else ""
        raise ArchivoRechazado(f"Este archivo es {UN_TIPO[tipo]}{aunque} y la lista de {nombre} se carga en {esperado}.")

    v = vistazo(contenido, tipo)
    otro = " ¿Es la lista de otro proveedor?"
    if tipo == "pdf":
        texto = " ".join(v["paginas"][: f.paginas])
        faltan = [t for t in f.textos if norm(t) not in texto]
        if faltan:
            donde = "la primera página" if f.paginas == 1 else f"las primeras {f.paginas} páginas"
            raise ArchivoRechazado(f"Este archivo no tiene el formato de la lista de {nombre}: no encontré "
                                   f"{_y([f'«{t}»' for t in faltan])} en {donde}.{otro}")
        return

    hojas = v["hojas"]
    problemas = []
    nombres = {norm(h) for h in hojas}
    faltan_hojas = [h for h in f.hojas if norm(h) not in nombres]
    if faltan_hojas:
        problemas.append(("la hoja " if len(faltan_hojas) == 1 else "las hojas ") + _y([f"«{h}»" for h in faltan_hojas]))
    if len(hojas) < f.min_hojas:
        problemas.append(f"las {f.min_hojas} hojas o más que tiene (este archivo tiene {len(hojas)})")
    if f.textos or f.encabezado:
        if f.hoja == "*":
            candidatas = list(hojas.values())
        elif f.hoja is None:
            candidatas = list(hojas.values())[:1]
        else:
            candidatas = [filas for h, filas in hojas.items() if norm(h) == norm(f.hoja)]
        if not any(_hoja_cumple(filas, f) for filas in candidatas):
            problemas.append(_que_falta_en_hoja(f))
    if problemas:
        raise ArchivoRechazado(f"Este archivo no tiene el formato de la lista de {nombre}: no encontré "
                               f"{' ni '.join(problemas)}.{otro}")


def chequear_cantidad(parser, reconocidos: int) -> None:
    """Después de leer: un mínimo de productos reconocidos."""
    minimo = parser.firma.min_productos if parser.firma else 1
    if reconocidos < minimo:
        raise ArchivoRechazado(f"El archivo parece la lista de {parser.nombre}, pero solo reconocí {reconocidos} "
                               f"productos (se esperan al menos {minimo}). ¿Está completo? No se guardó nada.")
