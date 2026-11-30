"""Avisos del día ("post-its" del Inicio): notas para no olvidarse de algo al abrir.

- ver=hoy: los no hechos con fecha_para hoy o anterior (los pendientes de días
  anteriores siguen hasta que se marcan como hechos). `dia` permite pedirlos "como
  si hoy fuera" otra fecha (lo usan los tests).
- ver=programados: los no hechos para días futuros.
- ver=hechos: los marcados como hechos en los últimos `dias` días (30 por defecto).
"""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/avisos", tags=["avisos"])
MAX_TEXTO = 300


def _texto(texto: str | None) -> str:
    texto = (texto or "").strip()
    if not texto:
        raise HTTPException(400, "Escribí el aviso")
    if len(texto) > MAX_TEXTO:
        raise HTTPException(400, f"El aviso es muy largo (hasta {MAX_TEXTO} caracteres)")
    return texto


def _fecha(f: date | None) -> date:
    if f is None:
        return date.today() + timedelta(days=1)       # la idea es dejarlo para mañana
    if f < date.today():
        raise HTTPException(400, "El aviso no puede ser para un día que ya pasó")
    return f


def _obtener(db: Session, aviso_id: int) -> models.Aviso:
    a = db.get(models.Aviso, aviso_id)
    if a is None:
        raise HTTPException(404, "Aviso no encontrado")
    return a


@router.get("", response_model=list[schemas.Aviso])
def listar(ver: str = "hoy", dia: date | None = None, dias: int = 30, db: Session = Depends(get_db)):
    hoy = dia or date.today()
    A = models.Aviso
    q = db.query(A)
    if ver == "hoy":
        q = q.filter(A.hecho == False, A.fecha_para <= hoy).order_by(A.fecha_para, A.creado)  # noqa: E712
    elif ver == "programados":
        q = q.filter(A.hecho == False, A.fecha_para > hoy).order_by(A.fecha_para, A.creado)  # noqa: E712
    elif ver == "hechos":
        desde = datetime.combine(hoy, datetime.min.time()) - timedelta(days=dias)
        q = q.filter(A.hecho == True, A.hecho_en >= desde).order_by(A.hecho_en.desc())  # noqa: E712
    else:
        raise HTTPException(400, "ver tiene que ser hoy, programados o hechos")
    return q.all()


@router.post("", response_model=schemas.Aviso)
def crear(data: schemas.AvisoCreate, db: Session = Depends(get_db)):
    aviso = models.Aviso(texto=_texto(data.texto), fecha_para=_fecha(data.fecha_para), hecho=False)
    db.add(aviso)
    db.commit()
    db.refresh(aviso)
    return aviso


@router.put("/{aviso_id}", response_model=schemas.Aviso)
def editar(aviso_id: int, data: schemas.AvisoUpdate, db: Session = Depends(get_db)):
    """Cambiar texto o fecha, o marcar como hecho (hecho=true) / deshacer (hecho=false)."""
    aviso = _obtener(db, aviso_id)
    if data.texto is not None:
        aviso.texto = _texto(data.texto)
    if data.fecha_para is not None and data.fecha_para != aviso.fecha_para:
        aviso.fecha_para = _fecha(data.fecha_para)
    if data.hecho is not None and data.hecho != aviso.hecho:
        aviso.hecho = data.hecho
        aviso.hecho_en = datetime.now() if data.hecho else None
    db.commit()
    db.refresh(aviso)
    return aviso


@router.delete("/{aviso_id}")
def eliminar(aviso_id: int, db: Session = Depends(get_db)):
    db.delete(_obtener(db, aviso_id))
    db.commit()
    return {"ok": True}
