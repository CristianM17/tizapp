"""Análisis determinista de una sesión.

Son conteos, no opiniones: qué subtema falla más, qué pregunta y con qué opción equivocada, y qué
alumnos comparten el mismo error. El agente Analista parte de aquí para redactar; si no corre, el
Excel sale igual con estas recomendaciones básicas.
"""
from collections import Counter, defaultdict

UMBRAL = 60  # por debajo de este porcentaje de acierto, el subtema se marca como dificultad


def por_subtema(datos: dict) -> list[dict]:
    subtema = {p["id"]: p["subtema"] for p in datos["preguntas"]}
    total, aciertos = Counter(), Counter()
    for a in datos["participantes"]:
        for pid, r in a["respuestas"].items():
            total[subtema[pid]] += 1
            aciertos[subtema[pid]] += r["correcta"]
    return [
        {"subtema": s, "respuestas": total[s], "aciertos": aciertos[s],
         "porcentaje": round(100 * aciertos[s] / total[s], 1) if total[s] else None}
        for s in datos["juego"]["subtemas"]
    ]


def por_pregunta(datos: dict) -> list[dict]:
    """Una fila por pregunta, de la más fallada a la menos."""
    filas = []
    for p in datos["preguntas"]:
        elegidas = Counter()
        respuestas = fallos = 0
        for a in datos["participantes"]:
            r = a["respuestas"].get(p["id"])
            if r is None:
                continue
            respuestas += 1
            if not r["correcta"]:
                fallos += 1
                elegidas[r["opcion"]] += 1
        comun = elegidas.most_common(1)
        filas.append({
            "id": p["id"], "subtema": p["subtema"], "enunciado": p["enunciado"],
            "respuestas": respuestas, "fallos": fallos,
            "porcentaje_fallo": round(100 * fallos / respuestas, 1) if respuestas else None,
            "correcta": p["opciones"][p["correcta"]],
            "error_mas_comun": p["opciones"][comun[0][0]] if comun else "",
            "veces_error_mas_comun": comun[0][1] if comun else 0,
        })
    return sorted(filas, key=lambda f: (-(f["porcentaje_fallo"] or 0), f["id"]))


def _subtemas_del_alumno(datos: dict, alumno: dict) -> dict[str, tuple[int, int]]:
    """{subtema: (aciertos, respondidas)} de un alumno."""
    subtema = {p["id"]: p["subtema"] for p in datos["preguntas"]}
    cuenta = defaultdict(lambda: [0, 0])
    for pid, r in alumno["respuestas"].items():
        cuenta[subtema[pid]][0] += r["correcta"]
        cuenta[subtema[pid]][1] += 1
    return {s: (a, n) for s, (a, n) in cuenta.items()}


def dificultades(datos: dict, alumno: dict) -> list[str]:
    return [
        s for s in datos["juego"]["subtemas"]
        if (c := _subtemas_del_alumno(datos, alumno).get(s)) and 100 * c[0] / c[1] < UMBRAL
    ]


def grupos_de_refuerzo(datos: dict) -> list[dict]:
    """Alumnos que comparten dificultad en un subtema. Es la entrada del agente de Refuerzo."""
    preguntas = {p["id"]: p for p in datos["preguntas"]}
    grupos = []
    for subtema in datos["juego"]["subtemas"]:
        alumnos = [a for a in datos["participantes"] if subtema in dificultades(datos, a)]
        if not alumnos:
            continue
        errores = Counter()
        for a in alumnos:
            for pid, r in a["respuestas"].items():
                if preguntas[pid]["subtema"] == subtema and not r["correcta"]:
                    errores[(pid, r["opcion"])] += 1
        grupos.append({
            "subtema": subtema,
            "alumnos": [a["nombre"] for a in alumnos],
            "errores": [
                {"pregunta": pid, "enunciado": preguntas[pid]["enunciado"],
                 "eligieron": preguntas[pid]["opciones"][opcion],
                 "correcta": preguntas[pid]["opciones"][preguntas[pid]["correcta"]], "veces": veces}
                for (pid, opcion), veces in errores.most_common(5)
            ],
        })
    return sorted(grupos, key=lambda g: -len(g["alumnos"]))


def recomendaciones(datos: dict) -> list[dict]:
    """Una fila por alumno o equipo, con evidencia de sus propias respuestas."""
    preguntas = {p["id"]: p for p in datos["preguntas"]}
    filas = []
    for a in datos["participantes"]:
        cuesta = dificultades(datos, a)
        if not a["completo"]:
            filas.append({"nombre": a["nombre"], "le_cuesta": "No terminó", "evidencia": f"Respondió {len(a['respuestas'])} de {len(a['preguntas'])}",
                          "que_hacer": "Darle otra oportunidad para terminar antes de sacar conclusiones.", "refuerzo": ""})
            continue
        if not cuesta:
            filas.append({"nombre": a["nombre"], "le_cuesta": "Nada por ahora", "evidencia": f"{a['aciertos']} aciertos de {len(a['preguntas'])}",
                          "que_hacer": "Puede avanzar o ayudar a un compañero.", "refuerzo": ""})
            continue
        fallas = [(pid, r) for pid, r in a["respuestas"].items() if not r["correcta"] and preguntas[pid]["subtema"] in cuesta]
        pid, r = fallas[0]
        p = preguntas[pid]
        filas.append({
            "nombre": a["nombre"],
            "le_cuesta": ", ".join(cuesta),
            "evidencia": f"En «{p['enunciado']}» eligió «{p['opciones'][r['opcion']]}»; era «{p['opciones'][p['correcta']]}».",
            "que_hacer": p["retroalimentacion_error"],
            "refuerzo": f"Juego de refuerzo de {cuesta[0]}",
        })
    return filas


def resumen(datos: dict) -> dict:
    """Los números del mensaje corto que acompaña al Excel."""
    terminaron = [a for a in datos["participantes"] if a["completo"]]
    notas = [a["nota"] for a in terminaron]
    subtemas = [s for s in por_subtema(datos) if s["porcentaje"] is not None]
    debil = min(subtemas, key=lambda s: s["porcentaje"]) if subtemas else None
    return {
        "participantes": len(datos["participantes"]),
        "terminaron": len(terminaron),
        "promedio": round(sum(notas) / len(notas), 1) if notas else None,
        "aprobaron": sum(1 for a in terminaron if a["estado"] == "aprobado"),
        "subtema_mas_debil": debil["subtema"] if debil and debil["porcentaje"] < 100 else None,
        "en_riesgo": [a["nombre"] for a in terminaron if a["estado"] in ("en_riesgo", "no_aprobado")],
    }


def texto_resumen(datos: dict) -> str:
    r = resumen(datos)
    lineas = [f"{datos['juego']['titulo']}: terminaron {r['terminaron']} de {r['participantes']}."]
    if r["promedio"] is not None:
        lineas.append(f"Promedio {str(r['promedio']).replace('.', ',')}. Aprobaron {r['aprobaron']} de {r['terminaron']}.")
    if r["subtema_mas_debil"]:
        lineas.append(f"Lo que más costó: {r['subtema_mas_debil']}.")
    if r["en_riesgo"]:
        lineas.append("Para acompañar: " + ", ".join(r["en_riesgo"]) + ".")
    return "\n".join(lineas)
