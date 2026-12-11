"""La única puerta al modelo. Todos los agentes piden por aquí.

- Salida estructurada: el modelo responde con un tipo de `esquemas` ya validado.
- Sin temperatura, sin forzar herramientas y sin configurar el razonamiento: en los modelos
  actuales eso devuelve un error. La profundidad se gradúa con el esfuerzo.
- Se revisa `stop_reason` antes de leer la respuesta: un rechazo o un corte por largo es un paso
  fallido, no un resultado.
"""
import logging
import os
import warnings
from dataclasses import dataclass

from tizapp.config import config

log = logging.getLogger("tizapp.agentes")
# El SDK fijado recibe el tipo de salida por `output_format` y lo avisa como obsoleto en cada llamada.
warnings.filterwarnings("ignore", message="The 'output_format' parameter is deprecated")

# Si el modelo principal declina por política, la API reintenta en otro modelo dentro de la misma llamada.
BETA_RESPALDO = "server-side-fallback-2026-07-01"
_cliente = None
_con_respaldo = True


class PasoFallido(RuntimeError):
    """El modelo no entregó un resultado utilizable. El flujo decide si reintenta."""


class SinModelo(RuntimeError):
    """No hay clave de la API de Claude configurada."""


@dataclass
class Uso:
    entrada: int = 0
    salida: int = 0

    def sumar(self, otro: "Uso") -> None:
        self.entrada += otro.entrada
        self.salida += otro.salida


def disponible() -> bool:
    return _cliente is not None or bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def cliente():
    global _cliente
    if _cliente is None:
        if not disponible():
            raise SinModelo("Falta ANTHROPIC_API_KEY")
        import anthropic

        _cliente = anthropic.Anthropic(max_retries=1, timeout=300.0)
    return _cliente


def usar_cliente(nuevo) -> None:
    """Para las pruebas: reemplaza el cliente por uno que responde sin llamar a la API."""
    global _cliente, _con_respaldo
    _cliente = nuevo
    _con_respaldo = True


def _uso(respuesta) -> Uso:
    u = getattr(respuesta, "usage", None)
    return Uso(getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0)


def pedir(formato, sistema: str, contenido, esfuerzo: str = "medium", max_tokens: int = 16000):
    """Una llamada: (objeto del tipo `formato`, uso de tokens).

    contenido: texto, o una lista de bloques (por ejemplo una imagen y un texto).
    """
    global _con_respaldo
    import anthropic
    import pydantic

    c = cliente()
    pedido = dict(
        model=config().modelo,
        max_tokens=max_tokens,
        system=sistema,
        messages=[{"role": "user", "content": contenido}],
        output_format=formato,
        output_config={"effort": esfuerzo},
    )
    try:
        if _con_respaldo:
            try:
                respuesta = c.beta.messages.parse(betas=[BETA_RESPALDO], fallbacks="default", **pedido)
            except anthropic.BadRequestError as e:
                # Puede ser una cuenta sin el respaldo activo. Se prueba sin él; si así funciona,
                # las siguientes llamadas ya no lo piden. Si tampoco, el error era otro y sube.
                log.warning("La API rechazó la petición (%s); se reintenta sin respaldo ante rechazos", str(e)[:300])
                respuesta = c.messages.parse(**pedido)
                _con_respaldo = False
        else:
            respuesta = c.messages.parse(**pedido)
    except anthropic.APIError as e:
        raise PasoFallido(f"La API del modelo falló: {type(e).__name__}: {str(e)[:200]}") from e
    except pydantic.ValidationError as e:
        # El SDK valida al recibir: una respuesta cortada por larga, o que no cumple el tipo, llega aquí.
        raise PasoFallido(f"La respuesta no tiene la estructura pedida ({e.error_count()} errores)") from e

    if respuesta.stop_reason == "refusal":
        raise PasoFallido("El modelo declinó responder este pedido")
    if respuesta.stop_reason == "max_tokens":
        raise PasoFallido("La respuesta se cortó por larga")
    resultado = getattr(respuesta, "parsed_output", None)
    if resultado is None:
        raise PasoFallido("El modelo no devolvió la estructura esperada")
    return resultado, _uso(respuesta)
