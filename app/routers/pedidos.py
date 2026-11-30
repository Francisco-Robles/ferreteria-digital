from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import cobros

router = APIRouter(prefix="/api/pedidos", tags=["pedidos"])


@router.get("", response_model=list[schemas.Pedido])
def listar(proveedor_id: int | None = None, estado: str | None = None, db: Session = Depends(get_db)):
    query = db.query(models.Pedido)
    if proveedor_id is not None:
        query = query.filter(models.Pedido.proveedor_id == proveedor_id)
    if estado:
        query = query.filter(models.Pedido.estado == estado)
    return query.order_by(models.Pedido.fecha.desc()).all()


@router.post("", response_model=schemas.Pedido)
def crear(data: schemas.PedidoCreate, db: Session = Depends(get_db)):
    pedido = models.Pedido(proveedor_id=data.proveedor_id, descuento=data.descuento or 0)
    pedido.productos = [
        models.ItemProducto(
            producto_id=i.producto_id,
            cantidad=i.cantidad,
            precio_unitario=i.precio_unitario,
            descuento=i.descuento or 0,
        )
        for i in data.items
    ]
    if data.total is not None:
        pedido.total = data.total
    else:
        pedido.total = cobros.total_items(pedido.productos, pedido.descuento)
    db.add(pedido)
    db.commit()
    db.refresh(pedido)
    return pedido


@router.put("/{pedido_id}", response_model=schemas.Pedido)
def editar(pedido_id: int, data: schemas.PedidoUpdate, db: Session = Depends(get_db)):
    pedido = db.get(models.Pedido, pedido_id)
    if pedido is None:
        raise HTTPException(404, "Pedido no encontrado")
    if data.estado is not None:
        pedido.estado = data.estado
    db.commit()
    db.refresh(pedido)
    return pedido


@router.delete("/{pedido_id}")
def eliminar(pedido_id: int, db: Session = Depends(get_db)):
    pedido = db.get(models.Pedido, pedido_id)
    if pedido is None:
        raise HTTPException(404, "Pedido no encontrado")
    db.delete(pedido)
    db.commit()
    return {"ok": True}
