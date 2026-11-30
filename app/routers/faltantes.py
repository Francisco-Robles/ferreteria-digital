"""Faltantes: productos que hay que reponer (el stock se controla a mano).

Cada faltante puede tener hasta 3 proveedores posibles a quienes pedirlo. El producto que
falta es texto libre (no se busca en las listas de los proveedores).
"""
import math

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/faltantes", tags=["faltantes"])

MAX_PROVEEDORES = 3
POR_PAGINA = 50
# pendiente (hay que pedirlo) -> pedido (ya se encargó) -> entregado (ya llegó)
ESTADOS = ("pendiente", "pedido", "entregado")


def _proveedores(db: Session, ids: list[int]) -> list[models.Proveedor]:
    ids = list(dict.fromkeys(ids))  # sin repetidos, respetando el orden
    if len(ids) > MAX_PROVEEDORES:
        raise HTTPException(400, f"Se pueden elegir hasta {MAX_PROVEEDORES} proveedores")
    proveedores = []
    for pid in ids:
        prov = db.get(models.Proveedor, pid)
        if prov is None:
            raise HTTPException(400, f"Proveedor inexistente (id {pid})")
        proveedores.append(prov)
    return proveedores


def _query(db: Session, estado, proveedor_id, ocultar_entregados):
    query = db.query(models.Faltante)
    if estado:
        query = query.filter(models.Faltante.estado == estado)
    if ocultar_entregados:
        query = query.filter(models.Faltante.estado != "entregado")
    if proveedor_id is not None:
        query = query.filter(models.Faltante.proveedores.any(models.Proveedor.id == proveedor_id))
    return query


@router.get("/listado")
def listado(estado: str | None = None, proveedor_id: int | None = None, ocultar_entregados: bool = False,
            pagina: int = 1, por_pagina: int = POR_PAGINA, db: Session = Depends(get_db)):
    """La lista de la pantalla, de a `por_pagina` (50), con los filtros (proveedor, estado,
    ocultar entregados). `total` y `por_estado` cuentan TODO lo filtrado, no solo la página."""
    por_pagina = max(1, min(por_pagina, 200))
    query = _query(db, estado, proveedor_id, ocultar_entregados)
    total = query.count()
    paginas = max(1, math.ceil(total / por_pagina))
    pagina = max(1, min(pagina, paginas))
    filas = (query.order_by(models.Faltante.fecha.desc(), models.Faltante.id.desc())
             .offset((pagina - 1) * por_pagina).limit(por_pagina).all())
    por_estado = {e: 0 for e in ESTADOS}
    for (e,) in query.with_entities(models.Faltante.estado):
        por_estado[e] = por_estado.get(e, 0) + 1
    return {"faltantes": [schemas.Faltante.model_validate(f) for f in filas], "total": total,
            "pagina": pagina, "paginas": paginas, "por_pagina": por_pagina, "por_estado": por_estado}


@router.get("", response_model=list[schemas.Faltante])
def listar(
    estado: str | None = None,
    proveedor_id: int | None = None,
    ocultar_entregados: bool = False,
    db: Session = Depends(get_db),
):
    """Lista faltantes. Con proveedor_id devuelve solo los que se le pueden
    pedir a ese proveedor (útil a la hora de armarle el pedido).
    Con ocultar_entregados=true quedan solo los pendientes y los ya pedidos."""
    return _query(db, estado, proveedor_id, ocultar_entregados).order_by(models.Faltante.fecha.desc()).all()


@router.post("", response_model=schemas.Faltante)
def crear(data: schemas.FaltanteCreate, db: Session = Depends(get_db)):
    descripcion = (data.descripcion or "").strip()
    if not descripcion:
        raise HTTPException(400, "Anotá qué producto falta")
    faltante = models.Faltante(
        descripcion=descripcion,
        nota=(data.nota or "").strip() or None,
        proveedores=_proveedores(db, data.proveedor_ids),
    )
    db.add(faltante)
    db.commit()
    db.refresh(faltante)
    return faltante


@router.put("/{faltante_id}", response_model=schemas.Faltante)
def editar(faltante_id: int, data: schemas.FaltanteUpdate, db: Session = Depends(get_db)):
    faltante = db.get(models.Faltante, faltante_id)
    if faltante is None:
        raise HTTPException(404, "Faltante no encontrado")
    if data.descripcion is not None:
        if not data.descripcion.strip():
            raise HTTPException(400, "Anotá qué producto falta")
        faltante.descripcion = data.descripcion.strip()
    if data.nota is not None:
        faltante.nota = data.nota.strip() or None
    if data.estado is not None:
        if data.estado not in ESTADOS:
            raise HTTPException(400, "Estado inválido")
        faltante.estado = data.estado
    if data.proveedor_ids is not None:
        faltante.proveedores = _proveedores(db, data.proveedor_ids)
    db.commit()
    db.refresh(faltante)
    return faltante


@router.delete("/{faltante_id}")
def eliminar(faltante_id: int, db: Session = Depends(get_db)):
    faltante = db.get(models.Faltante, faltante_id)
    if faltante is None:
        raise HTTPException(404, "Faltante no encontrado")
    db.delete(faltante)
    db.commit()
    return {"ok": True}
