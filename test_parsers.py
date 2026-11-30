"""Tests de los parsers de listas de proveedores (con muestras chicas de cada formato).

    python test_parsers.py            # tests con fragmentos (rápido, no necesita archivos)
    python test_parsers.py --reales   # además verifica las listas reales de listas-proveedores/
                                      # y la matriz de firmas (cada lista pasa solo su formato)

Corre sobre una base TEMPORAL propia (nunca toca ferreteria.db).
"""
import dataclasses
import io
import os
import sys
import tempfile
from pathlib import Path

# Importante: base temporal ANTES de importar la app
os.environ["FERRETERIA_DB"] = os.path.join(tempfile.mkdtemp(prefix="ferreteria-test-"), "test.db")

import openpyxl  # noqa: E402

from app.services import parsers  # noqa: E402
from app.services.parsers import base, pinturas_arco, electro_andina, generico, aguaplast, catalogo_rivera, trebol  # noqa: E402
from app.services.parsers import ferretera_centro, bulones_sur, sanitarios_rio, distri_luna, pinturas_faro, plasticos_meridiano, adhesivos_cima  # noqa: E402
from app.services.parsers.validacion import clasificar  # noqa: E402

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CARPETA_LISTAS = Path(__file__).parent / "listas-proveedores"
CARPETA_LISTAS_2 = Path(__file__).parent.parent / "ferre-listas-proveedores"   # Mayorista Delta-11, Distri Sol, Distri Lima


def xlsx(hojas: dict) -> bytes:
    """Arma un Excel en memoria: {nombre_hoja: [[celdas], ...]}."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nombre, filas in hojas.items():
        ws = wb.create_sheet(nombre)
        for f in filas:
            ws.append(f)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def sin_progreso(*_):
    pass


# ---------------------------------------------------------------------------
def test_registro():
    for clave in ("generico", "pinturas_arco", "trebol", "electro_andina", "aguaplast", "catalogo_rivera", "ferretera_centro", "plasticos_meridiano", "sanitarios_rio",
                  "pinturas_faro", "adhesivos_cima", "bulones_sur", "distri_luna", "mayorista_delta", "distri_sol", "distri_lima"):
        assert clave in parsers.PARSERS, clave
    # todos tienen firma salvo el genérico, que no se puede asignar
    assert set(parsers.asignables()) == set(parsers.PARSERS) - {"generico"}, set(parsers.asignables())
    assert "generico" not in [f["clave"] for f in parsers.listar()]
    assert parsers.obtener("bulones_sur").resumen()["espera"].startswith("Excel (.xlsx) · ")
    assert "ejemplo" not in parsers.PARSERS  # la plantilla no se registra

    class Prov:  # proveedor de mentira
        def __init__(self, nombre, formato=None):
            self.nombre, self.formato_lista = nombre, formato

    assert parsers.para_proveedor(Prov("Pinturas Arco")).clave == "pinturas_arco"
    assert parsers.para_proveedor(Prov("Catálogo Rivera")).clave == "catalogo_rivera"
    assert parsers.para_proveedor(Prov("Electro Andina")).clave == "electro_andina"
    assert parsers.para_proveedor(Prov("Mayorista Delta")).clave == "mayorista_delta"
    assert parsers.para_proveedor(Prov("Distri Sol")).clave == "distri_sol"
    assert parsers.para_proveedor(Prov("Distri Lima")).clave == "distri_lima"
    assert parsers.para_proveedor(Prov("Albertoni")).clave == "generico"  # "pinturas_arco" no es palabra suelta
    assert parsers.para_proveedor(Prov("Mayorista Delta", "trebol")).clave == "trebol"  # elegido a mano
    # Proveedores nuevos (por nombre)
    assert parsers.para_proveedor(Prov("Ferretera Centro")).clave == "ferretera_centro"
    assert parsers.para_proveedor(Prov("Ferretera Centro Ferretera")).clave == "ferretera_centro"
    assert parsers.para_proveedor(Prov("Plásticos Meridiano")).clave == "plasticos_meridiano"
    assert parsers.para_proveedor(Prov("Sanitarios Rio")).clave == "sanitarios_rio"
    assert parsers.para_proveedor(Prov("Sanitarios Rio")).clave == "sanitarios_rio"     # a veces se escribe así
    assert parsers.para_proveedor(Prov("Pinturería Pinturas Faro")).clave == "pinturas_faro"
    assert parsers.para_proveedor(Prov("Adhesivos Cima")).clave == "adhesivos_cima"
    assert parsers.para_proveedor(Prov("Jimena")).clave == "generico"   # "ferretera_centro" no es palabra suelta
    assert parsers.para_proveedor(Prov("Bulones Sur")).clave == "bulones_sur"
    assert parsers.para_proveedor(Prov("Distri Luna")).clave == "distri_luna"
    assert parsers.obtener("bulones_sur").codigo_por_categoria and not parsers.obtener("generico").codigo_por_categoria
    # El precio sugerido se avisa en pantalla
    assert "PRECIO SUGERIDO" in parsers.obtener("sanitarios_rio").descripcion
    assert "PRECIO SUGERIDO" in parsers.obtener("adhesivos_cima").descripcion
    print("registro de parsers OK")


def test_base():
    assert base.a_float("$ 13.142,77") == 13142.77
    assert base.a_float("$ 1 .8 5 1 ,6 9") == 1851.69
    assert base.a_float("372,79") == 372.79 and base.a_float(1500) == 1500.0
    assert base.codigo_texto(2523.0) == "2523" and base.codigo_texto("COD: MCC-EG") == "MCC-EG"
    assert base.texto("Escoﬁnas  ﬂex ") == "Escofinas flex"
    assert base.es_xls(b"\xd0\xcf\x11\xe0resto") and not base.es_xls(b"PK\x03\x04")
    # Formato EE.UU. (coma de miles, punto decimal): función aparte
    assert base.a_float_us("$ 1,217") == 1217.0
    assert base.a_float_us("$ 4,222.00") == 4222.0
    assert base.a_float_us("$ 36,400") == 36400.0
    assert base.a_float_us("$ 1,234,567.89") == 1234567.89
    assert base.a_float_us("947") == 947.0 and base.a_float_us(None) == 0.0 and base.a_float_us(12.5) == 12.5
    # a_float sigue igual que antes (esos textos los lee como formato argentino)
    assert base.a_float("$ 1,217") == 1.217 and base.a_float("$ 4,222.00") == 4.222
    assert base.precio_de("$ 1,217", "us") == 1217.0 and base.precio_de("47.122,53", "ar") == 47122.53
    print("helpers OK")


def test_validacion():
    f = lambda nombre, precio, codigo=None, **k: base.fila(nombre, precio, codigo=codigo, **k)  # noqa: E731
    r = clasificar([
        f("Martillo", 100, "A1"),
        f("Martillo", 100, "A1"),            # repetida exacta -> se cuenta y se ignora
        f("Pinza", 0, "A2"),                 # sin precio
        f("", 50, "A3"),                     # nombre vacío
        f("ab", 50, "A4"),                   # nombre corto
        f("Tenaza", 50, "$ 1.234,56"),       # código que parece precio
        f("Llave 10", 50, 'LL-10"'),         # comillas de pulgada: válido
        f("Otra cosa", 70, "A1"),            # código repetido con otro nombre
        f("Martillo", 120, "A1"),            # mismo código y nombre, otro precio
        f("Cinta", 30, duda="nombre sin precio en su renglón"),  # marcada por el parser
    ])
    motivos = [d["motivo"] for d in r["dudosas"]]
    assert r["duplicados"] == 1
    assert [x["codigo"] for x in r["validas"]] == ["A1", 'LL-10"'], r["validas"]
    assert motivos[0] == "sin precio" and motivos[1] == "nombre vacío"
    assert motivos[2] == "nombre muy corto o sin letras" and motivos[3] == "código raro"
    assert "ya está en la lista como «Martillo»" in motivos[4]
    assert "distinto precio" in motivos[5] and motivos[6] == "nombre sin precio en su renglón"
    print("validación de filas dudosas OK")


def test_generico_sin_cambios():
    # Excel con títulos en la fila 1 (como Distri Sol) y líneas de PDF (como Mayorista Delta / Distri Lima)
    contenido = xlsx({"Hoja": [["Referencia interna", "Nombre", "Marca", "Precio de venta con impuestos"],
                               ["2523", "Tenaza 1/2 corte", "3 Puntos", 19887.14]]})
    filas = generico.parsear(contenido, "distri_sol.xlsx", {}, sin_progreso)
    assert filas == [{"nombre": "Tenaza 1/2 corte", "marca": "3 Puntos", "categoria": None, "subcategoria": None,
                      "precio": 19887.14, "codigo": "2523", "descuento": 0.0}], filas
    assert generico._parsear_linea("9624 ABRAZADERA 10-12 T/T (GAS) PERFECTO $ 372,79", True, True) == {
        "nombre": "ABRAZADERA 10-12 T/T (GAS)", "marca": "PERFECTO", "categoria": None, "subcategoria": None,
        "precio": 372.79, "codigo": "9624", "descuento": 0.0}
    print("genérico (Mayorista Delta / Distri Sol / Distri Lima) sin cambios OK")


def test_beto():
    contenido = xlsx({"Hoja1": [
        [None] * 7,
        ["Código", "Producto", "Precio", None, "Código", "Producto", "Precio"],
        ["ace1b", "Aceite bombeador x 1L", 1311.01, None, "PIM10E", "LATEX PIMVAL EXT X 10 LTS", 0],
        ["LINO18", "ACEITE DE PINTOR X 18LT", 0, None, "PIM10I", "LATEX PIMVAL X 10 LTS", 15485.15],
        ["2359", "Latex p/ cercos x 20lts", 56000.56, None, None, None, None],
    ]})
    filas = pinturas_arco.PARSER.parsear(contenido, "pinturas_arco.xlsx")
    assert [f["codigo"] for f in filas] == ["ace1b", "LINO18", "2359", "PIM10E", "PIM10I"]  # izq y después der
    assert filas[3]["origen"] == "fila 3 (der)"
    r = clasificar(filas)
    assert len(r["validas"]) == 3 and [d["codigo"] for d in r["dudosas"]] == ["LINO18", "PIM10E"]
    print("Pinturas Arco (dos bloques lado a lado) OK")


def test_trebol():
    contenido = xlsx({"trebol": [
        [None] * 4,
        [None, "   LISTA AGOSTO", None, "          TEL: 01137733730"],
        [None, "•Aliafor", "•Moldesur"],
        [None, "•Sideral", "•Importados"],
        [None, None, None, "Precios sujetos a variacion sin previo aviso"],
        [None, None, "ALIAFOR"],
        [None, "CODIGO", "DESCRIPCION", "PRECIO"],
        [None, "TRF-4.5E", 'Turbo Fino Ø 4,5"  Azul', 13811.794285714284],
        [None, None, " GRIFERIAS"],
        [None, "COD: MCC-EG", "GRIFERIA MONOCOMANDO MESADA", 17798],
        [None, None, "ELECTRODO SIDERAL"],
        [None, "CODIGO", "DESCRIPCION", "PRECIO"],               # títulos repetidos
        [None, "ES-25", "Electrodo 2,5 mm x kg", 9000.126],
        [None, None, "IMPORTADOS "],
        [None, "TG-1", "Trampera Grande", 1854],
    ]})
    filas = trebol.PARSER.parsear(contenido, "trebol.xlsx")
    assert len(filas) == 4, filas
    a, b, c, d = filas
    assert (a["codigo"], a["precio"], a["marca"], a["categoria"]) == ("TRF-4.5E", 13811.79, "Aliafor", None)
    assert (b["codigo"], b["categoria"], b["marca"]) == ("MCC-EG", "Griferias", None)
    assert (c["categoria"], c["marca"], c["precio"]) == ("Electrodo Sideral", "Sideral", 9000.13)
    assert (d["categoria"], d["marca"]) == ("Importados", None)  # "Importados" no es una marca
    print("Distribuidora Trebol (secciones, encabezado corrido, redondeo) OK")


def test_franco():
    vacias = [[None] * 12 for _ in range(16)]
    hoja = vacias + [
        [None, "CANTIDAD", "SINONIMO", "ALTERNATIVO", "DESCRIPCION", "ADICIONAL", "LISTA +IVA", "LISTA",
         "BULTO +IVA", "BULTO/DIST", "CXB", "DISPONIBILIDAD"],
        ["28ABR0010", None, "NA8009", None, "ABRAZADERA 12MM 12-22MM 100u", "NACIONAL", 93436.2, 77220, 79420.77, 65637, None, "STOCK ALTO"],
        ["01LLA2010", None, "NA1", None, "LLAVE COMBINADA 10mm Cr-v", "B. JACK", 2256, 1864.46, 1900, 1500, 10, "SIN STOCK"],
        ["01LLA9003", None, "NA2", None, "LLAVE COMBINADA 12 mm", "POWER", 5983.34, 4945, 5000, 4000, 10, "STOCK BAJO"],
    ]
    contenido = xlsx({"PRECIO POR ARTICULO": hoja, "HACER PEDIDO": [["CODIGO", "CANTIDAD"]],
                      "HACER PEDIDO POR BULTO": [["CODIGO", "CANTIDAD"]]})
    filas = electro_andina.PARSER.parsear(contenido, "electro_andina.xlsx")
    assert [(f["codigo"], f["precio"], f["marca"]) for f in filas] == [
        ("28ABR0010", 93436.2, None), ("01LLA2010", 2256.0, "BLACK JACK"), ("01LLA9003", 5983.34, "POWER")], filas
    assert filas[0]["origen"] == "fila 18"
    print("Electro Andina (hoja, encabezado en fila 17, LISTA +IVA, marca) OK")


def test_aguaplast():
    lineas = [(1, t) for t in [
        "AGUAPLAST S.R.L.", "FABRICA DE TANQUES", "TEL : 4444-0000 CELULAR 15-5555-0000", "Lista 84",
        "TANQUES DE POLIETILENO", "DIAMETRO ALTURA",
        "Tanque de 300 litros Bicapa 0,82 0,72 ………………………$.. 67700,00",
        "Base de hierro (1050 lts) 1,1 ………………………$.. 51300,00",
        "Tanque 2750 litros tricapa 1,42 1,78 ……………………",       # el precio quedó abajo
        "$.. 471000,00",
    ]] + [(2, t) for t in [
        "ARTICULOS VARIOS",
        "Sopapa diametro 0,40 ……………………….….……………………$.. 1400,00",
        "Bridas ……………………….. ……………………….….……………………$.. 1900,00",
    ]]
    filas = aguaplast.parsear_lineas(lineas, aguaplast.CONFIG)
    nombres = [f["nombre"] for f in filas]
    assert nombres == ["Tanque de 300 litros Bicapa (Ø 0,82 m x 0,72 m alto)", "Base de hierro (1050 lts) (Ø 1,1 m)",
                       "Tanque 2750 litros tricapa (Ø 1,42 m x 1,78 m alto)", "Sopapa diametro 0,40", "Bridas"], nombres
    assert [f["precio"] for f in filas] == [67700, 51300, 471000, 1400, 1900]
    assert filas[0]["categoria"] == "Tanques de Polietileno" and filas[3]["categoria"] == "Articulos Varios"
    assert all(f["marca"] == "Aguaplast" and not f["duda"] for f in filas)
    print("Aguaplast (descripción ……… precio, precio en la línea de abajo) OK")


# --- Rivera: caracteres con posición, como los entrega pdfplumber ---
def chars(t: str, x: float, top: float, fuente="JWTMAH+Calibri", size=7.0) -> list:
    out = []
    for ch in t:
        w = size * 0.5
        out.append({"text": ch, "x0": x, "x1": x + w, "top": top, "size": size, "fontname": fuente})
        x += w
    return out


def test_simon():
    cfg = catalogo_rivera.CONFIG
    impact = "UDFNOF+Impact"
    pagina1 = (
        chars("LISTA DE PRECIOS", 386, 3, "FranklinGothic-Heavy", 24)
        + chars("Abrazaderas - Aceites - Aceiteras", 286, 45, "JZBQAF+ArialMT", 10)
        + chars("Abrazaderas a Cremallera", 76, 88, impact, 11)
        # Nombres primero y precios después (en otro orden que en pantalla): igual se emparejan por altura
        + chars("191 ABRAZADERAS CARBIZ Nº 00 - 9 - 13MM (-)", 80, 100) + chars("4205ABRAZADERA ART 402 (*)", 80, 110)
        + chars("$ 938,47 cada uno", 290, 100) + chars("$ 4.153,62 CI", 290, 110)
        # Subtítulo con dos copias de la plantilla superpuestas
        + chars("Abrazaderas MicroInox", 76, 130, impact, 11) + chars("Abrazaderas MicroInox", 76, 130, impact, 11)
        + chars("Aceiteras", 76, 130, impact, 11)
        # Nombre partido en dos corridas que se tocan + precio con letras separadas
        + chars("7245 ACEITERA GROW", 80, 142) + chars("ER 1/8\"", 80 + 18 * 3.5, 142)
        + chars("$ 1 .8 5 1 ,6 9 unidad", 290, 142)
        # Código y nombre con letras separadas
        + chars("2 5 2 7 A CEITEX A FLOJA TU ERCA S- 1 0 0 CM 3 . (-)", 80, 152) + chars("$ 1.851,69 Jgo", 290, 152)
        # Renglón con código pero sin precio
        + chars("9441 MARTILLO GALPONERO", 80, 162)
        # Publicidad (otra fuente): se ignora
        + chars("Ajustan Siempre...", 422, 154, "NKAOJC+BrushScriptMT", 24)
    )
    pagina2 = chars("2764 ACEITERA PLASTICA 400cc. (-)", 80, 100) + chars("$ 2.454,44 unidad", 290, 100)
    paginas = [catalogo_rivera.procesar_pagina(pagina1, 1, cfg), catalogo_rivera.procesar_pagina(pagina2, 2, cfg)]
    filas = catalogo_rivera.unir_paginas(paginas)

    por_codigo = {f["codigo"]: f for f in filas}
    a = por_codigo["191"]
    assert (a["nombre"], a["precio"], a["unidad"]) == ("ABRAZADERAS CARBIZ Nº 00 - 9 - 13MM", 938.47, "unidad"), a
    assert (a["categoria"], a["subcategoria"]) == ("Abrazaderas", "Abrazaderas a Cremallera")
    b = por_codigo["4205"]
    assert (b["nombre"], b["precio"], b["unidad"]) == ("ABRAZADERA ART 402", 4153.62, "ciento"), b
    c = por_codigo["7245"]
    assert (c["nombre"], c["precio"], c["subcategoria"]) == ('ACEITERA GROWER 1/8"', 1851.69, "Aceiteras"), c
    d = por_codigo["2527"]
    assert d["precio"] == 1851.69 and d["unidad"] == "juego" and "letras separadas" in d["duda"], d
    e = por_codigo["9441"]
    assert e["precio"] == 0 and e["duda"] == "nombre sin precio en su renglón"
    f = por_codigo["2764"]   # página 2 sin subtítulo: sigue en el rubro anterior
    assert (f["subcategoria"], f["categoria"], f["origen"]) == ("Aceiteras", "Aceiteras", "pág. 2"), f
    assert len(filas) == 6
    r = clasificar(filas)
    assert sorted(x["codigo"] for x in r["dudosas"]) == ["2527", "9441"]
    print("Rivera (posiciones, superpuestos, letras separadas, unidades, rubros) OK")


# --- Páginas de PDF de mentira para los parsers que leen palabras/letras con posición ---
class PaginaFalsa:
    def __init__(self, palabras=(), letras=()):
        self._palabras = list(palabras)
        self.chars = list(letras)

    def extract_words(self, **_):
        return [dict(w) for w in self._palabras]


def palabras(t: str, x: float, top: float, fuente="Helvetica", ancho=3.5, size=7.0) -> list:
    """Palabras de `t` a partir de x (cada letra mide `ancho`, el espacio también)."""
    out = []
    for p in t.split(" "):
        if p:
            out.append({"text": p, "x0": x, "x1": x + len(p) * ancho, "top": top, "bottom": top + size,
                        "fontname": fuente, "size": size})
        x += (len(p) + 1) * ancho
    return out


def letras(t: str, x: float, top: float, fuente="Helvetica", ancho=3.5, size=7.0) -> list:
    out = []
    for ch in t:
        out.append({"text": ch, "x0": x, "x1": x + ancho, "top": top, "size": size, "fontname": fuente})
        x += ancho
    return out


def test_im():
    cfg = ferretera_centro.CONFIG
    R, A = "MUFUZY+Roboto-Regular", "MUFUZY+ArialMT"
    titulo_largo = "CLAVADORA ENGRAMPADORA NEUMATICA [Clavos 10-50mm] y [Grampas 25-40 mm] BREMEN® = Repuesto PISTON"
    pagina = PaginaFalsa(letras=(
        chars("CÓDIGO", 187, 55, "MUFUZY+Arial-BoldMT", 9.8) + chars("TÍTULO", 525, 55, "MUFUZY+Arial-BoldMT", 9.8)
        + chars("PRECIO LISTA", 733, 55, "MUFUZY+Arial-BoldMT", 9.8)
        + chars("AC4501", 52.7, 81, R, 9.8) + chars("Aceitera Aceitex Multiuso Total - 110 Cm3", 367.6, 81, R, 9.8)
        + chars("$ 1,217", 778, 81, A, 9.8)
        # código numérico + marca con ®
        + chars("8525", 340, 94, R, 9.8) + chars("Llave De Golpe Estriada Recta 34mm Bremen®", 367.6, 94, R, 9.8)
        + chars("$ 26,985", 772, 94, A, 9.8)
        # título largo que pasa por debajo del precio (el precio se dibuja después)
        + chars("8985", 52.6, 107, A, 9.8) + chars(titulo_largo, 367.6, 107, R, 9.8) + chars("$ 12,103", 772, 107, A, 9.8)
        # título que termina pegado al "$"
        + chars("7819", 52.6, 120, A, 9.8) + chars("Kit De Repuesto Entrada De Aire", 367.6, 120, R, 9.8)
        + chars("$ 21,440", 367.6 + 31 * 4.9, 120, A, 9.8)
        # sin precio en la lista
        + chars("5420", 52.6, 133, A, 9.8) + chars("Exhibidor Bremen® Hojas De Calar", 367.6, 133, R, 9.8)
        + chars("$ 0", 790, 133, A, 9.8)
    ))
    filas = ferretera_centro.procesar_pagina(pagina, 7, cfg)
    assert len(filas) == 5, filas                      # el encabezado no cuenta
    a, b, c, d, e = filas
    assert (a["codigo"], a["nombre"], a["precio"], a["marca"]) == (
        "AC4501", "Aceitera Aceitex Multiuso Total - 110 Cm3", 1217.0, None), a
    assert (b["codigo"], b["nombre"], b["precio"], b["marca"]) == (
        "8525", "Llave De Golpe Estriada Recta 34mm Bremen", 26985.0, "Bremen"), b
    assert c["nombre"] == titulo_largo.replace("®", "") and c["precio"] == 12103.0 and c["marca"] == "Bremen", c
    assert (d["nombre"], d["precio"], d["duda"]) == ("Kit De Repuesto Entrada De Aire", 21440.0, None), d
    assert e["precio"] == 0 and e["origen"] == "pág. 7" and e["marca"] == "Bremen"
    r = clasificar(filas)
    assert [x["codigo"] for x in r["dudosas"]] == ["5420"]
    print("Ferretera Centro (posición de letras, título debajo del precio, formato $ 1,217, marca ®) OK")


def test_meridiano():
    hoja = [[" ATRAS ", None, None, None], [None] * 4,
            ["LLAVES ESFERICAS FUSIÓN REDECO", None, None, None],
            ["CÓDIGO", "DESCRIPCIÓN", "UNIDAD MED.", "PRECIO"],
            [202009, "LLAVE 20 ESF. METAL CON MANIJA METAL REDECO", "CU", 17271.6126],
            ["VEMM63000       ", "LLAVE 63 ESF. METAL CON MANIJA METAL REDECO", "CU", 117226.373],
            [None] * 4,
            ["LLAVES DE PASO VALVULA REDECO ", None, None, None],
            ["CÓDIGO", "DESCRIPCIÓN", "UNIDAD MED.", "PRECIO"],          # encabezado repetido
            [202011, "LLAVE PASO 20 CAB.BRONCE C/CAMP. REDECO", "MTS", 24743.7135]]
    contenido = xlsx({"INDICE": [["Hoja", "Rubro"], [1, "REDECO"]],
                      "REDECO (1)": hoja,
                      "PVC ACCESORIOS (2)": [[" ATRAS "], ["PILETAS DE PVC                "],
                                             ["CÓDIGO", "DESCRIPCIÓN", "UNIDAD MED.", "PRECIO"],
                                             [45060, "BOCA DE ACCESO 63x50  PVC T 3.2", "CU", 0]]})
    filas = plasticos_meridiano.PARSER.parsear(contenido, "plasticos_meridiano.xlsx")
    assert [f["codigo"] for f in filas] == ["202009", "VEMM63000", "202011", "45060"], filas
    a, b, c, d = filas
    assert (a["categoria"], a["subcategoria"], a["unidad"], a["precio"]) == (
        "Redeco", "Llaves Esfericas Fusión Redeco", "unidad", 17271.61), a
    assert b["precio"] == 117226.37 and c["subcategoria"] == "Llaves de Paso Valvula Redeco" and c["unidad"] == "metro"
    assert d["categoria"] == "Pvc Accesorios" and d["origen"] == "hoja PVC ACCESORIOS (2), fila 4"
    assert [x["codigo"] for x in clasificar(filas)["dudosas"]] == ["45060"]   # precio 0
    print("Plásticos Meridiano (57 hojas, sin INDICE, secciones, unidad, 4 decimales) OK")


def test_pinturas_faro():
    H, C, CB, CI = "Helvetica-Bold", "ABCDEE+Cambria", "ABCDEE+Cambria,Bold", "BCDEE+Cambria,Italic"
    w = lambda t, x, top, f=C: palabras(t, x, top, f, ancho=5.5, size=11)  # noqa: E731
    pagina = PaginaFalsa(palabras=(
        w("LISTA Nº 112 - MARZO 2026", 167, 140, H)
        + w("LATEX FARO-TEX", 21.6, 163, H) + w("1Lt", 337.9, 163, H) + w("4Lts", 400.3, 163, H)
        + w("10Lts", 460.9, 163, H)
        + w("LATEX INTERIOR PROFESIONAL", 21.4, 182) + w("$", 329.7, 182) + w("4,222.00", 337.7, 182)
        + w("$", 389.7, 182) + w("10,949.00", 397.7, 182) + w("$", 455.8, 182) + w("23,461.00", 463.8, 182)
        # celda vacía en 1Lt: el precio va a 4Lts por su x
        + w("FINO A LA CAL", 21.4, 198) + w("$", 395.7, 198) + w("2,029.00", 403.7, 198)
        # el nombre ya dice la cantidad: no se le agrega el tamaño
        + w("CAL STA ELENA x20 kg", 21.4, 212) + w("$", 455.8, 212) + w("7,704.00", 463.8, 212)
        + w("SINTETICOS 3 EN 1", 21.6, 230, H) + w("1/4 Lt", 330.7, 230, H) + w("1/2Lt", 398.5, 230, H)
        # nombre en varias líneas, precio en la última
        + w("GRUPO 1", 21.6, 246, CB) + w("NEGRO BRILLANTE/MATE", 21.2, 260, CI)
        + w("VERDE INGLES-MARRON", 21.2, 274, CI) + w("$", 329.7, 274) + w("5,163.00", 337.7, 274)
        + w("POLVOS PARA COLOREAR", 21.6, 292, H) + w("1KG", 337.9, 292, H) + w("25KG", 400.3, 292, H)
        + w("ROJO-AMARILLO", 21.2, 308, "ABCDEE+Calibri") + w("$", 329.7, 308) + w("3,319.00", 337.7, 308)
        + w("$", 389.7, 308) + w("70,355.00", 397.7, 308)
        + w("¡LIQUIDACION TOTAL! ¡20 % DE DESCUENTO LLEVANDO 6 U!", 22.8, 330, "ABCDEE+Cambria,Bold")
        + w("VARIOS by EL GALGO", 21.6, 350, H)
        + w("BANDEJA PARA COLGAR", 21.4, 366) + w("$", 529.4, 366) + w("4,127.00", 537.4, 366)
        # producto con sus propios tamaños (en negrita) y los precios en la línea de abajo
        + w("KIT PARCHE", 21.4, 382) + w("1/4KG", 448.6, 382, CB) + w("1/2KG", 520.0, 382, CB)
        + w("$", 440.0, 396) + w("15,414.00", 448.0, 396) + w("$", 512.0, 396) + w("20,887.00", 520.0, 396)
        + w("LATEX ECO CIBEL - PAREDES BLANCAS", 21.6, 420, H) + w("X20 LTS", 514.8, 420, CB)
        + w("$", 537.6, 436) + w("36,400", 545.6, 436)          # sin nombre: el producto es el título
    ))
    filas = pinturas_faro.armar_filas(pinturas_faro.procesar_pagina(pagina, 1, pinturas_faro.CONFIG), pinturas_faro.CONFIG)
    vistos = [(f["nombre"], f["precio"]) for f in filas]
    assert vistos == [
        ("LATEX INTERIOR PROFESIONAL 1Lt", 4222.0), ("LATEX INTERIOR PROFESIONAL 4Lts", 10949.0),
        ("LATEX INTERIOR PROFESIONAL 10Lts", 23461.0),
        ("FINO A LA CAL 4Lts", 2029.0),
        ("CAL STA ELENA x20 kg", 7704.0),
        ("SINTETICOS 3 EN 1 GRUPO 1 NEGRO BRILLANTE/MATE VERDE INGLES-MARRON 1/4 Lt", 5163.0),
        ("POLVOS PARA COLOREAR ROJO-AMARILLO 1KG", 3319.0), ("POLVOS PARA COLOREAR ROJO-AMARILLO 25KG", 70355.0),
        ("BANDEJA PARA COLGAR", 4127.0),
        ("KIT PARCHE 1/4KG", 15414.0), ("KIT PARCHE 1/2KG", 20887.0),
        ("LATEX ECO CIBEL - PAREDES BLANCAS X20 LTS", 36400.0),
    ], vistos
    assert filas[0]["categoria"] == "LATEX FARO-TEX" and filas[0]["codigo"] is None
    assert filas[8]["marca"] == "El Galgo" and filas[8]["categoria"] == "VARIOS by EL GALGO"
    assert not clasificar(filas)["dudosas"]
    print("Pinturas Faro (matriz producto x tamaño, celdas vacías, varias líneas, formato $ 4,222.00) OK")


def test_adhesivos_cima():
    B = "Helvetica-Bold"

    def texto_en(t, x, top, fuente="Helvetica"):
        return palabras(t, x, top, fuente), letras(t, x, top, fuente)

    partes = [
        texto_en("Código", 29.7, 127.9, B), texto_en("Descripcion", 128, 127.9, B), texto_en("Medida", 240.3, 127.9, B),
        texto_en("Bulto", 299.1, 127.9, B), texto_en("Comerci", 343.8, 127.9, B), texto_en("Precio", 390.9, 127.9, B),
        texto_en("Precio Sugerido", 432.2, 127.9, B), texto_en("CodBarra", 513.6, 127.9, B),
        texto_en("oS/IVA", 346.9, 136.9, B), texto_en("Sugerido", 387.0, 136.9, B), texto_en("ONLINE", 448.8, 136.9, B),
        texto_en("Adhesivo de contacto", 16.2, 149.9, B), texto_en("ADHESIVOS CIMA", 446.4, 149.9, B),
        # código pegado a la descripción: "SBD TR PR 100 EADHESIVO" (termina justo donde empieza la descripción)
        texto_en("SBD TR PR 100 E", 72.6 - 15 * 3.5, 178.0), texto_en("ADHESIVO DE CONTACTO", 72.6, 178.0),
        texto_en("7.399,90", 352.9, 178.0), texto_en("11.906,44", 397.4, 178.0), texto_en("15687,79", 470.1, 178.0),
        texto_en("7793300708860", 513.7, 178.0),
        texto_en("TRANSPARENTE PRECISIÓN 100 ML", 72.6, 185.9),             # 2ª línea de la fila
        texto_en("SBD 25 ST", 14.2, 192.0), texto_en("Fórmula sin tolueno", 72.6, 192.0),
        texto_en("25 cc", 229.1, 192.0), texto_en("24 blisters", 279.1, 192.0),
        texto_en("2.589,66", 352.9, 192.0), texto_en("4.166,77", 401.3, 192.0), texto_en("5490,08", 474.1, 192.0),
        texto_en("7793300423527", 513.7, 192.0),
        texto_en("LBARRIENTOS Página 1 de 18", 16, 820),
    ]
    pagina = PaginaFalsa(palabras=[w for p in partes for w in p[0]], letras=[c for p in partes for c in p[1]])
    filas = adhesivos_cima.armar_filas(adhesivos_cima.procesar_pagina(pagina, 1, adhesivos_cima.CONFIG), adhesivos_cima.CONFIG)
    assert len(filas) == 2, filas
    a, b = filas
    assert (a["codigo"], a["nombre"], a["precio"], a["codigo_barras"]) == (
        "SBD TR PR 100 E", "ADHESIVO DE CONTACTO TRANSPARENTE PRECISIÓN 100 ML", 11906.44, "7793300708860"), a
    assert (a["categoria"], a["marca"], a["origen"]) == ("Adhesivo de contacto", "Adhesivos Cima", "pág. 1")
    # precio sugerido (no el de comercio 2.589,66 ni el online 5490,08); la medida va al nombre
    assert (b["codigo"], b["nombre"], b["precio"]) == ("SBD 25 ST", "Fórmula sin tolueno 25 cc", 4166.77), b
    print("Adhesivos Cima (precio sugerido, código pegado, 2 líneas, rubro y marca, EAN) OK")


def test_sanitarios_rio():
    def renglon(col, y, pagina, *items):
        return {"col": col, "y": y, "pagina": pagina,
                "palabras": [{"t": t, "x0": x0, "x1": x1, "y": y} for t, x0, x1 in items]}

    enc_izq = [("Cod", 53, 70), ("Medida", 169, 207), ("Precio", 223, 247), ("Bulto", 253, 279)]
    pag1 = [
        renglon(0, 40, 1, ("Codo", 53, 75), ("a", 78, 83), ("90°", 86, 100)),
        renglon(0, 55, 1, *enc_izq),
        renglon(0, 70, 1, ("0111", 53, 71), ("20", 196, 207), ("285,02", 220, 250), ("40", 268, 279)),
        renglon(0, 85, 1, ("0112", 53, 71), ("25", 196, 207), ("399,61", 220, 250), ("25", 268, 279)),
        # nota con un número en la columna del precio: no es un producto
        renglon(0, 100, 1, ("Ejemplo", 53, 90), ("si", 92, 100), ("compras", 102, 140), ("3", 230, 236)),
        # título con un número en la columna del código: sigue siendo título
        renglon(0, 120, 1, ("Caño", 53, 79), ("160", 85, 101), ("mm", 104, 124), ("x", 126, 132), ("4", 135, 140),
                ("metros", 143, 177)),
        renglon(0, 135, 1, *enc_izq),
        renglon(0, 150, 1, ("02177", 53, 76), ("160mm", 171, 207), ("60627,02", 215, 250), ("10", 268, 279)),
        # medida que empieza a la izquierda del título "Medida"
        renglon(0, 165, 1, ("02730", 53, 76), ("0,8", 101, 114), ("mtrs", 117, 140), ("13361,11", 215, 250)),
        # derecha: encabezado partido en dos renglones y celdas corridas medio renglón
        renglon(1, 38, 1, ("Niples", 290, 323), ("epoxi", 325, 352)),
        renglon(1, 50, 1, ("Precio", 467, 491), ("Bulto", 500, 526)),
        renglon(1, 54, 1, ("Cod", 290, 307), ("Medida", 348, 386), ("en", 389, 401), ("pulgadas", 403, 448)),
        renglon(1, 68, 1, ("0700", 290, 313), ("839,08", 464, 494)),
        renglon(1, 72, 1, ("1/2", 418, 434), ("x", 436, 442), ("5cm", 444, 458)),
        renglon(1, 90, 1, ("1/2", 418, 434), ("x", 436, 442), ("25cm", 444, 458), ("#N/A", 469, 494)),
        # tabla sin columna Medida: lo que está entre código y precio igual es la medida
        renglon(1, 120, 1, ("Ultra", 357, 383), ("Blocks", 385, 417), ("Raticida", 420, 460)),
        renglon(1, 135, 1, ("Cod", 290, 307), ("Precio", 467, 491), ("Bulto", 500, 526)),
        renglon(1, 150, 1, ("038140", 290, 317), ("24", 399, 410), ("blisters", 413, 448), ("7462,01", 464, 494),
                ("20", 515, 526)),
        renglon(1, 200, 1, ("Codo", 370, 391), ("Canaleta", 394, 429), ("a", 431, 436), ("90", 438, 447)),
        renglon(1, 215, 1, ("Cod", 290, 307), ("Medida", 377, 408), ("Precio", 467, 491), ("Bulto", 505, 526)),
        renglon(1, 230, 1, ("010209", 290, 324), ("Codo", 381, 407), ("4144,47", 464, 494), ("10", 515, 526)),
    ]
    # la tabla de la izquierda sigue en la página siguiente, sin título ni encabezado
    pag2 = [renglon(0, 58, 2, ("02731", 53, 76), ("1,5", 101, 114), ("mtrs", 117, 140), ("15663,65", 215, 250))]
    filas = sanitarios_rio.armar_filas([pag1, pag2], sanitarios_rio.CONFIG)
    vistos = {f["codigo"] or f["nombre"]: (f["nombre"], f["precio"]) for f in filas}
    assert vistos["0111"] == ("Codo a 90° 20", 285.02), vistos
    assert vistos["0112"] == ("Codo a 90° 25", 399.61)
    assert vistos["02177"] == ("Caño 160 mm x 4 metros 160mm", 60627.02)
    assert vistos["02730"] == ("Caño 160 mm x 4 metros 0,8 mtrs", 13361.11)
    assert vistos["02731"] == ("Caño 160 mm x 4 metros 1,5 mtrs", 15663.65)      # siguió en la pág. 2
    assert vistos["0700"] == ('Niples epoxi 1/2 x 5cm', 839.08)
    assert vistos["038140"] == ("Ultra Blocks Raticida 24 blisters", 7462.01)
    assert vistos["010209"] == ("Codo Canaleta a 90 Codo", 4144.47)
    na = [f for f in filas if f["codigo"] is None]
    assert len(na) == 1 and na[0]["nombre"] == "Niples epoxi 1/2 x 25cm" and na[0]["precio"] == 0
    assert "#N/A" in na[0]["duda"]
    assert len(filas) == 9, [f["nombre"] for f in filas]     # la nota "si compras 3" no es un producto
    assert next(f for f in filas if f["codigo"] == "02731")["origen"] == "pág. 2"
    print("Sanitarios Rio (dos columnas, tabla que sigue de página, encabezado partido, celdas corridas, #N/A) OK")


def libro_bulones_sur() -> bytes:
    """Muestra mínima con las variantes de la lista de Bulones Sur."""
    def hoja(aclaracion, desplazada=False, hueco=False, filas=()):
        pre = [None] if desplazada else []
        enc = pre + (["Código", "Descripción", None, "Precio de lista", "Descuento", "Precio neto"] if hueco
                     else ["Código", "Descripción", "Precio de lista", "Descuento", "Precio neto"])
        datos = []
        for cod, desc, lista, dto, neto in filas:
            datos.append(pre + ([cod, None, desc, lista, dto, neto] if hueco else [cod, desc, lista, dto, neto]))
        arriba = [["              BULONES SUR", None, aclaracion]] + [[None]] * 4
        return arriba + [enc] + datos
    return xlsx({
        "Autoperforantes": hoja("*Precios por 100 unidades.", hueco=True, filas=[
            (100001, "ARANDELA SELLADORA 12/14  16mm", 8379, 0.23, 6451.83)]),
        "Fix": hoja("*Precios por 100 unidades.", filas=[
            (100060, "FIX             2.5 x 10", 1335, 0.4, 801),
            (100069, "FIX 3 x 20", 2422.08, 0.4, 1453.248)]),
        "Drywall": hoja("*Precios por 100 unidades.", filas=[
            (100069, "PTA. AGUJA R/MAD ANCHA 6 X 5/8", 3186, 0.48, 1656.72)]),   # mismo código, otro producto
        "Arandelas": hoja("*Precios por kilo.", desplazada=True, filas=[
            (101284, "ARANDELA GALVA. 1/8", 87534, 0.42, 50769.72)]),
        "Espárragos": hoja("*Precios por unidad.", filas=[(101910, "ESP. MILIM. 5 P 0,8 20", 1708, 0.229999999999997, 1315.16)]),
        " Brocas y Cuplas": hoja("*Precios por 100 unidades.", desplazada=True, filas=[
            (101369, "BROCAS 1/4", 96460, 0.12, 84884.8),
            (101370, None, 129410, 0.12, 113880.8),                  # código sin descripción
            (101371, "BROCAS 3/8", 0, 0.12, 0)]),                    # sin precio
        "Tuercas": hoja("*Precios por 100 unidades.", desplazada=True, filas=[
            (101218, "TCA. FLANGE 16", 122907, 0, 63911.64)]),     # el neto no da lista - descuento
        "Camero": hoja(None, filas=[(101145, "BULON CAMERO 5/16 X 90", 154560, 0.26, 114374.4)]),  # sin aclaración
        "Sábana": [[None]],
    })


def test_bulones_sur():
    filas = bulones_sur.PARSER.parsear(libro_bulones_sur(), "bulones_sur.xlsx")
    por = {(f["codigo"], f["categoria"]): f for f in filas}
    assert len(filas) == 11, [(f["codigo"], f["categoria"]) for f in filas]
    a = por[("100001", "Autoperforantes")]          # texto una columna a la derecha del título
    assert (a["nombre"], a["precio"], a["descuento"], a["unidad"]) == ("ARANDELA SELLADORA 12/14 16mm", 8379, 23, "x 100 u"), a
    assert por[("100060", "Fix")]["nombre"] == "FIX 2.5 x 10"                    # espacios colapsados
    assert por[("100069", "Fix")]["nombre"] == "FIX 3 x 20"
    assert por[("100069", "Drywall")]["nombre"] == "PTA. AGUJA R/MAD ANCHA 6 X 5/8"  # mismo código, los dos quedan
    assert por[("101284", "Arandelas")]["unidad"] == "kg"                          # tabla corrida a la derecha
    assert (por[("101910", "Espárragos")]["unidad"], por[("101910", "Espárragos")]["descuento"]) == ("unidad", 23)
    assert ("101369", "Brocas y Cuplas") in por                                    # hoja con espacio adelante
    assert por[("101145", "Camero")]["unidad"] is None and "unidad" in por[("101145", "Camero")]["duda"]
    assert "neto" in por[("101218", "Tuercas")]["duda"]
    assert por[("100001", "Autoperforantes")]["origen"] == "hoja Autoperforantes, fila 7"
    r = clasificar(filas, codigo_por_categoria=True)
    assert sorted(d["codigo"] for d in r["dudosas"]) == ["101145", "101218", "101370", "101371"], r["dudosas"]
    # sin código + categoría, el 100069 de Drywall quedaría como "código repetido"
    assert any("100069" in d["motivo"] for d in clasificar(filas)["dudosas"])
    print("Bulones Sur (hojas, unidad por hoja, columnas corridas, descuento %, código repetido entre hojas) OK")


def test_Luna():
    hoja = [["DISTRI LUNA"], [None], ["LISTA IMÁGENES 2026"], [None],
            [None, "ACEITE PINTOR 1L", 3909],
            [None, "ACEITE BOMBEADOR 1L", 4915.5],
            [None, "CASTEL LASUR ALGARROBO X4L", 37175, None, None, None, "2882*60"],
            [8, "ESCALERA PINTOR Nº6", 49884],
            [None, "ANTIOXIDO NEGRO DAMA 4L", 0],
            [None, None, None],
            [None, "NUEVOS PRODUCTOS", None],
            [None, "LATEX ALBA 4L", 22692],
            [None, None, None],
            [None, "LATEX ALBA 10L", 48875],
            [None, "ANDINA", None]]
    filas = distri_luna.PARSER.parsear(xlsx({"Hoja1": hoja}), "distri_luna.xlsx")
    productos = [f for f in filas if f["nombre"]]
    assert [(f["nombre"], f["precio"], f["categoria"]) for f in productos] == [
        ("ACEITE PINTOR 1L", 3909, None), ("ACEITE BOMBEADOR 1L", 4915.5, None),
        ("CASTEL LASUR ALGARROBO X4L", 37175, None), ("ESCALERA PINTOR Nº6", 49884, None),
        ("ANTIOXIDO NEGRO DAMA 4L", 0, None),
        ("LATEX ALBA 4L", 22692, "Nuevos Productos"), ("LATEX ALBA 10L", 48875, "Nuevos Productos")], productos
    assert all(f["codigo"] is None and f["marca"] is None and f["unidad"] is None for f in productos)
    avisos = [(f["codigo"], f["origen"]) for f in filas if not f["nombre"]]
    assert avisos == [("G7", "fila 7"), ("A8", "fila 8"), ("B15", "fila 15")], avisos
    r = clasificar(filas)
    assert len(r["validas"]) == 6 and r["duplicados"] == 0
    assert sorted(d["origen"] for d in r["dudosas"]) == ["fila 15", "fila 7", "fila 8", "fila 9"]
    print("Luna (nombre/precio, secciones como categoría, celdas sueltas y sección vacía avisadas) OK")


def _como_esta_pc(app):
    """La app vista desde 127.0.0.1 (TestClient dice "testclient", que para el
    control de acceso es otro dispositivo y pediría el PIN)."""
    async def asgi(scope, receive, send):
        if scope["type"] == "http":
            scope = dict(scope, client=("127.0.0.1", 50000))
        await app(scope, receive, send)
    return asgi


def test_importador_codigo_por_categoria():
    """Bulones Sur por la API: el mismo código en dos hojas son dos productos; al volver a
    importar no se fusionan ni se pisan, y el informe no inventa cambios."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import importacion

    real = parsers.PARSERS["bulones_sur"]
    # la muestra tiene 3 hojas y 7 productos: misma lectura, firma sin el mínimo de hojas/productos
    parsers.PARSERS["bulones_sur"] = dataclasses.replace(real, firma=dataclasses.replace(real.firma, hojas=(), textos=(), min_productos=1))
    try:
        _importador_bulones_sur(TestClient(_como_esta_pc(app)), importacion)
    finally:
        parsers.PARSERS["bulones_sur"] = real


def _importador_bulones_sur(c, importacion):
    prov = c.post("/api/proveedores", json={"nombre": "Bulones Sur", "formato_lista": "bulones_sur"}).json()
    assert c.get(f"/api/importacion/formato-de-proveedor/{prov['id']}").json()["clave"] == "bulones_sur"
    archivo = {"archivo": ("bulones_sur.xlsx", libro_bulones_sur(), XLSX)}
    prev = c.post("/api/importacion/previsualizar", data={"proveedor_id": prov["id"]}, files=archivo).json()
    assert (prev["leidas"], prev["cantidad"], prev["dudosas_cantidad"]) == (11, 7, 4), prev
    r1 = c.post("/api/importacion/importar", data={"proveedor_id": prov["id"]}, files=archivo).json()
    r2 = c.post("/api/importacion/importar", data={"proveedor_id": prov["id"]}, files=archivo).json()
    assert (r1["creados"], r2["creados"], r2["actualizados"]) == (7, 0, 7), (r1, r2)
    assert (r2["informe"]["sin_cambios"], r2["informe"]["aumentos"], r2["informe"]["no_figuran"]) == (7, 0, 0), r2
    prods = [p for p in c.get(f"/api/productos?proveedor_id={prov['id']}").json() if p["codigo"] == "100069"]
    assert sorted((p["categoria"]["nombre"], p["nombre"]) for p in prods) == [
        ("Drywall", "PTA. AGUJA R/MAD ANCHA 6 X 5/8"), ("Fix", "FIX 3 x 20")], prods
    assert {p["unidad"] for p in c.get(f"/api/productos?proveedor_id={prov['id']}").json()} == {"x 100 u", "kg", "unidad"}
    importacion._CACHE.clear()
    print("importador con código + categoría (Bulones Sur: no fusiona códigos repetidos entre hojas) OK")


def test_importador():
    """Previsualizar e importar por la API con un parser de prueba (base temporal)."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import importacion

    def parsear_prueba(contenido, filename, config, progreso):
        progreso(1, 2, "mitad")
        return [base.fila("Bulón 1/4 x 1", 4153.62, codigo="B1", unidad="ciento", origen="pág. 1"),
                base.fila("Tuerca 1/4", 0, codigo="T1", origen="pág. 1"),
                base.fila("", 99, origen="pág. 2")]

    parsers.PARSERS["prueba"] = base.Parser(
        "prueba", "De prueba", "solo tests", parsear_prueba,
        firma=base.Firma(tipo="xlsx", archivo="«Prueba» en A1", encabezado=("Prueba",), fila=1, min_productos=1))
    hoja = lambda *filas: xlsx({"Hoja": [["Prueba"], *filas]})  # noqa: E731
    try:
        c = TestClient(_como_esta_pc(app))
        prov = c.post("/api/proveedores", json={"nombre": "Proveedor test", "formato_lista": "prueba"}).json()
        assert prov["formato_lista"] == "prueba"
        assert c.post("/api/proveedores", json={"nombre": "X", "formato_lista": "no-existe"}).status_code == 400
        assert c.get("/api/importacion/formato-de-proveedor/%d" % prov["id"]).json()["clave"] == "prueba"
        # editar sin mandar formato_lista no lo borra
        assert c.put(f"/api/proveedores/{prov['id']}", json={"nombre": "Proveedor test 2"}).json()["formato_lista"] == "prueba"

        archivo = {"archivo": ("lista.xlsx", hoja(["a"]), XLSX)}
        prev = c.post("/api/importacion/previsualizar", data={"proveedor_id": prov["id"]}, files=archivo).json()
        assert prev["formato"]["clave"] == "prueba"
        assert (prev["leidas"], prev["cantidad"], prev["dudosas_cantidad"]) == (3, 1, 2), prev
        assert prev["productos"][0]["unidad"] == "ciento"
        assert {d["motivo"] for d in prev["dudosas"]} == {"sin precio", "nombre vacío"}

        # stream: trae progreso de lectura y al final la previsualización
        import json
        otro = {"archivo": ("lista2.xlsx", hoja(["b"]), XLSX)}
        r = c.post("/api/importacion/previsualizar-stream", data={"proveedor_id": prov["id"]}, files=otro)
        msgs = [json.loads(x) for x in r.text.strip().split("\n")]
        assert any(m.get("mensaje") == "mitad" for m in msgs) and msgs[-1]["resultado"]["cantidad"] == 1, msgs
        # el mismo archivo otra vez: sale de la caché, sin volver a leerlo
        r = c.post("/api/importacion/previsualizar-stream", data={"proveedor_id": prov["id"]}, files=otro)
        msgs = [json.loads(x) for x in r.text.strip().split("\n")]
        assert not any(m.get("mensaje") == "mitad" for m in msgs) and msgs[-1]["resultado"]["cantidad"] == 1

        # importar solo las válidas
        imp = c.post("/api/importacion/importar", data={"proveedor_id": prov["id"]}, files=archivo).json()
        assert (imp["creados"], imp["omitidas"]) == (1, 2), imp
        prods = c.get(f"/api/productos?proveedor_id={prov['id']}").json()
        assert [(p["codigo"], p["unidad"]) for p in prods] == [("B1", "ciento")]
        # con las dudosas: entra la que tiene nombre (precio 0); la sin nombre nunca
        imp = c.post("/api/importacion/importar", data={"proveedor_id": prov["id"], "incluir_dudosas": "true"},
                     files=archivo).json()
        assert (imp["creados"], imp["actualizados"], imp["omitidas"]) == (1, 1, 1), imp
        # formato elegido a mano que no existe; un formato distinto del de su ficha tampoco
        r = c.post("/api/importacion/previsualizar", data={"formato": "nada"}, files=archivo)
        assert r.status_code == 400
        r = c.post("/api/importacion/importar", data={"proveedor_id": prov["id"], "formato": "pinturas_arco"}, files=archivo)
        assert r.status_code == 400, r.text
        # proveedor sin formato: no se importa
        sin = c.post("/api/proveedores", json={"nombre": "Sin formato SRL"}).json()
        r = c.post("/api/importacion/importar", data={"proveedor_id": sin["id"]}, files=archivo)
        assert r.status_code == 400 and r.json()["detail"].startswith("Primero elegí el formato de lista de Sin formato SRL"), r.text
        # el servidor controla la firma aunque no se haya previsualizado: un PDF no entra
        r = c.post("/api/importacion/importar", data={"proveedor_id": prov["id"]},
                   files={"archivo": ("lista.xlsx", b"%PDF-1.4 falso", XLSX)})
        assert r.status_code == 400 and "es un PDF (aunque se llame «lista.xlsx»)" in r.json()["detail"], r.text
        importacion._CACHE.clear()
        print("importador por la API (formato del proveedor, dudosas, stream, unidad) OK")
    finally:
        parsers.PARSERS.pop("prueba", None)


def test_firmas():
    """Firma de cada formato: tipo por el contenido (no la extensión), textos, títulos y
    hojas; mensajes claros. Con muestras armadas en memoria (no hacen falta las listas)."""
    from app.services.parsers import firma

    def rechazo(clave, nombre, contenido):
        try:
            firma.validar(parsers.obtener(clave), nombre, contenido)
        except firma.ArchivoRechazado as e:
            return str(e)
        return None

    pdf = b"%PDF-1.4\n%%EOF\n"
    assert rechazo("distri_sol", "lista.pdf", pdf) == "Este archivo es un PDF y la lista de Distri Sol se carga en Excel (.xlsx)."
    assert rechazo("distri_sol", "distri_sol.xlsx", pdf) == ("Este archivo es un PDF (aunque se llame «distri_sol.xlsx») y la lista de Distri Sol "
                                               "se carga en Excel (.xlsx).")
    assert rechazo("electro_andina", "f.xls", xlsx({"PRECIO POR ARTICULO": [["x"]]})).startswith(
        "Este archivo es un Excel (.xlsx) (aunque se llame «f.xls») y la lista de Electro Andina")
    assert rechazo("catalogo_rivera", "s.xlsx", xlsx({"Hoja": [["x"]]})) == "Este archivo es un Excel (.xlsx) y la lista de Catálogo Rivera (PDF) se carga en PDF."
    assert rechazo("pinturas_arco", "b.xlsx", b"") == "El archivo está vacío."
    assert rechazo("pinturas_arco", "b.xlsx", b"   \n ") == "El archivo está vacío."
    assert rechazo("pinturas_arco", "b.xlsx", b"PK\x03\x04" + b"roto" * 20).startswith("El archivo está dañado")
    protegido = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100 + "EncryptedPackage".encode("utf-16-le")
    assert rechazo("pinturas_arco", "b.xlsx", protegido).startswith("El archivo está protegido con contraseña")
    assert rechazo("pinturas_arco", "b.txt", b"codigo;nombre;precio").startswith("Este archivo no es un Excel ni un PDF")
    # Excel con otros títulos: dice qué esperaba
    msg = rechazo("distri_sol", "d.xlsx", xlsx({"Hoja": [["Codigo", "Descripcion", "Precio"], ["1", "x", 2]]}))
    assert msg.startswith("Este archivo no tiene el formato de la lista de Distri Sol: no encontré los títulos "
                          "«Referencia interna · Nombre · Marca · Precio de venta con impuestos» en la fila 1"), msg
    assert msg.endswith("¿Es la lista de otro proveedor?")
    # los mismos títulos de Distri Sol pero en la fila 3: no (la firma dice fila 1)
    enc = ["Referencia interna", "Nombre", "Marca", "Precio de venta con impuestos"]
    assert rechazo("distri_sol", "d.xlsx", xlsx({"Hoja": [[], [], enc]})) is not None
    assert rechazo("distri_sol", "d.xlsx", xlsx({"Hoja": [enc, ["R1", "x", "m", 3]]})) is None
    # hojas que faltan (Bulones Sur)
    msg = rechazo("bulones_sur", "l.xlsx", xlsx({"Autoperforantes": [["x"]]}))
    assert "las hojas «Fix», «Drywall», «Tuercas» y «Arandelas»" in msg or "las hojas" in msg, msg
    # la cantidad mínima, después de leer
    try:
        firma.chequear_cantidad(parsers.obtener("catalogo_rivera"), 12)
        raise AssertionError("tenía que rechazar")
    except firma.ArchivoRechazado as e:
        assert "solo reconocí 12 productos (se esperan al menos 1000)" in str(e), e
    # el genérico no sirve para importar
    assert rechazo("generico", "x.xlsx", xlsx({"H": [["Codigo", "Precio"]]})).startswith("El formato «")
    print("firmas: tipo por contenido, PDF renombrado, vacío, dañado, protegido, títulos/hojas, mínimo de productos OK")


# Qué formato tiene que aceptar cada lista real (y ningún otro)
MATRIZ = {
    "PINTURAS ARCO - LISTA GENERAL 06-08-26.xlsx": "pinturas_arco",
    "Bulones Sur - JULIO - LISTA 1.xlsx": "bulones_sur",
    "AGUAPLAST Lista 84.pdf": "aguaplast",
    "Ferretera_Centro_Lista_Noviembre 2026.xlsx - Lista Sabana.pdf": "ferretera_centro",
    "LISTA MAYORISTA DELTA-31.pdf": "mayorista_delta",
    "LISTA MAYORISTA DELTA-11.pdf": "mayorista_delta",
    "LISTA MERIDIANO 13042026.xlsx": "plasticos_meridiano",
    "Lista Sanitarios Rio 26-10-2026.pdf": "sanitarios_rio",
    "Lista de precios trebol AGOSTO.xlsx": "trebol",
    "LUNA LISTA IMAGENES 26 1007.xlsx": "distri_luna",
    "FARO  MARZO 2026.pdf": "pinturas_faro",
    "ADHESIVOS CIMA - PDF 18-8 L1.pdf": "adhesivos_cima",
    "electro_andina - LISTA DE PRECIOS ANDINA 02-11-26.xls": "electro_andina",
    "catalogo_rivera - Catalogo 2026 LOCAL-5.pdf": "catalogo_rivera",
    "Distri Sol-listasabana 101.xlsx": "distri_sol",
    "DISTRI LIMA - LISTA 16-6-2026.pdf": "distri_lima",
    "Aberturas Delta.pdf": None,          # Aberturas Delta: sin formato, no pasa ninguno
}


def test_matriz_firmas():
    """Cada lista real contra cada formato: tiene que pasar SOLO la firma del suyo."""
    from app.services.parsers import firma

    formatos = sorted(parsers.asignables())
    print("  " + "lista".ljust(36) + " ".join(f[:7].ljust(7) for f in formatos))
    probadas = 0
    for archivo, esperado in MATRIZ.items():
        ruta = next((d / archivo for d in (CARPETA_LISTAS, CARPETA_LISTAS_2) if (d / archivo).exists()), None)
        if ruta is None:
            print(f"  (no está {archivo}: se saltea)")
            continue
        datos = ruta.read_bytes()
        pasa = []
        for clave in formatos:
            try:
                firma.validar(parsers.obtener(clave), archivo, datos)
                pasa.append(clave)
            except firma.ArchivoRechazado:
                pass
        print("  " + archivo[:35].ljust(36) + " ".join(("PASA" if f in pasa else "  · ").ljust(7) for f in formatos))
        assert pasa == ([esperado] if esperado else []), (archivo, pasa)
        probadas += 1
    print(f"matriz de firmas OK ({probadas} listas x {len(formatos)} formatos: cada una pasa solo la suya)")


# ---------------------------------------------------------------------------
REALES = {
    # archivo: (clave, mínimo de filas válidas esperado, conteo de control)
    "PINTURAS ARCO - LISTA GENERAL 06-08-26.xlsx": ("pinturas_arco", 1300, 1595),
    "Lista de precios trebol AGOSTO.xlsx": ("trebol", 800, 818),
    "electro_andina - LISTA DE PRECIOS ANDINA 02-11-26.xls": ("electro_andina", 2800, 2843),
    "AGUAPLAST Lista 84.pdf": ("aguaplast", 40, 40),
    "catalogo_rivera - Catalogo 2026 LOCAL-5.pdf": ("catalogo_rivera", 3200, 3317),
    "Ferretera_Centro_Lista_Noviembre 2026.xlsx - Lista Sabana.pdf": ("ferretera_centro", 8400, 8523),
    "LISTA MERIDIANO 13042026.xlsx": ("plasticos_meridiano", 3400, 3465),
    "Lista Sanitarios Rio 26-10-2026.pdf": ("sanitarios_rio", 1450, 1634),
    "FARO  MARZO 2026.pdf": ("pinturas_faro", 220, 224),
    "ADHESIVOS CIMA - PDF 18-8 L1.pdf": ("adhesivos_cima", 720, 729),
    "Bulones Sur - JULIO - LISTA 1.xlsx": ("bulones_sur", 2336, 2337),
    "LUNA LISTA IMAGENES 26 1007.xlsx": ("distri_luna", 337, 347),   # 344 productos + 3 avisos
}


def test_listas_reales():
    for archivo, (clave, minimo, control) in REALES.items():
        ruta = CARPETA_LISTAS / archivo
        if not ruta.exists():
            print(f"  (no está {archivo}: se saltea)")
            continue
        parser = parsers.obtener(clave)
        filas = parser.parsear(ruta.read_bytes(), archivo)
        r = clasificar(filas, parser.codigo_por_categoria)
        assert len(filas) == control, (archivo, len(filas), control)
        assert len(r["validas"]) >= minimo, (archivo, len(r["validas"]))
        print(f"  {archivo}: {len(filas)} filas, {len(r['validas'])} válidas, {len(r['dudosas'])} para revisar")
    print("listas reales OK")


if __name__ == "__main__":
    test_registro()
    test_base()
    test_validacion()
    test_generico_sin_cambios()
    test_beto()
    test_trebol()
    test_franco()
    test_aguaplast()
    test_simon()
    test_im()
    test_meridiano()
    test_pinturas_faro()
    test_adhesivos_cima()
    test_sanitarios_rio()
    test_bulones_sur()
    test_Luna()
    test_importador_codigo_por_categoria()
    test_importador()
    test_firmas()
    if "--reales" in sys.argv:
        test_listas_reales()
        test_matriz_firmas()
    print("\nTEST PARSERS OK")
