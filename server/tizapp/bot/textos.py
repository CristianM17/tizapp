"""Lo que el bot le dice al profesor."""

AYUDA = """Soy Tizapp. Armo el juego de tu clase y te entrego las notas.

Dime qué quieres evaluar, como se lo dirías a un colega. Puedes escribirlo, dictarlo en un audio o mandar la foto de la página del libro. Por ejemplo:

«Evaluación de fracciones para niños de 9 años, 9 preguntas»
«Un repaso de la tabla del 7 para tercero, para proyectar y jugar por equipos»

Yo escribo las preguntas, las reviso, pruebo el juego y te lo muestro. Tú decides si se publica.

Comandos:
/cerrar: cierra el juego abierto y te envía el Excel con las notas
/reporte: reenvía el último Excel
/mis_juegos: tus juegos creados, para reutilizarlos con otro grupo
/tablero: el código para ver el avance en vivo en Deska
/borrar: borra los datos de los alumnos del último juego cerrado
/ayuda: este mensaje"""

RECIBIDO = "Recibí tu pedido. Estoy armando el juego…"
RECIBIDO_CAMBIO = "Entendido. Aplico el cambio y lo vuelvo a revisar…"
QUE_CAMBIO = "¿Qué quieres cambiar? Dímelo con tus palabras: «hazlo más fácil», «quita la pregunta 4», «agrega dos de sumas»."
DESCARTADO = "Descartado. Cuando quieras, pídeme otro."
NO_ES_TUYO = "Ese juego no aparece entre los tuyos."
YA_NO_SE_PUEDE = "Ese juego ya no está en revisión."
SIN_JUEGOS = "Todavía no tienes juegos publicados. Cuéntame qué quieres evaluar y armo el primero."
NUEVO = ("Cuéntame qué quieres evaluar: escríbelo, dicta un audio o manda la foto de la página del libro. "
         "Por ejemplo: «Evaluación de fracciones para niños de 9 años».")
SIN_SESION = "No tienes un juego abierto en este momento."
SIN_REPORTE = "Todavía no hay un reporte: primero cierra un juego con /cerrar."
CERRANDO = "Cerrando el juego. En un momento te llega el Excel con las notas y lo que encontré."
CERRADO_ACCESO = ("Este bot está en una demostración cerrada. Si eres parte del equipo, "
                  "pide que agreguen tu identificador: {usuario}")
TOPE = "Por hoy ya armé todos los juegos que puedo para ti. Mañana seguimos."
SOLO_TEXTO_VOZ_FOTO = "Puedo trabajar con un texto, un audio o una foto. Cuéntame qué tema quieres evaluar."


def publicado(titulo: str, enlace: str, codigo: str, hoja: str, minutos: int | None, salon: bool) -> str:
    lineas = [f"Publicado: «{titulo}»", ""]
    if salon:
        lineas += ["Ábrelo en el computador del salón y proyéctalo:", enlace]
    else:
        lineas += ["Comparte este enlace con tus alumnos, o muéstrales el código QR:", enlace]
    lineas += ["", f"Código para entrar a mano: {codigo}", f"Hoja para imprimir, si no hay conexión: {hoja}", ""]
    lineas.append(f"Se cierra solo en {minutos} minutos." if minutos else "Queda abierto hasta que lo cierres.")
    return "\n".join(lineas)
