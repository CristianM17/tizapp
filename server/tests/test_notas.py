import pytest

from tizapp.report.notas import calcular, turnos

ESCALA = {"min": 0, "max": 5, "aprueba": 3}
CLAVE = {f"p{i}": {"correcta": 0, "peso": 1} for i in range(1, 10)}


def _respuestas(aciertos, errores=0):
    r = {f"p{i}": 0 for i in range(1, aciertos + 1)}
    r.update({f"p{i}": 1 for i in range(aciertos + 1, aciertos + errores + 1)})
    return r


@pytest.mark.parametrize("aciertos, nota, estado", [
    (9, 5.0, "aprobado"),
    (6, 3.3, "aprobado"),
    (5, 2.8, "en_riesgo"),      # 2,777… redondea a 2,8: entre 2,4 y 2,9
    (4, 2.2, "no_aprobado"),
    (0, 0.0, "no_aprobado"),
])
def test_nota_y_estado(aciertos, nota, estado):
    r = calcular(CLAVE, _respuestas(aciertos, 9 - aciertos), ESCALA, completo=True)
    assert (r.nota, r.estado, r.aciertos, r.errores) == (nota, estado, aciertos, 9 - aciertos)


def test_sin_terminar_conserva_lo_respondido():
    r = calcular(CLAVE, _respuestas(3), ESCALA, completo=False)
    assert (r.estado, r.aciertos, r.sin_responder, r.nota) == ("sin_terminar", 3, 6, 1.7)


def test_redondeo_hacia_arriba_en_la_mitad():
    # 1 de 4 en escala 0 a 5 = 1,25 -> 1,3 (no 1,2 como redondearía el banquero)
    clave = {f"p{i}": {"correcta": 0, "peso": 1} for i in range(1, 5)}
    assert calcular(clave, {"p1": 0, "p2": 1, "p3": 1, "p4": 1}, ESCALA, True).nota == 1.3


def test_pesos_y_escala_distinta():
    clave = {"p1": {"correcta": 0, "peso": 3}, "p2": {"correcta": 0, "peso": 1}}
    r = calcular(clave, {"p1": 0, "p2": 1}, {"min": 1, "max": 10, "aprueba": 6}, True)
    assert (r.porcentaje, r.nota, r.estado) == (75.0, 7.8, "aprobado")


def test_equipo_solo_responde_por_sus_preguntas():
    r = calcular(CLAVE, {"p1": 0, "p4": 0, "p7": 1}, ESCALA, True, asignadas=["p1", "p4", "p7"])
    assert (r.aciertos, r.errores, r.sin_responder, r.nota) == (2, 1, 0, 3.3)


def test_turnos_reparte_en_orden():
    ids = [f"p{i}" for i in range(1, 10)]
    assert turnos(ids, 3) == [["p1", "p4", "p7"], ["p2", "p5", "p8"], ["p3", "p6", "p9"]]
    assert sorted(sum(turnos(ids, 4), [])) == sorted(ids)
