"""Precios de venta al público: las listas propias del negocio (PPN, PVC, Fusion...).

Cada cambio actualiza `actualizada` de la lista. Los cambios de estructura
(bloques, columnas, filas) devuelven la lista completa; editar una celda es una
llamada liviana que devuelve solo esa celda.
"""
import json
from typing import List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..services import precios_venta as pv
from ..services.parsers.base import norm

router = APIRouter(prefix="/api/precios-venta", tags=["precios-venta"])


# ---------------------------------------------------------------- esquemas
class ListaIn(BaseModel):
    nombre: Optional[str] = None
    nota: Optional[str] = None


class BloqueIn(BaseModel):
    titulo: str
    encabezado_columnas: Optional[str] = None
    columnas: List[str] = []  # vacío = bloque simple con una columna "Precio"


class BloqueEdit(BaseModel):
    titulo: Optional[str] = None
    encabezado_columnas: Optional[str] = None


class ColumnaIn(BaseModel):
    titulo: str
    posicion: Optional[int] = None  # índice donde insertarla (None = al final)


class FilaIn(BaseModel):
    nombre: Optional[str] = None
    nota: Optional[str] = None


class Mover(BaseModel):
    direccion: str  # arriba | abajo (en las listas también izquierda | derecha)


class CeldaIn(BaseModel):
    fila_id: int
    columna_id: int
    # Texto como lo escribió el usuario ("1.700", "1700,50") o número; vacío = sin precio
    precio: Union[str, float, None] = None
    nota: Optional[str] = None
    cambiar_nota: bool = False  # True = también guarda `nota` (si no, la nota no se toca)


# ---------------------------------------------------------------- helpers
def _texto(valor: Optional[str], que: str) -> str:
    t = (valor or "").strip()
    if not t:
        raise HTTPException(400, f"Falta {que}")
    return t


def _get(db: Session, modelo, id_: int, que: str):
    obj = db.get(modelo, id_)
    if obj is None:
        raise HTTPException(404, f"{que} no encontrada" if que.endswith("a") else f"{que} no encontrado")
    return obj


def _guardar_y_devolver(db: Session, lista: models.ListaPrecios, **extra) -> dict:
    pv.tocar(lista)
    db.commit()
    db.refresh(lista)
    return {**pv.lista_completa(lista), **extra}


def _nombre_libre(db: Session, nombre: Optional[str], salvo: Optional[int] = None) -> str:
    """Nombre obligatorio y sin repetir otra lista (sin importar mayúsculas ni tildes)."""
    nombre = _texto(nombre, "el nombre de la lista")
    for l in db.query(models.ListaPrecios).all():
        if l.id != salvo and norm(l.nombre) == norm(nombre):
            raise HTTPException(400, f"Ya hay una lista que se llama «{l.nombre}»")
    return nombre


# ---------------------------------------------------------------- listas
@router.post("")
def crear_lista(data: ListaIn, db: Session = Depends(get_db)):
    """Lista nueva, vacía, al final de las pestañas."""
    nombre = _nombre_libre(db, data.nombre)
    ultimo = max([l.orden or 0 for l in db.query(models.ListaPrecios).all()], default=-1)
    lista = models.ListaPrecios(nombre=nombre, orden=ultimo + 1, nota=(data.nota or "").strip() or None)
    db.add(lista)
    db.flush()
    return _guardar_y_devolver(db, lista)


@router.get("")
def listar(db: Session = Depends(get_db)):
    listas = db.query(models.ListaPrecios).order_by(models.ListaPrecios.orden, models.ListaPrecios.id).all()
    return [{
        "id": l.id, "nombre": l.nombre, "orden": l.orden, "nota": l.nota, "actualizada": l.actualizada,
        "bloques": len(l.bloques),
        "precios": sum(pv.precios_en(f.celdas) for b in l.bloques for f in b.filas),
    } for l in listas]


# ---------------------------------------------------------------- celdas
@router.put("/celdas")
def guardar_celda(data: CeldaIn, db: Session = Depends(get_db)):
    """Guarda el precio (y opcionalmente la nota) de una celda. Liviana: devuelve
    solo la celda. Sin precio y sin nota, la celda se borra (= medida que no existe)."""
    fila = _get(db, models.FilaPrecios, data.fila_id, "Fila")
    col = _get(db, models.ColumnaPrecios, data.columna_id, "Columna")
    if fila.bloque_id != col.bloque_id:
        raise HTTPException(400, "La fila y la columna son de bloques distintos")
    try:
        precio = pv.parsear_precio(data.precio)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    celda = (db.query(models.CeldaPrecios)
             .filter_by(fila_id=fila.id, columna_id=col.id).one_or_none())
    nota = ((data.nota or "").strip() or None) if data.cambiar_nota else (celda.nota if celda else None)
    if precio is None and nota is None:
        if celda is not None:
            db.delete(celda)
    else:
        if celda is None:
            celda = models.CeldaPrecios(fila_id=fila.id, columna_id=col.id)
            db.add(celda)
        celda.precio = precio
        celda.nota = nota
    lista = fila.bloque.lista
    pv.tocar(lista)
    db.commit()
    return {"fila_id": fila.id, "columna_id": col.id, "precio": precio, "nota": nota,
            "actualizada": lista.actualizada}


# (las rutas con /{lista_id} van después de /celdas para no taparla)
@router.get("/{lista_id}")
def obtener(lista_id: int, db: Session = Depends(get_db)):
    return pv.lista_completa(_get(db, models.ListaPrecios, lista_id, "Lista"))


@router.put("/{lista_id}")
def editar_lista(lista_id: int, data: ListaIn, db: Session = Depends(get_db)):
    lista = _get(db, models.ListaPrecios, lista_id, "Lista")
    if data.nombre is not None:
        lista.nombre = _nombre_libre(db, data.nombre, salvo=lista.id)
    if data.nota is not None:
        lista.nota = data.nota.strip() or None
    return _guardar_y_devolver(db, lista)


@router.post("/{lista_id}/mover")
def mover_lista(lista_id: int, data: Mover, db: Session = Depends(get_db)):
    """Cambia la lista de lugar entre las pestañas (izquierda/derecha)."""
    lista = _get(db, models.ListaPrecios, lista_id, "Lista")
    direccion = {"izquierda": "arriba", "derecha": "abajo"}.get(data.direccion, data.direccion)
    if direccion not in ("arriba", "abajo"):
        raise HTTPException(400, "Dirección: izquierda o derecha")
    todas = db.query(models.ListaPrecios).all()
    pv.renumerar(todas)
    pv.mover(todas, lista, direccion)
    db.commit()
    return listar(db)


@router.delete("/{lista_id}")
def borrar_lista(lista_id: int, confirmar: str = "", db: Session = Depends(get_db)):
    """Borra la lista con todos sus bloques y precios. Hay que mandar su nombre en
    `confirmar` (la pantalla lo pide escrito). Si la había creado el seed, se anota
    para que `seed_precios_venta.py` no la vuelva a crear."""
    lista = _get(db, models.ListaPrecios, lista_id, "Lista")
    if norm(confirmar) != norm(lista.nombre):
        raise HTTPException(400, f"Para borrarla hay que escribir el nombre de la lista («{lista.nombre}»)")
    perdidos = sum(pv.precios_en(f.celdas) for b in lista.bloques for f in b.filas)
    if lista.clave_seed:
        aj = db.get(models.Ajuste, pv.AJUSTE_BORRADAS)
        borradas = set(json.loads(aj.valor)) if aj and aj.valor else set()
        borradas.add(lista.clave_seed)
        if aj is None:
            db.add(models.Ajuste(clave=pv.AJUSTE_BORRADAS, valor=json.dumps(sorted(borradas))))
        else:
            aj.valor = json.dumps(sorted(borradas))
    db.delete(lista)
    db.commit()
    pv.renumerar(db.query(models.ListaPrecios).all())
    db.commit()
    return {"ok": True, "precios_borrados": perdidos}


# ---------------------------------------------------------------- bloques
@router.post("/{lista_id}/bloques")
def crear_bloque(lista_id: int, data: BloqueIn, db: Session = Depends(get_db)):
    lista = _get(db, models.ListaPrecios, lista_id, "Lista")
    columnas = [c.strip() for c in data.columnas if c.strip()]
    pv.nuevo_bloque(lista, _texto(data.titulo, "el título del bloque"), columnas,
                    (data.encabezado_columnas or "").strip() or None)
    return _guardar_y_devolver(db, lista)


@router.post("/{lista_id}/varios")
def bloque_varios(lista_id: int, db: Session = Depends(get_db)):
    """Bloque "Varios" (una columna "Precio") para lo que no entra en ninguna tabla.
    Si ya existe, no se crea otro."""
    lista = _get(db, models.ListaPrecios, lista_id, "Lista")
    if not any(norm(b.titulo) == "varios" for b in lista.bloques):
        pv.nuevo_bloque(lista, "Varios", ["Precio"])
    return _guardar_y_devolver(db, lista)


@router.put("/bloques/{bloque_id}")
def editar_bloque(bloque_id: int, data: BloqueEdit, db: Session = Depends(get_db)):
    bloque = _get(db, models.BloquePrecios, bloque_id, "Bloque")
    if data.titulo is not None:
        bloque.titulo = _texto(data.titulo, "el título del bloque")
    if data.encabezado_columnas is not None:
        bloque.encabezado_columnas = data.encabezado_columnas.strip() or None
    return _guardar_y_devolver(db, bloque.lista)


@router.post("/bloques/{bloque_id}/mover")
def mover_bloque(bloque_id: int, data: Mover, db: Session = Depends(get_db)):
    bloque = _get(db, models.BloquePrecios, bloque_id, "Bloque")
    pv.mover(bloque.lista.bloques, bloque, data.direccion)
    return _guardar_y_devolver(db, bloque.lista)


@router.delete("/bloques/{bloque_id}")
def borrar_bloque(bloque_id: int, db: Session = Depends(get_db)):
    bloque = _get(db, models.BloquePrecios, bloque_id, "Bloque")
    lista = bloque.lista
    perdidos = sum(pv.precios_en(f.celdas) for f in bloque.filas)
    lista.bloques.remove(bloque)
    return _guardar_y_devolver(db, lista, precios_borrados=perdidos)


# ---------------------------------------------------------------- columnas
@router.post("/bloques/{bloque_id}/columnas")
def crear_columna(bloque_id: int, data: ColumnaIn, db: Session = Depends(get_db)):
    bloque = _get(db, models.BloquePrecios, bloque_id, "Bloque")
    titulo = _texto(data.titulo, "el título de la columna")
    pv.renumerar(bloque.columnas)
    pos = len(bloque.columnas) if data.posicion is None else max(0, min(data.posicion, len(bloque.columnas)))
    for c in bloque.columnas:
        if c.orden >= pos:
            c.orden += 1
    bloque.columnas.append(models.ColumnaPrecios(titulo=titulo, orden=pos))
    return _guardar_y_devolver(db, bloque.lista)


@router.put("/columnas/{columna_id}")
def editar_columna(columna_id: int, data: ColumnaIn, db: Session = Depends(get_db)):
    col = _get(db, models.ColumnaPrecios, columna_id, "Columna")
    col.titulo = _texto(data.titulo, "el título de la columna")
    return _guardar_y_devolver(db, col.bloque.lista)


@router.delete("/columnas/{columna_id}")
def borrar_columna(columna_id: int, db: Session = Depends(get_db)):
    col = _get(db, models.ColumnaPrecios, columna_id, "Columna")
    bloque = col.bloque
    if len(bloque.columnas) <= 1:
        raise HTTPException(400, "El bloque tiene que tener al menos una columna (borrá el bloque entero)")
    perdidos = pv.precios_en(col.celdas)
    bloque.columnas.remove(col)
    db.delete(col)
    return _guardar_y_devolver(db, bloque.lista, precios_borrados=perdidos)


# ---------------------------------------------------------------- filas
@router.post("/bloques/{bloque_id}/filas")
def crear_fila(bloque_id: int, data: FilaIn, db: Session = Depends(get_db)):
    bloque = _get(db, models.BloquePrecios, bloque_id, "Bloque")
    bloque.filas.append(models.FilaPrecios(
        nombre=_texto(data.nombre, "el nombre de la pieza"), nota=(data.nota or "").strip() or None,
        orden=max([f.orden or 0 for f in bloque.filas], default=-1) + 1,
    ))
    return _guardar_y_devolver(db, bloque.lista)


@router.put("/filas/{fila_id}")
def editar_fila(fila_id: int, data: FilaIn, db: Session = Depends(get_db)):
    fila = _get(db, models.FilaPrecios, fila_id, "Fila")
    if data.nombre is not None:
        fila.nombre = _texto(data.nombre, "el nombre de la pieza")
    if data.nota is not None:
        fila.nota = data.nota.strip() or None
    return _guardar_y_devolver(db, fila.bloque.lista)


@router.post("/filas/{fila_id}/mover")
def mover_fila(fila_id: int, data: Mover, db: Session = Depends(get_db)):
    fila = _get(db, models.FilaPrecios, fila_id, "Fila")
    pv.mover(fila.bloque.filas, fila, data.direccion)
    return _guardar_y_devolver(db, fila.bloque.lista)


@router.delete("/filas/{fila_id}")
def borrar_fila(fila_id: int, db: Session = Depends(get_db)):
    fila = _get(db, models.FilaPrecios, fila_id, "Fila")
    bloque = fila.bloque
    perdidos = pv.precios_en(fila.celdas)
    bloque.filas.remove(fila)
    return _guardar_y_devolver(db, bloque.lista, precios_borrados=perdidos)
