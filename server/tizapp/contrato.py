"""El contrato del juego: validar un game.json y separar lo público de la clave.

La definición formal vive en contrato/game.schema.json. Este módulo solo depende de
jsonschema, para que contrato/verificar.py funcione sin instalar el servidor.
"""
import json
import os
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

# Largo máximo de una opción para que quepa en la pieza que se mueve. El juego (player/minijuegos.js)
# usa los mismos números: una pregunta que no cabe se responde con botones.
LIMITE_MINIJUEGO = {"atrapar": 16, "globos": 12}
SOLO_SERVIDOR = ("correcta", "peso", "retroalimentacion_acierto", "retroalimentacion_error")


def ruta_esquema() -> Path:
    raiz = Path(os.environ.get("TIZAPP_RAIZ") or Path(__file__).resolve().parents[2])
    return raiz / "contrato" / "game.schema.json"


@lru_cache
def _validador() -> Draft202012Validator:
    esquema = json.loads(ruta_esquema().read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(esquema)
    return Draft202012Validator(esquema)


def reglas_cruzadas(juego: dict) -> list[str]:
    """Reglas que JSON Schema no expresa."""
    errores = []
    meta = juego["meta"]
    vistos = set()
    for nivel in juego["niveles"]:
        for p in nivel["preguntas"]:
            donde = f"{nivel['id']}/{p['id']}"
            if p["id"] in vistos:
                errores.append(f"{donde}: id de pregunta repetido")
            vistos.add(p["id"])
            if p["subtema"] not in meta["subtemas"]:
                errores.append(f"{donde}: subtema '{p['subtema']}' no está en meta.subtemas")
            if p["correcta"] >= len(p["opciones"]):
                errores.append(f"{donde}: 'correcta' apunta fuera de las opciones")
            if p["tipo"] == "verdadero_falso" and p["opciones"] != ["Verdadero", "Falso"]:
                errores.append(f"{donde}: verdadero_falso debe tener las opciones Verdadero y Falso")
            ilus = p.get("ilustracion") or {}
            if ilus.get("tipo") == "fraccion" and ilus["resaltadas"] > ilus["partes"]:
                errores.append(f"{donde}: la ilustración resalta más partes de las que tiene")
            if ilus.get("tipo") == "conjunto" and ilus["resaltados"] > ilus["cantidad"]:
                errores.append(f"{donde}: la ilustración resalta más objetos de los que tiene")
    escala = meta["escala"]
    if not escala["min"] < escala["aprueba"] <= escala["max"]:
        errores.append("meta.escala: se espera min < aprueba <= max")
    if meta["categoria"] == "evaluacion" and not meta["pide_nombre"]:
        errores.append("meta: una evaluación debe pedir el nombre")
    # Un refuerzo que el profesor pide directo ("un repaso de la tabla del 7") no nace de otra sesión
    if meta["origen"]["refuerzo_de"] is not None and meta["categoria"] != "refuerzo":
        errores.append("meta.origen.refuerzo_de: solo los juegos de refuerzo lo llevan")
    dudosas = set(juego["validacion"]["validador"]["dudosas"])
    if not dudosas <= vistos:
        errores.append("validacion.validador.dudosas: nombra preguntas que no existen")
    return errores


def cabe_en_minijuego(nombre: str, pregunta: dict) -> bool:
    return nombre in LIMITE_MINIJUEGO and all(len(o) <= LIMITE_MINIJUEGO[nombre] for o in pregunta["opciones"])


def validar(juego: dict) -> list[str]:
    """Lista de problemas; vacía si el juego cumple el contrato."""
    errores = [f"{'/'.join(map(str, e.path))}: {e.message}" for e in _validador().iter_errors(juego)]
    return errores or reglas_cruzadas(juego)


def separar(juego: dict) -> tuple[dict, dict]:
    """Parte pública (lo que recibe el navegador) y clave (solo el servidor)."""
    publico = json.loads(json.dumps(juego))
    publico.pop("validacion")
    clave = {"version": juego["version"], "preguntas": {}}
    for nivel in publico["niveles"]:
        for p in nivel["preguntas"]:
            clave["preguntas"][p["id"]] = {campo: p.pop(campo) for campo in SOLO_SERVIDOR}
            if publico["meta"]["categoria"] == "evaluacion":
                p["pistas"] = []
    return publico, clave


def preguntas(juego: dict) -> list[dict]:
    """Las preguntas en orden de juego, cada una con el id de su nivel."""
    return [{**p, "nivel": n["id"]} for n in juego["niveles"] for p in n["preguntas"]]
