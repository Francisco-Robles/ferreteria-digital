"""Catálogo Rivera — catálogo PDF de ~72 páginas (el formato más difícil).

Cómo es el PDF:
- Cada página tiene arriba "LISTA DE PRECIOS" y un encabezado con los rubros de la
  página ("Abrazaderas - Aceites - Aceiteras"), y abajo publicidad / pie de página.
- Los productos están en una o dos columnas. Cada producto es un renglón con
  "CODIGO DESCRIPCION (-)" a la izquierda y "$ 1.020,47 unidad" a la derecha.
- Bajo cada subtítulo de rubro (fuente Impact, ej. "Abrazaderas a Cremallera")
  vienen sus productos. Muchos subtítulos tienen debajo, superpuesto, un texto
  viejo de plantilla ("Abrazaderas MicroInox", a veces dos veces).

Cómo se lee (sin depender del orden en que pdfplumber arma las líneas de texto):
1. Se agrupan los caracteres en "corridas" siguiendo el orden en que están
   dibujados en el PDF: cada texto se dibuja seguido, así el nombre y el precio
   quedan en corridas distintas aunque estén a la misma altura.
2. Cada corrida de precio se empareja con la corrida de nombre que está a su
   izquierda en el mismo renglón visual (misma coordenada y).
3. Los subtítulos superpuestos se limpian descartando el texto de plantilla.
4. Subtítulo -> subcategoría; el rubro del encabezado de página que coincide -> categoría.
5. Se quitan los sufijos "(-)" y "(*)"; la unidad del precio ("unidad", "CI" = ciento,
   "Kg.", "caja"...) se guarda aparte normalizada.

Lo que no se puede emparejar con seguridad (un nombre sin precio en su renglón,
un precio sin nombre, texto con letras separadas) sale como fila dudosa.

Rendimiento: leer las 72 páginas con pdfplumber tarda ~18 s; con varios
procesos en paralelo, ~5 s. Se avisa el progreso página por página.
"""
from __future__ import annotations

import io
import os
import re
import tempfile
from collections import Counter


from .base import Firma, Parser, Progreso, a_float, fila, norm, texto

CONFIG = {
    # Fuentes de cada tipo de texto (se compara en minúsculas, por contenido)
    "fuente_productos": "calibri",
    "tam_max_productos": 9.0,
    "fuente_subtitulos": "impact",
    "tam_subtitulos": (9.0, 14.0),
    "fuente_encabezado": "arial",
    "tam_encabezado": (9.5, 10.5),
    "encabezado_hasta_y": 80,
    # Texto viejo de plantilla que aparece superpuesto debajo de los subtítulos
    "textos_de_relleno": ("Abrazaderas MicroInox",),
    # Geometría
    "tolerancia_y": 3.0,          # cuánto pueden diferir en altura nombre y precio de un renglón
    "x_columna_derecha": 200,     # x a partir de la cual un renglón es de la 2ª columna
    # Paralelismo (0 o 1 = sin procesos extra)
    "procesos": 8,
    "paralelo_desde_paginas": 12,
    "paginas_por_tarea": 3,
}

_LETRA = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
_CODIGO = re.compile(r"^(\d{1,7})\s*(.+)$")
_SUFIJOS = re.compile(r"\((?:-|\*)\)")

# Unidad del precio, normalizada
_UNIDADES = {
    "unidad": "unidad", "cada uno": "unidad", "c/u": "unidad",
    "ci": "ciento", "cie": "ciento",
    "kg": "kg", "kgr": "kg",
    "caja": "caja", "caj": "caja", "cja": "caja",
    "par": "par", "pa": "par",
    "rollo": "rollo",
    "mt": "metro", "metro": "metro",
    "doc": "docena", "dc": "docena",
    "paquete": "paquete", "paq": "paquete", "pte": "paquete",
    "gsa": "gruesa",
    "juego": "juego", "jgo": "juego",
    "bli": "blister", "bl": "blister",
    "bol": "bolsa", "bolsa": "bolsa",
    "dis": "display",
    "sin detalles": None, "sin definir": None, "": None,
}


def normalizar_unidad(u: str):
    u0 = norm(u).rstrip(".").strip()
    m = re.match(r"^caja x ?(\d+) ?u?$", u0)
    if m:
        return f"caja x {m.group(1)}"
    if u0 in _UNIDADES:
        return _UNIDADES[u0]
    return texto(u)


# ---------------------------------------------------------------------------
# Caracteres -> corridas de texto
# ---------------------------------------------------------------------------
def _char_min(c: dict) -> dict:
    """Lo único que hace falta de cada carácter (liviano para pasar entre procesos)."""
    return {"text": c["text"], "x0": c["x0"], "x1": c["x1"], "top": c["top"],
            "size": c["size"], "fontname": c["fontname"]}


def corridas(chars: list, filtro) -> list[list]:
    """Agrupa caracteres consecutivos (en el orden en que están dibujados) que
    avanzan hacia la derecha en el mismo renglón."""
    out, cur = [], []
    for c in chars:
        if not filtro(c):
            if cur:
                out.append(cur)
                cur = []
            continue
        if cur:
            p = cur[-1]
            if not (abs(c["top"] - p["top"]) < 2 and -1 < c["x0"] - p["x1"] < 12):
                out.append(cur)
                cur = []
        cur.append(c)
    if cur:
        out.append(cur)
    return out


def texto_corrida(r: list) -> str:
    s = []
    for i, c in enumerate(r):
        if i and c["text"] != " " and r[i - 1]["text"] != " " and c["x0"] - r[i - 1]["x1"] > c["size"] * 0.25:
            s.append(" ")
        s.append(c["text"])
    return re.sub(r"\s+", " ", "".join(s)).strip()


def parece_espaciado(t: str) -> bool:
    """'2 5 2 7 A CEITEX A FLOJA TU ERCA' -> True (letras separadas por espacios)."""
    tokens = t.split()
    sueltos = [x for x in tokens if len(x) == 1 and x.isalnum()]
    return len(tokens) >= 6 and len(sueltos) / len(tokens) >= 0.5


def colapsar_espaciado(t: str) -> str:
    """Junta los caracteres sueltos seguidos: '2 5 2 7 ACEITEX 1 0 0' -> '2527 ACEITEX 100'."""
    out, grupo = [], []
    for tok in t.split():
        if len(tok) == 1 and tok.isalnum():
            grupo.append(tok)
            continue
        if grupo:
            out.append("".join(grupo))
            grupo = []
        out.append(tok)
    if grupo:
        out.append("".join(grupo))
    return " ".join(out)


# ---------------------------------------------------------------------------
# Una página
# ---------------------------------------------------------------------------
def _es(c, fuente: str, tam_min: float, tam_max: float) -> bool:
    return fuente in c["fontname"].lower() and tam_min <= c["size"] <= tam_max


def _subtitulos(chars: list, config: dict) -> list[dict]:
    t0, t1 = config["tam_subtitulos"]
    rs = [r for r in corridas(chars, lambda c: _es(c, config["fuente_subtitulos"], t0, t1))
          if texto_corrida(r)]
    relleno = {norm(t) for t in config["textos_de_relleno"]}
    # Agrupar corridas superpuestas (mismo renglón, rangos x que se pisan)
    grupos: list[list] = []
    for r in rs:
        top, x0, x1 = r[0]["top"], r[0]["x0"], r[-1]["x1"]
        for g in grupos:
            if abs(g[0][0]["top"] - top) < 2 and x0 < max(q[-1]["x1"] for q in g) and x1 > min(q[0]["x0"] for q in g):
                g.append(r)
                break
        else:
            grupos.append([r])
    salida = []
    for g in grupos:
        textos = [texto_corrida(r) for r in g]
        cuenta = Counter(norm(t) for t in textos)
        if len(cuenta) > 1:
            g = [r for r, t in zip(g, textos) if cuenta[norm(t)] == 1 and norm(t) not in relleno] or \
                [r for r, t in zip(g, textos) if norm(t) not in relleno] or g[:1]
        else:
            g = g[:1]
        g.sort(key=lambda r: r[0]["x0"])
        salida.append({"top": g[0][0]["top"], "x0": g[0][0]["x0"],
                       "texto": texto(" ".join(texto_corrida(r) for r in g))})
    return salida


def _terminos_encabezado(chars: list, config: dict) -> list[str]:
    t0, t1 = config["tam_encabezado"]
    cs = sorted((c for c in chars if _es(c, config["fuente_encabezado"], t0, t1)
                 and c["top"] < config["encabezado_hasta_y"]), key=lambda c: c["x0"])
    if not cs:
        return []
    return [t for t in (texto(x) for x in texto_corrida(cs).split(" - ")) if t]


def _prefijo_comun(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def categoria_de(subtitulo: str, terminos: list[str]):
    """El rubro del encabezado de la página que corresponde al subtítulo
    ('Abrazaderas a Cremallera' -> 'Abrazaderas'); si ninguno coincide, la
    primera palabra del subtítulo."""
    s = norm(subtitulo)
    mejor, puntos = None, 0
    for t in terminos:
        p = _prefijo_comun(s, norm(t))
        if p > puntos:
            mejor, puntos = t, p
    if mejor and puntos >= min(4, len(norm(mejor))):
        return texto(mejor)
    # Primera palabra que no sea una marca entre comillas ('“ARS” Tijeras' -> 'Tijeras')
    for palabra in re.split(r"[\s\-/(]+", subtitulo.strip()):
        if len(palabra) >= 3 and not re.match(r"^[\"“”'«]", palabra):
            return texto(palabra)
    return None


def renglones(rs: list, tolerancia: float) -> list[dict]:
    """Junta las corridas que están a la misma altura (renglón visual), sin importar
    en qué orden aparecen en el PDF, y las une de izquierda a derecha. Dos corridas
    que se tocan se pegan sin espacio (nombres partidos: 'ARANDELA GROW' + 'ER')."""
    items = sorted(({"r": r, "top": r[0]["top"], "x0": r[0]["x0"], "x1": r[-1]["x1"],
                     "size": r[0]["size"], "t": texto_corrida(r)} for r in rs if texto_corrida(r)),
                   key=lambda i: i["top"])
    lineas: list[list] = []
    for it in items:
        if lineas and it["top"] - lineas[-1][0]["top"] <= tolerancia:
            lineas[-1].append(it)
        else:
            lineas.append([it])
    salida = []
    for linea in lineas:
        linea.sort(key=lambda i: i["x0"])
        partes = [linea[0]["t"]]
        for prev, it in zip(linea, linea[1:]):
            pegado = it["x0"] - prev["x1"] < prev["size"] * 0.2
            partes.append(it["t"] if pegado else " " + it["t"])
        salida.append({"t": "".join(partes), "top": linea[0]["top"], "x0": linea[0]["x0"]})
    return salida


_PRECIO_EN_TEXTO = re.compile(r"\$\s*(\d[\d.\s]*,\s*\d\s*\d)")
_UNIDAD_INICIO = re.compile(r"^\s*(caja x ?\d+ ?u?|sin detalles|sin definir|cada uno|[^\s\d][^\s]*)?", re.IGNORECASE)


def _separar_registros(t: str) -> list[tuple[str, str, str]]:
    """'COD NOMBRE (-) $ 1.020,47 unidad' -> [(nombre, '1.020,47', 'unidad')].
    Si en el renglón hay varios precios, devuelve un registro por precio."""
    regs = []
    pos = 0
    ms = list(_PRECIO_EN_TEXTO.finditer(t))
    for k, m in enumerate(ms):
        fin = ms[k + 1].start() if k + 1 < len(ms) else len(t)
        u = _UNIDAD_INICIO.match(t[m.end():fin])
        unidad = (u.group(1) or "") if u else ""
        regs.append((t[pos:m.start()].strip(), re.sub(r"\s", "", m.group(1)), unidad))
        pos = m.end() + (u.end() if u else 0)
    return regs


def _limpiar_nombre(t: str) -> str:
    return re.sub(r"\s+", " ", _SUFIJOS.sub(" ", t)).strip(" -")


def procesar_pagina(chars: list, numero: int, config: dict) -> dict:
    """Lee una página. Devuelve {"productos": [...], "sueltas": [...]} con los
    productos en orden de lectura (columna izquierda y después derecha)."""
    rs = corridas(chars, lambda c: _es(c, config["fuente_productos"], 0, config["tam_max_productos"]))
    subtitulos = _subtitulos(chars, config)
    terminos = _terminos_encabezado(chars, config)
    xcol = config["x_columna_derecha"]

    def subtitulo_de(top, x0):
        # El subtítulo más cercano por arriba, en la misma columna
        cand = [s for s in subtitulos if s["top"] < top + 1 and -20 <= x0 - s["x0"] <= 150]
        return max(cand, key=lambda s: s["top"])["texto"] if cand else None

    productos, sueltas = [], []
    for ren in renglones(rs, config["tolerancia_y"]):
        t = ren["t"]
        meta = {"origen": f"pág. {numero}", "_col": 1 if ren["x0"] >= xcol else 0, "_top": ren["top"]}
        sub = subtitulo_de(ren["top"], ren["x0"])
        regs = _separar_registros(t)
        if not regs:
            # Renglón sin precio: si empieza con código es un producto al que le falta el precio
            m = _CODIGO.match(t)
            if m and _LETRA.search(m.group(2)):
                sueltas.append({"nombre": _limpiar_nombre(m.group(2)), "codigo": m.group(1),
                                "subtitulo": sub, **meta})
            continue
        for nombre_t, precio_t, unidad in regs:
            duda = None
            if parece_espaciado(nombre_t):
                nombre_t = colapsar_espaciado(nombre_t)
                duda = "texto con letras separadas: revisar el nombre"
            m = _CODIGO.match(nombre_t)
            if m and _LETRA.search(m.group(2)):
                codigo, nombre_t = m.group(1), m.group(2)
            else:
                codigo = None
                duda = duda or ("precio sin descripción en su renglón" if not _LETRA.search(nombre_t)
                                else "renglón sin código")
            productos.append({
                "nombre": _limpiar_nombre(nombre_t), "codigo": codigo,
                "precio": a_float(precio_t), "unidad": normalizar_unidad(unidad), "duda": duda,
                "subtitulo": sub, "categoria": categoria_de(sub, terminos) if sub else None, **meta,
            })
    productos.sort(key=lambda x: (x["_col"], x["_top"]))
    return {"productos": productos, "sueltas": sueltas}


# ---------------------------------------------------------------------------
# Todo el PDF
# ---------------------------------------------------------------------------
def _procesar_rango(ruta: str, desde: int, hasta: int, config: dict) -> list:
    """(Corre en otro proceso.) Lee las páginas [desde, hasta)."""
    import pdfplumber  # pesado: se carga recién al leer un PDF
    with pdfplumber.open(ruta) as pdf:
        return [(i, procesar_pagina([_char_min(c) for c in pdf.pages[i].chars], i + 1, config))
                for i in range(desde, hasta)]


def _en_paralelo(contenido: bytes, total: int, config: dict, procesos: int, progreso: Progreso) -> list:
    from concurrent.futures import ProcessPoolExecutor, as_completed

    tam = config["paginas_por_tarea"]
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(contenido)
        ruta = tmp.name
    try:
        paginas = [None] * total
        hechas = 0
        with ProcessPoolExecutor(max_workers=min(procesos, -(-total // tam))) as ex:
            tareas = [ex.submit(_procesar_rango, ruta, a, min(a + tam, total), config)
                      for a in range(0, total, tam)]
            for t in as_completed(tareas):
                for i, res in t.result():
                    paginas[i] = res
                    hechas += 1
                progreso(hechas, total, f"Página {hechas} de {total}")
        return paginas
    finally:
        try:
            os.remove(ruta)
        except OSError:
            pass


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    import pdfplumber  # pesado: se carga recién al leer un PDF
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        total = len(pdf.pages)
        procesos = int(os.environ.get("FERRETERIA_PROCESOS", config["procesos"]))
        paginas = None
        if procesos > 1 and total >= config["paralelo_desde_paginas"]:
            try:
                paginas = _en_paralelo(contenido, total, config, procesos, progreso)
            except Exception:
                paginas = None  # si no se pueden usar varios procesos, se hace de a una
        if paginas is None:
            paginas = []
            for i, page in enumerate(pdf.pages):
                paginas.append(procesar_pagina([_char_min(c) for c in page.chars], i + 1, config))
                progreso(i + 1, total, f"Página {i + 1} de {total}")
    return unir_paginas(paginas)


def unir_paginas(paginas: list) -> list:
    """Arma la lista final. Un producto sin subtítulo arriba (en su columna)
    sigue en el rubro anterior (columna anterior o página anterior)."""
    resultado = []
    sub, cat = None, None
    for pagina in paginas:
        for p in pagina["productos"]:
            if p["subtitulo"]:
                sub, cat = p["subtitulo"], p["categoria"]
            resultado.append(fila(p["nombre"], p["precio"], codigo=p["codigo"], categoria=cat,
                                  subcategoria=sub, unidad=p["unidad"], origen=p["origen"],
                                  duda=p["duda"]))
        for s in pagina["sueltas"]:
            resultado.append(fila(s["nombre"], 0.0, codigo=s["codigo"], categoria=cat,
                                  subcategoria=s["subtitulo"] or sub, origen=s["origen"],
                                  duda="nombre sin precio en su renglón"))
    return resultado


PARSER = Parser(
    clave="catalogo_rivera",
    firma=Firma(
        tipo="pdf", archivo="catálogo con «LISTA DE PRECIOS» y www.catalogorivera.example en cada página",
        textos=("LISTA DE PRECIOS", "www.catalogorivera.example"), min_productos=1000),
    nombre="Catálogo Rivera (PDF)",
    descripcion="Catálogo PDF en una o dos columnas: CODIGO DESCRIPCION ... $ precio unidad.",
    funcion=parsear,
    config=CONFIG,
    alias=("catalogo rivera", "rivera"),
)
