"""En local no hay webhook: el bot pregunta a Telegram por mensajes nuevos (sondeo largo)."""
import logging
import time

import httpx

from tizapp.bot import manejador
from tizapp.config import config

log = logging.getLogger("tizapp.bot")


def sondear() -> None:
    base = f"https://api.telegram.org/bot{config().telegram_token}"
    cliente = httpx.Client(timeout=40)
    desde = None
    log.info("Bot en modo sondeo")
    while True:
        try:
            respuesta = cliente.get(f"{base}/getUpdates", params={"timeout": 25, **({"offset": desde} if desde else {})})
            if respuesta.status_code == 409:
                log.warning("Este bot tiene un webhook activo en otro lado; el sondeo local no recibe mensajes")
                time.sleep(30)
                continue
            for actualizacion in respuesta.json().get("result", []):
                desde = actualizacion["update_id"] + 1
                try:
                    manejador.procesar(actualizacion)
                except Exception:
                    log.exception("No se pudo atender la actualización %s", actualizacion.get("update_id"))
        except httpx.HTTPError:
            time.sleep(5)
