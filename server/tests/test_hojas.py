"""Hojas impresas: el profesor manda la foto, el Lector dice qué marcó el niño y nada se guarda sin confirmar.

El modelo es de mentira (falso.py): aquí se prueba el camino, no qué tan bien ve la foto el modelo real.
"""
import io

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

import falso
from test_agentes import _agentes, _boton, _usar, bot  # noqa: F401  (bot es la fixture del chat)

FOTO = [{"file_id": "chica"}, {"file_id": "grande"}]


@pytest.fixture
def clase(bot, monkeypatch):  # noqa: F811
    """Un juego publicado y abierto. Devuelve (decir, tocar, enviados, modelo, código)."""
    from tizapp import notificador

    decir, tocar, enviados = bot
    descargas = []
    monkeypatch.setattr(notificador._consola, "archivo", lambda file_id: descargas.append(file_id) or b"\xff\xd8 una foto")
    modelo = _usar()
    modelo.descargas = descargas
    decir("Evaluación de fracciones para niños de 9 años")
    tocar(_boton(enviados, "ap:"))
    return decir, tocar, enviados, modelo, _boton(enviados, "ce:").split(":")[1]


def _participantes(codigo):
    from tizapp.db import sesion_db
    from tizapp.report import datos
    from tizapp.servicios import sesiones

    with sesion_db() as db:
        return {p["nombre"]: p for p in datos.de_sesion(sesiones.buscar(db, codigo))["participantes"]}


def test_la_foto_de_una_hoja_se_lee_se_confirma_y_cuenta_como_un_intento(clase):
    decir, tocar, enviados, modelo, codigo = clase
    assert "escribe /hojas y mándame las fotos" in [e for e in enviados if e["tipo"] == "foto"][-1]["texto"]
    decir("/hojas")
    assert "Mándame las fotos de las hojas de «Fracciones en la granja»" in enviados[-1]["texto"]

    modelo.hojas = [falso.hoja("Ana Pérez", "AAAAB-", codigo=codigo)]      # la clave es A A A A B B: falla una y deja otra en blanco
    decir("", photo=FOTO)

    lectura = enviados[-1]
    assert "Alumno: Ana Pérez" in lectura["texto"] and "1-A   2-A   3-A   4-A   5-B" in lectura["texto"]
    assert "Aciertos: 5 de 6" in lectura["texto"] and "Sin marcar: la 6." in lectura["texto"] and "Ojo" not in lectura["texto"]
    assert [b[0] for b in lectura["botones"][0]] == ["Guardar", "Corregir", "Descartar"]
    assert _agentes()[-1] == "Lector" and modelo.descargas == ["grande"]          # la foto más grande que mandó Telegram
    assert _participantes(codigo) == {}                                           # nada guardado sin el visto bueno

    # El Lector ve la foto y las preguntas, nunca la clave
    llamada = modelo.de("LecturaHoja")[0]["messages"][1]["content"]
    assert llamada[0]["type"] == "image_url" and "La hoja tiene 6 preguntas" in llamada[1]["text"]
    assert "correcta" not in llamada[1]["text"]

    tocar(_boton(enviados, "hg:"))
    assert enviados[-2]["texto"].startswith("Guardada: Ana Pérez, 5 de 6.")
    ana = _participantes(codigo)["Ana Pérez"]
    assert (ana["completo"], ana["aciertos"], ana["errores"], ana["sin_responder"]) == (True, 5, 0, 1)
    assert "1 de 1 terminaron" in enviados[-1]["texto"]                           # el tablero del chat se actualiza

    tocar(_boton(enviados, "hg:"))                                                # un segundo toque no la guarda dos veces
    assert _participantes(codigo)["Ana Pérez"]["intentos"] == 1

    tocar(_boton(enviados, "ce:"))                                                # y sale en el Excel como cualquier alumno
    documento = next(e for e in enviados if e["tipo"] == "documento")
    notas = {fila[0]: fila for fila in load_workbook(io.BytesIO(documento["contenido"]))["Notas"].iter_rows(values_only=True)}
    assert "Ana Pérez" in notas


def test_lo_que_no_se_lee_se_pregunta_y_el_profesor_lo_corrige(clase):
    decir, tocar, enviados, modelo, codigo = clase
    modelo.hojas = [falso.hoja(None, "AAA?BB", codigo="ZZZ999")]
    decir("", photo=FOTO, caption="hoja de mi clase")                             # también vale decirlo en el pie de la foto

    lectura = enviados[-1]
    assert "no pude leer el nombre" in lectura["texto"] and "4-?" in lectura["texto"]
    assert "No pude leer la 4: dos círculos rellenos." in lectura["texto"]
    assert f"leí el código ZZZ999 y este juego es el {codigo}" in lectura["texto"]
    assert [b[0] for b in lectura["botones"][0]] == ["Corregir", "Descartar"]     # sin nombre no se puede guardar

    tocar(_boton(enviados, "hc:"))
    assert "Dime qué corrijo" in enviados[-1]["texto"]
    decir("la 4 no sé")
    assert "No entendí la corrección" in enviados[-1]["texto"]
    decir("nombre Luis Díaz, 4 a")
    corregida = enviados[-1]
    assert "Alumno: Luis Díaz" in corregida["texto"] and "4-A" in corregida["texto"] and "Aciertos: 6 de 6" in corregida["texto"]
    assert len(modelo.de("LecturaHoja")) == 1                                     # corregir no vuelve a llamar al modelo

    tocar(_boton(enviados, "hg:"))
    assert _participantes(codigo)["Luis Díaz"]["aciertos"] == 6

    modelo.hojas = [falso.hoja("Luis Díaz", "AAAABB")]                           # la tanda sigue: otra foto, sin pie
    decir("", photo=FOTO)
    assert "Ya hay un resultado de Luis Díaz" in enviados[-1]["texto"]
    tocar(_boton(enviados, "hx:"))
    assert enviados[-1]["texto"] == "Hoja descartada. No guardé nada de ella."
    assert _participantes(codigo)["Luis Díaz"]["intentos"] == 1


def test_una_foto_que_no_es_una_hoja_no_guarda_nada(clase):
    decir, tocar, enviados, modelo, codigo = clase
    decir("/hojas")
    modelo.hojas = [{"es_hoja": False, "codigo": None, "nombre": None, "nombre_dudoso": False, "marcas": []}]
    decir("", photo=FOTO)
    assert "no parece una hoja de Tizapp" in enviados[-1]["texto"] and not enviados[-1]["botones"]
    assert _participantes(codigo) == {}

    decir("/listo")                                                               # fuera de la tanda, una foto vuelve a ser un pedido
    assert "terminamos con las hojas" in enviados[-1]["texto"]
    decir("", photo=FOTO)
    assert len(modelo.de("LecturaHoja")) == 1 and len(modelo.de("Pedido")) == 2


def test_sin_un_juego_abierto_no_hay_a_donde_sumar_la_hoja(clase):
    decir, tocar, enviados, modelo, codigo = clase
    decir("/hojas")
    modelo.hojas = [falso.hoja("Ana", "AAAABB")]
    decir("", photo=FOTO)
    tocar(_boton(enviados, "ce:"))                                                # el profesor cierra antes de confirmar la hoja
    tocar(_boton(enviados, "hg:"))
    assert enviados[-1]["texto"] == "Ese juego ya cerró, así que no guardé esta hoja."
    assert _participantes(codigo) == {}

    decir("/hojas")
    assert "No tienes un juego abierto" in enviados[-1]["texto"]
    decir("", photo=FOTO, caption="hoja")
    assert "No tienes un juego abierto" in enviados[-1]["texto"] and len(modelo.de("LecturaHoja")) == 1


def test_las_hojas_no_gastan_el_cupo_diario_de_juegos(clase, monkeypatch):
    decir, tocar, enviados, modelo, codigo = clase
    monkeypatch.setenv("TIZAPP_TOPE_DIARIO", "2")
    monkeypatch.setenv("TIZAPP_TOPE_HOJAS", "2")
    decir("/hojas")
    modelo.hojas = [falso.hoja("Ana", "AAAABB"), falso.hoja("Beto", "AAAABB")]
    decir("", photo=FOTO)
    decir("", photo=FOTO)
    decir("", photo=FOTO)
    assert "ya leí todas las hojas" in enviados[-1]["texto"] and len(modelo.de("LecturaHoja")) == 2
    decir("/listo")
    decir("Un repaso de sumas para niños de 7 años")                              # el segundo juego del día sí se arma
    assert "Por hoy ya armé" not in enviados[-1]["texto"] and len(modelo.de("Pedido")) == 2


def test_la_correccion_escrita_se_entiende_de_varias_formas():
    from tizapp.servicios import hojas

    hoja = {"nombre": "", "nombre_dudoso": False, "codigo": "", "respuestas": [0, None, None, 3], "dudas": {"2": "tachón"}}
    assert hojas.corregir(hoja, "Ana María Ruiz") == 1 and hoja["nombre"] == "Ana María Ruiz"
    assert hojas.corregir(hoja, "2-b; la 3 es la C\n4 nada") == 3
    assert hoja["respuestas"] == [0, 1, 2, None] and hoja["dudas"] == {}
    assert hojas.corregir(hoja, "9 a") == 0 and hojas.corregir(hoja, "gracias") == 0      # fuera de rango o sin sentido
    assert hojas.corregir(hoja, "nombre: Ana Ruiz") == 1 and hoja["nombre"] == "Ana Ruiz"
