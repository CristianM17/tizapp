"""El recorrido completo sin Telegram ni agentes: publicar, jugar, tablero, cierre y Excel."""
import io
import json

import pytest
from openpyxl import load_workbook

from conftest import CLAVE_FRACCIONES, ejemplo


def _jugar(cliente, codigo, nombre, errores=(), hasta=None):
    intento = cliente.post(f"/api/sesion/{codigo}/participante", json={"nombre": nombre}).json()["intento"]
    respuestas = []
    for n, (pid, correcta) in enumerate(CLAVE_FRACCIONES.items()):
        if hasta is not None and n >= hasta:
            break
        opcion = (correcta + 1) % 2 if pid in errores else correcta
        r = cliente.post(f"/api/sesion/{codigo}/respuesta", json={"intento": intento, "pregunta_id": pid, "opcion": opcion, "tiempo_ms": 5000})
        assert r.status_code == 200, r.text
        respuestas.append({"pregunta_id": pid, "opcion": opcion, "tiempo_ms": 5000, "pistas": 0})
    return intento, respuestas


def test_el_navegador_no_recibe_las_respuestas(cliente, publicar):
    codigo, _, _ = publicar()
    r = cliente.get(f"/api/sesion/{codigo}/juego")
    assert r.status_code == 200
    for prohibido in ("correcta", "peso", "retroalimentacion", "validacion"):
        assert prohibido not in r.text
    juego = r.json()["juego"]
    assert all(p["pistas"] == [] for n in juego["niveles"] for p in n["preguntas"])   # evaluación: sin pistas


def test_evaluacion_no_dice_si_acerto_hasta_el_final(cliente, publicar):
    codigo, _, _ = publicar()
    intento, respuestas = _jugar(cliente, codigo, "Sofía", errores=("p4", "p5"), hasta=3)
    r = cliente.post(f"/api/sesion/{codigo}/respuesta", json={"intento": intento, "pregunta_id": "p4", "opcion": 1})
    assert r.json() == {"recibida": True}


def test_recorrido_completo_hasta_el_excel(cliente, publicar, entorno):
    codigo, tablero, _ = publicar()
    for nombre, errores in (("Valentina", ()), ("Sofía", ("p4", "p5", "p6")), ("Mateo", ("p4", "p5", "p6", "p8"))):
        intento, respuestas = _jugar(cliente, codigo, nombre, errores)
        fin = cliente.post(f"/api/sesion/{codigo}/lote", json={"intento": intento, "respuestas": respuestas}).json()
        assert fin["total"] == 9 and fin["aciertos"] == 9 - len(errores)
        assert len(fin["detalle"]) == 9 and "correcta_idx" in fin["detalle"][0]
    _jugar(cliente, codigo, "Samuel", hasta=4)    # empieza y no termina

    t = cliente.get(f"/api/tablero/{tablero}")
    assert t.headers["access-control-allow-origin"] == "*"
    t = t.json()
    assert (t["entraron"], t["terminaron"]) == (4, 3)
    assert t["titulo_corto"] == "Fracciones en la granja · 3 de 4 terminaron"
    comparar = next(s for s in t["subtemas"] if s["subtema"] == "comparar fracciones")
    assert comparar["errores"] == 6

    from tizapp import trabajos
    from tizapp.almacen import almacen
    from tizapp.db import sesion_db
    from tizapp.db.modelos import Reporte
    from sqlalchemy import select

    trabajos.ejecutar({"tipo": "cerrar_sesion", "codigo": codigo})
    with sesion_db() as db:
        reporte = db.scalar(select(Reporte))
        assert reporte.nombre_archivo.startswith("Reporte_Fracciones_") and reporte.enviado_en
        libro = load_workbook(io.BytesIO(almacen().leer(reporte.ruta)))
    assert libro.sheetnames == ["Resumen", "Notas", "Detalle", "Análisis por tema", "Recomendaciones"]
    notas = {f[0]: f for f in libro["Notas"].iter_rows(min_row=2, values_only=True)}
    assert notas["Valentina"][5] == 5.0 and notas["Valentina"][6] == "Aprobado"
    assert notas["Sofía"][5] == 3.3 and notas["Mateo"][5] == 2.8 and notas["Mateo"][6] == "En riesgo"
    assert notas["Samuel"][6] == "Sin terminar" and notas["Samuel"][3] == 5
    assert libro["Detalle"].max_row == 1 + 4 * 9
    assert not any(h.merged_cells.ranges for h in libro.worksheets)
    recomendaciones = {f[0]: f for f in libro["Recomendaciones"].iter_rows(min_row=2, values_only=True)}
    assert "comparar fracciones" in recomendaciones["Sofía"][1]
    assert recomendaciones["Valentina"][1] == "Nada por ahora"

    # Cerrada: no entra nadie más ni se aceptan respuestas
    assert cliente.get(f"/api/sesion/{codigo}/juego").status_code == 410
    assert cliente.post(f"/api/sesion/{codigo}/participante", json={"nombre": "Tarde"}).status_code == 410


def test_reenviar_no_duplica_y_vale_la_primera(cliente, publicar):
    codigo, tablero, _ = publicar()
    intento = cliente.post(f"/api/sesion/{codigo}/participante", json={"nombre": "Ana"}).json()["intento"]
    for opcion in (1, 0, 3):
        cliente.post(f"/api/sesion/{codigo}/respuesta", json={"intento": intento, "pregunta_id": "p1", "opcion": opcion})
    fin = cliente.post(f"/api/sesion/{codigo}/lote", json={"intento": intento, "respuestas": [{"pregunta_id": "p1", "opcion": 2}]}).json()
    assert fin["detalle"][0] == {"pregunta_id": "p1", "opcion": 1, "correcta": True, "correcta_idx": 1, "retroalimentacion": "Muy bien: 1 parte de 4."}


def test_mismo_nombre_continua_y_luego_cuenta_el_mejor_intento(cliente, publicar):
    codigo, tablero, _ = publicar()
    a = cliente.post(f"/api/sesion/{codigo}/participante", json={"nombre": "  ana  maría "}).json()
    cliente.post(f"/api/sesion/{codigo}/respuesta", json={"intento": a["intento"], "pregunta_id": "p1", "opcion": 0})
    b = cliente.post(f"/api/sesion/{codigo}/participante", json={"nombre": "Ana María"}).json()
    assert b["intento"] == a["intento"] and b["respondidas"] == {"p1": 0} and b["nombre"] == "ana maría"
    cliente.post(f"/api/sesion/{codigo}/lote", json={"intento": a["intento"], "respuestas": []})
    intento2, respuestas = _jugar(cliente, codigo, "ANA MARÍA")
    assert intento2 != a["intento"]
    cliente.post(f"/api/sesion/{codigo}/lote", json={"intento": intento2, "respuestas": respuestas})
    t = cliente.get(f"/api/tablero/{tablero}").json()
    assert t["entraron"] == 1 and t["participantes"][0]["aciertos"] == 9


def test_refuerzo_responde_al_instante_y_trae_pistas(cliente, publicar):
    codigo, _, _ = publicar("refuerzo-comparar")
    juego = cliente.get(f"/api/sesion/{codigo}/juego").json()["juego"]
    assert len(juego["niveles"][0]["preguntas"][0]["pistas"]) == 3
    intento = cliente.post(f"/api/sesion/{codigo}/participante", json={"nombre": "Mateo"}).json()["intento"]
    r = cliente.post(f"/api/sesion/{codigo}/respuesta", json={"intento": intento, "pregunta_id": "p1", "opcion": 1, "pistas": 2}).json()
    assert r["correcta"] is False and r["correcta_idx"] == 0 and "más pequeño" in r["retroalimentacion"]


def test_modo_salon_reparte_turnos_y_califica_por_equipo(cliente, publicar):
    codigo, tablero, _ = publicar(salon=True)
    assert cliente.post(f"/api/sesion/{codigo}/participante", json={"equipos": ["Solo uno"]}).status_code == 422
    equipos = cliente.post(f"/api/sesion/{codigo}/participante", json={"equipos": ["Rojos", "Azules", "Verdes"]}).json()["equipos"]
    assert [e["preguntas"] for e in equipos] == [["p1", "p4", "p7"], ["p2", "p5", "p8"], ["p3", "p6", "p9"]]
    for n, equipo in enumerate(equipos):
        respuestas = [{"pregunta_id": pid, "opcion": CLAVE_FRACCIONES[pid] if n else (CLAVE_FRACCIONES[pid] + 1) % 2} for pid in equipo["preguntas"]]
        fin = cliente.post(f"/api/sesion/{codigo}/lote", json={"intento": equipo["intento"], "respuestas": respuestas}).json()
        assert fin["total"] == 3 and fin["aciertos"] == (3 if n else 0)
    t = cliente.get(f"/api/tablero/{tablero}").json()
    assert [(p["nombre"], p["total"], p["aciertos"]) for p in t["participantes"]] == [("Rojos", 3, 0), ("Azules", 3, 3), ("Verdes", 3, 3)]


def test_vista_previa_corrige_y_no_guarda(cliente, publicar):
    codigo, tablero, vista = publicar()
    assert cliente.get(f"/api/vista/{vista}/juego").json()["sesion"]["vista_previa"] is True
    r = cliente.post(f"/api/vista/{vista}/respuesta", json={"pregunta_id": "p1", "opcion": 1}).json()
    assert r["correcta"] is True
    assert cliente.get(f"/api/tablero/{tablero}").json()["entraron"] == 0
    assert cliente.get("/api/vista/no-existe/juego").status_code == 404


def test_cierre_solo_cuando_terminan_los_esperados(cliente, publicar):
    codigo, _, _ = publicar(esperados=1)
    intento, respuestas = _jugar(cliente, codigo, "Única")
    cliente.post(f"/api/sesion/{codigo}/lote", json={"intento": intento, "respuestas": respuestas})
    import time
    for _ in range(50):
        if cliente.get(f"/api/sesion/{codigo}/juego").status_code == 410:
            break
        time.sleep(0.1)
    assert cliente.get(f"/api/sesion/{codigo}/juego").status_code == 410


def test_el_reloj_cierra_las_vencidas_por_la_entrada_de_la_cola(cliente, publicar):
    from tizapp.db import sesion_db
    from tizapp.db.modelos import ahora
    from tizapp.servicios import sesiones
    from datetime import timedelta

    codigo, _, _ = publicar(minutos=30)
    otra, _, _ = publicar(minutos=30)
    with sesion_db() as db:
        sesiones.buscar(db, codigo).cierra_en = ahora() - timedelta(seconds=1)
    evento = {"Records": [{"body": json.dumps({"tipo": "reloj"})}]}
    assert cliente.post("/events", json=evento).json() == {"ok": True}
    with sesion_db() as db:
        assert (sesiones.buscar(db, codigo).estado, sesiones.buscar(db, codigo).cerrada_por) == ("cerrada", "reloj")
        assert sesiones.buscar(db, otra).estado == "abierta"


def test_un_juego_que_no_cumple_el_contrato_no_entra(entorno):
    from tizapp.db import sesion_db
    from tizapp.servicios import juegos

    juego = ejemplo("fracciones-granja")
    juego["niveles"][0]["preguntas"][0]["correcta"] = 3
    juego["niveles"][0]["preguntas"][0]["opciones"] = ["1/2", "1/4"]
    with sesion_db() as db, pytest.raises(juegos.ContratoInvalido) as error:
        juegos.registrar_borrador(db, juegos.profesor_local(db), juego)
    assert "fuera de las opciones" in str(error.value)


def test_paginas_y_qr(cliente, publicar):
    codigo, _, vista = publicar()
    for ruta in (f"/g/{codigo}", f"/vista/{vista}", f"/hoja/{codigo}", "/", "/static/juego.js", "/static/minijuegos.js", "/static/dibujos.js", "/static/juego.css", "/healthz"):
        assert cliente.get(ruta).status_code == 200, ruta
    qr = cliente.get(f"/qr/{codigo}.png")
    assert qr.headers["content-type"] == "image/png" and qr.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert cliente.get("/api/sesion/NOEXISTE/juego").status_code == 404
    assert cliente.get("/api/tablero/nada").status_code == 404


def test_telegram_recibe_el_excel_con_su_resumen():
    import httpx
    from tizapp.notificador import Telegram

    vistas = []

    def responder(peticion: httpx.Request):
        vistas.append((peticion.url.path, peticion.read()))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 7}})

    t = Telegram("123:abc", httpx.Client(transport=httpx.MockTransport(responder)))
    assert t.mensaje(55, "hola") == 7
    t.documento(55, "Reporte.xlsx", b"PK...", "Promedio 3,7")
    t.documento(None, "Reporte.xlsx", b"PK...")      # profesor sin chat: no se llama a Telegram
    assert [v[0] for v in vistas] == ["/bot123:abc/sendMessage", "/bot123:abc/sendDocument"]
    assert b"Promedio 3,7" in vistas[1][1] and b'filename="Reporte.xlsx"' in vistas[1][1]
