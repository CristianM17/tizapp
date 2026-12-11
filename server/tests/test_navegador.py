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


def _recorrer(pagina, opcion_para):
    n = 0
    while True:
        pagina.wait_for_selector("#vamos, .opcion:not(:disabled), .app.final", timeout=15000)
        if pagina.query_selector(".app.final"):
            return n
        if pagina.query_selector("#vamos"):
            pagina.click("#vamos")
            continue
        pagina.click(f'.opcion[data-i="{opcion_para(n)}"]')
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
    pagina.click('.opcion[data-i="1"]')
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
    pagina.click('.opcion[data-i="0"]')
    pagina.wait_for_selector(".opcion.correcta")     # en vista previa el profesor sí ve la correcta
    pagina.goto(f"{servidor}/hoja/{codigo}")
    pagina.wait_for_function("window.hojaLista === true")
    assert pagina.locator(".pregunta").count() == 9 and pagina.locator(".dibujo").count() == 5
    pdf = contexto.request.get(f"{servidor}/hoja/{codigo}.pdf")
    assert pdf.status == 200 and pdf.body()[:5] == b"%PDF-"
    assert errores == []
    contexto.close()
