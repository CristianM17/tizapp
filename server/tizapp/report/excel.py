"""Reporte en Excel: cinco hojas, sin celdas combinadas, con fórmulas que el profesor puede recalcular."""
import io
import re
import unicodedata

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from tizapp.report import analisis as analisis_mod

VERDE = PatternFill("solid", start_color="1F5F4A")
ROJO_SUAVE = PatternFill("solid", start_color="F8D7DA")
AMBAR_SUAVE = PatternFill("solid", start_color="FDEBD0")
BLANCO_NEGRITA = Font(bold=True, color="FFFFFF")
ESTADOS = {"aprobado": "Aprobado", "en_riesgo": "En riesgo", "no_aprobado": "No aprobado", "sin_terminar": "Sin terminar"}
CATEGORIAS = {"evaluacion": "Evaluación", "refuerzo": "Refuerzo", "aprendizaje": "Aprendizaje", "quiz": "Quiz"}


def nombre_archivo(datos: dict) -> str:
    tema = unicodedata.normalize("NFKD", datos["juego"]["tema"]).encode("ascii", "ignore").decode()
    tema = re.sub(r"[^A-Za-z0-9]+", "_", tema).strip("_") or "clase"
    fecha = (datos["sesion"]["cerrada_en"] or datos["sesion"]["abierta_en"]).strftime("%Y-%m-%d")
    return f"Reporte_{tema}_{fecha}.xlsx"


def _hoja(libro: Workbook, titulo: str, encabezados: list[str], filas: list[list], anchos: list[int]):
    hoja = libro.create_sheet(titulo)
    hoja.append(encabezados)
    for fila in filas:
        hoja.append(fila)
    for celda in hoja[1]:
        celda.fill, celda.font = VERDE, BLANCO_NEGRITA
        celda.alignment = Alignment(vertical="center", wrap_text=True)
    for i, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(i)].width = ancho
    hoja.freeze_panes = "A2"
    if filas:
        hoja.auto_filter.ref = f"A1:{get_column_letter(len(encabezados))}{len(filas) + 1}"
    for fila in hoja.iter_rows(min_row=2):
        for celda in fila:
            celda.alignment = Alignment(vertical="top", wrap_text=True)
    return hoja


def _segundos(ms: int) -> int:
    return round(ms / 1000)


def construir(datos: dict, analisis: dict | None = None) -> bytes:
    """datos: lo que devuelve report.datos.de_sesion.

    analisis (opcional, lo entrega el agente Analista):
        {"recomendaciones": [{"nombre", "le_cuesta", "evidencia", "que_hacer", "refuerzo"}], "resumen": "texto"}
    """
    juego, sesion, alumnos = datos["juego"], datos["sesion"], datos["participantes"]
    escala = juego["escala"]
    quien = "Equipo" if juego["modo"] == "salon" else "Alumno"
    libro = Workbook()
    libro.remove(libro.active)
    n = len(alumnos)
    rango_nota = f"Notas!$F$2:$F${n + 1}"
    rango_estado = f"Notas!$G$2:$G${n + 1}"
    rango_tiempo = f"Notas!$H$2:$H${n + 1}"

    # --- Resumen ---
    fecha = sesion["cerrada_en"] or sesion["abierta_en"]
    filas = [
        ["Título", juego["titulo"]],
        ["Tema", juego["tema"]],
        ["Categoría", CATEGORIAS.get(juego["categoria"], juego["categoria"])],
        ["Modo", "Salón, por equipos" if juego["modo"] == "salon" else "Individual"],
        ["Fecha", fecha.strftime("%Y-%m-%d %H:%M") + " UTC"],
        ["Código de la sesión", sesion["codigo"]],
        ["Escala", f"De {escala['min']} a {escala['max']}; se aprueba con {escala['aprueba']}"],
        ["Participantes", n],
        ["Terminaron", f'=COUNTIF({rango_estado},"<>Sin terminar")' if n else 0],
        ["Promedio", f"=IFERROR(ROUND(AVERAGE({rango_nota}),1),\"\")" if n else ""],
        ["Nota máxima", f"=IFERROR(MAX({rango_nota}),\"\")" if n else ""],
        ["Nota mínima", f"=IFERROR(MIN({rango_nota}),\"\")" if n else ""],
        ["Aprobación", f"=IFERROR(COUNTIF({rango_nota},\">={escala['aprueba']}\")/COUNT({rango_nota}),\"\")" if n else ""],
        ["Tiempo promedio (segundos)", f"=IFERROR(ROUND(AVERAGE({rango_tiempo}),0),\"\")" if n else ""],
    ]
    if analisis and analisis.get("resumen"):
        filas.append(["Lectura del grupo", analisis["resumen"]])
    hoja = _hoja(libro, "Resumen", ["Dato", "Valor"], filas, [30, 70])
    hoja["B14"].number_format = "0%"
    hoja.auto_filter.ref = None

    # --- Notas ---
    filas = [
        [a["nombre"], a["aciertos"], a["errores"], a["sin_responder"], a["porcentaje"] / 100, a["nota"],
         ESTADOS[a["estado"]], _segundos(a["tiempo_ms"]), a["intentos"]]
        for a in alumnos
    ]
    hoja = _hoja(libro, "Notas", [quien, "Aciertos", "Errores", "Sin responder", "Porcentaje", "Nota", "Estado",
                                  "Tiempo (segundos)", "Intentos"], filas, [28, 10, 10, 14, 12, 9, 14, 18, 10])
    for fila in hoja.iter_rows(min_row=2, min_col=5, max_col=5):
        fila[0].number_format = "0%"
    for fila in hoja.iter_rows(min_row=2, min_col=6, max_col=6):
        fila[0].number_format = "0.0"
    if n:
        hoja.conditional_formatting.add(f"F2:F{n + 1}", CellIsRule(operator="lessThan", formula=[str(escala["aprueba"])], fill=ROJO_SUAVE))
        hoja.conditional_formatting.add(f"G2:G{n + 1}", FormulaRule(formula=['$G2="En riesgo"'], fill=AMBAR_SUAVE))

    # --- Detalle ---
    preguntas = {p["id"]: p for p in datos["preguntas"]}
    filas = []
    for a in alumnos:
        for pid in a["preguntas"]:
            p, r = preguntas[pid], a["respuestas"].get(pid)
            filas.append([
                a["nombre"], pid, p["subtema"], p["enunciado"],
                p["opciones"][r["opcion"]] if r else "", p["opciones"][p["correcta"]],
                ("Sí" if r["correcta"] else "No") if r else "Sin responder",
                _segundos(r["tiempo_ms"]) if r else "", r["pistas"] if r else "",
            ])
    _hoja(libro, "Detalle", [quien, "Pregunta", "Subtema", "Enunciado", "Respondió", "Respuesta correcta", "¿Acertó?",
                             "Tiempo (segundos)", "Pistas usadas"], filas, [24, 10, 26, 60, 22, 22, 14, 18, 14])

    # --- Análisis por tema ---
    filas = [[s["subtema"], s["respuestas"], s["aciertos"], (s["porcentaje"] or 0) / 100 if s["respuestas"] else ""]
             for s in analisis_mod.por_subtema(datos)]
    filas.append(["", "", "", ""])
    filas.append(["Preguntas, de la más fallada a la menos", "Respuestas", "Fallos", "Error más elegido"])
    primera_pregunta = len(filas) + 1
    for q in analisis_mod.por_pregunta(datos):
        filas.append([f"{q['id']}. {q['enunciado']}", q["respuestas"], q["fallos"],
                      f"{q['error_mas_comun']} ({q['veces_error_mas_comun']})" if q["error_mas_comun"] else ""])
    hoja = _hoja(libro, "Análisis por tema", ["Subtema", "Respuestas", "Aciertos", "Acierto"], filas, [70, 12, 12, 26])
    for celda in hoja[primera_pregunta]:
        celda.fill, celda.font = VERDE, BLANCO_NEGRITA
    for fila in hoja.iter_rows(min_row=2, max_row=primera_pregunta - 2, min_col=4, max_col=4):
        fila[0].number_format = "0%"
    hoja.auto_filter.ref = None

    # --- Recomendaciones ---
    recomendaciones = (analisis or {}).get("recomendaciones") or analisis_mod.recomendaciones(datos)
    filas = [[r["nombre"], r["le_cuesta"], r.get("evidencia", ""), r["que_hacer"], r.get("refuerzo", "")] for r in recomendaciones]
    _hoja(libro, "Recomendaciones", [quien, "Qué le cuesta", "En qué se ve", "Qué hacer en clase", "Refuerzo propuesto"],
          filas, [24, 30, 60, 60, 34])

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
