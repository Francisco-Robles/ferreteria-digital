"""Informes de cambios generados al cargar la lista de un proveedor."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import importacion as imp_svc

router = APIRouter(prefix="/api/informes", tags=["informes"])


@router.get("", response_model=list[schemas.InformeImportacion])
def listar(proveedor_id: int | None = None, db: Session = Depends(get_db)):
    """Historial de informes, del más nuevo al más viejo."""
    query = db.query(models.InformeImportacion)
    if proveedor_id is not None:
        query = query.filter(models.InformeImportacion.proveedor_id == proveedor_id)
    return query.order_by(models.InformeImportacion.fecha.desc()).all()


@router.get("/{informe_id}", response_model=schemas.InformeImportacion)
def obtener(informe_id: int, db: Session = Depends(get_db)):
    informe = db.get(models.InformeImportacion, informe_id)
    if informe is None:
        raise HTTPException(404, "Informe no encontrado")
    informe.puede_deshacer, informe.motivo_no_deshacer = imp_svc.estado_deshacer(db, informe)
    return informe


@router.post("/{informe_id}/deshacer")
def deshacer(informe_id: int, db: Session = Depends(get_db)):
    """Deshace la importación: borra los productos que creó (salvo los usados en un
    pedido, factura o deuda) y devuelve los modificados a como estaban."""
    try:
        return imp_svc.deshacer_importacion(db, informe_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/{informe_id}/cambios", response_model=list[schemas.CambioImportacion])
def cambios(
    informe_id: int,
    response: Response,
    tipo: str | None = None,
    q: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """Detalle del informe, filtrable por tipo (nuevo | aumento | baja | no_figura)
    y por texto. Paginado; el total va en el header X-Total-Count.

    Los aumentos salen ordenados del mayor al menor y las bajas de la más
    fuerte a la más leve, que es lo que más interesa mirar primero.
    """
    C = models.CambioImportacion
    query = db.query(C).filter(C.informe_id == informe_id)
    if tipo:
        query = query.filter(C.tipo == tipo)
    if q:
        for palabra in q.split():
            like = f"%{palabra}%"
            query = query.filter(C.nombre.ilike(like) | C.marca.ilike(like))   # el código no se busca

    response.headers["X-Total-Count"] = str(query.count())
    if tipo == "aumento":
        query = query.order_by(C.variacion.desc(), C.nombre)
    elif tipo == "baja":
        query = query.order_by(C.variacion.asc(), C.nombre)
    else:
        query = query.order_by(C.tipo, C.nombre)
    return query.offset(offset).limit(limit).all()


@router.delete("/{informe_id}")
def eliminar(informe_id: int, db: Session = Depends(get_db)):
    informe = db.get(models.InformeImportacion, informe_id)
    if informe is None:
        raise HTTPException(404, "Informe no encontrado")
    db.query(models.CambioImportacion).filter(
        models.CambioImportacion.informe_id == informe_id
    ).delete(synchronize_session=False)
    db.query(models.ImportacionProducto).filter(
        models.ImportacionProducto.informe_id == informe_id
    ).delete(synchronize_session=False)
    db.delete(informe)
    db.commit()
    return {"ok": True}
