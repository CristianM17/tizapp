"""Conexión a la base y sesión por petición."""
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

import logging

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from tizapp.config import config
from tizapp.db import modelos
from tizapp.db.modelos import Base

__all__ = ["Base", "modelos", "sesion_db", "dep_db", "crear_tablas", "reiniciar"]
log = logging.getLogger("tizapp")


@lru_cache
def _motor():
    url = config().db_url
    extra = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    return create_engine(url, **extra)


@lru_cache
def _fabrica():
    return sessionmaker(bind=_motor(), expire_on_commit=False)


def crear_tablas() -> None:
    motor = _motor()
    Base.metadata.create_all(motor)
    _completar_columnas(motor)


def _completar_columnas(motor) -> None:
    """Agrega a las tablas que ya existían las columnas que el modelo ganó después.

    Solo suma columnas (con su valor por defecto); nunca borra ni cambia nada. Así una versión
    nueva arranca sobre la base de la anterior sin perder las sesiones abiertas.
    """
    revisor = inspect(motor)
    for tabla in Base.metadata.sorted_tables:
        existentes = {c["name"] for c in revisor.get_columns(tabla.name)}
        for columna in tabla.columns:
            if columna.name in existentes:
                continue
            sql = f"ALTER TABLE {tabla.name} ADD COLUMN {columna.name} {columna.type.compile(dialect=motor.dialect)}"
            defecto = columna.default.arg if columna.default is not None and columna.default.is_scalar else None
            if isinstance(defecto, bool):
                sql += f" DEFAULT {'TRUE' if defecto else 'FALSE'}"
            elif isinstance(defecto, (int, float)):
                sql += f" DEFAULT {defecto}"
            elif isinstance(defecto, str):
                sql += " DEFAULT '" + defecto.replace("'", "''") + "'"
            try:
                with motor.begin() as conexion:
                    conexion.execute(text(sql))
                log.info("Columna nueva: %s.%s", tabla.name, columna.name)
            except Exception as e:      # otra copia del servicio la agregó al mismo tiempo
                log.warning("No se agregó %s.%s: %s", tabla.name, columna.name, str(e)[:160])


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
