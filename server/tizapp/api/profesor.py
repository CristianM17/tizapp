"""Lo que usa el profesor fuera del chat: tablero en vivo, código QR y hoja imprimible."""
import io

import segno
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from tizapp import navegador as navegador_mod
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


def _pdf(url: str) -> bytes:
    """Imprime la hoja con el mismo navegador que usa el Probador."""
    try:
        with navegador_mod.abrir() as navegador:
            pagina = navegador.new_page()
            pagina.goto(url, wait_until="networkidle")
            pagina.wait_for_function("window.hojaLista === true", timeout=15000)
            return pagina.pdf(format="Letter", print_background=True,
                              margin={"top": "14mm", "bottom": "14mm", "left": "14mm", "right": "14mm"})
    except navegador_mod.SinNavegador as e:
        raise HTTPException(501, "No hay navegador para armar el PDF. La hoja se puede imprimir desde su página.") from e


def guardar_hoja(codigo: str) -> str:
    """Deja el PDF de la hoja en el almacén (una sola vez) y devuelve su ruta.

    Al publicar, el trabajador de agentes la prepara de antemano: abrir el navegador en frío tarda
    y así la primera descarga del profesor no espera.
    """
    ruta = f"hojas/{codigo}.pdf"
    if not almacen().existe(ruta):
        # El servicio se llama a sí mismo por la dirección local: el navegador corre en la misma máquina.
        almacen().guardar(ruta, _pdf(f"http://127.0.0.1:{config().puerto}/hoja/{codigo}"))
    return ruta


@router.get("/hoja/{codigo}.pdf")
def hoja_pdf(codigo: str, db: Session = Depends(dep_db)):
    sesion = sesiones.buscar(db, codigo)
    if sesion is None:
        raise HTTPException(404, "No existe esa sesión.")
    ruta = guardar_hoja(sesion.codigo)
    return Response(almacen().leer(ruta), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="Hoja_{sesion.codigo}.pdf"'})
