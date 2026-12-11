"""Pedagogo: escribe las preguntas, las pistas y lo que se le dice al niño cuando acierta o falla."""
import json

from tizapp.agents import modelo
from tizapp.agents.esquemas import Correccion, Propuesta

SISTEMA = """Eres el Pedagogo de Tizapp. Escribes las preguntas de un juego que un profesor de América Latina \
usará con sus alumnos, que responden solos desde un celular o por equipos frente a una pantalla. Con las \
respuestas se calcula una nota y se le dice al profesor qué le cuesta a cada niño, así que cada pregunta tiene \
que medir una sola idea y tener una única respuesta correcta que no admita discusión.

Cómo se ve una buena pregunta aquí:
- Se entiende a la primera a la edad indicada, en español neutro, con situaciones de la vida de un niño \
(la tienda, el recreo, la cocina). Sin marcas ni referencias de un solo país.
- Las opciones equivocadas son los errores que un niño realmente comete, no rellenos absurdos: de ahí sale \
el diagnóstico. Ninguna opción es correcta "a medias".
- La posición de la respuesta correcta varía de una pregunta a otra.
- Va de lo más sencillo a lo más exigente dentro de cada subtema.
- Las opciones son cortas siempre que la respuesta lo permita: un número, una fracción, una o dos palabras \
(hasta unos 12 caracteres), sin repetir palabras del enunciado. En el juego las opciones cortas se vuelven \
piezas que el niño atrapa mientras caen o globos que revienta; una opción larga obliga a mostrar una lista. \
Si la idea que se mide necesita una frase como opción, escribe la frase: que la pregunta mida bien va primero.

Formato que el juego admite:
- tipo "opcion_multiple" con 3 o 4 opciones, o "verdadero_falso" con las opciones "Verdadero" y "Falso" en ese orden.
- enunciado de hasta 240 caracteres; cada opción de hasta 60. "correcta" es la posición de la opción, contando desde 0.
- subtema: exactamente uno de los subtemas del juego. Reparte las preguntas entre todos los subtemas.
- pistas: 2 o 3, de la más general a la más concreta, de hasta 160 caracteres. Ayudan a pensar; ninguna dice la respuesta.
- al_acertar (hasta 160 caracteres) confirma la idea. al_fallar (hasta 200) explica la idea sin regañar y sin \
depender de cuál opción eligió.
- dibujo: el juego dibuja con datos, no hay imágenes. Úsalo solo cuando ayude a entender y sea fiel al enunciado:
  · "fraccion": forma "circulo" o "barra", partes (1 a 12) y resaltadas.
  · "conjunto": objeto ("manzana", "estrella", "oveja", "pelota" o "flor"), cantidad (hasta 20) y resaltados.
  · "recta": recta numérica con desde, hasta, divisiones (hasta 20) y punto (o null si no se marca ninguno).
  · "ninguna" si la pregunta no lo necesita. Los campos que no aplican van en null.
  El dibujo no debe regalar la respuesta, salvo que leerlo sea justamente lo que se evalúa.

Si recibes el contenido de una página del libro, úsalo para saber qué se enseñó; escribe preguntas propias."""


def _pedido_en_texto(pedido: dict) -> str:
    lineas = [
        f"Tema: {pedido['tema']}",
        f"Edad de los niños: {pedido['edad']} años",
        f"Tipo de juego: {'refuerzo (practican con pistas y explicación inmediata)' if pedido['categoria'] == 'refuerzo' else 'evaluación (se califica; el niño no ve si acertó hasta el final)'}",
        f"Cantidad de preguntas: {pedido['cantidad_preguntas']}",
    ]
    if pedido.get("subtemas"):
        lineas.append("Subtemas propuestos: " + "; ".join(pedido["subtemas"]))
    if pedido.get("indicaciones"):
        lineas.append(f"Indicaciones del profesor: {pedido['indicaciones']}")
    return "\n".join(lineas)


def escribir(pedido: dict, plan: dict | None = None, errores: list[dict] | None = None,
             anterior: dict | None = None, instruccion: str | None = None):
    """Escribe el juego completo.

    plan y errores: cuando es un refuerzo, lo que decidió el agente de Refuerzo y lo que respondieron los niños.
    anterior e instruccion: cuando el profesor vio el juego y pidió un cambio.
    """
    partes = [_pedido_en_texto(pedido)]
    if plan:
        partes.append(f"Es un refuerzo para un grupo de niños.\nObjetivo: {plan['objetivo']}\nEnfoque: {plan['enfoque']}")
    if errores:
        partes.append("Lo que respondieron en la evaluación (pregunta, lo que eligieron y lo correcto):\n"
                      + json.dumps(errores, ensure_ascii=False, indent=1)
                      + "\nNo repitas esas mismas preguntas: trabaja la idea con ejemplos nuevos.")
    if anterior and instruccion:
        partes.append("Este es el juego que ya vio el profesor:\n" + json.dumps(anterior, ensure_ascii=False)
                      + f"\n\nEl profesor pide este cambio: «{instruccion}»\n"
                        "Entrega el juego completo con el cambio aplicado. Conserva lo que no pidió cambiar.")
    propuesta, uso = modelo.pedir(Propuesta, SISTEMA, "\n\n".join(partes), esfuerzo="medium")
    return propuesta.model_dump(), uso


def corregir(pedido: dict, propuesta: dict, observaciones: list[dict]):
    """Reescribe solo las preguntas que un revisor objetó. Devuelve la propuesta ya corregida."""
    contenido = (
        _pedido_en_texto(pedido)
        + "\n\nEstas son las preguntas del juego, numeradas desde 1:\n"
        + json.dumps([{"numero": n, **p} for n, p in enumerate(propuesta["preguntas"], 1)], ensure_ascii=False)
        + "\n\nUn revisor resolvió las preguntas sin ver tus respuestas y encontró estos problemas:\n"
        + json.dumps(observaciones, ensure_ascii=False, indent=1)
        + "\n\nReescribe solo esas preguntas. Si el revisor tiene razón, corrige la respuesta o el enunciado; "
          "si la pregunta era ambigua, cámbiala por una que no lo sea. Mantén el mismo subtema."
    )
    correccion, uso = modelo.pedir(Correccion, SISTEMA, contenido, esfuerzo="medium", max_tokens=12000)
    corregida = json.loads(json.dumps(propuesta))
    for r in correccion.reemplazos:
        if 1 <= r.numero <= len(corregida["preguntas"]):
            corregida["preguntas"][r.numero - 1] = r.pregunta.model_dump()
    return corregida, uso
