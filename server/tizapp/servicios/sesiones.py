"""Sesiones: quién entra, qué responde y cómo se cierra. Aquí corrige el servidor."""
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from tizapp import contrato
from tizapp.almacen import almacen
from tizapp.db.modelos import Intento, Participante, Reporte, Respuesta, Sesion, ahora
from tizapp.report import datos as datos_mod
from tizapp.report import excel
from tizapp.report.notas import turnos
from tizapp.servicios import juegos

MAX_NOMBRE = 40
MAX_EQUIPOS = 6


class SesionCerrada(Exception):
    pass


def buscar(db: Session, codigo: str) -> Sesion | None:
    return db.scalar(select(Sesion).where(Sesion.codigo == codigo.strip().upper()))


def por_token_tablero(db: Session, token: str) -> Sesion | None:
    return db.scalar(select(Sesion).where(Sesion.token_tablero == token))


def intento_por_token(db: Session, sesion: Sesion, token: str) -> Intento | None:
    return db.scalar(
        select(Intento).join(Participante).where(Intento.token == token, Participante.sesion_id == sesion.id)
    )


def _limpio(nombre: str) -> str:
    return " ".join(nombre.split())[:MAX_NOMBRE]


def _nuevo_intento(db: Session, participante: Participante) -> Intento:
    intento = Intento(participante_id=participante.id, token=secrets.token_urlsafe(18))
    db.add(intento)
    db.flush()
    return intento


def _participante(db: Session, sesion: Sesion, nombre: str, tipo: str, orden: int = 0) -> Participante:
    clave = nombre.casefold()
    fila = db.scalar(select(Participante).where(Participante.sesion_id == sesion.id, Participante.clave == clave))
    if fila is None:
        fila = Participante(sesion_id=sesion.id, nombre=nombre, clave=clave, tipo=tipo, orden=orden)
        db.add(fila)
        db.flush()
    return fila


def registrar_alumno(db: Session, sesion: Sesion, nombre: str) -> Intento:
    """Mismo nombre sin terminar: continúa. Si ya había terminado: intento nuevo (cuenta el mejor)."""
    _exigir_abierta(sesion)
    nombre = _limpio(nombre)
    if not nombre:
        raise ValueError("Escribe tu nombre para empezar")
    participante = _participante(db, sesion, nombre, "alumno")
    pendiente = next((i for i in participante.intentos if not i.completo), None)
    return pendiente or _nuevo_intento(db, participante)


def registrar_equipos(db: Session, sesion: Sesion, nombres: list[str]) -> list[Intento]:
    """Modo salón: un intento por equipo, en el orden de los turnos."""
    _exigir_abierta(sesion)
    limpios = [n for n in (_limpio(n) for n in nombres) if n]
    if not 2 <= len(limpios) <= MAX_EQUIPOS or len({n.casefold() for n in limpios}) != len(limpios):
        raise ValueError(f"Se necesitan entre 2 y {MAX_EQUIPOS} equipos con nombres distintos")
    intentos = []
    for orden, nombre in enumerate(limpios):
        participante = _participante(db, sesion, nombre, "equipo", orden)
        participante.orden = orden
        pendiente = next((i for i in participante.intentos if not i.completo), None)
        intentos.append(pendiente or _nuevo_intento(db, participante))
    return intentos


def preguntas_del_equipo(sesion: Sesion, participante: Participante) -> list[str]:
    _, publico, _ = juegos.cargar(sesion.juego)
    ids = [p["id"] for p in contrato.preguntas(publico)]
    equipos = sum(1 for p in sesion.participantes if p.tipo == "equipo") or 1
    return turnos(ids, equipos)[participante.orden]


def _exigir_abierta(sesion: Sesion) -> None:
    if sesion.estado != "abierta" or (sesion.cierra_en and ahora() >= sesion.cierra_en):
        raise SesionCerrada()


def responder(db: Session, sesion: Sesion, intento: Intento, pregunta_id: str, opcion: int,
              tiempo_ms: int = 0, pistas: int = 0) -> Respuesta:
    """Guarda y corrige una respuesta. Repetir el envío no cambia nada: vale la primera."""
    _exigir_abierta(sesion)
    completo, _, clave = juegos.cargar(sesion.juego)
    pregunta = next((p for p in contrato.preguntas(completo) if p["id"] == pregunta_id), None)
    if pregunta is None or not 0 <= opcion < len(pregunta["opciones"]):
        raise ValueError("Pregunta u opción desconocida")
    previa = db.scalar(select(Respuesta).where(Respuesta.intento_id == intento.id, Respuesta.pregunta_id == pregunta_id))
    if previa is not None:
        return previa
    fila = Respuesta(
        intento_id=intento.id,
        pregunta_id=pregunta_id,
        subtema=pregunta["subtema"],
        respuesta=opcion,
        correcta=opcion == clave["preguntas"][pregunta_id]["correcta"],
        tiempo_ms=max(0, min(int(tiempo_ms), 3_600_000)),
        pistas=max(0, min(int(pistas), 3)),
    )
    db.add(fila)
    db.flush()
    return fila


def completar(db: Session, sesion: Sesion, intento: Intento) -> bool:
    """Marca el intento como terminado. Devuelve True si con este ya terminaron todos los esperados."""
    if not intento.completo:
        intento.completo = True
        intento.fin = ahora()
        db.flush()
    if not sesion.esperados:
        return False
    terminaron = sum(1 for p in sesion.participantes if any(i.completo for i in p.intentos))
    return terminaron >= sesion.esperados


def vencidas(db: Session) -> list[Sesion]:
    return list(db.scalars(select(Sesion).where(Sesion.estado == "abierta", Sesion.cierra_en <= ahora())))


def cerrar(db: Session, sesion: Sesion, por: str = "profesor", analisis: dict | None = None) -> Reporte:
    """Cierra la sesión, calcula las notas y deja el Excel en el almacén. Se puede llamar dos veces sin daño."""
    if sesion.estado == "abierta":
        sesion.estado = "cerrada"
        sesion.cerrada_en = ahora()
        sesion.cerrada_por = por
        sesion.juego.estado = "cerrado"
        db.flush()
    reporte = db.scalar(select(Reporte).where(Reporte.sesion_id == sesion.id))
    if reporte is not None and analisis is None:
        return reporte
    datos = datos_mod.de_sesion(sesion)
    nombre = excel.nombre_archivo(datos)
    ruta = f"reportes/{sesion.codigo}/{nombre}"
    almacen().guardar(ruta, excel.construir(datos, analisis))
    if reporte is None:
        reporte = Reporte(sesion_id=sesion.id, ruta=ruta, nombre_archivo=nombre)
        db.add(reporte)
    db.flush()
    return reporte
