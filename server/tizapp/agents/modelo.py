"""La única puerta al modelo (OpenAI). Todos los agentes piden por aquí.

- Salida estructurada: el modelo responde con un tipo de `esquemas` ya validado.
- Se revisa el motivo de parada antes de leer la respuesta: un rechazo o un corte por largo es un
  paso fallido, no un resultado.
- El Probador usa `correr_agente`: un ciclo de herramientas (llamadas a funciones) con tope de pasos.
"""
import base64
import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass

from tizapp.config import config

log = logging.getLogger("tizapp.agentes")

_cliente = None


class PasoFallido(RuntimeError):
    """El modelo no entregó un resultado utilizable. El flujo decide si reintenta."""


class SinModelo(RuntimeError):
    """No hay clave de la API de OpenAI configurada."""


@dataclass
class Uso:
    entrada: int = 0
    salida: int = 0

    def sumar(self, otro: "Uso") -> None:
        self.entrada += otro.entrada
        self.salida += otro.salida


@dataclass
class Herramienta:
    """Una herramienta que el modelo puede llamar. `parametros` es un JSON Schema de objeto."""
    name: str
    descripcion: str
    parametros: dict
    funcion: Callable[..., str]

    def call(self, argumentos: dict) -> str:
        return self.funcion(**argumentos)

    def esquema(self) -> dict:
        return {"type": "function", "function": {"name": self.name, "description": self.descripcion, "parameters": self.parametros}}


def disponible() -> bool:
    return _cliente is not None or bool(os.environ.get("OPENAI_API_KEY"))


def cliente():
    global _cliente
    if _cliente is None:
        if not disponible():
            raise SinModelo("Falta OPENAI_API_KEY")
        import openai

        _cliente = openai.OpenAI(max_retries=1, timeout=300.0)
    return _cliente


def usar_cliente(nuevo) -> None:
    """Para las pruebas: reemplaza el cliente por uno que responde sin llamar a la API."""
    global _cliente
    _cliente = nuevo


def _uso(respuesta) -> Uso:
    u = getattr(respuesta, "usage", None)
    return Uso(getattr(u, "prompt_tokens", 0) or 0, getattr(u, "completion_tokens", 0) or 0)


def _contenido(contenido):
    """Texto tal cual; una lista de bloques ({"type": "image", ...} y texto) pasa al formato de la API."""
    if isinstance(contenido, str):
        return contenido
    bloques = []
    for b in contenido:
        if b.get("type") == "image":
            origen = b["source"]
            bloques.append({"type": "image_url", "image_url": {"url": f"data:{origen['media_type']};base64,{origen['data']}"}})
        else:
            bloques.append({"type": "text", "text": b.get("text", "")})
    return bloques


def pedir(formato, sistema: str, contenido, esfuerzo: str = "medium", max_tokens: int = 16000):
    """Una llamada: (objeto del tipo `formato`, uso de tokens).

    contenido: texto, o una lista de bloques (por ejemplo una imagen y un texto).
    """
    import openai
    import pydantic

    c = cliente()
    try:
        respuesta = c.chat.completions.parse(
            model=config().modelo,
            messages=[{"role": "system", "content": sistema}, {"role": "user", "content": _contenido(contenido)}],
            response_format=formato,
            max_completion_tokens=max_tokens,
            reasoning_effort=esfuerzo,
        )
    except openai.OpenAIError as e:
        raise PasoFallido(f"La API del modelo falló: {type(e).__name__}: {str(e)[:200]}") from e
    except pydantic.ValidationError as e:
        # El SDK valida al recibir: una respuesta que no cumple el tipo llega aquí.
        raise PasoFallido(f"La respuesta no tiene la estructura pedida ({e.error_count()} errores)") from e

    eleccion = respuesta.choices[0]
    if eleccion.message.refusal:
        raise PasoFallido("El modelo declinó responder este pedido")
    if eleccion.finish_reason == "length":
        raise PasoFallido("La respuesta se cortó por larga")
    resultado = eleccion.message.parsed
    if resultado is None:
        raise PasoFallido("El modelo no devolvió la estructura esperada")
    return resultado, _uso(respuesta)


def correr_agente(sistema: str, mensaje: str, herramientas: list[Herramienta], max_pasos: int,
                  terminado: Callable[[], bool], esfuerzo: str = "low", max_tokens: int = 4000) -> Uso:
    """Ciclo de herramientas: el modelo pide una, se ejecuta y se le devuelve el resultado.

    Termina cuando `terminado()` es verdadero, cuando el modelo deja de pedir herramientas, cuando
    rechaza el pedido o al llegar a `max_pasos`.
    """
    c = cliente()
    if hasattr(c, "correr_agente"):           # gancho de las pruebas: un modelo falso que juega con las herramientas
        return c.correr_agente(sistema, mensaje, {h.name: h for h in herramientas}, max_pasos, terminado)

    import openai

    por_nombre = {h.name: h for h in herramientas}
    mensajes = [{"role": "system", "content": sistema}, {"role": "user", "content": mensaje}]
    uso = Uso()
    for _ in range(max_pasos):
        try:
            respuesta = c.chat.completions.create(
                model=config().modelo, messages=mensajes, tools=[h.esquema() for h in herramientas],
                max_completion_tokens=max_tokens, reasoning_effort=esfuerzo,
            )
        except openai.OpenAIError as e:
            raise PasoFallido(f"La API del modelo falló: {type(e).__name__}: {str(e)[:200]}") from e
        uso.sumar(_uso(respuesta))
        eleccion = respuesta.choices[0]
        turno = eleccion.message
        if turno.refusal or eleccion.finish_reason == "length" or not turno.tool_calls:
            break
        mensajes.append({"role": "assistant", "content": turno.content,
                         "tool_calls": [{"id": t.id, "type": "function", "function": {"name": t.function.name, "arguments": t.function.arguments}}
                                        for t in turno.tool_calls]})
        for t in turno.tool_calls:
            herramienta = por_nombre.get(t.function.name)
            try:
                salida = herramienta.call(json.loads(t.function.arguments or "{}")) if herramienta else f"No existe la herramienta {t.function.name}."
            except Exception as e:                      # un argumento mal escrito no debe tumbar la prueba
                salida = f"La herramienta falló: {type(e).__name__}: {str(e)[:200]}"
            mensajes.append({"role": "tool", "tool_call_id": t.id, "content": salida})
        if terminado():
            break
    return uso


def imagen_a_bloque(datos: bytes, tipo: str = "image/jpeg") -> dict:
    """Un bloque de imagen para `pedir`."""
    return {"type": "image", "source": {"type": "base64", "media_type": tipo, "data": base64.standard_b64encode(datos).decode("ascii")}}
