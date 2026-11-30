from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import parsers

router = APIRouter(prefix="/api/proveedores", tags=["proveedores"])


def _datos(data: schemas.ProveedorCreate, solo_enviados: bool = False) -> dict:
    """Valida el formato de lista elegido. Vacío = sin formato (no se le pueden
    importar listas hasta elegirle uno)."""
    datos = data.model_dump(exclude_unset=solo_enviados)
    if "formato_lista" in datos:
        datos["formato_lista"] = datos["formato_lista"] or None
        if datos["formato_lista"] and datos["formato_lista"] not in parsers.asignables():
            raise HTTPException(400, f"Formato de lista desconocido: {datos['formato_lista']}")
    return datos


@router.get("", response_model=list[schemas.Proveedor])
def listar(db: Session = Depends(get_db)):
    return db.query(models.Proveedor).order_by(models.Proveedor.nombre).all()


@router.get("/{proveedor_id}", response_model=schemas.Proveedor)
def obtener(proveedor_id: int, db: Session = Depends(get_db)):
    prov = db.get(models.Proveedor, proveedor_id)
    if prov is None:
        raise HTTPException(404, "Proveedor no encontrado")
    return prov


@router.post("", response_model=schemas.Proveedor)
def crear(data: schemas.ProveedorCreate, db: Session = Depends(get_db)):
    prov = models.Proveedor(**_datos(data))
    db.add(prov)
    db.commit()
    db.refresh(prov)
    return prov


@router.put("/{proveedor_id}", response_model=schemas.Proveedor)
def editar(proveedor_id: int, data: schemas.ProveedorCreate, db: Session = Depends(get_db)):
    prov = db.get(models.Proveedor, proveedor_id)
    if prov is None:
        raise HTTPException(404, "Proveedor no encontrado")
    for k, v in _datos(data, solo_enviados=True).items():
        setattr(prov, k, v)
    db.commit()
    db.refresh(prov)
    return prov


@router.delete("/{proveedor_id}")
def eliminar(proveedor_id: int, db: Session = Depends(get_db)):
    prov = db.get(models.Proveedor, proveedor_id)
    if prov is None:
        raise HTTPException(404, "Proveedor no encontrado")
    # Se van también sus informes de listas (con el detalle de cambios)
    ids_informes = [
        i.id for i in db.query(models.InformeImportacion.id)
        .filter(models.InformeImportacion.proveedor_id == proveedor_id)
    ]
    if ids_informes:
        db.query(models.ImportacionProducto).filter(
            models.ImportacionProducto.informe_id.in_(ids_informes)
        ).delete(synchronize_session=False)
        db.query(models.CambioImportacion).filter(
            models.CambioImportacion.informe_id.in_(ids_informes)
        ).delete(synchronize_session=False)
        db.query(models.InformeImportacion).filter(
            models.InformeImportacion.id.in_(ids_informes)
        ).delete(synchronize_session=False)
    db.delete(prov)
    db.flush()
    # y sus categorías (son suyas; sus productos ya se borraron con él)
    db.query(models.Categoria).filter(models.Categoria.proveedor_id == proveedor_id).delete(synchronize_session=False)
    db.commit()
    return {"ok": True}
