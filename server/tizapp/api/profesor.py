"""Lo que usa el profesor fuera del chat: tablero en vivo, código QR y hoja imprimible."""
import io
import os

import segno
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from tizapp.almacen import almacen
from tizapp.config import config
from tizapp.db import dep_db
from tizapp.report import datos as datos_mod
from tizapp.report import tablero as tablero_mod
from tizapp.servicios import sesiones

router = APIRouter()


def enlace(codigo: str) -> str:
    return f"{config().url_publica}/g/{codigo}"


def qr_png(codigo: str, escala: int = 10) -> bytes:
    salida = io.BytesIO()
    segno.make(enlace(codigo), error="m").save(salida, kind="png", scale=escala, border=3)
    return salida.getvalue()


@router.get("/api/tablero/{token}")
def tablero(token: str, response: Response, db: Session = Depends(dep_db)):
    """Solo lectura. Abierto a cualquier origen porque el panel de Deska corre en un origen opaco."""
    sesion = sesiones.por_token_tablero(db, token)
    if sesion is None:
        raise HTTPException(404, "Ese código de tablero no existe.", headers={"Access-Control-Allow-Origin": "*"})
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Cache-Control"] = "no-store"
    estado = tablero_mod.estado(datos_mod.de_sesion(sesion))
    return {**estado, "titulo_corto": tablero_mod.titulo_corto(estado)}


@router.get("/qr/{codigo}.png")
def qr(codigo: str, db: Session = Depends(dep_db)):
    sesion = sesiones.buscar(db, codigo)
    if sesion is None:
        raise HTTPException(404, "No existe esa sesión.")
    return Response(qr_png(sesion.codigo), media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


def _argumentos_del_navegador() -> list[str]:
    """Chromium no puede usar su caja de arena dentro de un contenedor ni en Lambda."""
    como_root = hasattr(os, "geteuid") and os.geteuid() == 0
    if config().es_local and not como_root:
        return []
    argumentos = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
    return argumentos if config().es_local else argumentos + ["--single-process"]


def _pdf(url: str) -> bytes:
    """Imprime la hoja con el mismo navegador que usa el Probador."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise HTTPException(501, "Para el PDF hace falta Playwright. La hoja se puede imprimir desde el navegador.") from e
    argumentos = _argumentos_del_navegador()
    with sync_playwright() as p:
        try:
            navegador = p.chromium.launch(args=argumentos)
        except Exception:
            navegador = p.chromium.launch(channel="chrome", args=argumentos)
        try:
            pagina = navegador.new_page()
            pagina.goto(url, wait_until="networkidle")
            pagina.wait_for_function("window.hojaLista === true", timeout=15000)
            return pagina.pdf(format="Letter", print_background=True,
                              margin={"top": "14mm", "bottom": "14mm", "left": "14mm", "right": "14mm"})
        finally:
            navegador.close()


@router.get("/hoja/{codigo}.pdf")
def hoja_pdf(codigo: str, db: Session = Depends(dep_db)):
    sesion = sesiones.buscar(db, codigo)
    if sesion is None:
        raise HTTPException(404, "No existe esa sesión.")
    ruta = f"hojas/{sesion.codigo}.pdf"
    if not almacen().existe(ruta):
        # La función se llama a sí misma por la dirección local: el navegador corre en la misma máquina.
        almacen().guardar(ruta, _pdf(f"http://127.0.0.1:{config().puerto}/hoja/{sesion.codigo}"))
    return Response(almacen().leer(ruta), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="Hoja_{sesion.codigo}.pdf"'})
