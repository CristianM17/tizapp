"""La aplicación web: juego estático, API de sesión, tablero, webhook de Telegram y entrada de la cola."""
import hmac
import json
import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from tizapp import trabajos
from tizapp.api import alumno, profesor
from tizapp.config import RAIZ, config
from tizapp.db import crear_tablas

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)      # sus líneas llevan la dirección del bot, con el token
log = logging.getLogger("tizapp")
PLAYER = RAIZ / "player"


def _reloj_local() -> None:
    """En AWS esto lo hace EventBridge cada minuto."""
    while True:
        time.sleep(30)
        try:
            trabajos.ejecutar({"tipo": "reloj"})
        except Exception:
            log.exception("Falló el reloj local")


@asynccontextmanager
async def _vida(app: FastAPI):
    c = config()
    if not c.es_local:
        from tizapp import secretos
        secretos.cargar_app()
    crear_tablas()
    if c.es_local and app.state.reloj:
        threading.Thread(target=_reloj_local, daemon=True).start()
        if c.telegram_token:
            from tizapp.bot import sondeo
            threading.Thread(target=sondeo.sondear, daemon=True).start()
    yield


def crear_app(reloj: bool = True) -> FastAPI:
    app = FastAPI(title="Tizapp", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=_vida)
    app.state.reloj = reloj
    app.include_router(alumno.router)
    app.include_router(profesor.router)
    app.mount("/static", StaticFiles(directory=PLAYER), name="static")

    def _pagina(nombre: str) -> FileResponse:
        return FileResponse(PLAYER / nombre, headers={"Cache-Control": "no-cache"})

    @app.get("/healthz")
    def salud():
        return {"ok": True}

    @app.get("/", include_in_schema=False)
    def inicio():
        return _pagina("entrar.html")

    @app.get("/g/{codigo}", include_in_schema=False)
    def jugar(codigo: str):
        return _pagina("index.html")

    @app.get("/vista/{token}", include_in_schema=False)
    def vista(token: str):
        return _pagina("index.html")

    @app.get("/hoja/{codigo}", include_in_schema=False)
    def hoja(codigo: str):
        return _pagina("hoja.html")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return RedirectResponse("/static/favicon.svg")

    @app.post("/telegram/webhook", include_in_schema=False)
    async def telegram(request: Request):
        """Telegram entrega aquí cada mensaje y cada botón. Se responde 200 siempre: lo largo va a la cola."""
        c = config()
        secreto = request.headers.get("x-telegram-bot-api-secret-token", "")
        if not c.webhook_secret or not hmac.compare_digest(secreto, c.webhook_secret):
            raise HTTPException(403)
        actualizacion = await request.json()
        try:
            from tizapp.bot import manejador
            await run_in_threadpool(manejador.procesar, actualizacion)
        except Exception:
            log.exception("No se pudo atender la actualización %s", actualizacion.get("update_id"))
        return {"ok": True}

    @app.post("/events", include_in_schema=False)
    async def eventos(request: Request):
        """Entrada del trabajador en AWS: Lambda Web Adapter entrega aquí el evento de SQS."""
        if config().rol != "agentes" and not config().es_local:
            raise HTTPException(404)
        evento = await request.json()
        for registro in evento.get("Records", [evento]):
            await run_in_threadpool(trabajos.ejecutar, json.loads(registro["body"]) if "body" in registro else registro)
        return {"ok": True}

    return app


app = crear_app()
