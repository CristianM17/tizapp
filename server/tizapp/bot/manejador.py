"""Atiende cada actualización de Telegram. Corre en la función web: responde rápido y deja lo largo en la cola."""
import json
import logging
import os
import re
import time

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from tizapp import cola
from tizapp.agents import orquestador
from tizapp.almacen import almacen
from tizapp.api.profesor import enlace as enlace_juego, qr_png
from tizapp.bot import textos
from tizapp.config import config
from tizapp.db import sesion_db
from tizapp.db.modelos import (ActualizacionTelegram, Intento, Juego, Participante, Profesor, Refuerzo, Reporte,
                               Respuesta, Sesion, Solicitud, ahora)
from tizapp.notificador import notificador
from tizapp.report import datos as datos_mod, tablero as tablero_mod
from tizapp.servicios import hojas, juegos, sesiones

log = logging.getLogger("tizapp.bot")


def _permitidos() -> set[int]:
    return {int(x) for x in os.environ.get("TIZAPP_PROFESORES_PERMITIDOS", "").replace(" ", "").split(",") if x.isdigit()}


def _tope_diario() -> int:
    return int(os.environ.get("TIZAPP_TOPE_DIARIO", "15"))


def _tope_hojas() -> int:
    """Hojas leídas por día y por profesor: cada foto es una llamada al modelo."""
    return int(os.environ.get("TIZAPP_TOPE_HOJAS", "120"))


def _tope_global() -> int:
    """Juegos por día entre todos los profesores: el bot es público y cada juego le cuesta al equipo."""
    return int(os.environ.get("TIZAPP_TOPE_GLOBAL", "80"))


def procesar(actualizacion: dict) -> None:
    """Una actualización de Telegram (mensaje o botón). Atiende cada una una sola vez."""
    update_id = actualizacion.get("update_id")
    if update_id is not None:
        try:
            with sesion_db() as db:
                db.add(ActualizacionTelegram(update_id=update_id))
        except IntegrityError:
            return
    if "callback_query" in actualizacion:
        _boton(actualizacion["callback_query"])
    elif "message" in actualizacion:
        _mensaje(actualizacion["message"])


def _profesor(db, quien: dict, chat_id: int) -> Profesor:
    nombre = " ".join(x for x in (quien.get("first_name"), quien.get("last_name")) if x)[:80]
    profesor = juegos.profesor_por_telegram(db, quien["id"], chat_id, nombre)
    profesor.telegram_chat_id = chat_id
    return profesor


# --- Mensajes -----------------------------------------------------------------------------------

def _mensaje(m: dict) -> None:
    chat, quien = m["chat"]["id"], m.get("from") or {}
    if m["chat"].get("type") != "private" or not quien.get("id"):
        return
    n = notificador()
    permitidos = _permitidos()
    if permitidos and quien["id"] not in permitidos:
        n.mensaje(chat, textos.CERRADO_ACCESO.format(usuario=quien["id"]))
        return
    texto = (m.get("text") or m.get("caption") or "").strip()
    if texto.startswith("/"):
        _comando(texto.split()[0].split("@")[0].lower(), quien, chat)
        return
    voz = m.get("voice") or m.get("audio")
    foto = m["photo"][-1] if m.get("photo") else None
    if not (texto or voz or foto):
        n.mensaje(chat, textos.SOLO_TEXTO_VOZ_FOTO)
        return

    with sesion_db() as db:
        profesor = _profesor(db, quien, chat)
        # 0. Hojas respondidas a mano: la corrección de una lectura o la foto de otra hoja
        if profesor.estado_chat.startswith("hoja:") and texto and not (voz or foto):
            if _corregir_hoja(db, n, profesor, chat, texto):
                return
        if foto and (profesor.estado_chat.startswith(("hojas:", "hoja:")) or re.search(r"\bhojas?\b", texto, re.I)):
            solicitud_id = _recibir_hoja(db, n, profesor, chat, foto["file_id"])
            db.commit()
            if solicitud_id is not None:
                cola.encolar({"tipo": "leer_hoja", "solicitud_id": solicitud_id})
            return
        if profesor.estado_chat.startswith(("hojas:", "hoja:")):
            profesor.estado_chat = ""               # cualquier otro mensaje termina la tanda de hojas
        # 1. ¿Estaba pidiendo un cambio a un juego en revisión?
        if profesor.estado_chat.startswith("cambio:") and texto:
            juego = db.get(Juego, int(profesor.estado_chat.split(":")[1]))
            profesor.estado_chat = ""
            if juego and juego.estado == "en_revision" and juego.solicitud_id:
                anterior = db.get(Solicitud, juego.solicitud_id)
                extra = json.loads(anterior.datos or "{}")
                juegos.descartar(db, juego)
                nueva = Solicitud(profesor_id=profesor.id, origen=anterior.origen, texto=anterior.texto, estado="recibida",
                                  datos=json.dumps({"pedido": extra.get("pedido"), "cambio_de": anterior.id, "instruccion": texto[:600],
                                                    **({"refuerzo": extra["refuerzo"]} if extra.get("refuerzo") else {})}, ensure_ascii=False))
                db.add(nueva)
                db.flush()
                nueva.mensaje_id = n.mensaje(chat, textos.RECIBIDO_CAMBIO)
                solicitud_id = nueva.id
                db.commit()
                cola.encolar({"tipo": "crear_juego", "solicitud_id": solicitud_id})
                return
        # 2. ¿Había un pedido esperando un dato (el tema o la edad)?
        pendiente = db.scalar(select(Solicitud).where(Solicitud.profesor_id == profesor.id, Solicitud.estado == "esperando_dato")
                              .order_by(Solicitud.id.desc()))
        if pendiente is not None and texto and not (voz or foto):
            extra = json.loads(pendiente.datos or "{}")
            pendiente.datos = json.dumps({**extra, "respuesta_extra": texto[:600]}, ensure_ascii=False)
            pendiente.estado = "recibida"
            pendiente.mensaje_id = n.mensaje(chat, textos.RECIBIDO)
            solicitud_id = pendiente.id
            db.commit()
            cola.encolar({"tipo": "crear_juego", "solicitud_id": solicitud_id})
            return
        # 3. Un pedido nuevo
        hoy = ahora().replace(hour=0, minute=0, second=0, microsecond=0)
        usados = db.scalar(select(func.count(Solicitud.id)).where(Solicitud.profesor_id == profesor.id, Solicitud.creada_en >= hoy,
                                                                  Solicitud.origen != "hoja"))
        de_todos = db.scalar(select(func.count(Solicitud.id)).where(Solicitud.creada_en >= hoy, Solicitud.origen != "hoja"))
        if usados >= _tope_diario() or de_todos >= _tope_global():
            n.mensaje(chat, textos.TOPE)
            return
        if pendiente is not None:
            pendiente.estado = "fallida"            # el profesor cambió de idea: el pedido a medias se abandona
        origen = "voz" if voz else "foto" if foto else "texto"
        medio = f"telegram:{(voz or foto)['file_id']}" if (voz or foto) else None
        solicitud = Solicitud(profesor_id=profesor.id, origen=origen, texto=texto[:2000], ruta_medio=medio, estado="recibida")
        db.add(solicitud)
        db.flush()
        solicitud.mensaje_id = n.mensaje(chat, textos.RECIBIDO)
        solicitud_id = solicitud.id
        db.commit()
    cola.encolar({"tipo": "crear_juego", "solicitud_id": solicitud_id})


# --- Hojas respondidas a mano -------------------------------------------------------------------

def _sesion_de_hojas(db, profesor: Profesor) -> Sesion | None:
    """El juego abierto al que van las hojas: el de la tanda en curso o, si no hay, el más reciente."""
    estado = profesor.estado_chat
    if estado.startswith("hojas:"):
        sesion = sesiones.buscar(db, estado.split(":")[1])
    elif estado.startswith("hoja:"):
        anterior = db.get(Solicitud, int(estado.split(":")[1]))
        sesion = sesiones.buscar(db, json.loads(anterior.datos or "{}").get("codigo", "")) if anterior else None
    else:
        sesion = None
    if sesion is not None and sesion.estado == "abierta" and sesion.juego.profesor_id == profesor.id:
        return sesion
    abiertas = _sesiones_del_profesor(db, profesor, "abierta")
    return abiertas[0] if abiertas else None


def _recibir_hoja(db, n, profesor: Profesor, chat: int, file_id: str) -> int | None:
    """Anota la foto de una hoja y devuelve la solicitud que leerá el Lector. None si no se puede recibir."""
    sesion = _sesion_de_hojas(db, profesor)
    if sesion is None:
        profesor.estado_chat = ""
        n.mensaje(chat, textos.HOJAS_SIN_SESION)
        return None
    hoy = ahora().replace(hour=0, minute=0, second=0, microsecond=0)
    leidas = db.scalar(select(func.count(Solicitud.id)).where(Solicitud.profesor_id == profesor.id, Solicitud.creada_en >= hoy,
                                                              Solicitud.origen == "hoja"))
    if leidas >= _tope_hojas():
        n.mensaje(chat, textos.TOPE_HOJAS)
        return None
    profesor.estado_chat = f"hojas:{sesion.codigo}"
    solicitud = Solicitud(profesor_id=profesor.id, origen="hoja", ruta_medio=f"telegram:{file_id}", estado="recibida",
                          datos=json.dumps({"codigo": sesion.codigo}))
    db.add(solicitud)
    db.flush()
    solicitud.mensaje_id = n.mensaje(chat, textos.LEYENDO_HOJA)
    return solicitud.id


def _corregir_hoja(db, n, profesor: Profesor, chat: int, texto: str) -> bool:
    """El profesor escribió qué corregir de la última lectura. False si ya no había nada que corregir."""
    solicitud = db.get(Solicitud, int(profesor.estado_chat.split(":")[1]))
    if solicitud is None or solicitud.profesor_id != profesor.id or solicitud.estado != "por_confirmar":
        profesor.estado_chat = ""
        return False
    datos = json.loads(solicitud.datos or "{}")
    sesion = sesiones.buscar(db, datos.get("codigo", ""))
    if sesion is None or sesion.estado != "abierta":
        profesor.estado_chat = ""
        solicitud.estado = "fallida"
        n.mensaje(chat, textos.HOJA_JUEGO_CERRADO)
        return True
    hoja = datos["hoja"]
    if not hojas.corregir(hoja, texto):
        n.mensaje(chat, textos.HOJA_NO_ENTENDI)
        return True
    solicitud.datos = json.dumps({**datos, "hoja": hoja}, ensure_ascii=False)
    profesor.estado_chat = f"hojas:{sesion.codigo}"
    n.mensaje(chat, hojas.texto(hoja, sesion), hojas.botones(hoja, solicitud.id))
    return True


def _sobre_hoja(c: dict, chat: int, quien: dict, accion: str, solicitud_id: int) -> None:
    """Guardar, corregir o descartar lo que el Lector leyó en una hoja. Nada se guarda sin este toque."""
    n = notificador()
    cerrar = None
    with sesion_db() as db:
        profesor = _profesor(db, quien, chat)
        solicitud = db.get(Solicitud, solicitud_id)
        if solicitud is None or solicitud.profesor_id != profesor.id or solicitud.origen != "hoja":
            n.responder_boton(c["id"], textos.NO_ES_TUYO)
            return
        if solicitud.estado != "por_confirmar":
            n.responder_boton(c["id"], "Esa hoja ya se atendió")
            return
        datos = json.loads(solicitud.datos or "{}")
        hoja = datos["hoja"]
        burbuja = (c.get("message") or {}).get("message_id") or solicitud.mensaje_id
        if accion == "hx":
            solicitud.estado = "descartada"
            n.responder_boton(c["id"], "Descartada")
            n.editar(chat, burbuja, textos.HOJA_DESCARTADA)
            return
        if accion == "hc":
            profesor.estado_chat = f"hoja:{solicitud.id}"
            n.responder_boton(c["id"])
            n.mensaje(chat, textos.HOJA_QUE_CORRIJO)
            return
        if not hoja["nombre"]:
            n.responder_boton(c["id"], "Falta el nombre: toca Corregir")
            return
        sesion = sesiones.buscar(db, datos.get("codigo", ""))
        try:
            if sesion is None:
                raise sesiones.SesionCerrada()
            buenas, total, todos = hojas.guardar(db, sesion, hoja)
        except sesiones.SesionCerrada:
            db.rollback()
            db.get(Solicitud, solicitud_id).estado = "fallida"
            n.responder_boton(c["id"], "Ese juego ya cerró")
            n.editar(chat, burbuja, textos.HOJA_JUEGO_CERRADO)
            return
        solicitud.estado = "guardada"
        db.commit()
        n.responder_boton(c["id"], "Guardada")
        n.editar(chat, burbuja, textos.hoja_guardada(hoja["nombre"], buenas, total))
        if sesion.mensaje_tablero_id is not None:
            actualizar_tablero(sesion)
        if todos:
            cerrar = sesion.codigo
    if cerrar:
        cola.encolar({"tipo": "cerrar_sesion", "codigo": cerrar, "por": "todos"})


# --- Comandos -----------------------------------------------------------------------------------

def _sesiones_del_profesor(db, profesor: Profesor, estado: str) -> list[Sesion]:
    return list(db.scalars(select(Sesion).join(Juego).where(Juego.profesor_id == profesor.id, Sesion.estado == estado)
                           .order_by(Sesion.id.desc())))


def _comando(comando: str, quien: dict, chat: int) -> None:
    n = notificador()
    with sesion_db() as db:
        profesor = _profesor(db, quien, chat)
        en_hojas = profesor.estado_chat.startswith(("hojas:", "hoja:"))
        if en_hojas:
            profesor.estado_chat = ""               # un comando termina la tanda de hojas
        if comando in ("/start", "/ayuda", "/help"):
            n.mensaje(chat, textos.AYUDA)
        elif comando == "/hojas":
            abiertas = _sesiones_del_profesor(db, profesor, "abierta")
            if not abiertas:
                n.mensaje(chat, textos.HOJAS_SIN_SESION)
            else:
                profesor.estado_chat = f"hojas:{abiertas[0].codigo}"
                n.mensaje(chat, textos.hojas_listo(abiertas[0].juego.titulo))
        elif comando == "/listo":
            n.mensaje(chat, textos.HOJAS_FIN if en_hojas else textos.NUEVO)
        elif comando == "/cerrar":
            abiertas = _sesiones_del_profesor(db, profesor, "abierta")
            if not abiertas:
                n.mensaje(chat, textos.SIN_SESION)
                return
            n.mensaje(chat, textos.CERRANDO)
            codigos = [s.codigo for s in abiertas]
            db.commit()
            for codigo in codigos:
                cola.encolar({"tipo": "cerrar_sesion", "codigo": codigo, "por": "profesor"})
        elif comando == "/reporte":
            cerradas = _sesiones_del_profesor(db, profesor, "cerrada")
            reporte = db.scalar(select(Reporte).where(Reporte.sesion_id == cerradas[0].id)) if cerradas else None
            if reporte is None:
                n.mensaje(chat, textos.SIN_REPORTE)
            else:
                n.documento(chat, reporte.nombre_archivo, almacen().leer(reporte.ruta), f"Reporte de «{cerradas[0].juego.titulo}»")
        elif comando == "/mis_juegos":
            texto, botones = _lista_de_juegos(db, profesor)
            n.mensaje(chat, texto, botones or None)
        elif comando == "/tablero":
            sesiones_ = _sesiones_del_profesor(db, profesor, "abierta") or _sesiones_del_profesor(db, profesor, "cerrada")
            if not sesiones_:
                n.mensaje(chat, textos.SIN_SESION)
            else:
                s = sesiones_[0]
                n.mensaje(chat, f"Código del tablero de «{s.juego.titulo}»:\n\n{s.token_tablero}\n\n"
                                "Pégalo en el panel «Tablero del profe» de Deska para ver el avance en vivo.")
        elif comando == "/borrar":
            cerradas = _sesiones_del_profesor(db, profesor, "cerrada")
            if not cerradas:
                n.mensaje(chat, "No hay un juego cerrado del que borrar datos.")
            else:
                s = cerradas[0]
                n.mensaje(chat, f"Voy a borrar los nombres y las respuestas de los alumnos de «{s.juego.titulo}» ({s.codigo}). "
                                "El Excel que ya recibiste no cambia. No se puede deshacer.",
                          [[("Sí, borrar", f"bo:{s.codigo}")]])
        else:
            n.mensaje(chat, textos.AYUDA)


# --- Botones ------------------------------------------------------------------------------------

def _boton(c: dict) -> None:
    n = notificador()
    quien, dato = c["from"], c.get("data") or ""
    chat = (c.get("message") or {}).get("chat", {}).get("id", quien["id"])
    permitidos = _permitidos()
    if permitidos and quien["id"] not in permitidos:
        n.responder_boton(c["id"], "Demostración cerrada")
        return
    accion, _, resto = dato.partition(":")
    try:
        if accion == "ed":
            solicitud_id, edad = resto.split(":")
            _poner_edad(c, chat, quien, int(solicitud_id), int(edad))
        elif accion in ("ap", "ca", "de"):
            _sobre_juego(c, chat, quien, accion, int(resto))
        elif accion == "re":
            _reutilizar(c, chat, quien, int(resto))
        elif accion == "nu":
            n.responder_boton(c["id"])
            n.mensaje(chat, textos.NUEVO)
        elif accion == "ce":
            _cerrar(c, chat, quien, resto)
        elif accion == "bo":
            _borrar(c, chat, quien, resto)
        elif accion in ("hg", "hc", "hx"):
            _sobre_hoja(c, chat, quien, accion, int(resto))
        else:
            n.responder_boton(c["id"])
    except (ValueError, KeyError):
        log.exception("Botón con datos inesperados: %r", dato)
        n.responder_boton(c["id"], "Ese botón ya no sirve")


def _poner_edad(c: dict, chat: int, quien: dict, solicitud_id: int, edad: int) -> None:
    n = notificador()
    with sesion_db() as db:
        profesor = _profesor(db, quien, chat)
        solicitud = db.get(Solicitud, solicitud_id)
        if solicitud is None or solicitud.profesor_id != profesor.id or solicitud.estado != "esperando_dato":
            n.responder_boton(c["id"], "Ese pedido ya no está esperando")
            return
        extra = json.loads(solicitud.datos or "{}")
        pedido = orquestador.normalizar({**extra.get("pedido", {}), "edad": edad})
        solicitud.datos = json.dumps({**extra, "pedido": pedido}, ensure_ascii=False)
        solicitud.estado = "recibida"
        n.responder_boton(c["id"], f"{edad} años")
        n.editar(chat, solicitud.mensaje_id, f"{edad} años, entendido. Estoy armando el juego…")
    cola.encolar({"tipo": "crear_juego", "solicitud_id": solicitud_id})


def _sobre_juego(c: dict, chat: int, quien: dict, accion: str, juego_id: int) -> None:
    n = notificador()
    with sesion_db() as db:
        profesor = _profesor(db, quien, chat)
        juego = db.get(Juego, juego_id)
        if juego is None or juego.profesor_id != profesor.id:
            n.responder_boton(c["id"], textos.NO_ES_TUYO)
            return
        if juego.estado != "en_revision":
            n.responder_boton(c["id"], textos.YA_NO_SE_PUEDE)
            return
        if accion == "de":
            juegos.descartar(db, juego)
            n.responder_boton(c["id"], "Descartado")
            n.mensaje(chat, textos.DESCARTADO)
            return
        if accion == "ca":
            profesor.estado_chat = f"cambio:{juego.id}"
            n.responder_boton(c["id"])
            n.mensaje(chat, textos.QUE_CAMBIO)
            return
        # Aprobar: se publica y se abre la sesión
        pedido = json.loads(db.get(Solicitud, juego.solicitud_id).datos or "{}").get("pedido", {}) if juego.solicitud_id else {}
        sesion = juegos.publicar(db, juego, minutos=pedido.get("minutos"), esperados=pedido.get("alumnos_esperados"))
        refuerzo = db.scalar(select(Refuerzo).where(Refuerzo.juego_id == juego.id))
        if refuerzo is not None:
            refuerzo.estado = "publicado"
        n.responder_boton(c["id"], "Publicado")
        codigo = _entregar(n, chat, juego, sesion, pedido.get("minutos"))
    cola.encolar({"tipo": "hacer_hoja", "codigo": codigo})


def _entregar(n, chat: int, juego: Juego, sesion: Sesion, minutos: int | None) -> str:
    """Le muestra al profesor el enlace, el QR y el tablero de una sesión recién abierta."""
    texto = textos.publicado(juego.titulo, enlace_juego(sesion.codigo), sesion.codigo,
                             f"{config().url_publica}/hoja/{sesion.codigo}", minutos, juego.modo == "salon")
    n.foto(chat, qr_png(sesion.codigo), texto)
    sesion.mensaje_tablero_id = n.mensaje(chat, _texto_tablero(sesion), [[("Cerrar y ver las notas", f"ce:{sesion.codigo}")]])
    return sesion.codigo


def _reutilizar(c: dict, chat: int, quien: dict, juego_id: int) -> None:
    """Abre una sesión nueva de un juego que el profesor ya aprobó: otro código, otro QR y resultados aparte."""
    n = notificador()
    with sesion_db() as db:
        profesor = _profesor(db, quien, chat)
        juego = db.get(Juego, juego_id)
        if juego is None or juego.profesor_id != profesor.id:
            n.responder_boton(c["id"], textos.NO_ES_TUYO)
            return
        if juego.estado not in ("publicado", "cerrado"):
            n.responder_boton(c["id"], textos.YA_NO_SE_PUEDE)
            return
        sesion = juegos.publicar(db, juego)                  # sin hora límite: queda abierta hasta que la cierres
        n.responder_boton(c["id"], "Abierto de nuevo")
        codigo = _entregar(n, chat, juego, sesion, None)
    cola.encolar({"tipo": "hacer_hoja", "codigo": codigo})


def _lista_de_juegos(db, profesor: Profesor) -> tuple[str, list]:
    """El texto y los botones de /mis_juegos: los 8 juegos más recientes que el profesor aprobó."""
    filas = list(db.scalars(select(Juego).where(Juego.profesor_id == profesor.id, Juego.estado.in_(("publicado", "cerrado")))
                            .order_by(Juego.id.desc()).limit(8)))
    if not filas:
        return textos.SIN_JUEGOS, []
    lineas, botones = ["Tus juegos, del más reciente al más antiguo:", ""], []
    for i, juego in enumerate(filas, 1):
        abiertas = sum(1 for s in juego.sesiones if s.estado == "abierta")
        veces = len(juego.sesiones)
        estado = f"abierto ahora ({abiertas})" if abiertas else f"jugado {veces} {'vez' if veces == 1 else 'veces'}"
        lineas.append(f"{i}. «{juego.titulo}» · {juego.categoria} · {juego.creado_en:%d/%m} · {estado}")
        botones.append([(f"Reutilizar {i}", f"re:{juego.id}")])
    lineas += ["", "Con «Reutilizar» abro el mismo juego otra vez, con un código y un QR nuevos, para otro grupo. "
                   "Los resultados de cada grupo quedan separados. O pídeme uno nuevo cuando quieras."]
    botones.append([("Crear uno nuevo", "nu:")])
    return "\n".join(lineas), botones


def _texto_tablero(sesion: Sesion) -> str:
    estado = tablero_mod.estado(datos_mod.de_sesion(sesion))
    if not estado["participantes"]:
        return f"{estado['titulo']}\nAún no entra nadie. Aquí verás el avance en vivo."
    return tablero_mod.texto(estado)


_ultimo_tablero: dict[int, float] = {}


def actualizar_tablero(sesion: Sesion) -> None:
    """La burbuja del chat con el avance. La llama la API cada vez que un alumno termina.

    Cuando terminan muchos a la vez no se edita por cada uno (Telegram lo limita y el alumno
    no debe esperar por el chat): una vez cada dos segundos, y siempre cuando ya terminaron todos.
    """
    chat = sesion.juego.profesor.telegram_chat_id
    if chat is None or sesion.mensaje_tablero_id is None:
        return
    faltan = any(not any(i.completo for i in p.intentos) for p in sesion.participantes)
    if faltan and time.monotonic() - _ultimo_tablero.get(sesion.id, 0) < 2:
        return
    _ultimo_tablero[sesion.id] = time.monotonic()
    try:
        botones = [[("Cerrar y ver las notas", f"ce:{sesion.codigo}")]] if sesion.estado == "abierta" else None
        notificador().editar(chat, sesion.mensaje_tablero_id, _texto_tablero(sesion), botones)
    except Exception:
        log.exception("No se pudo actualizar el tablero del chat")      # el chat nunca frena al alumno


def _cerrar(c: dict, chat: int, quien: dict, codigo: str) -> None:
    n = notificador()
    with sesion_db() as db:
        profesor = _profesor(db, quien, chat)
        sesion = sesiones.buscar(db, codigo)
        if sesion is None or sesion.juego.profesor_id != profesor.id:
            n.responder_boton(c["id"], textos.NO_ES_TUYO)
            return
        if sesion.estado != "abierta":
            n.responder_boton(c["id"], "Ya estaba cerrado")
            return
        n.responder_boton(c["id"], "Cerrando")
        n.mensaje(chat, textos.CERRANDO)
    cola.encolar({"tipo": "cerrar_sesion", "codigo": codigo, "por": "profesor"})


def _borrar(c: dict, chat: int, quien: dict, codigo: str) -> None:
    """Borra nombres y respuestas de una sesión cerrada. El reporte ya entregado no se toca."""
    n = notificador()
    with sesion_db() as db:
        profesor = _profesor(db, quien, chat)
        sesion = sesiones.buscar(db, codigo)
        if sesion is None or sesion.juego.profesor_id != profesor.id or sesion.estado != "cerrada":
            n.responder_boton(c["id"], textos.NO_ES_TUYO)
            return
        participantes = [p.id for p in sesion.participantes]
        intentos = list(db.scalars(select(Intento.id).where(Intento.participante_id.in_(participantes)))) if participantes else []
        if intentos:
            db.query(Respuesta).filter(Respuesta.intento_id.in_(intentos)).delete(synchronize_session=False)
            db.query(Intento).filter(Intento.id.in_(intentos)).delete(synchronize_session=False)
        if participantes:
            db.query(Participante).filter(Participante.id.in_(participantes)).delete(synchronize_session=False)
        n.responder_boton(c["id"], "Borrado")
        n.mensaje(chat, f"Listo. Borré los datos de {len(participantes)} participantes de la sesión {codigo}.")
