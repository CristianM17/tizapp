"""El orden de los agentes. Cada agente decide dentro de su paso; el camino lo lleva este código.

    pedido -> Orquestador -> Pedagogo -> Validador (a ciegas) -> Constructor -> Probador -> profesor

Cada paso deja su resultado en el almacén (solicitudes/<id>/<paso>.json). Si el trabajo se corta
(un tiempo límite, un reinicio) y la cola lo vuelve a entregar, continúa desde el último paso
guardado en lugar de volver a pagarle al modelo por lo que ya está hecho.
"""
import json
import logging

from sqlalchemy import select

from tizapp.agents import analista, constructor, lector, modelo, orquestador, pedagogo, probador, refuerzo, validador, voz
from tizapp.agents.bitacora import Bitacora
from tizapp.almacen import almacen
from tizapp.config import config
from tizapp.db import sesion_db
from tizapp.db.modelos import Juego, Refuerzo, Solicitud, ahora
from tizapp.notificador import notificador
from tizapp.report import analisis as calculo, datos as datos_mod
from tizapp.servicios import hojas, juegos, sesiones

log = logging.getLogger("tizapp.agentes")
RONDAS_DE_CORRECCION = 2
REFUERZOS_POR_SESION = 2


# --- Lo que cada paso deja guardado -------------------------------------------------------------

def _ruta(solicitud_id: int, paso: str) -> str:
    return f"solicitudes/{solicitud_id}/{paso}.json"


def _hecho(solicitud_id: int, paso: str):
    ruta = _ruta(solicitud_id, paso)
    return json.loads(almacen().leer(ruta)) if almacen().existe(ruta) else None


def _dejar(solicitud_id: int, paso: str, resultado) -> None:
    almacen().guardar(_ruta(solicitud_id, paso), json.dumps(resultado, ensure_ascii=False).encode("utf-8"))


def _datos(solicitud: Solicitud) -> dict:
    return json.loads(solicitud.datos or "{}")


def _marcar(solicitud_id: int, estado: str | None = None, paso: str | None = None, **datos) -> None:
    with sesion_db() as db:
        solicitud = db.get(Solicitud, solicitud_id)
        if estado:
            solicitud.estado = estado
        if paso is not None:
            solicitud.paso_actual = paso
        if datos:
            solicitud.datos = json.dumps({**_datos(solicitud), **datos}, ensure_ascii=False)


# --- Textos para el profesor --------------------------------------------------------------------

def _numero(n: float) -> str:
    return str(int(n)) if float(n).is_integer() else str(n).replace(".", ",")


def _lista(nombres: list[str]) -> str:
    return nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]


def texto_vista_previa(juego: dict, prueba: dict, para_grupo: dict | None = None) -> str:
    meta, val = juego["meta"], juego["validacion"]["validador"]
    preguntas = sum(len(n["preguntas"]) for n in juego["niveles"])
    escala = meta["escala"]
    lineas = []
    if para_grupo:
        lineas.append(f"Propongo un refuerzo para {_lista(para_grupo['alumnos'])}: «{meta['titulo']}»")
        lineas.append(f"Por qué: {para_grupo['nombre']}.")
    else:
        lineas.append(f"Tu juego está listo para que lo revises: «{meta['titulo']}»")
    tipo = "refuerzo con pistas" if meta["categoria"] == "refuerzo" else "evaluación"
    donde = "por equipos en una pantalla" if meta["modo"] == "salon" else "cada niño en su celular"
    lineas.append(f"{preguntas} preguntas en {len(juego['niveles'])} niveles · {meta['edad']} años · {tipo} · {donde}")
    if meta["categoria"] == "evaluacion":
        lineas.append(f"Notas de {_numero(escala['min'])} a {_numero(escala['max'])}; se aprueba con {_numero(escala['aprueba'])}.")
    lineas.append("Temas: " + ", ".join(meta["subtemas"]) + ".")
    lineas.append("")
    lineas.append(f"Revisión: el Validador resolvió las {val['total']} preguntas sin ver las respuestas y coincidió en {val['coinciden']}.")
    if prueba["como"] == "agente":
        lineas.append("El Probador lo jugó completo en un celular." if prueba["ok"] else "El Probador lo jugó en un celular y encontró algo:")
    elif prueba["como"] == "recorrido fijo":
        lineas.append("Se recorrió completo en un navegador." if prueba["ok"] else "Al recorrerlo en un navegador apareció algo:")
    else:
        lineas.append("No se pudo abrir un navegador para probarlo; se comprobó su estructura.")
    for fallo in prueba["fallos"][:4]:
        lineas.append(f"· {fallo}")
    if val["dudosas"]:
        numeros = ", ".join(d[1:] for d in val["dudosas"])
        lineas.append(f"Revisa tú la pregunta {numeros}: los agentes no llegaron a un acuerdo sobre su respuesta.")
    return "\n".join(lineas)


def botones_vista_previa(juego_id: int, token: str, refuerzo_: bool = False) -> list:
    enlace = f"{config().url_publica}/vista/{token}"
    filas = [[("Ver el juego", enlace)]] if enlace.startswith("https://") else []
    filas.append([("Aprobar refuerzo" if refuerzo_ else "Aprobar", f"ap:{juego_id}"), ("Cambiar algo", f"ca:{juego_id}")])
    filas.append([("Descartar", f"de:{juego_id}")])
    return filas


# --- Crear un juego -----------------------------------------------------------------------------

class _Detenido(Exception):
    """El flujo paró a propósito: falta un dato del profesor o el mensaje no era un pedido."""


def _entrada(sol: dict, bit: Bitacora) -> tuple[str, bytes | None]:
    """El texto del pedido y, si la hubo, la foto. Un audio se transcribe aquí."""
    texto, imagen = sol["texto"], None
    medio = sol["ruta_medio"] or ""
    if sol["origen"] == "voz" and not texto:
        with bit.paso("Oído") as paso:
            texto = voz.transcribir(notificador().archivo(medio.removeprefix("telegram:")), sol["id"])
            paso.resumen = f"transcribí tu audio: «{texto[:140]}»"
        with sesion_db() as db:
            db.get(Solicitud, sol["id"]).texto = texto
    elif sol["origen"] == "foto" and medio:
        ruta = f"medios/{sol['id']}/foto.jpg"
        if not almacen().existe(ruta):
            almacen().guardar(ruta, notificador().archivo(medio.removeprefix("telegram:")))
        imagen = almacen().leer(ruta)
    return texto, imagen


def _decir(chat, bit: Bitacora, texto: str, botones=None) -> None:
    """Reemplaza la burbuja de bitácora por un mensaje para el profesor."""
    if bit.mensaje_id:
        notificador().editar(chat, bit.mensaje_id, texto, botones)
    else:
        notificador().mensaje(chat, texto, botones)


def _preguntar_lo_que_falta(sol: dict, pedido: dict, bit: Bitacora) -> None:
    falta = orquestador.falta(pedido)
    _marcar(sol["id"], estado="esperando_dato", pedido=pedido)
    if "tema" in falta:
        texto = "Para armar tu juego me falta saber el tema. ¿Sobre qué quieres evaluar a tus alumnos?"
        botones = None
    else:
        texto = f"Voy a armar un juego de {pedido['tema']}. ¿Qué edad tienen tus alumnos?"
        edades = [6, 7, 8, 9, 10, 11, 12, 13]
        botones = [[(f"{e} años", f"ed:{sol['id']}:{e}") for e in edades[i:i + 4]] for i in (0, 4)]
    _decir(sol["chat"], bit, texto, botones)
    raise _Detenido


def _validar(sol_id: int, pedido: dict, propuesta: dict, bit: Bitacora) -> tuple[dict, list[int]]:
    """El Validador resuelve a ciegas; lo que no coincide vuelve al Pedagogo, hasta dos veces."""
    solo = None
    for ronda in range(RONDAS_DE_CORRECCION + 1):
        with bit.paso("Validador") as paso:
            forma = constructor.revisar_forma(propuesta)
            observaciones, uso = validador.resolver(propuesta, pedido["edad"], solo)
            paso.sumar(uso)
            por_numero = {o["numero"]: o for o in observaciones}
            por_numero.update({o["numero"]: o for o in forma})        # un problema de forma pesa más
            observaciones = sorted(por_numero.values(), key=lambda o: o["numero"])
            revisadas = len(solo) if solo else len(propuesta["preguntas"])
            if not observaciones:
                paso.resumen = (f"resolví las {revisadas} preguntas sin ver las respuestas y coinciden todas" if ronda == 0
                                else f"volví a resolver las {revisadas} corregidas y ahora coinciden")
            else:
                numeros = ", ".join(str(o["numero"]) for o in observaciones)
                paso.resumen = f"no estoy de acuerdo con la pregunta {numeros}: {observaciones[0]['problema'][:140]}"
        if not observaciones:
            return propuesta, []
        if ronda == RONDAS_DE_CORRECCION:
            break
        with bit.paso("Pedagogo") as paso:
            propuesta, uso = pedagogo.corregir(pedido, propuesta, observaciones)
            paso.sumar(uso)
            paso.resumen = f"reescribí la pregunta {', '.join(str(o['numero']) for o in observaciones)}"
        _dejar(sol_id, "propuesta", propuesta)
        solo = [o["numero"] for o in observaciones]
    # Sin acuerdo tras dos correcciones: lo que no se puede armar se quita; lo demás lo decide el profesor.
    rotas = {o["numero"] for o in constructor.revisar_forma(propuesta)}
    dudosas = [o["numero"] for o in observaciones if o["numero"] not in rotas]
    if rotas:
        conservar = [n for n in range(1, len(propuesta["preguntas"]) + 1) if n not in rotas]
        if len(conservar) < 3:
            raise modelo.PasoFallido("Quedaron menos de tres preguntas utilizables")
        numero_nuevo = {viejo: nuevo for nuevo, viejo in enumerate(conservar, 1)}
        propuesta["preguntas"] = [propuesta["preguntas"][n - 1] for n in conservar]
        dudosas = [numero_nuevo[n] for n in dudosas]
        _dejar(sol_id, "propuesta", propuesta)
    return propuesta, dudosas


def _construir_y_registrar(sol: dict, pedido: dict, propuesta: dict, dudosas: list[int], bit: Bitacora, extra: dict) -> tuple[int, str, dict]:
    """Arma y registra el borrador. Deja `propuesta` en el orden de juego: desde aquí el número de
    una pregunta es el mismo en la propuesta, en el game.json y en la pantalla."""
    origen = {"tipo": sol["origen"], "refuerzo_de": None}
    if extra.get("refuerzo"):
        origen = {"tipo": sol["origen"], "refuerzo_de": extra["refuerzo"]["sesion"], "grupo": extra["refuerzo"]["nombre"][:80]}
    with bit.paso("Constructor") as paso:
        juego, armado, uso = constructor.construir(pedido, propuesta, origen, dudosas)
        paso.sumar(uso)
        with sesion_db() as db:
            solicitud = db.get(Solicitud, sol["id"])
            fila = juegos.registrar_borrador(db, solicitud.profesor, juego, solicitud)
            juego_id, token = fila.id, fila.token_vista_previa
        paso.resumen = (f"armé «{juego['meta']['titulo']}» en {len(juego['niveles'])} niveles, "
                        f"con {armado['mascota']} en {armado['escenario']}; cumple el contrato")
    en_juego = {viejo: nuevo for nuevo, viejo in enumerate(armado["orden"], 1)}
    propuesta["preguntas"] = [propuesta["preguntas"][n - 1] for n in armado["orden"]]
    _dejar(sol["id"], "propuesta", propuesta)
    _dejar(sol["id"], "validado", {"dudosas": sorted(en_juego[n] for n in dudosas if n in en_juego)})
    return juego_id, token, juego


def _probar(juego_id: int, token: str, edad: int, bit: Bitacora, con_agente: bool = True) -> dict:
    with bit.paso("Probador") as paso:
        prueba, uso = probador.probar(token, edad, con_agente)
        paso.sumar(uso)
        with sesion_db() as db:
            juegos.anotar_prueba(db.get(Juego, juego_id), prueba)
        if prueba["como"] == "sin navegador":
            paso.resumen = "no pude abrir un navegador; comprobé la estructura del juego"
        elif prueba["ok"]:
            paso.resumen = "lo jugué completo en un celular y funciona" if prueba["como"] == "agente" else "lo recorrí completo en un navegador y funciona"
        else:
            paso.resumen = "lo jugué y encontré: " + prueba["fallos"][0][:160]
    return prueba


def _armar(sol: dict, bit: Bitacora) -> None:
    sol_id, extra = sol["id"], sol["datos"]
    listo = _hecho(sol_id, "listo")
    if listo:                                   # una entrega repetida de la cola: ya se le mostró al profesor
        return

    # 1. Orquestador (un refuerzo o un cambio ya traen el pedido interpretado)
    pedido = extra.get("pedido") if not orquestador.falta(extra.get("pedido") or {}) and not extra.get("respuesta_extra") else None
    if pedido is None:
        texto, imagen = _entrada(sol, bit)
        with bit.paso("Orquestador") as paso:
            previo = extra.get("pedido")
            mensaje = texto if not extra.get("respuesta_extra") else f"{texto}\n\nRespuesta posterior del profesor: {extra['respuesta_extra']}"
            pedido, uso = orquestador.interpretar(mensaje, imagen, previo=previo)
            paso.sumar(uso)
            if not pedido["es_pedido"]:
                paso.resumen = "esto no es un pedido de juego"
            elif orquestador.falta(pedido):
                paso.resumen = "entendí el pedido, pero falta " + " y ".join("el tema" if f == "tema" else "la edad" for f in orquestador.falta(pedido))
            else:
                tipo = "refuerzo" if pedido["categoria"] == "refuerzo" else "evaluación"
                paso.resumen = (f"{tipo} de {pedido['tema']} para {pedido['edad']} años, {pedido['cantidad_preguntas']} preguntas"
                                + (", por equipos en pantalla" if pedido["modo"] == "salon" else ""))
        if not pedido["es_pedido"]:
            _marcar(sol_id, estado="lista")
            respuesta = pedido["respuesta"] or "Cuéntame qué tema quieres evaluar y la edad de tus alumnos, y armo el juego."
            _decir(sol["chat"], bit, respuesta)
            raise _Detenido
        if orquestador.falta(pedido):
            _preguntar_lo_que_falta(sol, pedido, bit)
        _marcar(sol_id, estado="en_proceso", pedido=pedido, respuesta_extra="")

    # 2. Pedagogo
    propuesta = _hecho(sol_id, "propuesta")
    if propuesta is None:
        with bit.paso("Pedagogo") as paso:
            anterior = _hecho(extra["cambio_de"], "propuesta") if extra.get("cambio_de") else None
            propuesta, uso = pedagogo.escribir(pedido, plan=extra.get("plan"), errores=extra.get("errores"),
                                               anterior=anterior, instruccion=extra.get("instruccion"))
            paso.sumar(uso)
            propuesta["preguntas"] = propuesta["preguntas"][:12]
            paso.resumen = (f"apliqué tu cambio; quedaron {len(propuesta['preguntas'])} preguntas" if extra.get("instruccion")
                            else f"escribí {len(propuesta['preguntas'])} preguntas sobre {', '.join(propuesta['subtemas'][:4])}")
        _dejar(sol_id, "propuesta", propuesta)

    # 3. Validador, con el Pedagogo corrigiendo lo que no coincide
    validado = _hecho(sol_id, "validado")
    if validado is None:
        propuesta, dudosas = _validar(sol_id, pedido, propuesta, bit)
        validado = {"dudosas": dudosas}
        _dejar(sol_id, "propuesta", propuesta)
        _dejar(sol_id, "validado", validado)

    # 4. Constructor
    borrador = _hecho(sol_id, "borrador")
    if borrador is None:
        juego_id, token, juego = _construir_y_registrar(sol, pedido, propuesta, validado["dudosas"], bit, extra)
        borrador = {"juego_id": juego_id, "token": token}
        _dejar(sol_id, "borrador", borrador)

    # 5. Probador. Si objeta preguntas, el Pedagogo las corrige una vez y se vuelve a armar.
    prueba = _hecho(sol_id, "prueba")
    if prueba is None:
        prueba = _probar(borrador["juego_id"], borrador["token"], pedido["edad"], bit)
        objetadas = [o for o in probador.preguntas_objetadas(prueba["fallos"]) if 1 <= o["numero"] <= len(propuesta["preguntas"])]
        if objetadas:
            with bit.paso("Pedagogo") as paso:
                propuesta, uso = pedagogo.corregir(pedido, propuesta, objetadas)
                paso.sumar(uso)
                paso.resumen = f"corregí la pregunta {', '.join(str(o['numero']) for o in objetadas)} con lo que encontró el Probador"
            _dejar(sol_id, "propuesta", propuesta)
            propuesta, dudosas = _validar(sol_id, pedido, propuesta, bit)
            with sesion_db() as db:
                juegos.descartar(db, db.get(Juego, borrador["juego_id"]))
            juego_id, token, _ = _construir_y_registrar(sol, pedido, propuesta, dudosas, bit, extra)
            borrador = {"juego_id": juego_id, "token": token}
            _dejar(sol_id, "propuesta", propuesta)
            _dejar(sol_id, "borrador", borrador)
            prueba = _probar(juego_id, token, pedido["edad"], bit, con_agente=False)
        _dejar(sol_id, "prueba", prueba)

    # 6. Al profesor: vista previa, advertencias y botones
    with sesion_db() as db:
        fila = db.get(Juego, borrador["juego_id"])
        juego, _, _ = juegos.cargar(fila)
        grupo = extra.get("refuerzo")
        if grupo:
            db.add(Refuerzo(sesion_id=grupo["sesion_id"], juego_id=fila.id, grupo=grupo["nombre"][:120], estado="propuesto"))
    texto = texto_vista_previa(juego, prueba, grupo)
    enlace = f"{config().url_publica}/vista/{borrador['token']}"
    if not enlace.startswith("https://"):
        texto += f"\n\nVista previa: {enlace}"
    botones = botones_vista_previa(borrador["juego_id"], borrador["token"], bool(grupo))
    captura = next((c for c in prueba.get("capturas", []) if c.endswith("pregunta.png")), None)
    bit.encabezado = "Así se armó:"
    bit.mostrar()
    enviado = False
    if captura and len(texto) <= 1000:
        try:
            notificador().foto(sol["chat"], almacen().leer(captura), texto, botones)
            enviado = True
        except Exception:
            log.exception("No se pudo enviar la captura; la vista previa va como texto")
    if not enviado:
        notificador().mensaje(sol["chat"], texto, botones)
    _dejar(sol_id, "listo", {"juego_id": borrador["juego_id"]})
    _marcar(sol_id, estado="lista", paso="listo")


def crear_juego(solicitud_id: int) -> None:
    """El trabajo completo de una solicitud. Se puede entregar dos veces sin repetir pasos."""
    with sesion_db() as db:
        solicitud = db.get(Solicitud, solicitud_id)
        if solicitud is None:
            raise ValueError(f"No existe la solicitud {solicitud_id}")
        if solicitud.estado in ("lista", "fallida"):
            return
        sol = {"id": solicitud.id, "origen": solicitud.origen, "texto": solicitud.texto, "ruta_medio": solicitud.ruta_medio,
               "chat": solicitud.profesor.telegram_chat_id, "mensaje": solicitud.mensaje_id, "datos": _datos(solicitud)}
    es_refuerzo = bool(sol["datos"].get("refuerzo"))
    bit = Bitacora(sol["id"], sol["chat"], sol["mensaje"], "Armando un refuerzo…" if es_refuerzo else "Armando tu juego…")
    if not modelo.disponible():
        _marcar(sol["id"], estado="fallida")
        notificador().mensaje(sol["chat"], "Todavía no puedo armar juegos: falta configurar la clave del modelo en el servidor.")
        return
    ultimo_error = None
    for intento in range(2):
        try:
            _armar(sol, bit)
            return
        except _Detenido:
            return
        except voz.SinTranscripcion as e:
            _marcar(sol["id"], estado="fallida")
            notificador().mensaje(sol["chat"], f"No pude oír el audio: {e} Escríbeme el pedido en texto y lo armo.")
            return
        except Exception as e:                      # un paso falló: se reintenta una vez desde lo guardado
            ultimo_error = e
            log.exception("Falló el armado de la solicitud %s (intento %d)", sol["id"], intento + 1)
    _marcar(sol["id"], estado="fallida")
    notificador().mensaje(sol["chat"], "No logré armar un juego confiable con ese pedido, así que prefiero no entregarte uno dudoso. "
                                       "Prueba a decírmelo de otra forma: tema, edad de los niños y cuántas preguntas.")
    log.error("Solicitud %s fallida: %s", sol["id"], ultimo_error)


# --- Leer una hoja respondida a mano ---------------------------------------------------------------

def leer_hoja(solicitud_id: int) -> None:
    """De la foto de una hoja a la lectura que el profesor confirma. Aquí no se guarda ninguna respuesta."""
    with sesion_db() as db:
        solicitud = db.get(Solicitud, solicitud_id)
        if solicitud is None:
            raise ValueError(f"No existe la solicitud {solicitud_id}")
        if solicitud.estado != "recibida":
            return
        sol = {"id": solicitud.id, "medio": solicitud.ruta_medio or "", "chat": solicitud.profesor.telegram_chat_id,
               "mensaje": solicitud.mensaje_id, "codigo": _datos(solicitud).get("codigo", "")}
    bit = Bitacora(sol["id"], sol["chat"], sol["mensaje"], "Leyendo la hoja…")

    def terminar(texto: str) -> None:
        _marcar(sol["id"], estado="fallida")
        _decir(sol["chat"], bit, texto)

    if not modelo.disponible():
        return terminar("Todavía no puedo leer hojas: falta configurar la clave del modelo en el servidor.")
    with sesion_db() as db:
        sesion = sesiones.buscar(db, sol["codigo"])
        if sesion is None or sesion.estado != "abierta":
            return terminar("Ese juego ya cerró, así que no puedo sumarle esta hoja.")
        preguntas = hojas.preguntas_de(sesion)
    try:
        ruta = f"medios/{sol['id']}/hoja.jpg"
        if not almacen().existe(ruta):
            almacen().guardar(ruta, notificador().archivo(sol["medio"].removeprefix("telegram:")))
        with bit.paso("Lector") as paso:
            lectura, uso = lector.leer(almacen().leer(ruta), preguntas)
            paso.sumar(uso)
            hoja = hojas.acomodar(lectura, preguntas)
            claras = sum(1 for r in hoja["respuestas"] if r is not None)
            paso.resumen = (f"leí la hoja de {hoja['nombre'] or 'un alumno sin nombre legible'}: {claras} de {len(preguntas)} "
                            "respuestas claras") if lectura["es_hoja"] else "la foto no es una hoja de Tizapp"
    except Exception:
        log.exception("No se pudo leer la hoja de la solicitud %s", sol["id"])
        return terminar("No logré leer esa foto. Tómala de nuevo, con buena luz y la hoja completa, y mándamela otra vez.")
    if not lectura["es_hoja"]:
        return terminar("Esa foto no parece una hoja de Tizapp. Mándame la hoja impresa completa, con el código que trae arriba. "
                        "Si lo que quieres es un juego nuevo a partir de esa página, escribe /listo y vuelve a enviarla.")
    with sesion_db() as db:
        sesion = sesiones.buscar(db, sol["codigo"])
        texto, botones = hojas.texto(hoja, sesion), hojas.botones(hoja, sol["id"])
    _marcar(sol["id"], estado="por_confirmar", hoja=hoja)
    _decir(sol["chat"], bit, texto, botones)


# --- Cerrar una sesión: notas, análisis, Excel y refuerzos ----------------------------------------

def cerrar_sesion(codigo: str, por: str = "profesor", reenviar: bool = False) -> None:
    """Cierra, calcula las notas (código), pide el análisis (agente) y entrega el Excel."""
    with sesion_db() as db:
        sesion = sesiones.buscar(db, codigo)
        if sesion is None:
            raise ValueError(f"No existe la sesión {codigo}")
        ya_cerrada = sesion.estado == "cerrada"
        reporte = sesiones.cerrar(db, sesion, por)
        if ya_cerrada and reporte.enviado_en and not reenviar:
            return
        datos = datos_mod.de_sesion(sesion)
        chat, sesion_id, profesor_id = sesion.juego.profesor.telegram_chat_id, sesion.id, sesion.juego.profesor_id
        primera_vez = reporte.enviado_en is None

    if not datos["participantes"]:
        notificador().mensaje(chat, f"Cerré «{datos['juego']['titulo']}». Nadie alcanzó a jugar, así que no hay notas que reportar.")
        with sesion_db() as db:
            sesiones.cerrar(db, sesiones.buscar(db, codigo), por).enviado_en = ahora()
        return

    analisis, grupos = analista.sin_modelo(datos)
    if primera_vez and modelo.disponible():
        bit = Bitacora(None, None, None, "")
        try:
            with bit.paso("Analista") as paso:
                analisis, grupos, uso = analista.analizar(datos)
                paso.sumar(uso)
                paso.resumen = f"leí las respuestas de {len(datos['participantes'])} participantes de la sesión {codigo}"
        except Exception:
            log.exception("El Analista falló; el reporte sale con el cálculo directo")

    with sesion_db() as db:
        sesion = sesiones.buscar(db, codigo)
        reporte = sesiones.cerrar(db, sesion, por, analisis=analisis if primera_vez else None)
        texto = calculo.texto_resumen(datos)
        if analisis.get("resumen"):
            texto += "\n\n" + analisis["resumen"]
        notificador().documento(chat, reporte.nombre_archivo, almacen().leer(reporte.ruta), texto)
        reporte.enviado_en = ahora()

    # Refuerzo: solo tras una evaluación, y solo la primera vez que se entrega el reporte
    if primera_vez and datos["juego"]["categoria"] == "evaluacion" and modelo.disponible() and grupos:
        from tizapp import cola

        for grupo in grupos[:REFUERZOS_POR_SESION]:
            with sesion_db() as db:
                solicitud = Solicitud(
                    profesor_id=profesor_id, origen="texto", texto=f"Refuerzo de {grupo['subtema']} tras la sesión {codigo}",
                    estado="recibida",
                    datos=json.dumps({"refuerzo": {"sesion": codigo, "sesion_id": sesion_id, **grupo}}, ensure_ascii=False),
                )
                db.add(solicitud)
                db.flush()
                solicitud_id = solicitud.id
            cola.encolar({"tipo": "crear_refuerzo", "solicitud_id": solicitud_id})


def crear_refuerzo(solicitud_id: int) -> None:
    """El agente de Refuerzo decide el plan; después el juego recorre el mismo camino que cualquier otro."""
    with sesion_db() as db:
        solicitud = db.get(Solicitud, solicitud_id)
        if solicitud is None or solicitud.estado in ("lista", "fallida"):
            return
        extra = _datos(solicitud)
        sesion = sesiones.buscar(db, extra["refuerzo"]["sesion"])
        datos = datos_mod.de_sesion(sesion)
    grupo = extra["refuerzo"]
    if "plan" not in extra:
        del_grupo = {g["subtema"]: g for g in calculo.grupos_de_refuerzo(datos)}.get(grupo["subtema"], {})
        errores = del_grupo.get("errores", [])
        juego = datos["juego"]
        try:
            with Bitacora(solicitud_id, None, None, "").paso("Refuerzo") as paso:
                plan, uso = refuerzo.planear(juego, grupo, errores)
                paso.sumar(uso)
                paso.resumen = f"para {_lista(grupo['alumnos'])}: {plan['objetivo'][:160]}"
        except Exception:
            log.exception("El agente de Refuerzo falló para la sesión %s", grupo["sesion"])
            _marcar(solicitud_id, estado="fallida")
            return
        pedido = orquestador.normalizar({
            "es_pedido": True, "respuesta": "", "tema": juego["tema"], "edad": juego["edad"], "categoria": "refuerzo",
            "modo": "individual", "cantidad_preguntas": plan["cantidad_preguntas"], "minutos": None, "alumnos_esperados": len(grupo["alumnos"]),
            "subtemas": [grupo["subtema"]], "indicaciones": f"Título sugerido: {plan['titulo']}",
            "escala_min": juego["escala"]["min"], "escala_max": juego["escala"]["max"], "escala_aprueba": juego["escala"]["aprueba"],
        })
        _marcar(solicitud_id, pedido=pedido, plan=plan, errores=errores)
    crear_juego(solicitud_id)
