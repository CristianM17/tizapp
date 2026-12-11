"""Cola de trabajos: SQS en AWS; en local, un hilo del mismo proceso."""
import json
import logging
import threading

from tizapp.config import config

log = logging.getLogger("tizapp.cola")


def _en_local(mensaje: dict) -> None:
    from tizapp import trabajos

    try:
        trabajos.ejecutar(mensaje)
    except Exception:
        log.exception("Falló el trabajo %s", mensaje.get("tipo"))


def encolar(mensaje: dict, esperar: bool = False) -> None:
    """Deja un trabajo para el trabajador. esperar=True lo corre en el acto (solo en local; útil en pruebas)."""
    c = config()
    if c.cola_url:
        import boto3

        boto3.client("sqs").send_message(QueueUrl=c.cola_url, MessageBody=json.dumps(mensaje))
        return
    if esperar:
        _en_local(mensaje)
    else:
        threading.Thread(target=_en_local, args=(mensaje,), daemon=True).start()
