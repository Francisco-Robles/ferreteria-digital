"""Categorías de productos. Son de cada proveedor (cada uno agrupa su lista a su
manera): la misma palabra en dos proveedores son dos categorías distintas."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/categorias", tags=["categorias"])


@router.get("", response_model=list[schemas.Categoria])
def listar(proveedor_id: int | None = None, db: Session = Depends(get_db)):
    """Las categorías de un proveedor (`proveedor_id`), por nombre. Sin proveedor: todas."""
    q = db.query(models.Categoria)
    if proveedor_id is not None:
        q = q.filter(models.Categoria.proveedor_id == proveedor_id)
    return q.order_by(models.Categoria.nombre).all()


@router.post("", response_model=schemas.Categoria)
def crear(data: schemas.CategoriaCreate, db: Session = Depends(get_db)):
    nombre = (data.nombre or "").strip()
    if not nombre:
        raise HTTPException(400, "Falta el nombre de la categoría")
    if not data.proveedor_id or db.get(models.Proveedor, data.proveedor_id) is None:
        raise HTTPException(400, "Las categorías son de cada proveedor: elegí el proveedor")
    existente = (db.query(models.Categoria)
                 .filter(models.Categoria.proveedor_id == data.proveedor_id, models.Categoria.nombre == nombre).first())
    if existente:
        return existente
    cat = models.Categoria(nombre=nombre, proveedor_id=data.proveedor_id)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/{categoria_id}")
def eliminar(categoria_id: int, db: Session = Depends(get_db)):
    cat = db.get(models.Categoria, categoria_id)
    if cat is None:
        raise HTTPException(404, "Categoría no encontrada")
    db.query(models.Producto).filter(models.Producto.categoria_id == cat.id).update({"categoria_id": None})
    db.delete(cat)
    db.commit()
    return {"ok": True}
