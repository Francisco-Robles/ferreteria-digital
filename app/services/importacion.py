"""Importación de listas de productos de proveedores (Excel o PDF).

Cada proveedor tiene UN formato de lista asignado (proveedores.formato_lista), que
es siempre el mismo. Sin formato asignado no se puede importar.

Flujo:
1. `previsualizar*()`: controla que el archivo sea la lista de ese proveedor (tipo
   por contenido + firma del formato, ver parsers/firma.py), la lee y separa las
   filas válidas de las dudosas (precio 0, nombre corto, código raro...). Además
   la compara con la lista actual del proveedor (coincidencia). No guarda nada.
2. `importar*()`: hace los MISMOS controles (no confía en que se previsualizó) y
   guarda las válidas (y las dudosas solo si se pide). Si coincide muy poco con la
   lista actual, hay que confirmarlo. Si el proveedor ya tenía lista, guarda un
   informe de cambios (nuevos, aumentos, bajas, no figuran) y lo necesario para
   DESHACER la importación (`deshacer_importacion`).

La lectura de un archivo se guarda unos minutos en memoria: si se previsualiza
y después se importa el mismo archivo, no se vuelve a leer (el PDF de Rivera tarda).
"""
from __future__ import annotations

import hashlib
import json
import queue
import threading
from collections import OrderedDict
from datetime import datetime

from sqlalchemy.orm import Session

from .. import models
from . import parsers
from .parsers.base import norm
from .parsers.firma import ArchivoRechazado, chequear_cantidad
from .parsers.firma import validar as validar_firma
from .parsers.validacion import clasificar

FILAS_EN_PREVIA = 200       # filas válidas que se muestran en la previsualización
DUDOSAS_EN_PREVIA = 2000    # filas dudosas que se devuelven para revisar
_CAMPOS_PUBLICOS = ("codigo", "nombre", "marca", "categoria", "subcategoria", "precio",
                    "descuento", "unidad", "origen", "motivo")


# ---------------------------------------------------------------------------
# Qué parser usar y lectura (con caché)
# ---------------------------------------------------------------------------
def resolver_parser(db: Session, proveedor_id: int | None = None, formato: str | None = None):
    """El formato asignado al proveedor (obligatorio). `formato`, si viene, tiene
    que ser el mismo: un proveedor no se lee con el formato de otro."""
    if proveedor_id is None:
        raise ValueError("Elegí el proveedor")
    proveedor = db.get(models.Proveedor, proveedor_id)
    if proveedor is None:
        raise ValueError("Proveedor inexistente")
    asignables = parsers.asignables()
    if not proveedor.formato_lista or proveedor.formato_lista not in asignables:
        raise ValueError(f"Primero elegí el formato de lista de {proveedor.nombre} en su ficha "
                         "(Proveedores → ✎).")
    parser = asignables[proveedor.formato_lista]
    if formato and formato != parser.clave:
        raise ValueError(f"La lista de {proveedor.nombre} se carga con el formato {parser.nombre}, no con otro.")
    return parser


_CACHE: OrderedDict = OrderedDict()
_CACHE_MAX = 4
_CACHE_LOCK = threading.Lock()


def leer_lista(parser, filename: str, contenido: bytes, progreso=None) -> list[dict]:
    """Controla que el archivo sea la lista del formato (firma) y la lee. Cualquier
    problema (otro formato, dañado, vacío, protegido) -> ArchivoRechazado con un
    mensaje entendible."""
    validar_firma(parser, filename, contenido)
    extension = filename.lower().rsplit(".", 1)[-1]
    clave = (hashlib.sha1(contenido).hexdigest(), parser.clave, extension)
    with _CACHE_LOCK:
        if clave in _CACHE:
            _CACHE.move_to_end(clave)
            return _CACHE[clave]
    try:
        filas = parser.parsear(contenido, filename, progreso)
    except ArchivoRechazado:
        raise
    except Exception as e:
        raise ArchivoRechazado(f"El archivo tiene el formato de la lista de {parser.nombre}, pero no se pudo leer "
                               f"({e}). No se guardó nada.") from None
    with _CACHE_LOCK:
        _CACHE[clave] = filas
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)
    return filas


def _con_progreso(trabajo):
    """Corre `trabajo(progreso)` en otro hilo y va emitiendo su progreso como
    mensajes del stream. Devuelve (con `yield from`) el resultado del trabajo."""
    cola: queue.Queue = queue.Queue()
    salida: dict = {}

    def progreso(hecho: int, total: int, mensaje: str = "") -> None:
        cola.put((hecho, total, mensaje))

    def correr():
        try:
            salida["ok"] = trabajo(progreso)
        except BaseException as e:  # se relanza en el hilo del stream
            salida["error"] = e
        finally:
            cola.put(None)

    hilo = threading.Thread(target=correr, daemon=True)
    hilo.start()
    while (item := cola.get()) is not None:
        hecho, total, mensaje = item
        yield {"fase": "leyendo", "hecho": hecho, "total": total, "mensaje": mensaje,
               "progreso": round(hecho / total * 100) if total else 0}
    hilo.join()
    if "error" in salida:
        raise salida["error"]
    return salida["ok"]


# ---------------------------------------------------------------------------
# Previsualización
# ---------------------------------------------------------------------------
def _publica(f: dict) -> dict:
    return {k: f.get(k) for k in _CAMPOS_PUBLICOS if f.get(k) is not None}


# Coincidencia con la lista actual: debajo de esto, aviso grande y confirmación
UMBRAL_COINCIDENCIA = 20.0


def coincidencia(db: Session, proveedor_id: int, parser, validas: list[dict]) -> dict:
    """% de filas del archivo que ya están en la lista actual del proveedor, con la
    misma regla de identidad de la importación (código, si no nombre; + categoría
    en los formatos donde el código se repite entre categorías). Red de seguridad
    por si dos proveedores tuvieran formatos parecidos."""
    existentes = (db.query(models.Producto.codigo, models.Producto.nombre, models.Categoria.nombre)
                  .outerjoin(models.Categoria, models.Producto.categoria_id == models.Categoria.id)
                  .filter(models.Producto.proveedor_id == proveedor_id).all())
    if not existentes:
        return {"hay_lista": False, "existentes": 0}
    por_cat = parser.codigo_por_categoria
    k = (lambda v, cat: (norm(v), norm(cat))) if por_cat else (lambda v, cat: norm(v))
    codigos = {k(c, cat) for c, _, cat in existentes if c}
    nombres = {k(n, cat) for _, n, cat in existentes}
    coinciden = sum(1 for f in validas
                    if (f.get("codigo") and k(f["codigo"], f.get("categoria")) in codigos)
                    or k(f.get("nombre"), f.get("categoria")) in nombres)
    pct = round(coinciden / len(validas) * 100, 1) if validas else 0.0
    return {"hay_lista": True, "existentes": len(existentes), "coinciden": coinciden, "total": len(validas),
            "porcentaje": pct, "baja": pct < UMBRAL_COINCIDENCIA, "umbral": UMBRAL_COINCIDENCIA}


def armar_previa(parser, filas: list[dict], db: Session | None = None, proveedor_id: int | None = None) -> dict:
    c = clasificar(filas, parser.codigo_por_categoria)
    chequear_cantidad(parser, len(c["validas"]))
    return {
        "coincidencia": coincidencia(db, proveedor_id, parser, c["validas"]) if db is not None and proveedor_id else None,
        "formato": parser.resumen(),
        "leidas": len(filas),
        "cantidad": len(c["validas"]),
        "productos": [_publica(f) for f in c["validas"][:FILAS_EN_PREVIA]],
        "dudosas_cantidad": len(c["dudosas"]),
        "dudosas": [_publica(f) for f in c["dudosas"][:DUDOSAS_EN_PREVIA]],
        "duplicados": c["duplicados"],
    }


def previsualizar(filename: str, contenido: bytes, parser, db: Session | None = None,
                  proveedor_id: int | None = None) -> dict:
    return armar_previa(parser, leer_lista(parser, filename, contenido), db, proveedor_id)


def previsualizar_stream(filename: str, contenido: bytes, parser, db: Session | None = None,
                         proveedor_id: int | None = None):
    yield {"fase": "leyendo", "mensaje": f"Controlando que sea la lista de {parser.nombre}...", "progreso": 0}
    filas = yield from _con_progreso(lambda prog: leer_lista(parser, filename, contenido, prog))
    yield {"fase": "listo", "done": True, "resultado": armar_previa(parser, filas, db, proveedor_id)}


# ---------------------------------------------------------------------------
# Importación
# ---------------------------------------------------------------------------
# Campos que la importación puede cambiar en un producto que ya estaba (se guardan para deshacer)
CAMPOS_RESPALDO = ("nombre", "precio", "descuento", "marca", "categoria_id", "subcategoria", "unidad", "codigo")

# Diferencia mínima de precio para considerar que "cambió" (evita ruido de redondeo)
_TOLERANCIA_PRECIO = 0.005


def _variacion(anterior: float, nuevo: float):
    """% de cambio entre dos precios (None si no había precio anterior)."""
    if not anterior:
        return None
    return round((nuevo - anterior) / anterior * 100, 2)


def _promedio(valores: list) -> float:
    valores = [v for v in valores if v is not None]
    return round(sum(valores) / len(valores), 2) if valores else 0.0


def importar_stream(db: Session, proveedor_id: int, filename: str, contenido: bytes,
                    formato: str | None = None, incluir_dudosas: bool = False,
                    confirmar_coincidencia: bool = False):
    """Importa la lista y va emitiendo el progreso (generador de dicts).

    Se guardan las filas válidas; las dudosas solo si `incluir_dudosas` (y nunca
    las que no tienen nombre). Compara contra la lista que ya tenía el proveedor
    y guarda un informe con los cambios: productos nuevos, aumentos, bajas y los
    que ya no figuran en la lista nueva (estos últimos NO se borran, solo se informan).
    """
    proveedor = db.get(models.Proveedor, proveedor_id)
    if proveedor is None:
        raise ValueError("Proveedor inexistente")
    parser = resolver_parser(db, proveedor_id, formato)

    yield {"fase": "leyendo", "mensaje": f"Controlando que sea la lista de {parser.nombre}...", "progreso": 0}
    filas = yield from _con_progreso(lambda prog: leer_lista(parser, filename, contenido, prog))
    c = clasificar(filas, parser.codigo_por_categoria)
    chequear_cantidad(parser, len(c["validas"]))
    coinc = coincidencia(db, proveedor_id, parser, c["validas"])
    if coinc.get("baja") and not confirmar_coincidencia:
        raise ArchivoRechazado(f"Este archivo coincide muy poco con la lista actual de {proveedor.nombre} "
                               f"({coinc['porcentaje']}% de los productos). Si estás seguro de que es su lista, "
                               "confirmalo en la previsualización. No se guardó nada.")
    extra = [d for d in c["dudosas"] if (d.get("nombre") or "").strip()] if incluir_dudosas else []
    productos = c["validas"] + extra
    omitidas = len(c["dudosas"]) - len(extra)
    total = len(productos)
    yield {"fase": "importando", "total": total, "procesados": 0, "progreso": 0,
           "creados": 0, "actualizados": 0}

    if total == 0:
        # Archivo vacío o ilegible: no se toca nada ni se genera informe
        yield {"fase": "listo", "done": True, "total": 0, "creados": 0, "actualizados": 0,
               "progreso": 100, "informe": None, "omitidas": omitidas, "formato": parser.resumen()}
        return

    # Lista anterior del proveedor (para deduplicar y para comparar precios)
    existentes = (
        db.query(models.Producto)
        .filter(models.Producto.proveedor_id == proveedor_id)
        .all()
    )
    primera_carga = len(existentes) == 0
    # Cómo se reconoce un producto de la lista anterior: por código y, si no tiene,
    # por nombre. En listas donde el código se repite entre categorías (Bulones Sur), por
    # código + categoría (y nombre + categoría), así no se pisan ni se fusionan.
    por_cat = parser.codigo_por_categoria
    clave = (lambda valor, categoria: (valor, norm(categoria))) if por_cat else (lambda valor, categoria: valor)
    por_codigo = {clave(p.codigo, p.categoria.nombre if p.categoria else None): p for p in existentes if p.codigo}
    por_nombre = {clave(p.nombre, p.categoria.nombre if p.categoria else None): p for p in existentes}
    # Productos de la lista anterior que todavía no aparecieron en la nueva
    pendientes = {id(p): p for p in existentes}

    cambios: list[dict] = []
    respaldo: dict[int, dict] = {}     # producto_id -> valores de antes (para deshacer)
    tocados: dict[int, models.Producto] = {}
    creados_objs: list = []
    creados_ids_py: set = set()        # id() de los creados en esta importación (no se respaldan)
    sin_cambios = 0
    cache_categorias: dict[str, int] = {}   # categorías DE ESTE proveedor, por nombre
    creados = 0
    actualizados = 0
    BATCH = 200

    for i, p in enumerate(productos, 1):
        # Categoría (se crea si no existe)
        categoria_id = None
        if p.get("categoria"):
            key = p["categoria"]
            categoria_id = cache_categorias.get(key)
            if categoria_id is None:
                cat = (db.query(models.Categoria)
                       .filter(models.Categoria.proveedor_id == proveedor_id, models.Categoria.nombre == key).first())
                if cat is None:
                    cat = models.Categoria(nombre=key, proveedor_id=proveedor_id)
                    db.add(cat)
                    db.flush()
                categoria_id = cat.id
                cache_categorias[key] = categoria_id

        # ¿Ya existe? (por código, si no por nombre; + categoría si el parser lo pide)
        existente = por_codigo.get(clave(p["codigo"], p.get("categoria"))) if p.get("codigo") else None
        if existente is None:
            existente = por_nombre.get(clave(p["nombre"], p.get("categoria")))

        if existente:
            if id(existente) not in creados_ids_py and existente.id not in respaldo:
                respaldo[existente.id] = {campo: getattr(existente, campo) for campo in CAMPOS_RESPALDO}
                tocados[existente.id] = existente
            # Comparamos precio solo la primera vez que aparece en este archivo
            if pendientes.pop(id(existente), None) is not None:
                anterior = existente.precio or 0
                if abs(p["precio"] - anterior) > _TOLERANCIA_PRECIO:
                    cambios.append({
                        "tipo": "aumento" if p["precio"] > anterior else "baja",
                        "nombre": p["nombre"], "marca": p.get("marca") or existente.marca,
                        "codigo": p.get("codigo") or existente.codigo,
                        "precio_anterior": anterior, "precio_nuevo": p["precio"],
                        "variacion": _variacion(anterior, p["precio"]),
                    })
                else:
                    sin_cambios += 1
            existente.nombre = p["nombre"]
            existente.precio = p["precio"]
            existente.descuento = p["descuento"]
            if p.get("marca"):
                existente.marca = p["marca"]
            if categoria_id:
                existente.categoria_id = categoria_id
            if p.get("subcategoria"):
                existente.subcategoria = p["subcategoria"]
            if p.get("unidad"):
                existente.unidad = p["unidad"]
            actualizados += 1
        else:
            nuevo = models.Producto(
                nombre=p["nombre"],
                marca=p.get("marca"),
                categoria_id=categoria_id,
                subcategoria=p.get("subcategoria"),
                precio=p["precio"],
                proveedor_id=proveedor_id,
                codigo=p.get("codigo"),
                descuento=p["descuento"],
                unidad=p.get("unidad"),
            )
            db.add(nuevo)
            creados_objs.append(nuevo)
            creados_ids_py.add(id(nuevo))
            # registrar para deduplicar dentro del mismo archivo
            if p.get("codigo"):
                por_codigo[clave(p["codigo"], p.get("categoria"))] = nuevo
            por_nombre[clave(p["nombre"], p.get("categoria"))] = nuevo
            creados += 1
            if not primera_carga:
                cambios.append({
                    "tipo": "nuevo", "nombre": p["nombre"], "marca": p.get("marca"),
                    "codigo": p.get("codigo"), "precio_anterior": None,
                    "precio_nuevo": p["precio"], "variacion": None,
                })

        if i % BATCH == 0:
            db.flush()
            yield {"fase": "importando", "total": total, "procesados": i,
                   "progreso": round(i / total * 100), "creados": creados, "actualizados": actualizados}

    # Lo que estaba en la lista anterior y no vino en la nueva
    for viejo in pendientes.values():
        cambios.append({
            "tipo": "no_figura", "nombre": viejo.nombre, "marca": viejo.marca,
            "codigo": viejo.codigo, "precio_anterior": viejo.precio,
            "precio_nuevo": None, "variacion": None,
        })

    # ---- Guardar el informe ----
    aumentos = [c for c in cambios if c["tipo"] == "aumento"]
    bajas = [c for c in cambios if c["tipo"] == "baja"]
    informe = models.InformeImportacion(
        proveedor_id=proveedor_id,
        archivo=filename,
        primera_carga=primera_carga,
        total_lista=total,
        nuevos=creados,
        aumentos=len(aumentos),
        bajas=len(bajas),
        sin_cambios=sin_cambios,
        no_figuran=len(pendientes),
        aumento_promedio=_promedio([c["variacion"] for c in aumentos]),
        baja_promedio=_promedio([c["variacion"] for c in bajas]),
        con_respaldo=True,
    )
    db.add(informe)
    db.flush()
    if cambios:
        db.bulk_insert_mappings(
            models.CambioImportacion, [{**c, "informe_id": informe.id} for c in cambios]
        )
    # Lo necesario para deshacer: qué creó y cómo estaba lo que modificó
    db.bulk_insert_mappings(models.ImportacionProducto, [
        *({"informe_id": informe.id, "producto_id": n.id, "accion": "creado"} for n in creados_objs),
        *({"informe_id": informe.id, "producto_id": pid, "accion": "modificado", "antes": json.dumps(antes)}
          for pid, antes in respaldo.items()
          # solo los que de verdad cambiaron (precio, nombre, marca...): lo igual no hay que restaurarlo
          if any(getattr(tocados[pid], campo) != valor for campo, valor in antes.items())),
    ])
    db.commit()

    yield {
        "fase": "listo", "done": True, "total": creados + actualizados,
        "creados": creados, "actualizados": actualizados, "progreso": 100,
        "omitidas": omitidas, "formato": parser.resumen(),
        "informe": {
            "id": informe.id, "primera_carga": primera_carga,
            "nuevos": informe.nuevos, "aumentos": informe.aumentos, "bajas": informe.bajas,
            "sin_cambios": informe.sin_cambios, "no_figuran": informe.no_figuran,
            "aumento_promedio": informe.aumento_promedio, "baja_promedio": informe.baja_promedio,
        },
    }


def importar(db: Session, proveedor_id: int, filename: str, contenido: bytes,
             formato: str | None = None, incluir_dudosas: bool = False,
             confirmar_coincidencia: bool = False) -> dict:
    """Versión sin streaming (consume el generador y devuelve el resultado final)."""
    resultado = {"creados": 0, "actualizados": 0, "total": 0, "informe": None}
    for msg in importar_stream(db, proveedor_id, filename, contenido, formato, incluir_dudosas,
                               confirmar_coincidencia):
        if msg.get("done"):
            resultado = {k: msg.get(k) for k in ("creados", "actualizados", "total", "informe", "omitidas", "formato")}
    return resultado


# ---------------------------------------------------------------------------
# Deshacer una importación
# ---------------------------------------------------------------------------
def estado_deshacer(db: Session, informe: models.InformeImportacion) -> tuple[bool, str | None]:
    """¿Se puede deshacer? Solo la ÚLTIMA importación de cada proveedor (si después
    hubo otra, o una factura que tocó su lista, ya no)."""
    if informe.deshecho:
        return False, "Esta importación ya se deshizo."
    if informe.factura_id:
        return False, "Estos cambios vinieron de una factura: se corrigen desde la factura."
    if not informe.con_respaldo:
        return False, "Es de antes de que el programa guardara lo necesario para deshacer."
    I = models.InformeImportacion
    posterior = (db.query(I).filter(I.proveedor_id == informe.proveedor_id, I.id != informe.id,
                                    (I.deshecho.is_(None)) | (I.deshecho == False),  # noqa: E712
                                    (I.fecha > informe.fecha) | ((I.fecha == informe.fecha) & (I.id > informe.id)))
                 .order_by(I.fecha.desc()).first())
    if posterior is not None:
        que = f"la factura #{posterior.factura_id}" if posterior.factura_id else "otra importación"
        nombre = informe.proveedor.nombre if informe.proveedor else "este proveedor"
        return False, (f"Solo se puede deshacer la última importación de {nombre}: después hubo {que} "
                       f"({posterior.fecha:%d/%m %H:%M}).")
    return True, None


def _categoria_del_proveedor(db: Session, categoria_id, proveedor_id):
    """Al deshacer: si la categoría guardada es de otro proveedor (respaldos de antes de
    que las categorías fueran de cada proveedor), se usa la del proveedor con ese nombre."""
    if not categoria_id:
        return categoria_id
    cat = db.get(models.Categoria, categoria_id)
    if cat is None or cat.proveedor_id == proveedor_id:
        return categoria_id if cat is not None else None
    propia = (db.query(models.Categoria)
              .filter(models.Categoria.proveedor_id == proveedor_id, models.Categoria.nombre == cat.nombre).first())
    if propia is None:
        propia = models.Categoria(nombre=cat.nombre, proveedor_id=proveedor_id)
        db.add(propia)
        db.flush()
    return propia.id


def deshacer_importacion(db: Session, informe_id: int) -> dict:
    """Borra los productos que creó la importación y devuelve los modificados a como
    estaban. Un producto creado que ya se usó en un pedido, factura o deuda NO se borra
    (queda y se avisa). El informe queda marcado como deshecho."""
    informe = db.get(models.InformeImportacion, informe_id)
    if informe is None:
        raise ValueError("Informe no encontrado")
    ok, motivo = estado_deshacer(db, informe)
    if not ok:
        raise ValueError(motivo)
    filas = db.query(models.ImportacionProducto).filter(models.ImportacionProducto.informe_id == informe_id).all()
    creados = [f.producto_id for f in filas if f.accion == "creado"]
    usados = {pid for (pid,) in db.query(models.ItemProducto.producto_id)
              .filter(models.ItemProducto.producto_id.in_(creados)).distinct()} if creados else set()
    borrados = restaurados = 0
    conservados = []
    for f in filas:
        prod = db.get(models.Producto, f.producto_id)
        if prod is None:
            continue
        if f.accion == "modificado":
            antes = json.loads(f.antes or "{}")
            antes["categoria_id"] = _categoria_del_proveedor(db, antes.get("categoria_id"), prod.proveedor_id)
            for campo, valor in antes.items():
                setattr(prod, campo, valor)
            restaurados += 1
        elif prod.id in usados:
            conservados.append(prod.nombre)
        else:
            db.delete(prod)
            borrados += 1
    informe.deshecho = True
    informe.deshecho_en = datetime.now()
    db.commit()
    return {"ok": True, "borrados": borrados, "restaurados": restaurados,
            "conservados": len(conservados), "conservados_nombres": conservados[:20]}
