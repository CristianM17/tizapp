"""Trabajos largos: lo que la función web deja en la cola y ejecuta el trabajador.

Cada trabajo es un diccionario {"tipo": ..., ...}. Para sumar uno nuevo (por ejemplo "crear_juego",
del frente de agentes) basta registrarlo con @trabajo("nombre").
"""
import logging
from collections.abc import Callable

from tizapp.almacen import almacen
from tizapp.db import sesion_db
from tizapp.notificador import notificador
from tizapp.report import analisis, datos as datos_mod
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
    """Cierra, calcula notas, arma el Excel y se lo entrega al profesor."""
    with sesion_db() as db:
        sesion = sesiones.buscar(db, mensaje["codigo"])
        if sesion is None:
            raise ValueError(f"No existe la sesión {mensaje['codigo']}")
        ya_enviado = sesion.estado == "cerrada" and not mensaje.get("reenviar")
        reporte = sesiones.cerrar(db, sesion, mensaje.get("por", "profesor"))
        if ya_enviado and reporte.enviado_en:
            return
        texto = analisis.texto_resumen(datos_mod.de_sesion(sesion))
        chat = sesion.juego.profesor.telegram_chat_id
        notificador().documento(chat, reporte.nombre_archivo, almacen().leer(reporte.ruta), texto)
        from tizapp.db.modelos import ahora
        reporte.enviado_en = ahora()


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
