"""Lo que cada agente devuelve. El modelo responde con estos tipos ya validados (salida estructurada).

Todos los campos son obligatorios y sin límites numéricos: así el esquema es el que la API
garantiza. Los límites del contrato (largos, cantidades) los aplica el Constructor en código.
"""
from typing import Literal

from pydantic import BaseModel


class Pedido(BaseModel):
    """Lo que el Orquestador entendió del mensaje del profesor."""
    es_pedido: bool                      # False si el mensaje no pide un juego (un saludo, una pregunta)
    respuesta: str                       # qué contestarle si no es un pedido; vacío si lo es
    tema: str | None                     # null si no lo dijo y no se deduce
    edad: int | None                     # edad de los niños en años; null si no lo dijo ni dio el grado
    categoria: Literal["evaluacion", "refuerzo"]
    modo: Literal["individual", "salon"]
    cantidad_preguntas: int
    minutos: int | None                  # cuánto dura abierta la sesión; null si no lo dijo
    alumnos_esperados: int | None
    subtemas: list[str]
    indicaciones: str                    # todo lo demás que pidió, o el contenido de la foto, en pocas líneas
    escala_min: float
    escala_max: float
    escala_aprueba: float


class Dibujo(BaseModel):
    """Una ilustración que el juego dibuja con datos. Los campos que no aplican van en null."""
    tipo: Literal["ninguna", "fraccion", "conjunto", "recta"]
    forma: Literal["circulo", "barra"] | None
    partes: int | None
    resaltadas: int | None
    objeto: Literal["manzana", "estrella", "oveja", "pelota", "flor"] | None
    cantidad: int | None
    resaltados: int | None
    desde: float | None
    hasta: float | None
    divisiones: int | None
    punto: float | None


class PreguntaEscrita(BaseModel):
    subtema: str
    enunciado: str
    tipo: Literal["opcion_multiple", "verdadero_falso"]
    opciones: list[str]
    correcta: int                        # posición de la opción correcta, desde 0
    pistas: list[str]
    al_acertar: str
    al_fallar: str
    dibujo: Dibujo


class Propuesta(BaseModel):
    """Lo que escribe el Pedagogo."""
    titulo: str
    tema: str
    subtemas: list[str]
    preguntas: list[PreguntaEscrita]


class Reemplazo(BaseModel):
    numero: int                          # número de la pregunta que se reemplaza, desde 1
    pregunta: PreguntaEscrita


class Correccion(BaseModel):
    reemplazos: list[Reemplazo]


class Resuelta(BaseModel):
    numero: int
    opcion: int                          # la opción que el Validador considera correcta, desde 0
    segura: bool                         # False si hay más de una respuesta válida, ninguna, o el enunciado confunde
    problema: str                        # qué está mal, en una frase; vacío si nada


class Veredicto(BaseModel):
    """Lo que entrega el Validador después de resolver a ciegas."""
    respuestas: list[Resuelta]


class NivelArmado(BaseModel):
    titulo: str
    explicacion: str                     # dos frases que preparan el nivel; se muestran en refuerzo
    numeros: list[int]                   # preguntas del nivel, por su número, en el orden en que se juegan
    minijuego: Literal["botones", "atrapar", "globos"]   # cómo se responde en ese nivel


class Armado(BaseModel):
    """Cómo organiza el juego el Constructor."""
    titulo: str
    mascota: Literal["oveja", "zorro", "colibri", "robot", "gato"]
    escenario: Literal["granja", "selva", "espacio", "mar", "ciudad"]
    paleta: Literal["calida", "fresca", "noche"]
    niveles: list[NivelArmado]


class Recomendacion(BaseModel):
    alumno: str                          # el alias con que se le presentó: "Alumno 3"
    le_cuesta: str
    evidencia: str                       # una respuesta concreta suya que lo muestra
    que_hacer: str                       # una acción para la próxima clase


class GrupoRefuerzo(BaseModel):
    subtema: str
    nombre: str                          # describe el error que comparten: "Comparan mirando solo el número de abajo"
    alumnos: list[str]                   # alias


class Analisis(BaseModel):
    """Lo que entrega el Analista."""
    resumen: str
    recomendaciones: list[Recomendacion]
    grupos: list[GrupoRefuerzo]


class PlanRefuerzo(BaseModel):
    """Lo que decide el agente de Refuerzo para un grupo."""
    titulo: str
    objetivo: str
    enfoque: str                         # cómo abordar el error: con qué ejemplos, en qué orden
    cantidad_preguntas: int
