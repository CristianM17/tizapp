"""El bot y los agentes, de punta a punta, con un modelo de mentira (ver falso.py).

Lo que aquí se comprueba es el camino: quién llama a quién, qué pasa cuando no hay acuerdo, qué ve
el profesor y qué no sale nunca hacia el modelo. Que el modelo real escriba buenas preguntas no se
prueba aquí: eso se ve jugando.
"""
import io
import itertools
import json

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

import falso

PROFE = {"id": 900, "first_name": "Laura"}
ENCOLADOS: list[dict] = []
_ids = itertools.count(1)


@pytest.fixture
def bot(cliente, monkeypatch):
    """Devuelve (decir, tocar, enviados). El trabajo de la cola corre en el acto y sin navegador."""
    from tizapp import cola, notificador
    from tizapp.agents import modelo, probador
    from tizapp.bot import manejador

    def encolar(mensaje, esperar=False):
        ENCOLADOS.append(mensaje)
        if mensaje["tipo"] != "hacer_hoja":             # la hoja abre un navegador contra el servicio: se prueba aparte
            cola._en_local(mensaje)

    ENCOLADOS.clear()
    monkeypatch.setattr(cola, "encolar", encolar)
    monkeypatch.setattr(probador, "probar", lambda token, edad, con_agente=True: (
        {"ok": True, "fallos": [], "capturas": [], "como": "recorrido fijo"}, modelo.Uso()))
    notificador._consola.enviados.clear()

    def decir(texto, **extra):
        manejador.procesar({"update_id": next(_ids), "message": {"chat": {"id": 55, "type": "private"}, "from": PROFE, "text": texto, **extra}})

    def tocar(dato):
        manejador.procesar({"update_id": next(_ids), "callback_query": {"id": "c1", "from": PROFE, "data": dato,
                                                                       "message": {"chat": {"id": 55}}}})

    yield decir, tocar, notificador._consola.enviados
    modelo.usar_cliente(None)


def _usar(**kw):
    from tizapp.agents import modelo

    m = falso.Modelo(**kw)
    modelo.usar_cliente(m)
    return m


def _boton(enviados, prefijo):
    for envio in reversed(enviados):
        for fila in envio.get("botones") or []:
            for _, dato in fila:
                if dato.startswith(prefijo):
                    return dato
    raise AssertionError(f"Ningún mensaje trae un botón {prefijo}: {[e['texto'][:60] for e in enviados]}")


def _agentes(solicitud_id=None):
    from tizapp.db import sesion_db
    from tizapp.db.modelos import EjecucionAgente

    with sesion_db() as db:
        consulta = select(EjecucionAgente).order_by(EjecucionAgente.id)
        return [f.agente for f in db.scalars(consulta) if solicitud_id is None or f.solicitud_id == solicitud_id]


def _juego(juego_id):
    from tizapp.db import sesion_db
    from tizapp.db.modelos import Juego
    from tizapp.servicios import juegos

    with sesion_db() as db:
        fila = db.get(Juego, juego_id)
        return fila.estado, juegos.cargar(fila)[0]


def test_del_pedido_a_la_vista_previa_con_un_desacuerdo_resuelto(bot):
    decir, _, enviados = bot
    modelo = _usar(errores=["¿Cuál es menor que 1/3?"])

    decir("Evaluación de fracciones para niños de 9 años")

    # El Validador no vio la respuesta del Pedagogo, discrepó en una y el Pedagogo la corrigió
    assert _agentes() == ["Orquestador", "Pedagogo", "Validador", "Pedagogo", "Validador", "Constructor", "Probador"]
    a_ciegas = modelo._texto(modelo.de("Veredicto")[0])
    assert '"correcta"' not in a_ciegas and "al_fallar" not in a_ciegas and "Eso es." not in a_ciegas
    assert len(json.loads(modelo._texto(modelo.de("Veredicto")[1]).split("\n\n", 1)[1])) == 1      # solo vuelve a resolver la corregida

    estado, juego = _juego(int(_boton(enviados, "ap:").split(":")[1]))
    assert estado == "en_revision"
    assert juego["validacion"]["validador"] == {"total": 6, "coinciden": 6, "dudosas": []}
    assert [len(n["preguntas"]) for n in juego["niveles"]] == [3, 3]
    assert juego["niveles"][1]["preguntas"][1]["correcta"] == 1                   # la corregida
    assert juego["niveles"][0]["preguntas"][0]["ilustracion"] == {"tipo": "fraccion", "forma": "circulo", "partes": 4, "resaltadas": 1}
    assert juego["meta"]["escala"] == {"min": 0, "max": 5, "aprueba": 3}

    final = enviados[-1]
    assert "Fracciones en la granja" in final["texto"] and "coincidió en 6" in final["texto"]
    assert [b[0] for fila in final["botones"] for b in fila] == ["Ver el juego", "Aprobar", "Cambiar algo", "Descartar"]
    bitacora = [e for e in enviados if e["tipo"] == "editar"][-1]["texto"]
    assert "Validador: no estoy de acuerdo con la pregunta 5" in bitacora and "Pedagogo: reescribí la pregunta 5" in bitacora


def test_si_no_hay_acuerdo_el_profesor_lo_sabe(bot):
    decir, _, enviados = bot
    _usar(errores=["¿Cuál fracción es mayor?"], terco=True)

    decir("Evaluación de fracciones para niños de 9 años")

    assert _agentes().count("Validador") == 3 and _agentes().count("Pedagogo") == 3      # escribe + dos correcciones
    _, juego = _juego(int(_boton(enviados, "ap:").split(":")[1]))
    assert juego["validacion"]["validador"] == {"total": 6, "coinciden": 5, "dudosas": ["p4"]}
    assert "Revisa tú la pregunta 4" in enviados[-1]["texto"]


def test_si_falta_la_edad_se_pregunta_con_botones_y_no_se_inventa(bot):
    decir, tocar, enviados = bot
    modelo = _usar(pedido_=falso.pedido(edad=None))

    decir("Quiero un juego de fracciones")
    assert _agentes() == ["Orquestador"]
    pregunta = enviados[-1]
    assert "¿Qué edad tienen tus alumnos?" in pregunta["texto"] and len(pregunta["botones"]) == 2

    tocar(_boton(enviados, "ed:").rsplit(":", 1)[0] + ":8")
    assert len(modelo.de("Pedido")) == 1                                            # el botón no vuelve a pasar por el modelo
    assert "Edad de los niños: 8 años" in modelo._texto(modelo.de("Propuesta")[0])
    assert _juego(int(_boton(enviados, "ap:").split(":")[1]))[1]["meta"]["edad"] == 8


def test_si_falta_el_tema_la_respuesta_completa_el_pedido(bot):
    decir, _, enviados = bot
    modelo = _usar(pedido_=lambda texto: falso.pedido(tema="fracciones" if "Respuesta posterior" in texto else None))

    decir("Hazme un juego para mis niños de 9 años")
    assert "me falta saber el tema" in enviados[-1]["texto"]
    decir("de fracciones")

    segunda = modelo._texto(modelo.de("Pedido")[1])
    assert "Pedido anterior, incompleto" in segunda and "Respuesta posterior del profesor: de fracciones" in segunda
    assert _boton(enviados, "ap:")


def test_un_saludo_no_arma_un_juego(bot):
    decir, _, enviados = bot
    _usar(pedido_=falso.pedido(es_pedido=False, respuesta="Hola, Laura. Dime qué tema quieres evaluar."))
    decir("hola")
    assert _agentes() == ["Orquestador"]
    assert enviados[-1]["texto"] == "Hola, Laura. Dime qué tema quieres evaluar."


def test_cambiar_algo_reescribe_sobre_el_juego_anterior(bot):
    decir, tocar, enviados = bot
    modelo = _usar()
    decir("Evaluación de fracciones para niños de 9 años")
    primero = int(_boton(enviados, "ca:").split(":")[1])

    tocar(f"ca:{primero}")
    assert "¿Qué quieres cambiar?" in enviados[-1]["texto"]
    decir("hazlo más fácil")

    assert len(modelo.de("Pedido")) == 1
    cambio = modelo._texto(modelo.de("Propuesta")[1])
    assert "«hazlo más fácil»" in cambio and "Este es el juego que ya vio el profesor" in cambio
    segundo = int(_boton(enviados, "ap:").split(":")[1])
    assert segundo != primero and _juego(primero)[0] == "descartado" and _juego(segundo)[0] == "en_revision"


def test_aprobar_jugar_cerrar_y_proponer_refuerzo(bot, cliente):
    decir, tocar, enviados = bot
    modelo = _usar()
    decir("Evaluación de fracciones para niños de 9 años")
    tocar(_boton(enviados, "ap:"))

    publicado = [e for e in enviados if e["tipo"] == "foto"][-1]
    assert "Publicado: «Fracciones en la granja»" in publicado["texto"] and "https://tizapp.test/g/" in publicado["texto"]
    cerrar = _boton(enviados, "ce:")
    codigo = cerrar.split(":")[1]
    assert "Aún no entra nadie" in enviados[-1]["texto"]
    assert ENCOLADOS[-1] == {"tipo": "hacer_hoja", "codigo": codigo}          # la hoja en PDF se prepara al publicar

    juego = cliente.get(f"/api/sesion/{codigo}/juego").json()["juego"]
    ids = [p["id"] for n in juego["niveles"] for p in n["preguntas"]]
    clave = dict(zip(ids, [v[1] for v in falso.VERDAD.values()]))
    for nombre, falla in (("Sofía", []), ("Mateo", ["p4", "p5", "p6"]), ("Valentina", ["p5", "p6"])):
        intento = cliente.post(f"/api/sesion/{codigo}/participante", json={"nombre": nombre}).json()["intento"]
        respuestas = [{"pregunta_id": p, "opcion": (clave[p] + 1) % 2 if p in falla else clave[p], "tiempo_ms": 4000, "pistas": 0} for p in ids]
        assert cliente.post(f"/api/sesion/{codigo}/lote", json={"intento": intento, "respuestas": respuestas}).status_code == 200
    tablero = [e for e in enviados if e["tipo"] == "editar"][-1]
    assert "3 de 3 terminaron" in tablero["texto"] and tablero["botones"][0][0][1] == cerrar

    tocar(cerrar)

    documento = next(e for e in enviados if e["tipo"] == "documento")
    assert documento["texto"].endswith("El grupo reconoce fracciones; lo que más cuesta es compararlas.")
    hoja = load_workbook(io.BytesIO(documento["contenido"]))["Recomendaciones"]
    filas = {fila[0]: fila[1:4] for fila in hoja.iter_rows(values_only=True)}
    assert filas["Mateo"] == ("comparar fracciones", "Falló 3 preguntas", "Comparar con tiras de papel.")
    assert filas["Sofía"][0] == "nada por ahora"

    # Al modelo no le llegan los nombres de los niños
    material = modelo._texto(modelo.de("Analisis")[0])
    assert "Alumno 2" in material and not any(n in material for n in ("Sofía", "Mateo", "Valentina"))
    plan = modelo._texto(modelo.de("PlanRefuerzo")[0])
    assert not any(n in plan for n in ("Sofía", "Mateo", "Valentina"))

    # El refuerzo recorre el mismo camino y espera la aprobación del profesor
    propuesta = enviados[-1]
    assert propuesta["texto"].startswith("Propongo un refuerzo para Mateo y Valentina: «Fracciones en la granja»")
    assert "Comparan mirando solo el número de abajo" in propuesta["texto"]
    assert [b[0] for fila in propuesta["botones"] for b in fila][1] == "Aprobar refuerzo"
    estado, refuerzo = _juego(int(_boton(enviados, "ap:").split(":")[1]))
    assert estado == "en_revision" and refuerzo["meta"]["categoria"] == "refuerzo"
    assert refuerzo["meta"]["origen"] == {"tipo": "texto", "refuerzo_de": codigo, "grupo": "Comparan mirando solo el número de abajo"}
    assert "Lo que respondieron en la evaluación" in modelo._texto(modelo.de("Propuesta")[1])

    tocar(cerrar)                                   # un segundo toque no reenvía ni vuelve a analizar
    assert len([e for e in enviados if e["tipo"] == "documento"]) == 1 and len(modelo.de("Analisis")) == 1


def test_sin_clave_del_modelo_se_dice_y_no_se_inventa(bot, monkeypatch):
    decir, _, enviados = bot
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    decir("Evaluación de fracciones para niños de 9 años")
    assert "falta configurar la clave del modelo" in enviados[-1]["texto"] and _agentes() == []


def test_el_cierre_sin_modelo_entrega_el_excel_con_el_calculo_directo(cliente, publicar, monkeypatch):
    from tizapp import notificador, trabajos

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    notificador._consola.enviados.clear()
    codigo, _, _ = publicar()
    cliente.post(f"/api/sesion/{codigo}/participante", json={"nombre": "Sofía"})
    trabajos.ejecutar({"tipo": "cerrar_sesion", "codigo": codigo})
    assert [e["tipo"] for e in notificador._consola.enviados] == ["documento"]


def test_solo_el_dueno_toca_sus_juegos_y_la_lista_cerrada_se_respeta(bot, monkeypatch):
    decir, tocar, enviados = bot
    from tizapp.bot import manejador

    _usar()
    decir("Evaluación de fracciones para niños de 9 años")
    aprobar = _boton(enviados, "ap:")
    manejador.procesar({"update_id": next(_ids), "callback_query": {"id": "c2", "from": {"id": 901, "first_name": "Otro"},
                                                                   "data": aprobar, "message": {"chat": {"id": 77}}}})
    assert _juego(int(aprobar.split(":")[1]))[0] == "en_revision"

    monkeypatch.setenv("TIZAPP_TOPE_GLOBAL", "1")                # ya se pidió un juego hoy: el siguiente no se arma
    decir("Otro de sumas para niños de 7 años")
    assert "Por hoy ya armé todos los juegos" in enviados[-1]["texto"]

    monkeypatch.setenv("TIZAPP_PROFESORES_PERMITIDOS", "900")
    manejador.procesar({"update_id": next(_ids), "message": {"chat": {"id": 77, "type": "private"}, "from": {"id": 901}, "text": "hola"}})
    assert "demostración cerrada" in enviados[-1]["texto"] and enviados[-1]["chat"] == 77


def test_mis_juegos_lista_reutiliza_y_cada_profesor_ve_solo_los_suyos(bot):
    decir, tocar, enviados = bot
    from tizapp.bot import manejador, textos
    from tizapp.db import sesion_db
    from tizapp.db.modelos import Sesion

    def como_otro(**mensaje):
        """El profesor 901 escribe desde su propio chat (77)."""
        quien = {"id": 901, "first_name": "Otro"}
        if "data" in mensaje:
            manejador.procesar({"update_id": next(_ids), "callback_query": {"id": "c9", "from": quien, **mensaje, "message": {"chat": {"id": 77}}}})
        else:
            manejador.procesar({"update_id": next(_ids), "message": {"chat": {"id": 77, "type": "private"}, "from": quien, **mensaje}})

    decir("/mis_juegos")
    assert enviados[-1]["texto"] == textos.SIN_JUEGOS

    _usar()
    decir("Evaluación de fracciones para niños de 9 años")
    tocar(_boton(enviados, "ap:"))
    primer_codigo = _boton(enviados, "ce:").split(":")[1]

    decir("/mis_juegos")
    lista = enviados[-1]
    assert "1. «Fracciones en la granja» · evaluacion" in lista["texto"] and "abierto ahora (1)" in lista["texto"]
    botones = [b for fila in lista["botones"] for b in fila]
    assert [b[0] for b in botones] == ["Reutilizar 1", "Crear uno nuevo"] and botones[1][1] == "nu:"

    # Reutilizar abre otra sesión: otro código y otro QR, con los resultados aparte
    tocar(botones[0][1])
    segundo_codigo = _boton(enviados, "ce:").split(":")[1]
    assert segundo_codigo != primer_codigo
    assert "Publicado: «Fracciones en la granja»" in [e for e in enviados if e["tipo"] == "foto"][-1]["texto"]
    assert ENCOLADOS[-1] == {"tipo": "hacer_hoja", "codigo": segundo_codigo}
    with sesion_db() as db:
        assert {s.codigo for s in db.scalars(select(Sesion))} == {primer_codigo, segundo_codigo}
    decir("/mis_juegos")
    assert "abierto ahora (2)" in enviados[-1]["texto"]

    # «Crear uno nuevo» explica cómo pedirlo
    tocar("nu:")
    assert enviados[-1]["texto"] == textos.NUEVO

    # Otro profesor no ve los juegos del primero ni puede abrirlos
    cantidad = len(enviados)
    como_otro(text="/mis_juegos")
    assert enviados[-1]["texto"] == textos.SIN_JUEGOS and enviados[-1]["chat"] == 77
    como_otro(data=botones[0][1])
    with sesion_db() as db:
        assert db.scalar(select(func.count(Sesion.id))) == 2
    assert not any(e["tipo"] == "foto" for e in enviados[cantidad:])


def test_el_webhook_exige_el_secreto_y_atiende_cada_mensaje_una_vez(cliente, monkeypatch):
    from tizapp import config, notificador

    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "s3creto-de-prueba")
    config.config.cache_clear()
    notificador._consola.enviados.clear()
    mensaje = {"update_id": 7001, "message": {"chat": {"id": 55, "type": "private"}, "from": PROFE, "text": "/ayuda"}}

    assert cliente.post("/telegram/webhook", json=mensaje).status_code == 403
    assert cliente.post("/telegram/webhook", json=mensaje, headers={"X-Telegram-Bot-Api-Secret-Token": "otro"}).status_code == 403
    for _ in range(2):                              # Telegram reintenta: la segunda entrega no repite la respuesta
        r = cliente.post("/telegram/webhook", json=mensaje, headers={"X-Telegram-Bot-Api-Secret-Token": "s3creto-de-prueba"})
        assert r.status_code == 200
    assert len(notificador._consola.enviados) == 1 and "Soy Tizapp" in notificador._consola.enviados[0]["texto"]


def test_el_constructor_no_deja_pasar_lo_que_el_juego_no_admite(entorno):
    from tizapp import contrato
    from tizapp.agents import constructor

    preguntas = [falso.pregunta(e) for e in falso.VERDAD]
    preguntas[2]["opciones"], preguntas[2]["correcta"] = ["Falso", "Verdadero"], 1           # V/F al revés: se reordena
    preguntas[0]["dibujo"].update(partes=40)                                                 # dibujo imposible: se quita
    preguntas[3]["pistas"] = ["a", "Compara los números de abajo.", "x" * 400, "otra pista", "una más"]
    propuesta = {"titulo": "T", "tema": "fracciones", "subtemas": falso.SUBTEMAS + ["sobra"], "preguntas": preguntas}
    armado = {"titulo": "", "mascota": "gato", "escenario": "ciudad", "paleta": "fresca",
              "niveles": [{"titulo": "", "explicacion": "", "numeros": [1, 1, 2, 99]}]}          # repite, inventa y olvida

    juego = constructor.ensamblar(falso.pedido(), propuesta, armado, {"tipo": "texto", "refuerzo_de": None}, dudosas=[])

    assert contrato.validar(juego) == []
    todas = [p for n in juego["niveles"] for p in n["preguntas"]]
    assert sorted(p["id"] for p in todas) == ["p1", "p2", "p3", "p4", "p5", "p6"]
    assert [n["titulo"] for n in juego["niveles"]] == ["Nivel 1"]          # las olvidadas se suman al último nivel
    assert juego["meta"]["subtemas"] == falso.SUBTEMAS and juego["meta"]["titulo"] == "Juego de fracciones"
    p3 = next(p for p in todas if p["id"] == "p3")
    assert p3["opciones"] == ["Verdadero", "Falso"] and p3["correcta"] == 0
    assert "ilustracion" not in next(p for p in todas if p["id"] == "p1")
    assert [len(h) for h in next(p for p in todas if p["id"] == "p4")["pistas"]] == [29, 160, 10]

    rotas = [falso.pregunta(e) for e in falso.VERDAD]
    rotas[1]["opciones"] = ["3/8", "3/8", "5/8"]
    rotas[4]["correcta"] = 7
    assert [o["numero"] for o in constructor.revisar_forma({"preguntas": rotas})] == [2, 5]


def test_las_preguntas_se_numeran_en_el_orden_en_que_se_juegan(entorno):
    """El Constructor puede reordenar: el número que ve el profesor y el Probador es el de la pantalla."""
    from tizapp.agents import constructor

    enunciados = list(falso.VERDAD)
    propuesta = {"titulo": "Fracciones", "tema": "fracciones", "subtemas": falso.SUBTEMAS, "preguntas": [falso.pregunta(e) for e in enunciados]}
    armado = {"titulo": "Fracciones", "mascota": "zorro", "escenario": "selva", "paleta": "fresca",
              "niveles": [{"titulo": "Comparar", "explicacion": "", "numeros": [4, 5, 6]}, {"titulo": "Reconocer", "explicacion": "", "numeros": [1, 2, 3]}]}

    juego = constructor.ensamblar(falso.pedido(), propuesta, armado, {"tipo": "texto", "refuerzo_de": None}, dudosas=[4, 2])

    jugadas = [(p["id"], p["enunciado"]) for n in juego["niveles"] for p in n["preguntas"]]
    assert jugadas == [(f"p{i}", enunciados[viejo - 1]) for i, viejo in enumerate([4, 5, 6, 1, 2, 3], 1)]
    assert juego["validacion"]["validador"] == {"total": 6, "coinciden": 4, "dudosas": ["p1", "p5"]}
    assert constructor.orden_de_juego(propuesta, armado) == [4, 5, 6, 1, 2, 3]


def test_el_constructor_elige_el_minijuego_y_el_codigo_cuida_que_quepa(entorno):
    from tizapp import contrato
    from tizapp.agents import constructor

    preguntas = [falso.pregunta(e) for e in falso.VERDAD]
    propuesta = {"titulo": "Fracciones", "tema": "fracciones", "subtemas": falso.SUBTEMAS, "preguntas": preguntas}
    origen = {"tipo": "texto", "refuerzo_de": None}

    def armar(niveles):
        armado = {"titulo": "Fracciones", "mascota": "zorro", "escenario": "selva", "paleta": "fresca", "niveles": niveles}
        juego = constructor.ensamblar(falso.pedido(), propuesta, armado, origen, dudosas=[])
        assert contrato.validar(juego) == []
        return [n["minijuego"] for n in juego["niveles"]]

    nivel = lambda numeros, minijuego: {"titulo": "Nivel", "explicacion": "", "numeros": numeros, "minijuego": minijuego}
    assert armar([nivel([1, 2, 3], "atrapar"), nivel([4, 5, 6], "globos")]) == ["atrapar", "globos"]
    assert armar([nivel([1, 2, 3, 4, 5, 6], "botones")]) == ["botones"]                 # el Constructor pidió calma: se respeta

    # Opciones de 14 letras no caben en un globo pero sí en la pieza que cae: el nivel pasa a atrapar.
    preguntas[0]["opciones"] = ["Un cuarto justo", "La mitad", "Un tercio", "Cuatro"][:4]
    preguntas[1]["opciones"] = ["Tres de ocho ya", "Ocho", "Tres", "Cinco"]
    assert max(len(o) for o in preguntas[0]["opciones"]) == 15
    assert armar([nivel([1, 2, 3], "globos"), nivel([4, 5, 6], "globos")]) == ["atrapar", "globos"]

    # Frases completas no caben en ninguna pieza: el nivel se responde con botones.
    for p in preguntas[:3]:
        if p["tipo"] == "opcion_multiple":
            p["opciones"] = [f"{o} de la pizza entera" for o in p["opciones"]]
    preguntas[2]["tipo"], preguntas[2]["opciones"] = "opcion_multiple", ["Es verdadero porque sí", "Es falso porque no"]
    assert armar([nivel([1, 2, 3], "atrapar"), nivel([4, 5, 6], "atrapar")]) == ["botones", "atrapar"]

    # Sin modelo, el armado simple alterna los minijuegos.
    propuesta["preguntas"] = [falso.pregunta(e) for e in falso.VERDAD]
    juego = constructor.ensamblar(falso.pedido(), propuesta, constructor.armado_simple(propuesta), origen, dudosas=[])
    assert [n["minijuego"] for n in juego["niveles"]] == ["atrapar", "globos"]


def test_un_refuerzo_pedido_por_el_profesor_no_necesita_sesion_de_origen(entorno):
    """«Hazme un repaso de la tabla del 7»: es un refuerzo, con pistas, y no nace de los errores de otra sesión."""
    from tizapp import contrato
    from tizapp.agents import constructor

    preguntas = [falso.pregunta(e) for e in falso.VERDAD]
    propuesta = {"titulo": "Repaso", "tema": "fracciones", "subtemas": falso.SUBTEMAS, "preguntas": preguntas}
    armado = {"titulo": "Repaso", "mascota": "zorro", "escenario": "selva", "paleta": "fresca",
              "niveles": [{"titulo": "Nivel", "explicacion": "", "numeros": [1, 2, 3], "minijuego": "atrapar"},
                          {"titulo": "Nivel", "explicacion": "", "numeros": [4, 5, 6], "minijuego": "globos"}]}

    juego = constructor.ensamblar(falso.pedido(categoria="refuerzo"), propuesta, armado, {"tipo": "voz", "refuerzo_de": None}, dudosas=[])

    assert juego["meta"]["categoria"] == "refuerzo"
    assert contrato.validar(juego) == []
    # Lo contrario sigue prohibido: una evaluación no puede decir que nació de otra sesión
    juego["meta"]["categoria"], juego["meta"]["origen"]["refuerzo_de"] = "evaluacion", "K7M4QX"
    assert "meta.origen.refuerzo_de: solo los juegos de refuerzo lo llevan" in contrato.validar(juego)
