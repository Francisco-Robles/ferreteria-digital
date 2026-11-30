"""Sanitarios Rio — PDF de ~190 páginas con tablas chicas en dos columnas.

PRECIO: se carga el PRECIO SUGERIDO DE VENTA (es el único precio de la lista).
Es una decisión del negocio para este proveedor. Formato argentino ("285,02", "1988,16").

Cada página tiene dos columnas de tablas (izquierda y derecha). Cada tabla:

    Codo a 90°                       <- título (nombre del producto)
    Cod  Medida  Precio  Bulto       <- encabezado (a veces sin Medida o sin Bulto,
    0111   20    285,02   40            o "Medida en pulgadas", "Potencia en Watts"...)
    0112   25    399,61   25

- Las columnas se separan por la x de cada tramo de texto (no por línea completa).
- Una tabla puede seguir en la página siguiente, en la misma columna: el título
  y las columnas de la tabla se mantienen de una página a otra.
- Nombre = título de la tabla + medida ("Codo a 90° 20"). Si el encabezado dice
  la unidad ("Medida en pulgadas", "en mm"...) se agrega al número ('Niple 1/2"').
- Código = Cod. Bulto (cantidad por bulto) NO se guarda: el precio es por unidad
  y ponerlo en "unidad" haría parecer que el precio es por bulto.
- Hay celdas corridas medio renglón (código o medida más arriba o más abajo que el
  precio): se emparejan por cercanía vertical; si no es claro, la fila queda para revisar.
- Las primeras páginas (reglas de la empresa) y las páginas en blanco no tienen
  tablas, así que no generan filas. Las notas sueltas ("10% de descuento...") se ignoran.
- Precio "#N/A" en la lista -> precio 0 (queda para revisar).
"""
from __future__ import annotations

import re

from .base import Firma, Parser, Progreso, fila, norm, paginas_pdf, precio_de, renglones_de_palabras, texto

CONFIG = {
    "formato_numeros": "ar",
    "x_columna_derecha": 286.0,   # un tramo que empieza a la derecha de esto es de la 2ª columna
    "separacion_tramos": 6.0,     # más espacio que esto entre palabras = otro tramo
    "distancia_max": 12.0,        # código/medida a más de esto (en altura) del precio no se empareja
    "ignorar_renglones": ("fecha lista", "la presente puede sufrir"),
    # Unidad que se agrega a la medida según el título de la columna
    "unidades_de_medida": (("pulgada", '"'), ("milimetro", " mm"), ("en mm", " mm"),
                           ("centimetro", " cm"), ("cm3", " cm3"), ("metro", " m")),
    "procesos": 8,
    "paralelo_desde_paginas": 12,
    "paginas_por_tarea": 10,
}

_PRECIO = re.compile(r"^(?:\d[\d.]*(?:,\d+)?|#N/A)$")
_CODIGO = re.compile(r"^\d{3,}[A-Za-z]?$")   # 0111, 01138, 06057b
_PALABRAS_ENCABEZADO = {"cod", "medida", "precio", "bulto"}


# ---------------------------------------------------------------------------
# Página -> renglones por columna (corre en otro proceso: devuelve datos simples)
# ---------------------------------------------------------------------------
def _tramos(palabras: list, separacion: float) -> list[list]:
    out = []
    for w in palabras:
        if out and w["x0"] - out[-1][-1]["x1"] <= separacion:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def procesar_pagina(page, numero: int, config: dict) -> list:
    """[{"col": 0|1, "y": altura, "pagina": n, "palabras": [{"t", "x0", "x1", "y"}]}]"""
    palabras = page.extract_words()
    ignorar = tuple(norm(i) for i in config["ignorar_renglones"])
    out = []
    for r in renglones_de_palabras(palabras, 2.5):
        t = norm(" ".join(w["text"] for w in r))
        if any(t.startswith(i) for i in ignorar):
            continue
        por_col = {0: [], 1: []}
        for tramo in _tramos(r, config["separacion_tramos"]):
            # por el centro del tramo: un título de la derecha puede empezar un poco antes del corte
            centro = (tramo[0]["x0"] + tramo[-1]["x1"]) / 2
            col = 1 if centro >= config["x_columna_derecha"] else 0
            por_col[col] += [{"t": w["text"], "x0": w["x0"], "x1": w["x1"], "y": w["top"]} for w in tramo]
        for col, ws in por_col.items():
            if ws:
                out.append({"col": col, "y": min(w["y"] for w in ws), "pagina": numero, "palabras": ws})
    return out


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
def _es_encabezado(palabras: list) -> bool:
    ts = {norm(w["t"]) for w in palabras}
    return "cod" in ts and "precio" in ts


def _es_fragmento_de_encabezado(palabras: list) -> bool:
    """Renglón con solo títulos de columna ("Medida  Bulto" partido en otro renglón)."""
    return all(norm(w["t"]) in _PALABRAS_ENCABEZADO for w in palabras)


def _tiene_cod(palabras: list) -> bool:
    return any(norm(w["t"]) == "cod" for w in palabras)


def _precios_y_codigos(palabras: list, limites: list) -> tuple[list, list]:
    """Palabras que son precio (columna Precio) y código (columna Cod) en un renglón.
    Un número entero sin coma solo cuenta como precio si el renglón tiene código
    (si no, es parte de un título o nota: "Codo Canaleta a 90", "si compras 3 rollos")."""
    # (un "código" en letra enorme es parte de un título de sección: "Piezas de 160 mm")
    codigos = [w for w in palabras if _campo(w, limites) == "codigo" and _CODIGO.match(w["t"])
               and (w["x1"] - w["x0"]) / len(w["t"]) < 10]
    precios = [w for w in palabras if _campo(w, limites) == "precio" and _PRECIO.match(w["t"])
               and ("," in w["t"] or w["t"] == "#N/A" or codigos)]
    return precios, codigos


def _es_texto(palabras: list, limites: list) -> bool:
    """Título o nota: empieza con una palabra sin números en la columna del código
    ("Caño 160 mm x 4 metros", "Punta PHS2 doble", "Ejemplo si compras 3 rollos...")."""
    primera = min(palabras, key=lambda w: w["x0"])
    return _campo(primera, limites) == "codigo" and not re.search(r"\d", primera["t"])


def _columnas(palabras: list) -> dict:
    """Encabezado -> {"limites": [(campo, x_desde, x_hasta)], "medida": título de la medida}."""
    ws = sorted(palabras, key=lambda w: w["x0"])
    cod = next(w for w in ws if norm(w["t"]) == "cod")
    # el "Precio" de más a la derecha ("Cod | Precio por blister | Precio | Bulto")
    pre = [w for w in ws if norm(w["t"]) == "precio"][-1]
    bul = next((w for w in ws if norm(w["t"]) == "bulto"), None)
    med = [w for w in ws if cod["x1"] < w["x0"] and w["x1"] < pre["x0"]]
    celdas = [("codigo", cod["x0"], cod["x1"])]
    if med:
        celdas.append(("medida", min(w["x0"] for w in med), max(w["x1"] for w in med)))
    else:
        # Sin título de medida igual puede haber algo entre el código y el precio
        # ("038130  30 sobres  55749,29"): columna de medida sin título.
        celdas.append(("medida", cod["x1"] + 40, pre["x0"] - 10))
    celdas.append(("precio", pre["x0"], pre["x1"]))
    if bul:
        celdas.append(("bulto", bul["x0"], bul["x1"]))
    limites = []
    for i, (campo, x0, x1) in enumerate(celdas):
        desde = (celdas[i - 1][2] + x0) / 2 if i else x0 - 40
        hasta = (x1 + celdas[i + 1][1]) / 2 if i + 1 < len(celdas) else x1 + 15
        limites.append((campo, desde, hasta))
    return {"limites": limites, "medida": " ".join(w["t"] for w in med)}


def _campo(w: dict, limites: list):
    c = (w["x0"] + w["x1"]) / 2
    for campo, desde, hasta in limites:
        if desde <= c < hasta:
            return campo
    return None


def _sufijo(titulo_medida: str, unidades) -> str:
    t = norm(titulo_medida)
    for clave, sufijo in unidades:
        if clave in t:
            return sufijo
    return ""


def _emparejar(precios: list, otros: list, distancia_max: float) -> dict:
    """Asigna cada elemento de `otros` (código o medida) al precio más cercano en
    altura, a lo sumo uno por precio. Devuelve {i_precio: (i_otro, seguro)}."""
    pares = sorted(
        (abs(p["y"] - o["y"]), i, j)
        for i, p in enumerate(precios) for j, o in enumerate(otros)
        if abs(p["y"] - o["y"]) <= distancia_max
    )
    usados_p, usados_o, out = set(), set(), {}
    for d, i, j in pares:
        if i in usados_p or j in usados_o:
            continue
        usados_p.add(i)
        usados_o.add(j)
        # "seguro" si es el más cercano para los dos (o está en el mismo renglón)
        mas_cerca_p = min(abs(precios[i]["y"] - o["y"]) for o in otros)
        mas_cerca_o = min(abs(p["y"] - otros[j]["y"]) for p in precios)
        out[i] = (j, d <= 3 or (d <= mas_cerca_p + 0.5 and d <= mas_cerca_o + 0.5))
    return out


def filas_de_tabla(tabla: dict, config: dict) -> list:
    """Una tabla terminada -> filas. `tabla` = {"titulo", "columnas", "renglones", "duda"}."""
    lim = tabla["columnas"]["limites"]
    precios, codigos, medidas = [], [], []
    for r in tabla["renglones"]:
        if _es_texto(r["palabras"], lim):
            continue   # notas y títulos sueltos: no aportan precios ni medidas
        pr, co = _precios_y_codigos(r["palabras"], lim)
        precios += [{"t": w["t"], "y": r["yg"], "pagina": r["pagina"]} for w in pr]
        codigos += [{"t": w["t"], "y": r["yg"], "pagina": r["pagina"]} for w in co]
        # La medida no siempre está debajo de su título: puede empezar en la columna del
        # código ("0,8 mtrs de manguera") o llegar hasta la del precio ('1/2"' cuando el
        # título "Medida" está corrido a la izquierda). Todo lo que no es código, precio
        # ni bulto es medida.
        usados = {id(w) for w in pr + co}
        medida_r = [w["t"] for w in r["palabras"]
                    if id(w) not in usados and _campo(w, lim) in ("codigo", "medida", "precio")]
        if medida_r:
            medidas.append({"t": " ".join(medida_r), "y": r["yg"], "pagina": r["pagina"]})

    dist = config["distancia_max"]
    cod_de = _emparejar(precios, codigos, dist)
    med_de = _emparejar(precios, medidas, dist)
    sufijo = _sufijo(tabla["columnas"]["medida"], config["unidades_de_medida"])
    titulo = tabla["titulo"] or ""
    resultado = []

    def nombre_con(medida):
        if not medida:
            return titulo
        if sufijo and not re.search(r"[A-Za-z\"”]", medida):
            medida = medida + sufijo
        return f"{titulo} {medida}".strip()

    for i, p in enumerate(precios):
        dudas = [tabla["duda"]] if tabla["duda"] else []
        codigo = medida = None
        if i in cod_de:
            j, seguro = cod_de[i]
            codigo = codigos[j]["t"]
            if not seguro:
                dudas.append("código en otro renglón que el precio")
        else:
            dudas.append("precio sin código")
        if i in med_de:
            j, seguro = med_de[i]
            medida = medidas[j]["t"]
            if not seguro:
                dudas.append("medida en otro renglón que el precio")
        if p["t"] == "#N/A":
            dudas.append("la lista dice #N/A en el precio")
        precio = 0.0 if p["t"] == "#N/A" else precio_de(p["t"], config["formato_numeros"])
        resultado.append(fila(nombre_con(medida), precio, codigo=codigo, origen=f"pág. {p['pagina']}",
                              duda="; ".join(dudas) or None))
    usados = {j for j, _ in cod_de.values()}
    for j, c in enumerate(codigos):
        if j not in usados:
            resultado.append(fila(titulo, 0.0, codigo=c["t"], origen=f"pág. {c['pagina']}",
                                  duda="código sin precio"))
    return resultado


def armar_filas(paginas: list, config: dict) -> list:
    """Recorre las páginas en orden, cada columna con su propio estado."""
    resultado = []
    estado = {c: {"tabla": None, "titulo": None, "sueltos": [], "fragmento": None, "cod_suelto": None}
              for c in (0, 1)}

    def cerrar(e):
        if e["tabla"]:
            resultado.extend(filas_de_tabla(e["tabla"], config))
        e["tabla"] = None

    def cerca(a, b):
        return a is not None and abs(a["yg"] - b["yg"]) <= 20

    def abrir_tabla(e, encabezado: list):
        """Cierra la tabla anterior de la columna y empieza una nueva con este encabezado."""
        # El título es el último renglón de texto antes del encabezado (y el de
        # arriba si está pegado y lejos de la última fila de la tabla anterior).
        titulo, duda = None, None
        if e["sueltos"]:
            ult = e["sueltos"].pop()
            lineas = [ult]
            if e["sueltos"]:
                ant = e["sueltos"][-1]
                ultima_fila = e["tabla"]["ultima_fila"] if e["tabla"] else None
                lejos = ultima_fila is None or ant["yg"] - ultima_fila > 14
                if 0 < ult["yg"] - ant["yg"] <= 11 and lejos:
                    lineas.insert(0, e["sueltos"].pop())
            titulo = texto(" ".join(w["t"] for l in lineas for w in l["palabras"]))
        if not titulo:
            titulo, duda = e["titulo"], "tabla sin título: se usó el de la tabla anterior"
        # lo que quedó suelto antes del título vuelve a la tabla anterior (medidas de la última fila)
        if e["tabla"]:
            e["tabla"]["renglones"] += e["sueltos"]
        e["sueltos"] = []
        cerrar(e)
        e["titulo"] = titulo
        e["tabla"] = {"titulo": titulo, "columnas": _columnas(encabezado), "encabezado": encabezado,
                      "renglones": [], "duda": duda, "ultima_fila": None}

    for pagina in paginas:
        for r in pagina:
            e = estado[r["col"]]
            r = {**r, "yg": r["pagina"] * 10000 + r["y"]}   # altura comparable entre páginas
            ps = r["palabras"]
            # Encabezado partido en dos renglones ("Precio Bulto" arriba y "Cod Medida en pulgada"
            # abajo, o al revés): se juntan las dos partes.
            if not _es_encabezado(ps):
                if _tiene_cod(ps) and cerca(e["fragmento"], r):
                    ps = ps + e["fragmento"]["palabras"]
                    e["fragmento"] = None
                elif _es_fragmento_de_encabezado(ps) and cerca(e["cod_suelto"], r):
                    ps = e["cod_suelto"]["palabras"] + ps
                    e["cod_suelto"] = None
                    abrir_tabla(e, ps)
                    continue
                elif norm(min(ps, key=lambda w: w["x0"])["t"]) == "cod":
                    e["cod_suelto"] = r          # "Cod Medida en pulgada": falta el "Precio"
                    continue
            if e["cod_suelto"] is not None:
                # Encabezado sin "Precio" en ningún lado ("Cod  Medida"): se usan las
                # columnas Precio/Bulto de la tabla anterior de esta columna.
                cs = e["cod_suelto"]["palabras"]
                previo = (e["tabla"] or {}).get("encabezado", [])
                extra = [w for w in previo if norm(w["t"]) in ("precio", "bulto")]
                if not any(norm(w["t"]) == "precio" for w in extra):
                    x = min(w["x0"] for w in cs) + 170
                    extra = [{"t": "Precio", "x0": x, "x1": x + 24, "y": cs[0]["y"]}]
                e["cod_suelto"] = None
                abrir_tabla(e, cs + extra)
            if _es_encabezado(ps):
                if cerca(e["fragmento"], r):
                    ps = ps + e["fragmento"]["palabras"]
                e["fragmento"] = None
                abrir_tabla(e, ps)
                continue
            if _es_fragmento_de_encabezado(ps):
                e["fragmento"] = r
                continue
            if e["tabla"] is None:
                e["sueltos"].append(r)
                continue
            lim = e["tabla"]["columnas"]["limites"]
            ancla = not _es_texto(ps, lim) and any(_precios_y_codigos(ps, lim))
            if ancla:
                # los renglones sueltos entre filas eran medidas corridas: van a la tabla
                e["tabla"]["renglones"] += e["sueltos"] + [r]
                e["sueltos"] = []
                e["tabla"]["ultima_fila"] = r["yg"]
            else:
                e["sueltos"].append(r)   # puede ser el título de la próxima tabla, o una nota
    for e in estado.values():
        if e["tabla"]:
            e["tabla"]["renglones"] += e["sueltos"]
        cerrar(e)
    return resultado


def parsear(contenido: bytes, filename: str, config: dict, progreso: Progreso) -> list:
    paginas = paginas_pdf(contenido, procesar_pagina, config, progreso)
    return armar_filas(paginas, config)


PARSER = Parser(
    clave="sanitarios_rio",
    firma=Firma(
        tipo="pdf", archivo="«Fecha lista» en cada página y tablas Cod / Medida / Precio / Bulto",
        textos=("Fecha lista", "La presente puede sufrir modificaciones sin previo aviso", "Cod Medida Precio Bulto"),
        paginas=4, min_productos=500),
    nombre="Sanitarios Rio",
    descripcion=("Se carga el PRECIO SUGERIDO DE VENTA. PDF con tablas en dos columnas "
                 "(título + Cod / Medida / Precio / Bulto)."),
    funcion=parsear,
    config=CONFIG,
    alias=("sanitarios rio",),
)
