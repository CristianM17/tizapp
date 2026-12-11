"""Los datos de una sesión en una sola estructura simple.

La usan el tablero, el Excel, el análisis y los agentes Analista y Refuerzo. Nada aquí depende
de un modelo: son las respuestas guardadas y las notas calculadas.
"""
from tizapp import contrato
from tizapp.db.modelos import Participante, Sesion
from tizapp.report.notas import Resultado, calcular, turnos
from tizapp.servicios import juegos


def _mejor_intento(participante: Participante, clave: dict, escala: dict, asignadas: list[str] | None):
    """El intento que cuenta: primero los terminados, luego la mejor nota."""
    mejor = None
    for intento in participante.intentos:
        respuestas = {r.pregunta_id: r.respuesta for r in intento.respuestas}
        resultado = calcular(clave, respuestas, escala, intento.completo, asignadas)
        orden = (intento.completo, resultado.nota, resultado.aciertos)
        if mejor is None or orden > mejor[0]:
            mejor = (orden, intento, resultado)
    return (mejor[1], mejor[2]) if mejor else (None, None)


def de_sesion(sesion: Sesion) -> dict:
    completo, _, clave = juegos.cargar(sesion.juego)
    meta = completo["meta"]
    preguntas = contrato.preguntas(completo)
    ids = [p["id"] for p in preguntas]
    equipos = sorted((p for p in sesion.participantes if p.tipo == "equipo"), key=lambda p: p.orden)
    reparto = turnos(ids, len(equipos)) if equipos else []

    participantes = []
    for p in sorted(sesion.participantes, key=lambda x: (x.orden, x.nombre.casefold())):
        asignadas = reparto[p.orden] if p.tipo == "equipo" and p.orden < len(reparto) else None
        intento, resultado = _mejor_intento(p, clave["preguntas"], meta["escala"], asignadas)
        if intento is None:
            continue
        resultado: Resultado
        participantes.append({
            "nombre": p.nombre,
            "tipo": p.tipo,
            "completo": intento.completo,
            "intentos": len(p.intentos),
            "preguntas": asignadas or ids,
            "aciertos": resultado.aciertos,
            "errores": resultado.errores,
            "sin_responder": resultado.sin_responder,
            "porcentaje": resultado.porcentaje,
            "nota": resultado.nota,
            "estado": resultado.estado,
            "tiempo_ms": sum(r.tiempo_ms for r in intento.respuestas),
            "respuestas": {
                r.pregunta_id: {"opcion": r.respuesta, "correcta": r.correcta, "tiempo_ms": r.tiempo_ms, "pistas": r.pistas}
                for r in intento.respuestas
            },
        })

    return {
        "juego": {
            "titulo": meta["titulo"], "tema": meta["tema"], "subtemas": meta["subtemas"], "edad": meta["edad"],
            "categoria": meta["categoria"], "modo": meta["modo"], "escala": meta["escala"],
        },
        "sesion": {
            "codigo": sesion.codigo, "estado": sesion.estado, "abierta_en": sesion.abierta_en,
            "cierra_en": sesion.cierra_en, "cerrada_en": sesion.cerrada_en, "esperados": sesion.esperados,
        },
        "preguntas": [
            {"id": p["id"], "nivel": p["nivel"], "subtema": p["subtema"], "enunciado": p["enunciado"],
             "opciones": p["opciones"], "correcta": p["correcta"], "peso": p["peso"],
             "retroalimentacion_error": p["retroalimentacion_error"]}
            for p in preguntas
        ],
        "participantes": participantes,
    }
