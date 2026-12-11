"""Exporta el diagrama de arquitectura de Tizapp a PNG.

    python docs/diagramas/fuente/generar.py

Abre arquitectura.html (los datos están en arquitectura.js) en Chrome sin ventana y guarda
docs/diagramas/arquitectura-aws.png a 3840 x 2160. Requiere `pip install playwright` y Google Chrome
instalado; si no hay Chrome, `playwright install chromium` y quitar `channel="chrome"`.
"""
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

FUENTE = Path(__file__).resolve().parent
SALIDA = FUENTE.parent / "arquitectura-aws.png"


def main() -> int:
    with sync_playwright() as p:
        navegador = p.chromium.launch(channel="chrome", args=["--force-color-profile=srgb"])
        pagina = navegador.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
        pagina.goto((FUENTE / "arquitectura.html").as_uri())
        pagina.wait_for_function("window.listo === true", timeout=30000)
        rotas = pagina.evaluate("window.rotas")
        if rotas:
            print("No cargaron estos íconos:", ", ".join(rotas))
            navegador.close()
            return 1
        pagina.wait_for_timeout(300)
        pagina.screenshot(path=str(SALIDA))
        navegador.close()
    print("listo:", SALIDA)
    return 0


if __name__ == "__main__":
    sys.exit(main())
