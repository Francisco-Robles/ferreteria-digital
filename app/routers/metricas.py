from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import metricas as metricas_svc

router = APIRouter(prefix="/api/metricas", tags=["metricas"])


@router.get("/resumen")
def resumen(db: Session = Depends(get_db)):
    """Lo vendido hoy + ventas y pagos a proveedores por período."""
    return metricas_svc.resumen(db)


@router.get("/ganancia-hoy")
def ganancia_hoy(dia: date | None = None, db: Session = Depends(get_db)):
    """Resumen de un día (hoy si no se dice): con dia=AAAA-MM-DD, el de ese día."""
    return metricas_svc.ganancia_del_dia(db, dia)


@router.get("/dia")
def resumen_dia(dia: date | None = None, db: Session = Depends(get_db)):
    """Lo mismo que /ganancia-hoy (nombre más claro para un día cualquiera)."""
    return metricas_svc.ganancia_del_dia(db, dia)


@router.get("/dia/detalle")
def detalle_dia(dia: date | None = None, db: Session = Depends(get_db)):
    """Detalle de un día ("Ver más detalle" en el Inicio)."""
    return metricas_svc.detalle_del_dia(db, dia)


@router.get("/analisis")
def analisis(periodo: str = "7", db: Session = Depends(get_db)):
    """Métricas de un período: 7 | 30 | 60 | 100 (últimos N días) | mes | mes_pasado."""
    try:
        return metricas_svc.analisis(db, periodo)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.get("/periodo")
def periodo(dias: int = 7, db: Session = Depends(get_db)):
    return metricas_svc.resumen_periodo(db, dias)
