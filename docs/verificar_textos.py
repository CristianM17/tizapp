"""Comprueba que los textos del formulario de entrega (docs/DEMO.md) caben en su tope.

Uso:  python docs/verificar_textos.py
"""
import io
import pathlib
import re
import sys

DEMO = pathlib.Path(__file__).with_name("DEMO.md")
PATRON = re.compile(r"<!-- texto:(\w+) max=(\d+) -->\n(.*?)\n<!-- /texto -->", re.S)


def main() -> int:
    contenido = io.open(DEMO, encoding="utf-8").read()
    bloques = PATRON.findall(contenido)
    if not bloques:
        print("No se encontraron textos en DEMO.md")
        return 1
    fallas = 0
    for nombre, tope, texto in bloques:
        largo = len(" ".join(texto.split()))
        ok = largo <= int(tope)
        fallas += 0 if ok else 1
        print(f"{'OK    ' if ok else 'LARGO '} {nombre:<9} {largo:>3} de {tope}")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
