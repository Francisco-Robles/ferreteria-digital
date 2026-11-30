from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import clientes as clientes_svc

router = APIRouter(prefix="/api/clientes", tags=["clientes"])


@router.get("", response_model=list[schemas.Cliente])
def listar(q: str | None = None, db: Session = Depends(get_db)):
    query = db.query(models.Cliente)
    if q:
        query = query.filter(models.Cliente.nombre.ilike(f"%{q}%"))
    return query.order_by(models.Cliente.nombre).all()


@router.get("/resumen")
def resumen(db: Session = Depends(get_db)):
    """Para la lista: cada cliente con lo que debe, cuánto tarda en pagar (promedio)
    y si lleva la alerta (tarda más de `umbral_dias` o tiene una deuda abierta más vieja)."""
    return {"umbral_dias": clientes_svc.DIAS_ALERTA, "clientes": clientes_svc.lista(db)}


@router.get("/{cliente_id}/detalle")
def detalle(cliente_id: int, db: Session = Depends(get_db)):
    cli = db.get(models.Cliente, cliente_id)
    if cli is None:
        raise HTTPException(404, "Cliente no encontrado")
    return clientes_svc.detalle(db, cli)


@router.post("", response_model=schemas.Cliente)
def crear(data: schemas.ClienteCreate, db: Session = Depends(get_db)):
    cli = models.Cliente(**data.model_dump())
    db.add(cli)
    db.commit()
    db.refresh(cli)
    return cli


@router.put("/{cliente_id}", response_model=schemas.Cliente)
def editar(cliente_id: int, data: schemas.ClienteCreate, db: Session = Depends(get_db)):
    cli = db.get(models.Cliente, cliente_id)
    if cli is None:
        raise HTTPException(404, "Cliente no encontrado")
    for k, v in data.model_dump().items():
        setattr(cli, k, v)
    db.commit()
    db.refresh(cli)
    return cli


@router.delete("/{cliente_id}")
def eliminar(cliente_id: int, db: Session = Depends(get_db)):
    cli = db.get(models.Cliente, cliente_id)
    if cli is None:
        raise HTTPException(404, "Cliente no encontrado")
    db.delete(cli)
    db.commit()
    return {"ok": True}
