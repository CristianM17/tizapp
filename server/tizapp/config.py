"""Configuración por variables de entorno. En local se lee además el archivo .env de la raíz."""
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

RAIZ = Path(os.environ.get("TIZAPP_RAIZ") or Path(__file__).resolve().parents[2])


def _leer_env_local() -> None:
    archivo = RAIZ / ".env"
    if not archivo.exists():
        return
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, _, valor = linea.partition("=")
        os.environ.setdefault(clave.strip(), valor.strip())


@dataclass(frozen=True)
class Config:
    entorno: str            # local | aws
    rol: str                # web | agentes (solo cambia en AWS)
    puerto: int
    url_publica: str        # con la que los niños abren el juego
    datos: Path             # base y archivos en local
    db_url: str
    bucket: str             # vacío en local
    cola_url: str           # vacío en local
    telegram_token: str
    webhook_secret: str
    modelo: str

    @property
    def es_local(self) -> bool:
        return self.entorno != "aws"


@lru_cache
def config() -> Config:
    _leer_env_local()
    env = os.environ.get
    entorno = env("TIZAPP_ENTORNO", "local")
    if entorno == "aws":
        from tizapp import secretos
        secretos.cargar_app()           # antes de leer el token del bot y la clave del modelo
    datos = Path(env("TIZAPP_DATOS", str(RAIZ / "datos"))).resolve()
    puerto = int(env("PORT", "8080"))
    db_url = env("TIZAPP_DB_URL", "")
    if not db_url:
        if entorno == "aws":
            from tizapp import secretos
            db_url = secretos.url_base()
        else:
            datos.mkdir(parents=True, exist_ok=True)
            db_url = f"sqlite:///{(datos / 'tizapp.db').as_posix()}"
    return Config(
        entorno=entorno,
        rol=env("TIZAPP_ROL", "web"),
        puerto=puerto,
        url_publica=env("PUBLIC_BASE_URL", f"http://localhost:{puerto}").rstrip("/"),
        datos=datos,
        db_url=db_url,
        bucket=env("S3_BUCKET", ""),
        cola_url=env("COLA_URL", ""),
        telegram_token=env("TELEGRAM_BOT_TOKEN", ""),
        webhook_secret=env("TELEGRAM_WEBHOOK_SECRET", ""),
        modelo=env("TIZAPP_MODELO", "claude-opus-5-5"),
    )
