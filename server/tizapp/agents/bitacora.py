"""La burbuja del chat que cuenta, paso a paso, qué hace cada agente.

Cada paso queda en `ejecuciones_agentes` con su duración y sus tokens. El texto del chat se
arma siempre desde esa tabla, así un trabajo que se reanuda muestra también lo ya hecho.
"""
import logging
import time
from contextlib import contextmanager

from sqlalchemy import select

from tizapp.agents.modelo import Uso
from tizapp.db import sesion_db
from tizapp.db.modelos import EjecucionAgente
from tizapp.notificador import notificador

log = logging.getLogger("tizapp.agentes")


class Paso:
    def __init__(self):
        self.resumen = ""
        self.uso = Uso()

    def sumar(self, uso: Uso) -> None:
        self.uso.sumar(uso)


class Bitacora:
    def __init__(self, solicitud_id: int | None, chat_id: int | None, mensaje_id: int | None, encabezado: str):
        self.solicitud_id = solicitud_id
        self.chat_id = chat_id
        self.mensaje_id = mensaje_id
        self.encabezado = encabezado

    def _lineas(self) -> list[str]:
        if self.solicitud_id is None:
            return []
        with sesion_db() as db:
            filas = db.scalars(select(EjecucionAgente).where(EjecucionAgente.solicitud_id == self.solicitud_id)
                               .order_by(EjecucionAgente.id)).all()
            return [f"{f.agente}: {f.resumen}" if f.ok else f"{f.agente}: no lo logró. {f.resumen}" for f in filas]

    def texto(self, trabajando: str = "") -> str:
        lineas = [self.encabezado, ""] + self._lineas()
        if trabajando:
            lineas.append(f"{trabajando}: trabajando…")
        return "\n".join(lineas).strip()

    def mostrar(self, trabajando: str = "") -> None:
        if self.chat_id is None:
            return
        try:
            if self.mensaje_id is None:
                self.mensaje_id = notificador().mensaje(self.chat_id, self.texto(trabajando))
            else:
                notificador().editar(self.chat_id, self.mensaje_id, self.texto(trabajando))
        except Exception:
            log.exception("No se pudo actualizar la bitácora en el chat")     # el chat no detiene el trabajo

    @contextmanager
    def paso(self, agente: str):
        """with bitacora.paso("Pedagogo") as p: ...; p.resumen = "escribió 9 preguntas"."""
        self.mostrar(agente)
        paso = Paso()
        inicio = time.monotonic()
        ok = True
        try:
            yield paso
        except Exception as e:
            ok = False
            paso.resumen = paso.resumen or str(e)[:200]
            raise
        finally:
            with sesion_db() as db:
                db.add(EjecucionAgente(
                    solicitud_id=self.solicitud_id, agente=agente, resumen=paso.resumen[:500], ok=ok,
                    duracion_ms=int((time.monotonic() - inicio) * 1000),
                    tokens_entrada=paso.uso.entrada, tokens_salida=paso.uso.salida,
                ))
            log.info("%s: %s (%s, %d ms, %d+%d tokens)", agente, paso.resumen, "ok" if ok else "falló",
                     int((time.monotonic() - inicio) * 1000), paso.uso.entrada, paso.uso.salida)
            self.mostrar()
