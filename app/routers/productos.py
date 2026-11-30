from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/productos", tags=["productos"])


def _filtro_por_palabras(query, q: str):
    """Filtra por cada palabra del texto (AND entre palabras, en cualquier orden).

    Cada palabra debe aparecer en el nombre, la marca o la subcategoría (el título de
    la sección de la lista, que es parte de la descripción). Así "abrazadera 12-22"
    encuentra "Abrazadera a cremallera 12-22" sin importar las palabras intermedias
    ni el orden.

    El CÓDIGO NO se usa para buscar: nunca se busca un producto por su código y traía
    resultados que no tenían nada que ver ("2114" encontraba productos de otras listas
    cuyo código es 2114). Los números se buscan dentro del nombre como cualquier palabra.
    El código se sigue mostrando y usando internamente (importación, informes, facturas).
    """
    for palabra in q.split():
        like = f"%{palabra}%"
        query = query.filter(
            or_(
                models.Producto.nombre.ilike(like),
                models.Producto.marca.ilike(like),
                models.Producto.subcategoria.ilike(like),
            )
        )
    return query


@router.get("", response_model=list[schemas.Producto])
def listar(
    response: Response,
    q: str | None = None,
    categoria_id: int | None = None,
    marca: str | None = None,
    proveedor_id: int | None = None,
    orden: str = "nombre",
    limit: int | None = None,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """Lista/busca productos de las listas de proveedores, con filtros combinables.

    - q: palabras sueltas en nombre, marca o subcategoría (el código NO se busca)
    - categoria_id, marca, proveedor_id
    - orden: "nombre" (por defecto), "precio" (más barato primero) o "-precio" (más caro
      primero). El precio que ordena es el final: precio de lista menos el descuento del proveedor.
    - limit/offset: paginación. El total (sin paginar) va en el header X-Total-Count.
      Si limit es None se devuelven todos (para autocompletar en pedidos).
    """
    query = db.query(models.Producto)
    if q:
        query = _filtro_por_palabras(query, q)
    if categoria_id is not None:
        query = query.filter(models.Producto.categoria_id == categoria_id)
    if marca:
        query = query.filter(models.Producto.marca.ilike(f"%{marca}%"))
    if proveedor_id is not None:
        query = query.filter(models.Producto.proveedor_id == proveedor_id)

    response.headers["X-Total-Count"] = str(query.count())
    final = models.Producto.precio * (1 - func.coalesce(models.Producto.descuento, 0) / 100.0)
    if orden == "precio":
        query = query.order_by(final, models.Producto.nombre)
    elif orden == "-precio":
        query = query.order_by(final.desc(), models.Producto.nombre)
    elif orden == "nombre":
        query = query.order_by(models.Producto.nombre)
    else:
        raise HTTPException(400, "Orden desconocido (nombre, precio o -precio)")
    if limit is not None:
        query = query.offset(offset).limit(limit)
    return query.all()


@router.get("/{producto_id}", response_model=schemas.Producto)
def obtener(producto_id: int, db: Session = Depends(get_db)):
    prod = db.get(models.Producto, producto_id)
    if prod is None:
        raise HTTPException(404, "Producto no encontrado")
    return prod


def _controlar_categoria(db: Session, prod: models.Producto) -> None:
    """La categoría tiene que ser del mismo proveedor que el producto."""
    if prod.categoria_id is None:
        return
    cat = db.get(models.Categoria, prod.categoria_id)
    if cat is None:
        raise HTTPException(400, "La categoría no existe")
    if cat.proveedor_id != prod.proveedor_id:
        raise HTTPException(400, "Esa categoría es de otro proveedor: cada proveedor tiene las suyas")


@router.post("", response_model=schemas.Producto)
def crear(data: schemas.ProductoCreate, db: Session = Depends(get_db)):
    prod = models.Producto(**data.model_dump())
    _controlar_categoria(db, prod)
    db.add(prod)
    db.commit()
    db.refresh(prod)
    return prod


@router.put("/{producto_id}", response_model=schemas.Producto)
def editar(producto_id: int, data: schemas.ProductoUpdate, db: Session = Depends(get_db)):
    prod = db.get(models.Producto, producto_id)
    if prod is None:
        raise HTTPException(404, "Producto no encontrado")
    datos = data.model_dump(exclude_unset=True)
    for k, v in datos.items():
        setattr(prod, k, v)
    if "proveedor_id" in datos and "categoria_id" not in datos and prod.categoria and \
            prod.categoria.proveedor_id != prod.proveedor_id:
        prod.categoria_id = None      # cambió de proveedor: la categoría del anterior no le sirve
    _controlar_categoria(db, prod)
    db.commit()
    db.refresh(prod)
    return prod


@router.delete("/{producto_id}")
def eliminar(producto_id: int, db: Session = Depends(get_db)):
    prod = db.get(models.Producto, producto_id)
    if prod is None:
        raise HTTPException(404, "Producto no encontrado")
    db.delete(prod)
    db.commit()
    return {"ok": True}
