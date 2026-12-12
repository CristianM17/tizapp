"""Tablas de Tizapp. El mismo modelo corre en SQLite (local) y PostgreSQL (AWS)."""
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Profesor(Base):
    __tablename__ = "profesores"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger)
    nombre: Mapped[str] = mapped_column(String(80), default="")
    # Qué espera el bot del próximo mensaje: "" | "cambio:<juego>" | "hojas:<código>" | "hoja:<solicitud>"
    estado_chat: Mapped[str] = mapped_column(String(40), default="")
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class Solicitud(Base):
    """Un pedido del profesor: de aquí sale un juego. La llenan el bot y los agentes."""
    __tablename__ = "solicitudes"
    id: Mapped[int] = mapped_column(primary_key=True)
    profesor_id: Mapped[int] = mapped_column(ForeignKey("profesores.id"))
    origen: Mapped[str] = mapped_column(String(10), default="texto")      # voz | texto | foto | hoja
    texto: Mapped[str] = mapped_column(Text, default="")
    ruta_medio: Mapped[str | None] = mapped_column(String(200))
    # recibida | esperando_dato | en_proceso | lista | fallida; una hoja: por_confirmar | guardada | descartada
    estado: Mapped[str] = mapped_column(String(20), default="recibida")
    paso_actual: Mapped[str] = mapped_column(String(30), default="")
    mensaje_id: Mapped[int | None] = mapped_column(BigInteger)            # la burbuja de bitácora en el chat
    datos: Mapped[str] = mapped_column(Text, default="{}")                # JSON: pedido interpretado, instrucción de cambio…

    profesor: Mapped[Profesor] = relationship()
    creada_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class Juego(Base):
    __tablename__ = "juegos"
    id: Mapped[int] = mapped_column(primary_key=True)
    profesor_id: Mapped[int] = mapped_column(ForeignKey("profesores.id"))
    solicitud_id: Mapped[int | None] = mapped_column(ForeignKey("solicitudes.id"))
    titulo: Mapped[str] = mapped_column(String(80))
    categoria: Mapped[str] = mapped_column(String(20))
    modo: Mapped[str] = mapped_column(String(12))
    # en_construccion | en_revision | publicado | cerrado | descartado | fallido
    estado: Mapped[str] = mapped_column(String(20), default="en_revision")
    ruta: Mapped[str] = mapped_column(String(200))                         # game.json en el almacén
    token_vista_previa: Mapped[str] = mapped_column(String(40), unique=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)

    profesor: Mapped[Profesor] = relationship()
    sesiones: Mapped[list["Sesion"]] = relationship(back_populates="juego")


class Sesion(Base):
    __tablename__ = "sesiones"
    id: Mapped[int] = mapped_column(primary_key=True)
    juego_id: Mapped[int] = mapped_column(ForeignKey("juegos.id"))
    codigo: Mapped[str] = mapped_column(String(8), unique=True)            # el que ven los niños
    token_tablero: Mapped[str] = mapped_column(String(40), unique=True)    # solo lectura, para el profesor
    estado: Mapped[str] = mapped_column(String(10), default="abierta")     # abierta | cerrada
    abierta_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    cierra_en: Mapped[datetime | None] = mapped_column(DateTime)
    cerrada_en: Mapped[datetime | None] = mapped_column(DateTime)
    esperados: Mapped[int | None] = mapped_column(Integer)
    cerrada_por: Mapped[str | None] = mapped_column(String(12))            # profesor | reloj | todos
    mensaje_tablero_id: Mapped[int | None] = mapped_column(BigInteger)     # la burbuja del tablero en el chat

    juego: Mapped[Juego] = relationship(back_populates="sesiones")
    participantes: Mapped[list["Participante"]] = relationship(back_populates="sesion")


class Participante(Base):
    __tablename__ = "participantes"
    __table_args__ = (UniqueConstraint("sesion_id", "clave"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    sesion_id: Mapped[int] = mapped_column(ForeignKey("sesiones.id"))
    nombre: Mapped[str] = mapped_column(String(40))
    clave: Mapped[str] = mapped_column(String(40))                         # nombre normalizado, para reconocerlo
    tipo: Mapped[str] = mapped_column(String(8), default="alumno")         # alumno | equipo
    orden: Mapped[int] = mapped_column(Integer, default=0)                 # turno del equipo en modo salón

    sesion: Mapped[Sesion] = relationship(back_populates="participantes")
    intentos: Mapped[list["Intento"]] = relationship(back_populates="participante")


class Intento(Base):
    __tablename__ = "intentos"
    id: Mapped[int] = mapped_column(primary_key=True)
    participante_id: Mapped[int] = mapped_column(ForeignKey("participantes.id"))
    token: Mapped[str] = mapped_column(String(40), unique=True)            # lo guarda el navegador
    inicio: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    fin: Mapped[datetime | None] = mapped_column(DateTime)
    completo: Mapped[bool] = mapped_column(Boolean, default=False)

    participante: Mapped[Participante] = relationship(back_populates="intentos")
    respuestas: Mapped[list["Respuesta"]] = relationship(back_populates="intento")


class Respuesta(Base):
    __tablename__ = "respuestas"
    __table_args__ = (UniqueConstraint("intento_id", "pregunta_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    intento_id: Mapped[int] = mapped_column(ForeignKey("intentos.id"))
    pregunta_id: Mapped[str] = mapped_column(String(8))
    subtema: Mapped[str] = mapped_column(String(60))
    respuesta: Mapped[int] = mapped_column(Integer)
    correcta: Mapped[bool] = mapped_column(Boolean)
    tiempo_ms: Mapped[int] = mapped_column(Integer, default=0)
    pistas: Mapped[int] = mapped_column(Integer, default=0)
    creada_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)

    intento: Mapped[Intento] = relationship(back_populates="respuestas")


class Reporte(Base):
    __tablename__ = "reportes"
    id: Mapped[int] = mapped_column(primary_key=True)
    sesion_id: Mapped[int] = mapped_column(ForeignKey("sesiones.id"), unique=True)
    ruta: Mapped[str] = mapped_column(String(200))
    nombre_archivo: Mapped[str] = mapped_column(String(120))
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    enviado_en: Mapped[datetime | None] = mapped_column(DateTime)


class Refuerzo(Base):
    """Un juego de refuerzo propuesto para un grupo de una sesión."""
    __tablename__ = "refuerzos"
    id: Mapped[int] = mapped_column(primary_key=True)
    sesion_id: Mapped[int] = mapped_column(ForeignKey("sesiones.id"))
    juego_id: Mapped[int | None] = mapped_column(ForeignKey("juegos.id"))
    grupo: Mapped[str] = mapped_column(String(120))
    estado: Mapped[str] = mapped_column(String(20), default="propuesto")


class EjecucionAgente(Base):
    """Bitácora: una fila por paso de un agente. De aquí sale lo que ve el profesor en el chat."""
    __tablename__ = "ejecuciones_agentes"
    id: Mapped[int] = mapped_column(primary_key=True)
    solicitud_id: Mapped[int | None] = mapped_column(ForeignKey("solicitudes.id"))
    agente: Mapped[str] = mapped_column(String(20))
    resumen: Mapped[str] = mapped_column(Text, default="")
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    duracion_ms: Mapped[int] = mapped_column(Integer, default=0)
    tokens_entrada: Mapped[int] = mapped_column(Integer, default=0)
    tokens_salida: Mapped[int] = mapped_column(Integer, default=0)
    creada_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class ActualizacionTelegram(Base):
    """Telegram reintenta un webhook que no recibió respuesta: cada actualización se atiende una vez."""
    __tablename__ = "actualizaciones_telegram"
    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    recibida_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)
