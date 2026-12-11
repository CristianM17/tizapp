"""El juego en un navegador real: celular, sin conexión, refuerzo, modo salón y hoja en PDF.

Se salta solo si no hay Playwright o no hay navegador instalado. Es también el recorrido fijo que
puede usar el agente Probador cuando no logra terminar por su cuenta.
"""
import socket
import threading
import time

import pytest

from conftest import CLAVE_FRACCIONES

playwright = pytest.importorskip("playwright.sync_api")
IDS = list(CLAVE_FRACCIONES)


@pytest.fixture
def servidor(monkeypatch, tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    monkeypatch.setenv("PORT", str(puerto))
    monkeypatch.setenv("TIZAPP_ENTORNO", "local")
    monkeypatch.setenv("TIZAPP_DATOS", str(tmp_path))
    monkeypatch.setenv("PUBLIC_BASE_URL", f"http://127.0.0.1:{puerto}")
    for variable in ("TIZAPP_DB_URL", "S3_BUCKET", "COLA_URL", "TELEGRAM_BOT_TOKEN"):
        monkeypatch.setenv(variable, "")
    import uvicorn
    from tizapp import almacen, config, db
    from tizapp.app import crear_app
    from tizapp.servicios import juegos

    config.config.cache_clear()
    almacen.almacen.cache_clear()
    juegos._cache.clear()
    db.reiniciar()
    db.crear_tablas()
    server = uvicorn.Server(uvicorn.Config(crear_app(reloj=False), host="127.0.0.1", port=puerto, log_level="warning"))
    hilo = threading.Thread(target=server.run, daemon=True)
    hilo.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{puerto}"
    server.should_exit = True
    hilo.join(timeout=5)
    db.reiniciar()
    config.config.cache_clear()
    almacen.almacen.cache_clear()


@pytest.fixture
def navegador():
    with playwright.sync_playwright() as p:
        try:
            nav = p.chromium.launch()
        except Exception:
            try:
                nav = p.chromium.launch(channel="chrome")
            except Exception:
                pytest.skip("No hay navegador para Playwright")
        yield nav
        nav.close()


def _publicar(nombre="fracciones-granja", salon=False):
    from conftest import ejemplo
    from tizapp.db import sesion_db
    from tizapp.servicios import juegos

    juego = ejemplo(nombre)
    if salon:
        juego["meta"]["modo"] = "salon"
    with sesion_db() as db:
        fila = juegos.registrar_borrador(db, juegos.profesor_local(db), juego)
        return juegos.publicar(db, fila).codigo


def _elegir(pagina, i):
    """Elige una opción como lo hace el teclado: en un minijuego las opciones se mueven y no se les puede hacer clic quietas."""
    pagina.wait_for_selector(f'.opcion[data-i="{i}"]:not(:disabled)')
    pagina.evaluate("i => document.querySelector(`.opcion[data-i=\"${i}\"]`).click()", i)


def _recorrer(pagina, opcion_para):
    n = 0
    while True:
        pagina.wait_for_selector("#vamos, .opcion:not(:disabled), .app.final", timeout=15000)
        if pagina.query_selector(".app.final"):
            return n
        if pagina.query_selector("#vamos"):
            pagina.click("#vamos")
            continue
        _elegir(pagina, opcion_para(n))
        pagina.click("#seguir")
        n += 1


def _celular(navegador):
    contexto = navegador.new_context(viewport={"width": 390, "height": 844}, locale="es-CO")
    pagina = contexto.new_page()
    errores = []
    pagina.on("pageerror", lambda e: errores.append(str(e)))
    return contexto, pagina, errores


def test_evaluacion_en_celular_sin_conexion_a_mitad(servidor, navegador):
    codigo = _publicar()
    contexto, pagina, errores = _celular(navegador)
    pagina.goto(f"{servidor}/g/{codigo}")
    pagina.fill("#nombre", "Lucía")
    pagina.click("#empezar")
    pagina.wait_for_selector("#vamos")
    contexto.set_offline(True)                      # se cae la red: el juego sigue
    assert _recorrer(pagina, lambda i: CLAVE_FRACCIONES[IDS[i]] if i != 3 else 1) == 9
    assert "a salvo" in pagina.inner_text("h1")
    contexto.set_offline(False)                     # vuelve la red: se envía solo
    pagina.wait_for_selector(".puntaje")
    assert pagina.inner_text(".puntaje").startswith("8")
    pagina.reload()                                 # recargar no reinicia la partida
    pagina.wait_for_selector(".puntaje")
    assert errores == []
    contexto.close()


def test_refuerzo_da_pistas_y_explica_el_error(servidor, navegador):
    codigo = _publicar("refuerzo-comparar")
    contexto, pagina, errores = _celular(navegador)
    pagina.goto(f"{servidor}/g/{codigo}")
    pagina.fill("#nombre", "Mateo")
    pagina.click("#empezar")
    pagina.click("#vamos")
    pagina.click("#pista")
    assert pagina.locator("#pistas li").count() == 1
    _elegir(pagina, 1)
    pagina.wait_for_selector(".resultado .mal")
    assert "más pequeño" in pagina.inner_text(".resultado .mal")
    assert pagina.locator(".opcion.correcta").count() == 1
    assert errores == []
    contexto.close()


def test_salon_por_turnos_y_marcador(servidor, navegador):
    codigo = _publicar(salon=True)
    contexto = navegador.new_context(viewport={"width": 1280, "height": 720})
    pagina = contexto.new_page()
    pagina.goto(f"{servidor}/g/{codigo}")
    pagina.wait_for_selector(".equipo")
    pagina.locator(".equipo").nth(0).fill("Cóndores")
    pagina.locator(".equipo").nth(1).fill("Jaguares")
    pagina.click("#empezar")
    pagina.click("#vamos")
    assert "Cóndores" in pagina.inner_text(".turno")
    # Cóndores (turnos pares) fallan todo; Jaguares aciertan todo
    _recorrer(pagina, lambda i: CLAVE_FRACCIONES[IDS[i]] if i % 2 else (CLAVE_FRACCIONES[IDS[i]] + 1) % 2)
    pagina.wait_for_selector(".marcador")
    assert pagina.inner_text(".marcador li:first-child").split() == ["Jaguares", "4", "de", "4"]
    contexto.close()


def test_vista_previa_y_hoja_en_pdf(servidor, navegador):
    from tizapp.db import sesion_db
    from tizapp.db.modelos import Juego
    from sqlalchemy import select

    codigo = _publicar()
    with sesion_db() as db:
        token = db.scalar(select(Juego.token_vista_previa))
    contexto, pagina, errores = _celular(navegador)
    pagina.goto(f"{servidor}/vista/{token}")
    pagina.click("#empezar")
    pagina.click("#vamos")
    _elegir(pagina, 0)
    pagina.wait_for_selector(".opcion.correcta")     # en vista previa el profesor sí ve la correcta
    pagina.goto(f"{servidor}/hoja/{codigo}")
    pagina.wait_for_function("window.hojaLista === true")
    assert pagina.locator(".pregunta").count() == 9 and pagina.locator(".dibujo").count() == 5
    pdf = contexto.request.get(f"{servidor}/hoja/{codigo}.pdf")
    assert pdf.status == 200 and pdf.body()[:5] == b"%PDF-"
    assert errores == []
    contexto.close()


# --- El agente Probador: juega la vista previa con sus herramientas -------------------------------

def _borrador(nombre="fracciones-granja"):
    from conftest import ejemplo
    from tizapp.db import sesion_db
    from tizapp.servicios import juegos

    with sesion_db() as db:
        return juegos.registrar_borrador(db, juegos.profesor_local(db), ejemplo(nombre)).token_vista_previa


def _probar(token, modelo_falso=None):
    from tizapp.agents import modelo, probador

    modelo.usar_cliente(modelo_falso)
    try:
        resultado, uso = probador.probar(token, edad=9)
    finally:
        modelo.usar_cliente(None)
    if resultado["como"] == "sin navegador":
        pytest.skip("No hay navegador para Playwright")
    return resultado, uso


def test_el_probador_juega_hasta_el_final_con_sus_herramientas(servidor):
    import falso
    from tizapp.almacen import almacen

    vistas, respuestas = [], []

    def jugar(herramientas):
        vistas.append(herramientas["mirar"].call({}))
        falso.jugar_bien(herramientas, vistas=respuestas)

    token = _borrador()
    modelo_falso = falso.Modelo(juega=jugar)
    resultado, uso = _probar(token, modelo_falso)

    assert resultado == {"ok": True, "fallos": [], "como": "agente",
                         "capturas": [f"capturas/{token}/pregunta.png", f"capturas/{token}/final.png"]}
    assert almacen().leer(resultado["capturas"][0])[:4] == b"\x89PNG"
    assert uso.entrada == 900
    llamada = modelo_falso.de("Probador")[0]
    assert [h.name for h in llamada["tools"]] == ["mirar", "tocar", "responder", "escribir", "informar"]
    assert llamada["max_iterations"] == 40 and "tool_choice" not in llamada and "temperature" not in llamada
    # responder devuelve lo que el juego marcó y deja la partida en la pantalla siguiente
    assert len(respuestas) == 9 and all(r["elegiste"] and r["el_juego_marca_como_correcta"] and r["mensaje_del_juego"] for r in respuestas)
    assert any(r["elegiste"] != r["el_juego_marca_como_correcta"] for r in respuestas)
    assert '"pantalla": "bienvenida"' in vistas[0] and "Probar el juego" in vistas[0]


def test_el_probador_ve_el_dibujo_y_la_respuesta_que_marca_el_juego(servidor):
    import json
    import falso

    pantallas = []

    def jugar(herramientas):
        estado = json.loads(herramientas["mirar"].call({}))
        for texto in ("Probar el juego", "A jugar"):
            if texto in estado["botones"]:
                estado = json.loads(herramientas["tocar"].call({"texto": texto}))
        pantallas.append(estado)
        pantallas.append(json.loads(herramientas["tocar"].call({"texto": estado["opciones"][-1]})))
        pantallas.append(json.loads(herramientas["tocar"].call({"texto": "no existe"})))
        herramientas["informar"].call({"se_puede_jugar": True, "observaciones": ["Pregunta 1: el dibujo no corresponde al enunciado."]})

    resultado, _ = _probar(_borrador(), falso.Modelo(juega=jugar))

    pregunta, respondida, error = pantallas
    assert pregunta["pantalla"] == "pregunta" and "pregunta 1 de 9" in pregunta["texto"].lower()
    assert "partes" in pregunta["dibujo"]                                # la figura llega descrita, no como imagen
    assert pregunta["minijuego"] == "atrapar" and pregunta["opciones"] == ["1/2", "1/4", "1/3", "4/1"]
    assert respondida["elegiste"] and respondida["el_juego_marca_como_correcta"] and "Siguiente" in respondida["botones"]
    assert "No hay un botón activo" in error["error"]
    assert resultado["ok"] is False and resultado["fallos"] == ["Pregunta 1: el dibujo no corresponde al enunciado."]

    from tizapp.agents import probador
    assert probador.preguntas_objetadas(resultado["fallos"] + ["El botón tarda"]) == [
        {"numero": 1, "problema": "Quien probó el juego reporta: el dibujo no corresponde al enunciado."}]


def test_sin_modelo_o_si_el_agente_no_informa_queda_el_recorrido_fijo(servidor):
    import falso

    resultado, _ = _probar(_borrador("refuerzo-comparar"))                # sin modelo
    assert resultado["ok"] and resultado["como"] == "recorrido fijo" and len(resultado["capturas"]) == 2

    resultado, _ = _probar(_borrador(), falso.Modelo(juega=lambda herramientas: None))      # el agente se fue sin informar
    assert resultado["ok"] and resultado["como"] == "recorrido fijo"


# ---------- minijuegos ----------

def _entrar_a_la_vista(servidor, navegador, juego):
    from tizapp.db import sesion_db
    from tizapp.servicios import juegos

    with sesion_db() as db:
        token = juegos.registrar_borrador(db, juegos.profesor_local(db), juego).token_vista_previa
    contexto, pagina, errores = _celular(navegador)
    pagina.goto(f"{servidor}/vista/{token}")
    pagina.click("#empezar")
    return contexto, pagina, errores


def _atrapar(pagina, i, hasta):
    """Lleva la mascota con el puntero debajo de la opción i hasta que pase lo esperado."""
    arena = pagina.locator(".arena").bounding_box()
    for _ in range(500):
        if pagina.query_selector(hasta):
            return True
        pieza = pagina.locator(f'.opcion[data-i="{i}"]').bounding_box()
        pagina.mouse.move(pieza["x"] + pieza["width"] / 2, arena["y"] + arena["height"] - 30)
        pagina.wait_for_timeout(40)
    return False


def test_atrapar_y_globos_se_juegan_con_el_dedo(servidor, navegador):
    from conftest import ejemplo

    contexto, pagina, errores = _entrar_a_la_vista(servidor, navegador, ejemplo("fracciones-granja"))
    assert "Atrapa la respuesta" in pagina.inner_text(".como-jugar")
    pagina.click("#vamos")
    pagina.wait_for_selector(".arena.m-atrapar")
    arena = pagina.locator(".arena").bounding_box()
    assert arena["y"] + arena["height"] <= 844                      # la escena entra completa en un celular
    pagina.wait_for_timeout(900)                                    # sin mover la mascota, nada se atrapa solo
    assert pagina.query_selector("#seguir") is None
    posiciones = [pagina.locator('.opcion[data-i="0"]').bounding_box()["y"]]
    pagina.wait_for_timeout(300)
    posiciones.append(pagina.locator('.opcion[data-i="0"]').bounding_box()["y"])
    assert posiciones[1] > posiciones[0]                            # las respuestas caen

    assert _atrapar(pagina, CLAVE_FRACCIONES["p1"], "#seguir")      # se mueve la mascota y recibe la correcta
    pagina.wait_for_selector(".resultado .bien")
    assert pagina.locator(".opcion.elegida.correcta").count() == 1
    assert pagina.inner_text("#estrellas").strip() == "1"
    pagina.click("#seguir")

    _elegir(pagina, CLAVE_FRACCIONES["p2"])                         # el teclado elige sin tener que jugar
    pagina.wait_for_selector(".racha")
    assert "2 seguidas" in pagina.inner_text(".racha")
    pagina.click("#seguir")
    _elegir(pagina, CLAVE_FRACCIONES["p3"])
    pagina.click("#seguir")

    assert "Revienta el globo" in pagina.inner_text(".como-jugar")
    pagina.click("#vamos")
    pagina.wait_for_selector(".arena.m-globos")
    arena = pagina.locator(".arena").bounding_box()
    equivocada = (CLAVE_FRACCIONES["p4"] + 1) % 3
    for _ in range(300):                                            # se toca un globo cuando está dentro de la escena
        globo = pagina.locator(f'.opcion[data-i="{equivocada}"]').bounding_box()
        if arena["y"] + 8 < globo["y"] and globo["y"] + globo["height"] < arena["y"] + arena["height"] - 8:
            pagina.mouse.click(globo["x"] + globo["width"] / 2, globo["y"] + globo["height"] / 2)
            break
        pagina.wait_for_timeout(50)
    pagina.wait_for_selector(".resultado .mal")
    assert pagina.locator(".opcion.incorrecta").count() == 1 and pagina.locator(".opcion.correcta").count() == 1
    assert pagina.inner_text("#estrellas").strip() == "3"
    assert errores == []
    contexto.close()


def test_en_una_evaluacion_lo_atrapado_se_confirma(servidor, navegador):
    codigo = _publicar()
    contexto, pagina, errores = _celular(navegador)
    pagina.goto(f"{servidor}/g/{codigo}")
    pagina.fill("#nombre", "Sofía")
    pagina.click("#empezar")
    pagina.click("#vamos")
    pagina.wait_for_selector(".arena.m-atrapar")
    assert pagina.query_selector("#estrellas") is None              # en una evaluación no se sabe si se acertó

    assert _atrapar(pagina, 0, ".arena-confirma")
    pagina.click(".arena-confirma .boton-suave")                    # "Elegir otra": el juego sigue
    pagina.wait_for_selector(".arena-confirma", state="detached")
    assert pagina.query_selector("#seguir") is None
    assert _atrapar(pagina, CLAVE_FRACCIONES["p1"], ".arena-confirma")
    pagina.click(".arena-confirma .boton")                          # "Sí, esa es"
    pagina.wait_for_selector("#seguir")
    assert "guardada" in pagina.inner_text(".resultado")
    assert pagina.locator(".opcion.correcta").count() == 0          # no se revela la correcta
    assert errores == []
    contexto.close()


def test_si_no_cabe_o_el_nino_lo_pide_se_responde_con_botones(servidor, navegador):
    from conftest import ejemplo

    juego = ejemplo("fracciones-granja")
    juego["niveles"][2]["minijuego"] = "atrapar"                    # su segunda pregunta tiene una opción de 17 letras
    for nivel in juego["niveles"][:2]:
        nivel.pop("minijuego")                                      # un juego hecho antes de los minijuegos
    contexto, pagina, errores = _entrar_a_la_vista(servidor, navegador, juego)

    def pregunta():
        """Espera la pregunta siguiente (pasando la pantalla del nivel si toca) y dice si es un minijuego."""
        pagina.wait_for_selector("#vamos, .opcion:not(:disabled)")
        if pagina.query_selector("#vamos"):
            pagina.click("#vamos")
            pagina.wait_for_selector(".opcion:not(:disabled)")
        return pagina.query_selector(".arena") is not None

    for _ in range(6):                                              # niveles sin el campo: botones
        assert pregunta() is False
        pagina.click('.opcion[data-i="0"]')
        pagina.click("#seguir")
    assert pregunta() is True                                       # p7 cabe: se juega
    _elegir(pagina, 0)
    pagina.click("#seguir")
    assert pregunta() is False                                      # p8 no cabe: botones
    pagina.click('.opcion[data-i="0"]')
    pagina.click("#seguir")
    assert pregunta() is True
    pagina.click("#conbotones")                                     # el niño prefiere la lista
    pagina.wait_for_selector("#conbotones", state="detached")
    assert pregunta() is False
    pagina.click('.opcion[data-i="0"]')
    pagina.click("#seguir")
    pagina.wait_for_selector(".app.final")
    assert errores == []
    contexto.close()
