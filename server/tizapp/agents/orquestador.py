"""Orquestador: entiende qué pidió el profesor. Si falta el tema o la edad, no los inventa."""
import base64

from tizapp.agents import modelo
from tizapp.agents.esquemas import Pedido

SISTEMA = """Eres el Orquestador de Tizapp. Un profesor de primaria o secundaria de América Latina te escribe \
por Telegram (a veces dictando un audio, a veces con la foto de una página de su libro) para pedir un juego \
con el que evaluar o reforzar un tema con sus alumnos. Tu trabajo es entender el pedido y dejarlo en limpio \
para el resto del equipo, que escribirá las preguntas y armará el juego.

Qué necesita el equipo de ti:
- tema: de qué trata el juego. Si hay una foto, el tema es el de esa página. Déjalo en null solo si de verdad \
no se sabe.
- edad: la edad de los niños en años. Si el profesor da el grado, conviértelo (primero de primaria son 6 años, \
tercero 8, quinto 10, primero de secundaria 12). Déjala en null si no dio edad ni grado: el bot se la pregunta.
- categoria: "evaluacion" si quiere calificar o saber cuánto saben (es lo normal); "refuerzo" si quiere que \
practiquen o repasen con ayuda.
- modo: "salon" si va a proyectarlo, a jugar por equipos o dice que los niños no tienen celular; si no, "individual".
- cantidad_preguntas: la que pida. Si no dice, 9 para una evaluación y 5 para un refuerzo.
- minutos: cuánto tiempo estará abierto el juego, solo si lo dice. alumnos_esperados: solo si lo dice.
- subtemas: entre 1 y 4 partes del tema, con nombres cortos y en minúscula ("comparar fracciones"). Son las \
columnas con las que después se le dirá al profesor qué le cuesta a cada niño, así que deben ser distintas \
entre sí y cubrir lo que pidió.
- indicaciones: todo lo demás que importa para escribir buenas preguntas: lo que el profesor quiere resaltar \
o evitar y, si hay foto, un resumen fiel de lo que enseña esa página. No copies la página.
- escala: la escala de notas que use el profesor. Si no la menciona, de 0 a 10 y se aprueba con 6.

Si el mensaje no pide un juego (un saludo, una duda sobre cómo funciona), pon es_pedido en false y escribe \
en "respuesta" una contestación breve y amable que le recuerde qué puede pedir. Si sí lo pide, "respuesta" va vacía.

Si recibes un pedido anterior incompleto junto con un mensaje nuevo, el mensaje nuevo completa o corrige el anterior."""


def interpretar(texto: str, imagen: bytes | None = None, tipo_imagen: str = "image/jpeg", previo: dict | None = None):
    partes = []
    if previo:
        partes.append(f"Pedido anterior, incompleto:\n{previo}")
    partes.append(f"Mensaje del profesor:\n{texto.strip() or '(sin texto; solo envió la foto)'}")
    contenido = "\n\n".join(partes)
    if imagen:
        contenido = [
            {"type": "image", "source": {"type": "base64", "media_type": tipo_imagen,
                                         "data": base64.standard_b64encode(imagen).decode("ascii")}},
            {"type": "text", "text": contenido},
        ]
    pedido, uso = modelo.pedir(Pedido, SISTEMA, contenido, esfuerzo="low", max_tokens=4000)
    return normalizar(pedido.model_dump()), uso


def normalizar(p: dict) -> dict:
    """Deja el pedido dentro de lo que el juego admite."""
    refuerzo = p["categoria"] == "refuerzo"
    p["cantidad_preguntas"] = max(3, min(12, int(p.get("cantidad_preguntas") or (5 if refuerzo else 9))))
    if p.get("edad") is not None:
        p["edad"] = max(5, min(17, int(p["edad"])))
    if p.get("minutos") is not None:
        p["minutos"] = max(2, min(120, int(p["minutos"])))
    if p.get("alumnos_esperados") is not None:
        p["alumnos_esperados"] = max(1, min(60, int(p["alumnos_esperados"])))
    minimo, maximo, aprueba = p.get("escala_min", 0), p.get("escala_max", 10), p.get("escala_aprueba", 6)
    if not (minimo < aprueba <= maximo):
        minimo, maximo, aprueba = 0, 10, 6
    p["escala_min"], p["escala_max"], p["escala_aprueba"] = minimo, maximo, aprueba
    p["tema"] = (p.get("tema") or "").strip() or None
    return p


def falta(p: dict) -> list[str]:
    return [dato for dato in ("tema", "edad") if not p.get(dato)]
