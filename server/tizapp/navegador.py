"""Un Chromium para la hoja en PDF y para el agente Probador."""
import os
from contextlib import contextmanager

from tizapp.config import config


class SinNavegador(RuntimeError):
    pass


def argumentos() -> list[str]:
    """Chromium no puede usar su caja de arena dentro de un contenedor ni en Lambda."""
    como_root = hasattr(os, "geteuid") and os.geteuid() == 0
    if config().es_local and not como_root:
        return []
    base = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
    return base if config().es_local else base + ["--single-process", "--no-zygote"]


@contextmanager
def abrir():
    """Entrega un navegador de Playwright y lo cierra al salir."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise SinNavegador("Playwright no está instalado") from e
    with sync_playwright() as p:
        try:
            navegador = p.chromium.launch(args=argumentos())
        except Exception:
            try:
                navegador = p.chromium.launch(channel="chrome", args=argumentos())
            except Exception as e:
                raise SinNavegador(f"No se pudo abrir el navegador: {e}") from e
        try:
            yield navegador
        finally:
            navegador.close()
