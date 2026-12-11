"""Conexión a la base y sesión por petición."""
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from tizapp.config import config
from tizapp.db import modelos
from tizapp.db.modelos import Base

__all__ = ["Base", "modelos", "sesion_db", "dep_db", "crear_tablas", "reiniciar"]


@lru_cache
def _motor():
    url = config().db_url
    extra = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    return create_engine(url, **extra)


@lru_cache
def _fabrica():
    return sessionmaker(bind=_motor(), expire_on_commit=False)


def crear_tablas() -> None:
    Base.metadata.create_all(_motor())


def reiniciar() -> None:
    """Olvida el motor en memoria (para pruebas que cambian de base)."""
    if _motor.cache_info().currsize:
        _motor().dispose()
    _motor.cache_clear()
    _fabrica.cache_clear()


@contextmanager
def sesion_db() -> Iterator[Session]:
    db = _fabrica()()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def dep_db() -> Iterator[Session]:
    """Dependencia de FastAPI."""
    with sesion_db() as db:
        yield db
