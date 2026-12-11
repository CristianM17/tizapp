import json
import os
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
EJEMPLOS = RAIZ / "contrato" / "ejemplos"


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    """Base y archivos nuevos en una carpeta temporal para cada prueba."""
    monkeypatch.setenv("TIZAPP_ENTORNO", "local")
    monkeypatch.setenv("TIZAPP_DATOS", str(tmp_path))
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://tizapp.test")
    for variable in ("TIZAPP_DB_URL", "S3_BUCKET", "COLA_URL", "TELEGRAM_BOT_TOKEN"):
        monkeypatch.setenv(variable, "")
    from tizapp import almacen, config, db
    from tizapp.servicios import juegos

    config.config.cache_clear()
    almacen.almacen.cache_clear()
    juegos._cache.clear()
    db.reiniciar()
    db.crear_tablas()
    yield tmp_path
    db.reiniciar()
    config.config.cache_clear()
    almacen.almacen.cache_clear()


@pytest.fixture
def cliente(entorno):
    from fastapi.testclient import TestClient
    from tizapp.app import crear_app

    with TestClient(crear_app(reloj=False)) as c:
        yield c


def ejemplo(nombre: str) -> dict:
    return json.loads((EJEMPLOS / f"{nombre}.game.json").read_text(encoding="utf-8"))


@pytest.fixture
def publicar(entorno):
    """publicar("fracciones-granja", salon=False, **opciones) -> (codigo, token_tablero, token_vista)"""
    from tizapp.db import sesion_db
    from tizapp.servicios import juegos

    def _publicar(nombre="fracciones-granja", salon=False, **opciones):
        juego = ejemplo(nombre)
        if salon:
            juego["meta"]["modo"] = "salon"
        with sesion_db() as db:
            fila = juegos.registrar_borrador(db, juegos.profesor_local(db), juego)
            sesion = juegos.publicar(db, fila, **opciones)
            return sesion.codigo, sesion.token_tablero, fila.token_vista_previa

    return _publicar


CLAVE_FRACCIONES = {"p1": 1, "p2": 0, "p3": 0, "p4": 0, "p5": 1, "p6": 1, "p7": 0, "p8": 2, "p9": 0}
