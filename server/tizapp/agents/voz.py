"""Voz a texto con Amazon Transcribe. El audio se sube al almacén, se transcribe y se borra el trabajo."""
import json
import logging
import time
import uuid

from tizapp.almacen import almacen
from tizapp.config import config

log = logging.getLogger("tizapp.agentes")


class SinTranscripcion(RuntimeError):
    pass


def transcribir(audio: bytes, solicitud_id: int, espera_seg: int = 120) -> str:
    c = config()
    if not c.bucket:
        raise SinTranscripcion("En local no hay transcripción: escribe el pedido en texto.")
    import boto3

    entrada = f"medios/{solicitud_id}/audio.ogg"
    salida = f"medios/{solicitud_id}/transcripcion.json"
    almacen().guardar(entrada, audio)
    cliente = boto3.client("transcribe")
    trabajo = f"tizapp-{solicitud_id}-{uuid.uuid4().hex[:8]}"
    cliente.start_transcription_job(
        TranscriptionJobName=trabajo, LanguageCode="es-US", MediaFormat="ogg",
        Media={"MediaFileUri": f"s3://{c.bucket}/{entrada}"},
        OutputBucketName=c.bucket, OutputKey=salida,
    )
    try:
        limite = time.monotonic() + espera_seg
        while time.monotonic() < limite:
            estado = cliente.get_transcription_job(TranscriptionJobName=trabajo)["TranscriptionJob"]
            if estado["TranscriptionJobStatus"] == "COMPLETED":
                resultado = json.loads(almacen().leer(salida))
                texto = " ".join(t["transcript"] for t in resultado["results"]["transcripts"]).strip()
                if not texto:
                    raise SinTranscripcion("No se oyó nada en el audio.")
                return texto
            if estado["TranscriptionJobStatus"] == "FAILED":
                raise SinTranscripcion(f"No se pudo transcribir: {estado.get('FailureReason', 'sin detalle')}")
            time.sleep(2)
        raise SinTranscripcion("La transcripción tardó demasiado.")
    finally:
        try:
            cliente.delete_transcription_job(TranscriptionJobName=trabajo)
        except Exception:
            log.info("No se pudo borrar el trabajo de transcripción %s", trabajo)
