"""Verifica los juegos de ejemplo contra el contrato y genera su parte pública y su clave.

Uso:
    python contrato/verificar.py             valida y compara con los archivos generados
    python contrato/verificar.py --escribir  valida y vuelve a generar .public.json y .key.json

Necesita: pip install jsonschema
"""
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

RAIZ = Path(__file__).parent
SOLO_SERVIDOR = ("correcta", "peso", "retroalimentacion_acierto", "retroalimentacion_error")


def reglas_cruzadas(juego):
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
    if (meta["categoria"] == "refuerzo") != (meta["origen"]["refuerzo_de"] is not None):
        errores.append("meta.origen.refuerzo_de: solo los juegos de refuerzo lo llevan")
    dudosas = set(juego["validacion"]["validador"]["dudosas"])
    if not dudosas <= vistos:
        errores.append("validacion.validador.dudosas: nombra preguntas que no existen")
    return errores


def separar(juego):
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


def texto(objeto):
    return json.dumps(objeto, ensure_ascii=False, indent=2) + "\n"


def main():
    escribir = "--escribir" in sys.argv
    esquema = json.loads((RAIZ / "game.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(esquema)
    validador = Draft202012Validator(esquema)
    fallos = 0
    for ruta in sorted((RAIZ / "ejemplos").glob("*.game.json")):
        juego = json.loads(ruta.read_text(encoding="utf-8"))
        errores = [f"{'/'.join(map(str, e.path))}: {e.message}" for e in validador.iter_errors(juego)]
        if not errores:
            errores = reglas_cruzadas(juego)
        if errores:
            fallos += 1
            print(f"FALLA  {ruta.name}")
            for e in errores:
                print(f"       {e}")
            continue
        publico, clave = separar(juego)
        base = ruta.name.removesuffix(".game.json")
        for sufijo, contenido in ((".public.json", publico), (".key.json", clave)):
            destino = ruta.with_name(base + sufijo)
            if escribir:
                destino.write_text(texto(contenido), encoding="utf-8", newline="\n")
            elif not destino.exists() or destino.read_text(encoding="utf-8") != texto(contenido):
                fallos += 1
                print(f"FALLA  {destino.name}: no coincide con {ruta.name}; corre con --escribir")
        preguntas = sum(len(n["preguntas"]) for n in juego["niveles"])
        print(f"OK     {ruta.name}: {len(juego['niveles'])} niveles, {preguntas} preguntas")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
