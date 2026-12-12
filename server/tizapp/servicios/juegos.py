"""Juegos: registrar el borrador que entregan los agentes y publicarlo cuando el profesor aprueba."""
import json
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from tizapp import contrato
from tizapp.almacen import almacen
from tizapp.db.modelos import Juego, Profesor, Sesion, Solicitud, ahora

# Sin letras ni números que se confundan al dictarlos en un salón (O/0, I/1, L)
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_cache: dict[str, tuple[dict, dict, dict]] = {}


class ContratoInvalido(ValueError):
    def __init__(self, errores: list[str]):
        super().__init__("; ".join(errores))
        self.errores = errores


def profesor_por_telegram(db: Session, user_id: int, chat_id: int, nombre: str = "") -> Profesor:
    profesor = db.scalar(select(Profesor).where(Profesor.telegram_user_id == user_id))
    if profesor is None:
        profesor = Profesor(telegram_user_id=user_id, telegram_chat_id=chat_id, nombre=nombre)
        db.add(profesor)
        db.flush()
    return profesor


def profesor_local(db: Session) -> Profesor:
    """Profesor de pruebas para trabajar sin Telegram."""
    profesor = db.scalar(select(Profesor).where(Profesor.telegram_user_id.is_(None)))
    if profesor is None:
        profesor = Profesor(nombre="Profe de prueba")
        db.add(profesor)
        db.flush()
    return profesor


def cargar(juego: Juego) -> tuple[dict, dict, dict]:
    """(juego completo, parte pública, clave) del game.json guardado."""
    if juego.ruta not in _cache:
        completo = json.loads(almacen().leer(juego.ruta))
        _cache[juego.ruta] = (completo, *contrato.separar(completo))
    return _cache[juego.ruta]


def _guardar(ruta: str, juego: dict) -> None:
    almacen().guardar(ruta, json.dumps(juego, ensure_ascii=False, indent=2).encode("utf-8"))
    _cache.pop(ruta, None)


def registrar_borrador(db: Session, profesor: Profesor, juego: dict, solicitud: Solicitud | None = None) -> Juego:
    """Valida el game.json contra el contrato y lo deja en revisión, con su enlace de vista previa."""
    errores = contrato.validar(juego)
    if errores:
        raise ContratoInvalido(errores)
    token = secrets.token_urlsafe(18)
    fila = Juego(
        profesor_id=profesor.id,
        solicitud_id=solicitud.id if solicitud else None,
        titulo=juego["meta"]["titulo"],
        categoria=juego["meta"]["categoria"],
        modo=juego["meta"]["modo"],
        estado="en_revision",
        ruta=f"juegos/{token}/game.json",
        token_vista_previa=token,
    )
    _guardar(fila.ruta, juego)
    db.add(fila)
    db.flush()
    return fila


def _codigo_libre(db: Session) -> str:
    while True:
        codigo = "".join(secrets.choice(ALFABETO) for _ in range(6))
        if db.scalar(select(Sesion.id).where(Sesion.codigo == codigo)) is None:
            return codigo


def publicar(db: Session, juego: Juego, minutos: int | None = None, esperados: int | None = None) -> Sesion:
    """El profesor aprobó: el juego queda publicado y se abre una sesión para los alumnos.

    minutos:   cuánto tiempo queda abierta la sesión; sin valor, hasta que el profesor la cierre
    esperados: cuántos alumnos se esperan; cuando terminan todos, la sesión se cierra sola
    """
    # "cerrado": ya lo aprobó el profesor y una sesión terminó; se reutiliza abriendo otra sesión.
    if juego.estado not in ("en_revision", "publicado", "cerrado"):
        raise ValueError(f"El juego está {juego.estado}; no se puede publicar")
    completo, _, _ = cargar(juego)
    if not completo["validacion"]["aprobado_por_profesor"]:
        completo["validacion"]["aprobado_por_profesor"] = True
        completo["validacion"]["aprobado_en"] = ahora().isoformat(timespec="seconds") + "Z"
        _guardar(juego.ruta, completo)
    juego.estado = "publicado"
    sesion = Sesion(
        juego_id=juego.id,
        codigo=_codigo_libre(db),
        token_tablero=secrets.token_urlsafe(18),
        cierra_en=ahora() + timedelta(minutes=minutos) if minutos else None,
        esperados=esperados,
    )
    db.add(sesion)
    db.flush()
    return sesion


def descartar(db: Session, juego: Juego) -> None:
    if juego.estado == "en_revision":
        juego.estado = "descartado"


def anotar_prueba(juego: Juego, probador: dict) -> None:
    """Deja en el game.json lo que encontró el Probador."""
    completo, _, _ = cargar(juego)
    completo["validacion"]["probador"] = {"ok": probador["ok"], "fallos": probador["fallos"], "capturas": probador.get("capturas", [])}
    _guardar(juego.ruta, completo)
