"""Secretos en AWS: se leen de Secrets Manager una vez, al arrancar la función."""
import json
import os
from functools import lru_cache
from urllib.parse import quote


@lru_cache
def _leer(nombre: str) -> dict:
    import boto3

    valor = boto3.client("secretsmanager").get_secret_value(SecretId=nombre)["SecretString"]
    return json.loads(valor)


def url_base() -> str:
    """Cadena de conexión a PostgreSQL con el usuario y la clave del secreto de la base."""
    s = _leer(os.environ["SECRETO_BASE"])
    return (
        f"postgresql+psycopg://{quote(s['username'])}:{quote(s['password'])}"
        f"@{os.environ['DB_HOST']}:5432/{os.environ.get('DB_NAME', 'tizapp')}"
    )


def cargar_app() -> None:
    """Pone en el entorno las claves de la aplicación (bot y modelo) si aún no están."""
    nombre = os.environ.get("SECRETO_APP")
    if not nombre:
        return
    for clave, valor in _leer(nombre).items():
        if str(valor).strip():          # una clave vacía es una clave que aún no se ha puesto
            os.environ.setdefault(clave, str(valor).strip())
