"""Apunta el panel de Deska al servidor desplegado.

    python deska/poner_host.py https://abc123.lambda-url.us-east-1.on.aws

Escribe el servidor en panel.json ("network") y en config.js. Deska solo deja que un panel
hable con los servidores de esa lista, por https y por nombre exacto, así que los dos
archivos tienen que coincidir.
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

PANEL = Path(__file__).resolve().parent / "tablero-del-profe"


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    url = urlparse(sys.argv[1].strip())
    host = (url.hostname or "").lower()
    if url.scheme != "https" or url.port or "." not in host or re.fullmatch(r"[\d.]+", host):
        print("Deska pide https, un nombre de servidor con punto, sin puerto y que no sea una IP.")
        return 1
    manifiesto = PANEL / "panel.json"
    datos = json.loads(manifiesto.read_text(encoding="utf-8"))
    datos["network"] = [host]
    manifiesto.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    config = PANEL / "config.js"
    texto = re.sub(r'window\.TIZAPP_BASE = ".*?";', f'window.TIZAPP_BASE = "https://{host}";', config.read_text(encoding="utf-8"))
    config.write_text(texto, encoding="utf-8", newline="\n")
    print(f"Panel apuntando a https://{host}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
