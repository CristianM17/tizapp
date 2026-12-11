"""Dónde se guardan los archivos: una carpeta en local, S3 en AWS. Misma interfaz."""
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from tizapp.config import config


class Almacen(Protocol):
    def guardar(self, ruta: str, contenido: bytes) -> None: ...
    def leer(self, ruta: str) -> bytes: ...
    def existe(self, ruta: str) -> bool: ...


class AlmacenLocal:
    def __init__(self, carpeta: Path):
        self.carpeta = carpeta

    def _archivo(self, ruta: str) -> Path:
        destino = (self.carpeta / ruta).resolve()
        if not destino.is_relative_to(self.carpeta.resolve()):
            raise ValueError("ruta fuera del almacén")
        return destino

    def guardar(self, ruta: str, contenido: bytes) -> None:
        destino = self._archivo(ruta)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(contenido)

    def leer(self, ruta: str) -> bytes:
        return self._archivo(ruta).read_bytes()

    def existe(self, ruta: str) -> bool:
        return self._archivo(ruta).exists()


class AlmacenS3:
    def __init__(self, bucket: str):
        import boto3

        self.bucket = bucket
        self.s3 = boto3.client("s3")

    def guardar(self, ruta: str, contenido: bytes) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=ruta, Body=contenido)

    def leer(self, ruta: str) -> bytes:
        return self.s3.get_object(Bucket=self.bucket, Key=ruta)["Body"].read()

    def existe(self, ruta: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.s3.head_object(Bucket=self.bucket, Key=ruta)
            return True
        except ClientError:
            return False


@lru_cache
def almacen() -> Almacen:
    c = config()
    return AlmacenS3(c.bucket) if c.bucket else AlmacenLocal(c.datos / "archivos")
