"""Avisos al profesor. En local se imprimen; con token de Telegram se envían a su chat.

Solo sabe enviar: mensajes con botones, fotos, documentos y descargas. Qué decir y cuándo lo
deciden el bot (tizapp/bot) y el flujo de los agentes (tizapp/agents).
"""
import json
import logging
from typing import Protocol

import httpx

from tizapp.config import config

log = logging.getLogger("tizapp.notificador")


Botones = list[list[tuple[str, str]]]      # filas de (texto, dato o enlace que empieza por http)


class Notificador(Protocol):
    def mensaje(self, chat_id: int | None, texto: str, botones: Botones | None = None) -> int | None: ...
    def editar(self, chat_id: int | None, mensaje_id: int | None, texto: str, botones: Botones | None = None) -> None: ...
    def documento(self, chat_id: int | None, nombre: str, contenido: bytes, texto: str = "") -> None: ...
    def foto(self, chat_id: int | None, contenido: bytes, texto: str = "", botones: Botones | None = None) -> None: ...
    def responder_boton(self, consulta_id: str, texto: str = "") -> None: ...
    def archivo(self, file_id: str) -> bytes: ...


class Consola:
    """Sin token de Telegram todo se escribe en el registro. `enviados` deja ver qué salió (pruebas)."""

    def __init__(self):
        self.enviados: list[dict] = []
        self._n = 0

    def _anotar(self, tipo: str, **datos):
        self.enviados.append({"tipo": tipo, **datos})

    def mensaje(self, chat_id, texto, botones=None):
        self._n += 1
        self._anotar("mensaje", chat=chat_id, texto=texto, botones=botones, id=self._n)
        log.info("Mensaje al profesor:\n%s", texto)
        return self._n

    def editar(self, chat_id, mensaje_id, texto, botones=None):
        self._anotar("editar", chat=chat_id, texto=texto, botones=botones, id=mensaje_id)
        log.info("Mensaje actualizado:\n%s", texto)

    def documento(self, chat_id, nombre, contenido, texto=""):
        self._anotar("documento", chat=chat_id, nombre=nombre, contenido=contenido, texto=texto)
        log.info("Documento para el profesor: %s (%d bytes)\n%s", nombre, len(contenido), texto)

    def foto(self, chat_id, contenido, texto="", botones=None):
        self._anotar("foto", chat=chat_id, texto=texto, botones=botones, bytes=len(contenido))
        log.info("Foto para el profesor (%d bytes)\n%s", len(contenido), texto)

    def responder_boton(self, consulta_id, texto=""):
        pass

    def archivo(self, file_id):
        raise RuntimeError("Sin token de Telegram no se pueden descargar archivos")


def _teclado(botones: Botones | None) -> dict | None:
    if not botones:
        return None
    return {"inline_keyboard": [
        [{"text": texto, "url": dato} if dato.startswith("http") else {"text": texto, "callback_data": dato} for texto, dato in fila]
        for fila in botones
    ]}


class Telegram:
    def __init__(self, token: str, cliente: httpx.Client | None = None):
        self.cliente = cliente or httpx.Client(timeout=20)
        self.token = token
        self.base = f"https://api.telegram.org/bot{token}"

    def _llamar(self, metodo: str, **kw) -> dict:
        respuesta = self.cliente.post(f"{self.base}/{metodo}", **kw)
        if respuesta.status_code >= 400:
            # El detalle de Telegram dice qué falló; la dirección no se registra porque lleva el token.
            raise RuntimeError(f"Telegram {metodo}: {respuesta.status_code} {respuesta.text[:200]}")
        resultado = respuesta.json().get("result")
        return resultado if isinstance(resultado, dict) else {}

    def mensaje(self, chat_id, texto, botones=None):
        if chat_id is None:
            return None
        cuerpo = {"chat_id": chat_id, "text": texto[:4000], "disable_web_page_preview": True}
        if botones:
            cuerpo["reply_markup"] = _teclado(botones)
        return self._llamar("sendMessage", json=cuerpo).get("message_id")

    def editar(self, chat_id, mensaje_id, texto, botones=None):
        if chat_id is None or mensaje_id is None:
            return
        cuerpo = {"chat_id": chat_id, "message_id": mensaje_id, "text": texto[:4000], "disable_web_page_preview": True}
        if botones:
            cuerpo["reply_markup"] = _teclado(botones)
        try:
            self._llamar("editMessageText", json=cuerpo)
        except RuntimeError as e:
            if "not modified" not in str(e):      # editar con el mismo texto no es un error
                raise

    def documento(self, chat_id, nombre, contenido, texto=""):
        if chat_id is None:
            return
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if nombre.endswith(".xlsx") else "application/octet-stream"
        self._llamar("sendDocument", data={"chat_id": str(chat_id), "caption": texto[:1024]},
                     files={"document": (nombre, contenido, tipo)})

    def foto(self, chat_id, contenido, texto="", botones=None):
        if chat_id is None:
            return
        datos = {"chat_id": str(chat_id), "caption": texto[:1024]}
        if botones:
            datos["reply_markup"] = json.dumps(_teclado(botones))
        self._llamar("sendPhoto", data=datos, files={"photo": ("imagen.png", contenido, "image/png")})

    def responder_boton(self, consulta_id, texto=""):
        try:
            self._llamar("answerCallbackQuery", json={"callback_query_id": consulta_id, "text": texto[:190]})
        except RuntimeError:
            log.info("El botón ya había vencido")

    def archivo(self, file_id):
        ruta = self._llamar("getFile", json={"file_id": file_id})["file_path"]
        respuesta = self.cliente.get(f"https://api.telegram.org/file/bot{self.token}/{ruta}")
        if respuesta.status_code >= 400:
            raise RuntimeError(f"Telegram no entregó el archivo: {respuesta.status_code}")
        return respuesta.content


_consola = Consola()


_telegram: dict[str, Telegram] = {}


def notificador() -> Notificador:
    token = config().telegram_token
    if not token:
        return _consola
    if token not in _telegram:
        _telegram[token] = Telegram(token)
    return _telegram[token]
