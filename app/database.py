"""Configuración de la base de datos SQLite con SQLAlchemy.

La base se guarda en un archivo `ferreteria.db` en la raíz del proyecto, así
los datos persisten entre reinicios del programa.

Para pruebas se puede apuntar a otro archivo con la variable de entorno
FERRETERIA_DB (así los tests nunca tocan la base real).
"""
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# El archivo de la base queda en la raíz del proyecto (junto a run.py)
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("FERRETERIA_DB") or (BASE_DIR / "ferreteria.db"))

SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={
        # SQLite + varios hilos (FastAPI) necesita esta opción
        "check_same_thread": False,
        # PC y celular a la vez: si otra operación está escribiendo, esperar hasta
        # 30 s a que termine en vez de fallar con "database is locked"
        "timeout": 30,
    },
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """Dependencia de FastAPI: entrega una sesión y la cierra al terminar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
