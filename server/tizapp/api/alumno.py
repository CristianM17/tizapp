"""API del juego: lo que usa el navegador del alumno. Las respuestas correctas nunca salen de aquí
antes de tiempo: en evaluación solo se conocen al terminar; en refuerzo, al responder cada pregunta."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from tizapp import cola, contrato
from tizapp.db import dep_db
from tizapp.db.modelos import Intento, Juego, Sesion, ahora
from tizapp.servicios import juegos, sesiones
from sqlalchemy import select

router = APIRouter(prefix="/api")


class Entrada(BaseModel):
    nombre: str | None = Field(default=None, max_length=80)
    equipos: list[str] | None = Field(default=None, max_length=sesiones.MAX_EQUIPOS)


class UnaRespuesta(BaseModel):
    pregunta_id: str = Field(max_length=8)
    opcion: int = Field(ge=0, le=3)
    tiempo_ms: int = 0
    pistas: int = 0


class RespuestaEntrada(UnaRespuesta):
    intento: str = Field(max_length=40)


class LoteEntrada(BaseModel):
    intento: str = Field(max_length=40)
    respuestas: list[UnaRespuesta] = Field(max_length=200)


def _sesion(codigo: str, db: Session) -> Sesion:
    sesion = sesiones.buscar(db, codigo)
    if sesion is None:
        raise HTTPException(404, "No encontramos ese código. Revisa que esté bien escrito.")
    return sesion


def _abierta(sesion: Sesion) -> None:
    if sesion.estado != "abierta" or (sesion.cierra_en and ahora() >= sesion.cierra_en):
        raise HTTPException(410, "Este juego ya cerró.")


def _intento(db: Session, sesion: Sesion, token: str) -> Intento:
    intento = sesiones.intento_por_token(db, sesion, token)
    if intento is None:
        raise HTTPException(404, "No reconocemos tu partida. Vuelve a entrar con tu nombre.")
    return intento


def _muestra_al_responder(sesion: Sesion) -> bool:
    return sesion.juego.categoria != "evaluacion"


def _veredicto(clave: dict, pregunta_id: str, opcion: int) -> dict:
    k = clave["preguntas"][pregunta_id]
    acerto = opcion == k["correcta"]
    return {"correcta": acerto, "correcta_idx": k["correcta"],
            "retroalimentacion": k["retroalimentacion_acierto"] if acerto else k["retroalimentacion_error"]}


def _respondidas(intento: Intento) -> dict[str, int]:
    return {r.pregunta_id: r.respuesta for r in intento.respuestas}


@router.get("/sesion/{codigo}/juego")
def juego(codigo: str, db: Session = Depends(dep_db)):
    sesion = _sesion(codigo, db)
    _abierta(sesion)
    _, publico, _ = juegos.cargar(sesion.juego)
    return {
        "sesion": {"codigo": sesion.codigo, "vista_previa": False,
                   "cierra_en": sesion.cierra_en.isoformat(timespec="seconds") + "Z" if sesion.cierra_en else None},
        "juego": publico,
    }


@router.post("/sesion/{codigo}/participante")
def participante(codigo: str, entrada: Entrada, db: Session = Depends(dep_db)):
    sesion = _sesion(codigo, db)
    try:
        if sesion.juego.modo == "salon":
            intentos = sesiones.registrar_equipos(db, sesion, entrada.equipos or [])
            db.refresh(sesion)
            return {"equipos": [
                {"nombre": i.participante.nombre, "intento": i.token, "respondidas": _respondidas(i),
                 "preguntas": sesiones.preguntas_del_equipo(sesion, i.participante)}
                for i in intentos
            ]}
        intento = sesiones.registrar_alumno(db, sesion, entrada.nombre or "")
        return {"nombre": intento.participante.nombre, "intento": intento.token, "respondidas": _respondidas(intento)}
    except sesiones.SesionCerrada:
        raise HTTPException(410, "Este juego ya cerró.")
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/sesion/{codigo}/respuesta")
def respuesta(codigo: str, entrada: RespuestaEntrada, db: Session = Depends(dep_db)):
    sesion = _sesion(codigo, db)
    intento = _intento(db, sesion, entrada.intento)
    try:
        fila = sesiones.responder(db, sesion, intento, entrada.pregunta_id, entrada.opcion, entrada.tiempo_ms, entrada.pistas)
    except sesiones.SesionCerrada:
        raise HTTPException(410, "Este juego ya cerró.")
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not _muestra_al_responder(sesion):
        return {"recibida": True}
    _, _, clave = juegos.cargar(sesion.juego)
    return {"recibida": True, **_veredicto(clave, fila.pregunta_id, fila.respuesta)}


@router.post("/sesion/{codigo}/lote")
def lote(codigo: str, entrada: LoteEntrada, db: Session = Depends(dep_db)):
    """Llega al terminar, con todo lo que el teléfono guardó. Marca el intento como completo y devuelve el resultado."""
    sesion = _sesion(codigo, db)
    intento = _intento(db, sesion, entrada.intento)
    try:
        for r in entrada.respuestas:
            sesiones.responder(db, sesion, intento, r.pregunta_id, r.opcion, r.tiempo_ms, r.pistas)
        todos = sesiones.completar(db, sesion, intento)
    except sesiones.SesionCerrada:
        raise HTTPException(410, "Este juego ya cerró.")
    except ValueError as e:
        raise HTTPException(422, str(e))
    db.refresh(intento)
    _, publico, clave = juegos.cargar(sesion.juego)
    propias = _respondidas(intento)
    if intento.participante.tipo == "equipo":
        ids = sesiones.preguntas_del_equipo(sesion, intento.participante)
    else:
        ids = [p["id"] for p in contrato.preguntas(publico)]
    detalle = [
        {"pregunta_id": pid, "opcion": propias.get(pid), **(_veredicto(clave, pid, propias[pid]) if pid in propias
                                                            else {"correcta": False, "correcta_idx": clave["preguntas"][pid]["correcta"], "retroalimentacion": ""})}
        for pid in ids
    ]
    db.commit()
    if todos:
        cola.encolar({"tipo": "cerrar_sesion", "codigo": sesion.codigo, "por": "todos"})
    if sesion.mensaje_tablero_id is not None:
        from tizapp.bot.manejador import actualizar_tablero
        actualizar_tablero(sesion)
    return {"aciertos": sum(1 for d in detalle if d["correcta"]), "total": len(ids), "detalle": detalle}


# --- Vista previa: mismo juego, sin guardar nada. La usan el profesor y el agente Probador. ---

def _juego_por_token(token: str, db: Session) -> Juego:
    fila = db.scalar(select(Juego).where(Juego.token_vista_previa == token))
    if fila is None:
        raise HTTPException(404, "Esta vista previa no existe.")
    return fila


@router.get("/vista/{token}/juego")
def vista_juego(token: str, db: Session = Depends(dep_db)):
    _, publico, _ = juegos.cargar(_juego_por_token(token, db))
    return {"sesion": {"codigo": None, "vista_previa": True, "cierra_en": None}, "juego": publico}


@router.post("/vista/{token}/respuesta")
def vista_respuesta(token: str, entrada: UnaRespuesta, db: Session = Depends(dep_db)):
    _, _, clave = juegos.cargar(_juego_por_token(token, db))
    if entrada.pregunta_id not in clave["preguntas"]:
        raise HTTPException(422, "Pregunta desconocida")
    return {"recibida": True, **_veredicto(clave, entrada.pregunta_id, entrada.opcion)}
