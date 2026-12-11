"""Avisos al profesor. En local se imprimen; con token de Telegram se envían a su chat.

Es deliberadamente pequeño: el bot conversacional vive en tizapp/bot. Esto solo cubre lo que
necesita el cierre de una sesión (entregar el Excel) y el tablero en vivo (editar un mensaje).
"""
import logging
from typing import Protocol

import httpx

from tizapp.config import config

log = logging.getLogger("tizapp.notificador")


class Notificador(Protocol):
    def mensaje(self, chat_id: int | None, texto: str) -> int | None: ...
    def editar(self, chat_id: int | None, mensaje_id: int, texto: str) -> None: ...
    def documento(self, chat_id: int | None, nombre: str, contenido: bytes, texto: str = "") -> None: ...


class Consola:
    def mensaje(self, chat_id, texto):
        log.info("Mensaje al profesor:\n%s", texto)
        return None

    def editar(self, chat_id, mensaje_id, texto):
        log.info("Mensaje actualizado:\n%s", texto)

    def documento(self, chat_id, nombre, contenido, texto=""):
        log.info("Documento para el profesor: %s (%d bytes)\n%s", nombre, len(contenido), texto)


class Telegram:
    def __init__(self, token: str, cliente: httpx.Client | None = None):
        self.cliente = cliente or httpx.Client(timeout=20)
        self.base = f"https://api.telegram.org/bot{token}"

    def _llamar(self, metodo: str, **kw) -> dict:
        respuesta = self.cliente.post(f"{self.base}/{metodo}", **kw)
        respuesta.raise_for_status()
        return respuesta.json().get("result") or {}

    def mensaje(self, chat_id, texto):
        if chat_id is None:
            return None
        return self._llamar("sendMessage", json={"chat_id": chat_id, "text": texto}).get("message_id")

    def editar(self, chat_id, mensaje_id, texto):
        if chat_id is not None:
            self._llamar("editMessageText", json={"chat_id": chat_id, "message_id": mensaje_id, "text": texto})

    def documento(self, chat_id, nombre, contenido, texto=""):
        if chat_id is None:
            return
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if nombre.endswith(".xlsx") else "application/octet-stream"
        self._llamar("sendDocument", data={"chat_id": str(chat_id), "caption": texto[:1024]},
                     files={"document": (nombre, contenido, tipo)})


def notificador() -> Notificador:
    token = config().telegram_token
    return Telegram(token) if token else Consola()
