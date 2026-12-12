"""Trabajos largos: lo que la función web deja en la cola y ejecuta el trabajador.

Cada trabajo es un diccionario {"tipo": ..., ...}. Para sumar uno nuevo basta registrarlo con
@trabajo("nombre").
"""
import logging
from collections.abc import Callable

from tizapp.db import sesion_db
from tizapp.servicios import sesiones

log = logging.getLogger("tizapp.trabajos")
_REGISTRO: dict[str, Callable[[dict], None]] = {}


def trabajo(tipo: str):
    def registrar(funcion):
        _REGISTRO[tipo] = funcion
        return funcion
    return registrar


def ejecutar(mensaje: dict) -> None:
    funcion = _REGISTRO.get(mensaje.get("tipo", ""))
    if funcion is None:
        raise ValueError(f"Trabajo desconocido: {mensaje.get('tipo')!r}")
    funcion(mensaje)


@trabajo("cerrar_sesion")
def cerrar_sesion(mensaje: dict) -> None:
    """Cierra, calcula notas, pide el análisis, arma el Excel y se lo entrega al profesor."""
    from tizapp.agents import flujo

    flujo.cerrar_sesion(mensaje["codigo"], mensaje.get("por", "profesor"), bool(mensaje.get("reenviar")))


@trabajo("crear_juego")
def crear_juego(mensaje: dict) -> None:
    """Del pedido del profesor a la vista previa: Orquestador, Pedagogo, Validador, Constructor y Probador."""
    from tizapp.agents import flujo

    flujo.crear_juego(mensaje["solicitud_id"])


@trabajo("crear_refuerzo")
def crear_refuerzo(mensaje: dict) -> None:
    """Un juego corto para el grupo de niños que comparte un error."""
    from tizapp.agents import flujo

    flujo.crear_refuerzo(mensaje["solicitud_id"])


@trabajo("leer_hoja")
def leer_hoja(mensaje: dict) -> None:
    """Lee la foto de una hoja respondida a mano y le muestra al profesor lo que entendió."""
    from tizapp.agents import flujo

    flujo.leer_hoja(mensaje["solicitud_id"])


@trabajo("hacer_hoja")
def hacer_hoja(mensaje: dict) -> None:
    """Prepara el PDF de la hoja imprimible apenas se publica el juego."""
    from fastapi import HTTPException

    from tizapp.api.profesor import guardar_hoja

    try:
        log.info("Hoja lista: %s", guardar_hoja(mensaje["codigo"]))
    except HTTPException as e:              # sin navegador: la hoja se imprime desde su página
        log.warning("No se preparó la hoja de %s: %s", mensaje["codigo"], e.detail)


@trabajo("probar_juego")
def probar_juego(mensaje: dict) -> None:
    """Recorre un borrador en el navegador, sin modelo. Sirve para comprobar el navegador del servicio."""
    from tizapp.agents import probador

    resultado, _ = probador.probar(mensaje["token"], int(mensaje.get("edad", 9)), con_agente=False)
    log.info("Prueba del juego %s: %s", mensaje["token"][:6], resultado)


@trabajo("reloj")
def reloj(_: dict) -> None:
    """Cada minuto: cierra las sesiones que llegaron a su hora límite."""
    with sesion_db() as db:
        codigos = [s.codigo for s in sesiones.vencidas(db)]
    for codigo in codigos:
        try:
            cerrar_sesion({"codigo": codigo, "por": "reloj"})
        except Exception:
            log.exception("No se pudo cerrar la sesión %s", codigo)
