"""Tablero en vivo: cómo va la sesión, para el chat del profesor y para el panel de Deska."""
from tizapp.report import analisis


def estado(datos: dict) -> dict:
    alumnos = datos["participantes"]
    sesion = datos["sesion"]
    return {
        "titulo": datos["juego"]["titulo"],
        "categoria": datos["juego"]["categoria"],
        "modo": datos["juego"]["modo"],
        "codigo": sesion["codigo"],
        "estado": sesion["estado"],
        "cierra_en": sesion["cierra_en"].isoformat(timespec="seconds") + "Z" if sesion["cierra_en"] else None,
        "esperados": sesion["esperados"],
        "entraron": len(alumnos),
        "terminaron": sum(1 for a in alumnos if a["completo"]),
        "participantes": [
            {"nombre": a["nombre"], "respondidas": len(a["respuestas"]), "total": len(a["preguntas"]),
             "aciertos": a["aciertos"], "completo": a["completo"]}
            for a in alumnos
        ],
        "subtemas": [
            {"subtema": s["subtema"], "respuestas": s["respuestas"], "errores": s["respuestas"] - s["aciertos"]}
            for s in analisis.por_subtema(datos)
        ],
    }


def titulo_corto(tablero: dict) -> str:
    """Una línea, para el título del panel de Deska (máximo 60 caracteres)."""
    de = tablero["esperados"] or tablero["entraron"]
    return f"{tablero['titulo'][:34]} · {tablero['terminaron']} de {de} terminaron"[:60]


def texto(tablero: dict) -> str:
    """El mensaje que el bot va editando en el chat del profesor."""
    de = tablero["esperados"] or tablero["entraron"]
    lineas = [tablero["titulo"], f"{tablero['terminaron']} de {de} terminaron"]
    for p in tablero["participantes"]:
        avance = "terminó" if p["completo"] else f"va en la {p['respondidas']} de {p['total']}"
        lineas.append(f"· {p['nombre']}: {avance}")
    debiles = sorted((s for s in tablero["subtemas"] if s["errores"]), key=lambda s: -s["errores"])
    if debiles:
        lineas.append(f"Donde más se equivocan: {debiles[0]['subtema']}")
    return "\n".join(lineas)
