"""Verifica los juegos de ejemplo contra el contrato y genera su parte pública y su clave.

Uso:
    python contrato/verificar.py             valida y compara con los archivos generados
    python contrato/verificar.py --escribir  valida y vuelve a generar .public.json y .key.json

Necesita: pip install jsonschema
Las reglas son las mismas que aplica el servidor: están en server/tizapp/contrato.py.
"""
import importlib.util
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).parent


def _contrato():
    """Carga server/tizapp/contrato.py por ruta, sin instalar el servidor."""
    ruta = RAIZ.parent / "server" / "tizapp" / "contrato.py"
    spec = importlib.util.spec_from_file_location("tizapp_contrato", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def texto(objeto):
    return json.dumps(objeto, ensure_ascii=False, indent=2) + "\n"


def main():
    contrato = _contrato()
    escribir = "--escribir" in sys.argv
    fallos = 0
    for ruta in sorted((RAIZ / "ejemplos").glob("*.game.json")):
        juego = json.loads(ruta.read_text(encoding="utf-8"))
        errores = contrato.validar(juego)
        if errores:
            fallos += 1
            print(f"FALLA  {ruta.name}")
            for e in errores:
                print(f"       {e}")
            continue
        publico, clave = contrato.separar(juego)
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
