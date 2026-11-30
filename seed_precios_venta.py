"""Carga inicial de las listas de PRECIOS DE VENTA del negocio desde los Excel.

    python seed_precios_venta.py                         # carga lo que falte
    python seed_precios_venta.py --agregar-a Awaduct     # suma los bloques del Excel a una lista que ya tiene datos

Lee los Excel de `listas-negocio/` con un mapeo EXPLÍCITO de celdas (nada de
adivinar). Es idempotente: una lista que ya tiene bloques no se vuelve a cargar
(no duplica). Al terminar imprime todas las normalizaciones que hizo.

Las listas que crea el script quedan marcadas (`clave_seed`): las reconoce aunque se
les cambie el nombre desde la pantalla. Nunca toca una lista creada a mano (aunque se
llame igual que una del script: avisa y la saltea) y no vuelve a crear una lista del
script que se borró desde la pantalla.

Para sumar una lista nueva (ej. cuando llegue el Excel de Awaduct):
1. Copiá el Excel a `listas-negocio/`.
2. Agregá su entrada en MAPEOS (copiá una existente y cambiá rangos y títulos).
3. Corré el script. Si la lista ya tiene cosas cargadas a mano, usá
   `--agregar-a <Lista>`: agrega los bloques del Excel cuyo título todavía no
   exista en esa lista y deja los demás como están.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.services.precios_venta import LISTAS_SEED, Bloque, Celda, Fila, Hoja

CARPETA = Path(__file__).resolve().parent / "listas-negocio"

# Pestañas, en este orden. Las que no tienen mapeo se crean vacías.
LISTAS = LISTAS_SEED

PULGADAS = "Pulgadas"
DIAMETRO = "Diámetro (mm)"

MAPEOS: dict[str, Hoja] = {
    "Epoxi": Hoja("EPOXI.xlsx", "Hoja1", [
        # D1 ("coingas") no se carga. La fila 13 (Buje reduc.) va a Reducciones.
        Bloque("Accesorios", "B2:C2", ["A3:C12", "A14:C15"], encabezado=PULGADAS),
        Bloque("Reducciones", ["¾ x ½"], [Fila("Buje reduc.", {"¾ x ½": "B13"})]),
        Bloque("Niples", "B2:C2", ["A16:C22"], encabezado=PULGADAS),
    ]),
    "PPN": Hoja("PPN.xlsx", "Hoja1", [
        Bloque("Accesorios", "B2:D2", ["A3:D11"], encabezado=PULGADAS),
        Bloque("Reducciones", "B12:D12", ["A13:D15"]),
        Bloque("Niples", "B17:D17", ["A18:D21"], encabezado=PULGADAS),
        Bloque("Conexión tanque", "B17:D17", ["A23:D23"], encabezado=PULGADAS),
    ], correcciones={"conexión tan ue": "Conexión tanque"}),
    "PVC": Hoja("PVC y Fusion - copia.xlsx", "Hoja1", [
        Bloque("Accesorios", "B2:F2", [
            "A3:F10",
            # En el original eran texto al costado de la tabla ("corta 2100", "larga 1400")
            Fila("Curva 45° corta", {"110": 2100}, controlar={"G7": "corta 2100"}),
            Fila("Tapa larga", {"110": 1400}, controlar={"G10": "larga 1400"}),
        ], encabezado=DIAMETRO),
        Bloque("Ramales reducidos", "B11:C11", ["A12:C13"]),
        Bloque("Cuplas reducidas", "B14:G14", ["A15:G15"]),
        Bloque("Piletas", "B16:C16", ["A17:C17"]),
        Bloque("Varios", ["Precio"], ["A19:B30"]),
        Bloque("Caños", "B33:F33", [
            Fila("Tira (4 m)", "B34:F34"),        # sin nombre en el original
            Fila("Por metro (1 m)", "B35:F35"),   # "x Mt." en el original
        ], encabezado=DIAMETRO),
    ]),
    "Fusion": Hoja("PVC y Fusion - copia.xlsx", "Hoja2", [
        Bloque("Accesorios", "B2:D2", ["A3:D9"], encabezado=DIAMETRO),
        Bloque("Reducciones", "G2:I2", ["F3:I4"]),
        Bloque("Caños", "F7:H7", [
            Fila("Tira entera", "F8:H8"),                             # sin nombre en el original
            Fila("Media tira", {"20": 0, "25": 0, "32": 0}),           # nueva: precio a definir
        ], encabezado=DIAMETRO),
        Bloque("Rosca", "B11:E11", ["A12:E21"]),   # acá las filas son medidas y las columnas piezas
        Bloque("Sobrepaso", "H11:I11", ["G12:I14"]),
        Bloque("Llaves de paso", "G17:I17", ["F18:I21"], encabezado=DIAMETRO),
    ], correcciones={
        "25 -20": "25 - 20",
        "Cupla reduc,": "Cupla reduc.",
        "25 x 1/2M": "25 x 1/2 M",
        '32 x 1" M': "32 x 1 M",
        '32 x 3/4" H': "32 x 3/4 H",
        '32 x 3/4" M': "32 x 3/4 M",
    }),
    "Sigas": Hoja("SIGAS.xlsx", "Hoja1", [
        # F4 ("60 y 50  %") no se carga
        Bloque("Accesorios", "B2:C2", ["A3:C10"], encabezado=DIAMETRO),
        Bloque("Rosca", "B11:D11", ["A12:D15"]),
        Bloque("Reducciones", "B16:B16", ["A17:B18"]),
    ]),
    "Awaduct": Hoja("AWADUCT.xlsx", "Awaduct", [
        # A1 (título), A3 ("Sección") y H2 ("Otros") no se cargan
        Bloque("Caños", "B3:E3", ["A4:E5"], encabezado=DIAMETRO),
        Bloque("Accesorios", "B3:E3", ["A6:E14"], encabezado=DIAMETRO),
        # "110x63" está en F10, una fila arriba de sus precios (F11 y F12)
        Bloque("Ramales reducidos", [Celda("F10")], [
            Fila("Ramal reduc. 45°", {"110x63": "F11"}),
            Fila("Ramal reduc. 90°", {"110x63": "F12"}),
        ]),
        # celdas combinadas: se leen en su celda superior izquierda (B16, D16, B17, D17...)
        Bloque("Piletas", [Celda("B16"), Celda("D16")], [
            Fila("Pileta patio", {"4 entradas": "B17", "7 entradas": "D17"}, controlar={"A17": "Pileta patio"}),
        ]),
        Bloque("Portarreja", [Celda("B19"), Celda("D19")], [
            Fila("Portarreja", {"12x12": "B20", "15x15": "D20"}, controlar={"A20": "Portarreja"}),
        ]),
        Bloque("Varios", ["Precio"], [
            "H5:I6",                                   # Codo c/ acometida, Codo c/ base
            # sin precio en el original: se cargan en 0 (a definir)
            Fila("Caño camara", {"Precio": 0}, controlar={"H7": "Caño camara"}),
            Fila("Caño camara c/ antiplaga", {"Precio": 0}, controlar={"H8": "Caño camara c/ antiplaga"}),
        ]),
    ]),
}


def cargar(db, carpeta: Path = CARPETA, agregar_a: str | None = None, salida=print) -> dict:
    """Crea las listas que falten y carga las que estén vacías. Devuelve
    {"cargadas": [...], "salteadas": [...], "normalizaciones": [...], "avisos": [...]}."""
    import json

    import openpyxl

    from app import models
    from app.services import precios_venta as pv
    from app.services.parsers.base import norm

    registro: list[str] = []
    cargadas, salteadas, avisos = [], [], []
    libros = {}
    aj = db.get(models.Ajuste, pv.AJUSTE_BORRADAS)
    borradas = set(json.loads(aj.valor)) if aj and aj.valor else set()
    for nombre in LISTAS:
        lista = db.query(models.ListaPrecios).filter_by(clave_seed=nombre).one_or_none()
        if lista is None:
            if nombre in borradas:
                avisos.append(f"{nombre}: se borró desde la pantalla, no se vuelve a crear")
                continue
            a_mano = next((l for l in db.query(models.ListaPrecios).all() if norm(l.nombre) == norm(nombre)), None)
            if a_mano is not None:
                avisos.append(f"{nombre}: ya hay una lista creada a mano con ese nombre («{a_mano.nombre}»): no se toca")
                continue
            ultimo = max([l.orden or 0 for l in db.query(models.ListaPrecios).all()], default=-1)
            lista = models.ListaPrecios(nombre=nombre, orden=ultimo + 1, clave_seed=nombre)
            db.add(lista)
            db.flush()
        mapeo = MAPEOS.get(nombre)
        if mapeo is None:
            continue
        agregar = bool(agregar_a) and norm(agregar_a) in (norm(nombre), norm(lista.nombre))   # nombre de origen o el actual
        if lista.bloques and not agregar:
            salteadas.append(nombre)
            continue
        ruta = carpeta / mapeo.archivo
        if not ruta.exists():
            salida(f"  ! falta {ruta.name}: {nombre} queda como está")
            continue
        if ruta not in libros:
            libros[ruta] = openpyxl.load_workbook(ruta, data_only=True)
        if lista.bloques:   # --agregar-a: solo los bloques que todavía no están
            existentes = {b.titulo for b in lista.bloques}
            mapeo = Hoja(mapeo.archivo, mapeo.hoja, [b for b in mapeo.bloques if b.titulo not in existentes],
                         mapeo.correcciones)
            if not mapeo.bloques:
                salteadas.append(nombre)   # ya tiene todos los bloques del Excel: no se toca
                continue
        pv.cargar_hoja(db, lista, libros[ruta], mapeo, registro)
        pv.tocar(lista)
        cargadas.append(nombre)
    db.commit()
    return {"cargadas": cargadas, "salteadas": salteadas, "normalizaciones": registro, "avisos": avisos}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--agregar-a", help="sumar los bloques del Excel a esta lista aunque ya tenga datos")
    args = ap.parse_args()

    import app.main  # noqa: F401  (crea tablas y migra la base)
    from app import models
    from app.database import SessionLocal
    from app.services import precios_venta as pv

    db = SessionLocal()
    try:
        r = cargar(db, agregar_a=args.agregar_a)
        for l in db.query(models.ListaPrecios).order_by(models.ListaPrecios.orden).all():
            precios = sum(pv.precios_en(f.celdas) for b in l.bloques for f in b.filas)
            clave = l.clave_seed or ""
            estado = ("cargada ahora" if clave in r["cargadas"]
                      else "ya tenía datos: no se tocó" if clave in r["salteadas"]
                      else "" if clave else "creada a mano: no se toca")
            print(f"  {l.nombre:8} {len(l.bloques):2} bloques · {precios:3} precios  {estado}")
        for a in r["avisos"]:
            print("  ! " + a)
        if r["normalizaciones"]:
            print("\nNormalizaciones:")
            for n in dict.fromkeys(r["normalizaciones"]):
                print("  - " + n)
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
