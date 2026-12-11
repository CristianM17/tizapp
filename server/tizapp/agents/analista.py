"""Analista: lee las respuestas de la clase y le dice al profesor qué pasó y qué hacer.

Las notas ya vienen calculadas por código. Al modelo no se le envían los nombres de los niños:
van como "Alumno 1", "Alumno 2" y aquí se vuelven a poner.
"""
import json

from tizapp.agents import modelo
from tizapp.agents.esquemas import Analisis
from tizapp.report import analisis as calculo

SISTEMA = """Eres el Analista de Tizapp. Un profesor acaba de cerrar un juego de evaluación con su clase. \
Las notas ya están calculadas; no las recalcules ni las contradigas. Tu trabajo es leer las respuestas y \
decirle al profesor, en lenguaje de colega, qué entendió el grupo, qué no y qué hacer mañana.

- resumen: tres o cuatro frases para leer en el chat. Qué salió bien, qué idea costó más y qué error concreto \
se repite. Sin cifras que no estén en los datos.
- recomendaciones: una por alumno, incluidos los que no terminaron y los que no fallaron nada. "le_cuesta" es \
la idea, no el número de la pregunta. "evidencia" cita una respuesta suya ("En «¿Cuál fracción es mayor?» \
eligió 1/4"). "que_hacer" es una acción concreta y corta para la próxima clase. A quien le fue bien, \
propónle un reto o que ayude a un compañero. A quien no terminó, no le atribuyas dificultades que los datos no muestran.
- grupos: alumnos que comparten el mismo error de fondo en un subtema y que se beneficiarían del mismo refuerzo. \
"nombre" describe el error que comparten, no a los niños ("Comparan mirando solo el número de abajo"). \
Solo forma un grupo cuando las respuestas lo sostienen; si nadie necesita refuerzo, la lista va vacía.

Hablas de respuestas en un juego, no de capacidades de un niño: nada de etiquetas ni diagnósticos."""


def _material(datos: dict) -> tuple[dict, dict[str, str]]:
    """Los datos de la sesión como los verá el modelo, y el mapa alias -> nombre real."""
    preguntas = {p["id"]: p for p in datos["preguntas"]}
    alias = {f"Alumno {i}": a["nombre"] for i, a in enumerate(datos["participantes"], 1)}
    alumnos = []
    for nombre_alias, a in zip(alias, datos["participantes"]):
        alumnos.append({
            "alumno": nombre_alias, "termino": a["completo"], "nota": a["nota"], "estado": a["estado"],
            "aciertos": a["aciertos"], "preguntas": len(a["preguntas"]),
            "fallos": [
                {"pregunta": pid, "eligio": preguntas[pid]["opciones"][r["opcion"]],
                 "correcta": preguntas[pid]["opciones"][preguntas[pid]["correcta"]], "pistas_usadas": r["pistas"]}
                for pid, r in a["respuestas"].items() if not r["correcta"]
            ],
        })
    material = {
        "juego": datos["juego"],
        "preguntas": [{"id": p["id"], "subtema": p["subtema"], "enunciado": p["enunciado"], "opciones": p["opciones"]} for p in datos["preguntas"]],
        "acierto_por_subtema": calculo.por_subtema(datos),
        "alumnos": alumnos,
    }
    return material, alias


def analizar(datos: dict):
    """(analisis para el Excel y el chat, grupos de refuerzo, uso).

    Si el modelo deja a alguien sin recomendación, se completa con la del cálculo directo.
    """
    material, alias = _material(datos)
    resultado, uso = modelo.pedir(Analisis, SISTEMA, json.dumps(material, ensure_ascii=False, default=str),
                                  esfuerzo="medium", max_tokens=16000)
    por_calculo = {r["nombre"]: r for r in calculo.recomendaciones(datos)}
    del_modelo = {alias[r.alumno]: r for r in resultado.recomendaciones if r.alumno in alias}
    recomendaciones = []
    for nombre, base in por_calculo.items():
        r = del_modelo.get(nombre)
        recomendaciones.append({
            "nombre": nombre,
            "le_cuesta": r.le_cuesta if r else base["le_cuesta"],
            "evidencia": r.evidencia if r else base["evidencia"],
            "que_hacer": r.que_hacer if r else base["que_hacer"],
            "refuerzo": base["refuerzo"],
        })
    subtemas = set(datos["juego"]["subtemas"])
    grupos = []
    for g in resultado.grupos:
        alumnos = [alias[a] for a in g.alumnos if a in alias]
        if g.subtema in subtemas and alumnos:
            grupos.append({"subtema": g.subtema, "nombre": g.nombre.strip()[:80], "alumnos": alumnos})
    return {"resumen": resultado.resumen.strip(), "recomendaciones": recomendaciones}, grupos, uso


def sin_modelo(datos: dict):
    """El mismo resultado con cálculo directo, para cuando el modelo no está o falla."""
    grupos = [{"subtema": g["subtema"], "nombre": f"Les cuesta {g['subtema']}"[:80], "alumnos": g["alumnos"]}
              for g in calculo.grupos_de_refuerzo(datos)]
    return {"resumen": "", "recomendaciones": calculo.recomendaciones(datos)}, grupos
