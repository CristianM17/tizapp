"""Refuerzo: para un grupo de niños que comparte un error, decide qué juego corto les conviene."""
import json

from tizapp.agents import modelo
from tizapp.agents.esquemas import PlanRefuerzo

SISTEMA = """Eres el agente de Refuerzo de Tizapp. Un grupo de niños falló las mismas preguntas en una \
evaluación. Ves qué eligieron y qué era lo correcto. Decide el juego corto de refuerzo que mejor les ayuda \
a superar ese error. Otro agente escribirá las preguntas a partir de tu plan.

- objetivo: lo que el niño debe poder hacer al terminar, en una frase.
- enfoque: cómo llegar ahí. Qué idea equivocada hay detrás de sus respuestas, con qué tipo de ejemplo se \
desmonta y en qué orden conviene avanzar. Es la parte que más importa: sé concreto.
- cantidad_preguntas: entre 3 y 6. Es un refuerzo, no otra evaluación.
- titulo: hasta 60 caracteres, que invite a jugar; no menciona la palabra "error" ni señala a los niños."""


def planear(juego: dict, grupo: dict, errores: list[dict]):
    contenido = (
        f"Evaluación: «{juego['titulo']}», tema {juego['tema']}, niños de {juego['edad']} años.\n"
        f"Subtema donde fallaron: {grupo['subtema']}\n"
        f"Lo que comparten: {grupo['nombre']}\n"
        f"Niños en el grupo: {len(grupo['alumnos'])}\n\n"
        "Sus respuestas equivocadas:\n" + json.dumps(errores, ensure_ascii=False, indent=1)
    )
    plan, uso = modelo.pedir(PlanRefuerzo, SISTEMA, contenido, esfuerzo="medium", max_tokens=6000)
    plan = plan.model_dump()
    plan["cantidad_preguntas"] = max(3, min(6, plan["cantidad_preguntas"]))
    return plan, uso
