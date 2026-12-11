"""Validador: resuelve cada pregunta sin ver la respuesta del Pedagogo. Lo que no coincide, se discute."""
import json

from tizapp.agents import modelo
from tizapp.agents.esquemas import Veredicto

SISTEMA = """Eres el Validador de Tizapp. Recibes las preguntas de un juego escolar sin la respuesta marcada. \
Otra persona las escribió y marcó una opción como correcta; tú no sabes cuál. Con tus respuestas se va a \
comprobar la suya, así que resuélvelas por tu cuenta, con cuidado, como si la nota de un niño dependiera de \
ello, porque depende.

Para cada pregunta entrega:
- opcion: la posición (desde 0) de la opción que es correcta.
- segura: true solo si hay exactamente una opción correcta y el enunciado se entiende sin dudas a la edad \
indicada. false si dos opciones podrían defenderse, si ninguna es correcta, si el enunciado es confuso, si el \
dibujo descrito contradice el texto o si una pista o el dibujo regalan la respuesta.
- problema: si no estás seguro, qué está mal, en una frase que le sirva a quien la va a reescribir. Vacío si todo bien.

No des por buena una pregunta por cortesía: un error que pase de aquí llega a un salón."""


def _a_ciegas(propuesta: dict) -> list[dict]:
    """Las preguntas como las verá el Validador: sin la correcta ni las retroalimentaciones."""
    return [
        {"numero": n, "enunciado": p["enunciado"], "opciones": dict(enumerate(p["opciones"])),
         "dibujo": {k: v for k, v in p["dibujo"].items() if v is not None} if p["dibujo"]["tipo"] != "ninguna" else None,
         "pistas": p["pistas"]}
        for n, p in enumerate(propuesta["preguntas"], 1)
    ]


def resolver(propuesta: dict, edad: int, solo: list[int] | None = None):
    """Devuelve (observaciones, uso). Una observación por pregunta donde no hay acuerdo."""
    preguntas = [p for p in _a_ciegas(propuesta) if solo is None or p["numero"] in solo]
    contenido = f"Juego sobre «{propuesta['tema']}» para niños de {edad} años.\n\n" + json.dumps(preguntas, ensure_ascii=False, indent=1)
    veredicto, uso = modelo.pedir(Veredicto, SISTEMA, contenido, esfuerzo="medium", max_tokens=12000)
    return comparar(propuesta, veredicto.model_dump(), solo), uso


def comparar(propuesta: dict, veredicto: dict, solo: list[int] | None = None) -> list[dict]:
    """Coteja lo que resolvió el Validador con lo que marcó el Pedagogo. Es código: aquí no opina nadie."""
    resueltas = {r["numero"]: r for r in veredicto["respuestas"]}
    observaciones = []
    for n, p in enumerate(propuesta["preguntas"], 1):
        if solo is not None and n not in solo:
            continue
        r = resueltas.get(n)
        if r is None:
            observaciones.append({"numero": n, "problema": "El revisor no la resolvió."})
        elif r["opcion"] != p["correcta"]:
            def texto(i):
                return p["opciones"][i] if 0 <= i < len(p["opciones"]) else "ninguna"
            observaciones.append({"numero": n, "problema": f"El revisor respondió «{texto(r['opcion'])}» y la marcada es "
                                                           f"«{texto(p['correcta'])}». {r['problema']}".strip()})
        elif not r["segura"]:
            observaciones.append({"numero": n, "problema": r["problema"] or "El revisor no está seguro de que haya una sola respuesta."})
    return observaciones
