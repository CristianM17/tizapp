"""Cálculo de notas. Código determinista: un número que va a la planilla no lo decide un modelo."""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class Resultado:
    aciertos: int
    errores: int
    sin_responder: int
    porcentaje: float       # de 0 a 100, un decimal
    nota: float             # en la escala del juego, un decimal
    estado: str             # aprobado | en_riesgo | no_aprobado | sin_terminar


def _un_decimal(valor: Decimal) -> float:
    return float(valor.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def calcular(clave: dict, respuestas: dict[str, int], escala: dict, completo: bool, asignadas: list[str] | None = None) -> Resultado:
    """Nota de un intento.

    clave:      {"p1": {"correcta": 1, "peso": 1, ...}, ...}
    respuestas: {"p1": 1, ...}  opción elegida por pregunta
    asignadas:  preguntas que le tocaban (modo salón); si no se indica, todas
    """
    ids = asignadas if asignadas is not None else list(clave)
    total = sum(Decimal(str(clave[i]["peso"])) for i in ids)
    ganado = Decimal(0)
    aciertos = errores = 0
    for i in ids:
        if i not in respuestas:
            continue
        if respuestas[i] == clave[i]["correcta"]:
            aciertos += 1
            ganado += Decimal(str(clave[i]["peso"]))
        else:
            errores += 1
    fraccion = ganado / total if total else Decimal(0)
    minimo, maximo, aprueba = (Decimal(str(escala[k])) for k in ("min", "max", "aprueba"))
    nota = _un_decimal(minimo + fraccion * (maximo - minimo))
    if not completo:
        estado = "sin_terminar"
    elif Decimal(str(nota)) >= aprueba:
        estado = "aprobado"
    elif Decimal(str(nota)) >= aprueba * Decimal("0.8"):
        estado = "en_riesgo"
    else:
        estado = "no_aprobado"
    return Resultado(aciertos, errores, len(ids) - aciertos - errores, _un_decimal(fraccion * 100), nota, estado)


def turnos(ids_preguntas: list[str], equipos: int) -> list[list[str]]:
    """Modo salón: reparte las preguntas por turnos. Devuelve las que le tocan a cada equipo."""
    return [ids_preguntas[i::equipos] for i in range(equipos)]
