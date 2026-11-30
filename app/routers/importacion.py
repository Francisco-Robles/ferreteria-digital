import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import importacion as imp_svc
from ..services import parsers

router = APIRouter(prefix="/api/importacion", tags=["importacion"])


def _ndjson(generador):
    """Pasa un generador de dicts a una respuesta NDJSON (una línea JSON por avance).
    Cualquier error termina en un mensaje {"error"} (no se corta la conexión)."""
    def lineas():
        try:
            for msg in generador:
                yield json.dumps(msg, ensure_ascii=False) + "\n"
        except ValueError as e:      # incluye ArchivoRechazado: ya trae un mensaje entendible
            yield json.dumps({"error": str(e)}, ensure_ascii=False) + "\n"
        except Exception as e:  # que el frontend se entere en vez de cortar el stream
            yield json.dumps({"error": f"No se pudo leer la lista ({e}). No se guardó nada."},
                             ensure_ascii=False) + "\n"
    return StreamingResponse(lineas(), media_type="application/x-ndjson")


@router.get("/formatos")
def formatos():
    """Formatos de lista que se le pueden asignar a un proveedor (cada uno con su firma)."""
    return parsers.listar()


@router.get("/formatos-de-proveedores")
def formatos_de_proveedores(db: Session = Depends(get_db)):
    """{proveedor_id: su formato asignado, o null si no tiene (no se le puede importar)}."""
    from .. import models

    asignables = parsers.asignables()
    return {p.id: (asignables[p.formato_lista].resumen() if p.formato_lista in asignables else None)
            for p in db.query(models.Proveedor).all()}


@router.get("/formato-de-proveedor/{proveedor_id}")
def formato_de_proveedor(proveedor_id: int, db: Session = Depends(get_db)):
    """El formato del proveedor y qué archivo espera (400 si no tiene formato)."""
    try:
        return imp_svc.resolver_parser(db, proveedor_id).resumen()
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/previsualizar")
async def previsualizar(
    archivo: UploadFile = File(...),
    proveedor_id: int | None = Form(None),
    formato: str | None = Form(None),
    db: Session = Depends(get_db),
):
    """Controla y lee el Excel/PDF y devuelve las filas válidas y las dudosas, SIN guardar."""
    contenido = await archivo.read()
    try:
        parser = imp_svc.resolver_parser(db, proveedor_id, formato or None)
        return imp_svc.previsualizar(archivo.filename, contenido, parser, db, proveedor_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/previsualizar-stream")
async def previsualizar_stream(
    archivo: UploadFile = File(...),
    proveedor_id: int | None = Form(None),
    formato: str | None = Form(None),
    db: Session = Depends(get_db),
):
    """Igual que /previsualizar pero avisando el progreso de lectura (NDJSON).
    El último mensaje trae {"done": true, "resultado": <previsualización>}."""
    contenido = await archivo.read()
    try:
        parser = imp_svc.resolver_parser(db, proveedor_id, formato or None)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return _ndjson(imp_svc.previsualizar_stream(archivo.filename, contenido, parser, db, proveedor_id))


@router.post("/importar")
async def importar(
    proveedor_id: int = Form(...),
    archivo: UploadFile = File(...),
    formato: str | None = Form(None),
    incluir_dudosas: bool = Form(False),
    confirmar_coincidencia: bool = Form(False),
    db: Session = Depends(get_db),
):
    """Da de alta los productos del archivo en la lista del proveedor indicado
    (mismos controles que la previsualización: no confía en que se hizo antes)."""
    contenido = await archivo.read()
    try:
        return imp_svc.importar(db, proveedor_id, archivo.filename, contenido,
                                formato or None, incluir_dudosas, confirmar_coincidencia)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/importar-stream")
async def importar_stream(
    proveedor_id: int = Form(...),
    archivo: UploadFile = File(...),
    formato: str | None = Form(None),
    incluir_dudosas: bool = Form(False),
    confirmar_coincidencia: bool = Form(False),
    db: Session = Depends(get_db),
):
    """Igual que /importar pero emitiendo el progreso en NDJSON (una línea JSON
    por cada avance), para que el frontend muestre una barra de progreso."""
    contenido = await archivo.read()
    return _ndjson(imp_svc.importar_stream(db, proveedor_id, archivo.filename, contenido,
                                           formato or None, incluir_dudosas, confirmar_coincidencia))
