"""Un modelo de mentira para las pruebas: responde con el tipo pedido, sin llamar a la API.

Cada agente pide un tipo distinto (Pedido, Propuesta, Veredicto…), así que el tipo dice quién llama.
`llamadas` guarda todo lo que se le envió, para comprobar qué vio cada agente.
"""
import json
from types import SimpleNamespace

# enunciado -> (opciones, la que es correcta de verdad)
VERDAD = {
    "¿Qué fracción de la pizza está pintada?": (["1/4", "3/4", "1/3"], 0),
    "Una barra tiene 8 partes y 3 están pintadas. ¿Qué fracción es?": (["3/8", "8/3", "5/8"], 0),
    "La mitad de un pastel se escribe 1/2.": (["Verdadero", "Falso"], 0),
    "¿Cuál fracción es mayor?": (["1/2", "1/4", "1/8"], 0),
    "¿Cuál es menor que 1/3?": (["1/2", "1/5", "2/3"], 1),
    "2/4 es mayor que 3/4.": (["Verdadero", "Falso"], 1),
}
SUBTEMAS = ["reconocer fracciones", "comparar fracciones"]


def pregunta(enunciado: str, correcta: int | None = None, **cambios) -> dict:
    opciones, real = VERDAD[enunciado]
    numero = list(VERDAD).index(enunciado)
    dibujo = {"tipo": "ninguna", "forma": None, "partes": None, "resaltadas": None, "objeto": None, "cantidad": None,
              "resaltados": None, "desde": None, "hasta": None, "divisiones": None, "punto": None}
    if numero == 0:
        dibujo.update(tipo="fraccion", forma="circulo", partes=4, resaltadas=1)
    return {
        "subtema": SUBTEMAS[0] if numero < 3 else SUBTEMAS[1], "enunciado": enunciado,
        "tipo": "verdadero_falso" if opciones[0] == "Verdadero" else "opcion_multiple",
        "opciones": list(opciones), "correcta": real if correcta is None else correcta,
        "pistas": ["Mira cuántas partes hay en total.", "Cuenta las partes pintadas."],
        "al_acertar": "Eso es.", "al_fallar": "El número de abajo dice en cuántas partes se partió.",
        "dibujo": dibujo, **cambios,
    }


def hoja(nombre: str | None, letras: str, **cambios) -> dict:
    """Lo que lee el Lector. letras: una por pregunta; "-" es sin marcar y "?" es dudosa."""
    marcas = [{"numero": n, "marcada": {"-": "ninguna", "?": "dudosa"}.get(letra, letra),
               "nota": "dos círculos rellenos" if letra == "?" else ""} for n, letra in enumerate(letras, 1)]
    return {"es_hoja": True, "codigo": None, "nombre": nombre, "nombre_dudoso": False, "marcas": marcas, **cambios}


def pedido(**cambios) -> dict:
    return {"es_pedido": True, "respuesta": "", "tema": "fracciones", "edad": 9, "categoria": "evaluacion", "modo": "individual",
            "cantidad_preguntas": 6, "minutos": None, "alumnos_esperados": None, "subtemas": SUBTEMAS, "indicaciones": "",
            "escala_min": 0, "escala_max": 5, "escala_aprueba": 3, **cambios}


class Modelo:
    """errores: enunciados que el Pedagogo marca mal en su primera versión.
    terco: si es True, el Pedagogo no corrige nunca (el Validador sigue en desacuerdo)."""

    def __init__(self, pedido_=None, errores=(), terco=False, juega=None):
        self.pedido = pedido_ or pedido()
        self.errores = set(errores)
        self.terco = terco
        self.juega = juega                    # función(herramientas) para el Probador
        self.hojas: list[dict] = []           # lo que el Lector "ve" en cada foto, en orden
        self.llamadas: list[tuple[str, dict]] = []
        self.chat = SimpleNamespace(completions=self)

    def de(self, tipo: str) -> list[dict]:
        return [kw for nombre, kw in self.llamadas if nombre == tipo]

    @staticmethod
    def _texto(kw) -> str:
        contenido = kw["messages"][1]["content"]
        return contenido if isinstance(contenido, str) else " ".join(b.get("text", "") for b in contenido)

    def parse(self, **kw):
        formato = kw["response_format"]
        self.llamadas.append((formato.__name__, kw))
        datos = getattr(self, f"_{formato.__name__.lower()}")(self._texto(kw))
        mensaje = SimpleNamespace(refusal=None, parsed=formato.model_validate(datos))
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=mensaje)],
                               usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40))

    def correr_agente(self, sistema, mensaje, herramientas, max_pasos, terminado):
        """Gancho de modelo.correr_agente: en lugar de la API, `juega` usa las herramientas."""
        from tizapp.agents.modelo import Uso

        self.llamadas.append(("Probador", {"system": sistema, "mensaje": mensaje, "tools": list(herramientas.values()),
                                           "max_iterations": max_pasos}))
        (self.juega or jugar_bien)(herramientas)
        return Uso(900, 120)

    # --- lo que responde cada agente ---
    def _pedido(self, texto):
        return self.pedido(texto) if callable(self.pedido) else self.pedido

    def _propuesta(self, texto):
        cantidad = 4 if "Es un refuerzo" in texto else len(VERDAD)
        preguntas = []
        for enunciado in list(VERDAD)[:cantidad]:
            opciones, real = VERDAD[enunciado]
            mala = (real + 1) % len(opciones)
            preguntas.append(pregunta(enunciado, mala if enunciado in self.errores else None))
        return {"titulo": "Fracciones en la granja", "tema": "fracciones", "subtemas": SUBTEMAS, "preguntas": preguntas}

    def _correccion(self, texto):
        observaciones = json.loads(texto[texto.index("estos problemas:\n") + 17:texto.index("\n\nReescribe")])
        todas = json.loads(texto[texto.index("numeradas desde 1:\n") + 19:texto.index("\n\nUn revisor")])
        por_numero = {p["numero"]: p for p in todas}
        reemplazos = []
        for o in observaciones:
            actual = por_numero[o["numero"]]
            nueva = pregunta(actual["enunciado"], actual["correcta"] if self.terco else None)
            reemplazos.append({"numero": o["numero"], "pregunta": nueva})
        return {"reemplazos": reemplazos}

    def _veredicto(self, texto):
        preguntas = json.loads(texto[texto.index("\n\n") + 2:])
        return {"respuestas": [{"numero": p["numero"], "opcion": VERDAD[p["enunciado"]][1], "segura": True, "problema": ""}
                               for p in preguntas]}

    def _armado(self, texto):
        preguntas = json.loads(texto[texto.index("Preguntas:\n") + 11:])
        niveles = {}
        for p in preguntas:
            niveles.setdefault(p["subtema"], []).append(p["numero"])
        return {"titulo": "Fracciones en la granja", "mascota": "oveja", "escenario": "granja", "paleta": "calida",
                "niveles": [{"titulo": s.capitalize(), "explicacion": "Una fracción es una parte de algo.", "numeros": n,
                             "minijuego": ("atrapar", "globos")[i % 2]}
                            for i, (s, n) in enumerate(niveles.items())]}

    def _analisis(self, texto):
        material = json.loads(texto)
        con_fallos = [a["alumno"] for a in material["alumnos"] if a["fallos"]]
        return {
            "resumen": "El grupo reconoce fracciones; lo que más cuesta es compararlas.",
            "recomendaciones": [{"alumno": a["alumno"], "le_cuesta": "comparar fracciones" if a["fallos"] else "nada por ahora",
                                 "evidencia": f"Falló {len(a['fallos'])} preguntas", "que_hacer": "Comparar con tiras de papel."}
                                for a in material["alumnos"]],
            "grupos": [{"subtema": "comparar fracciones", "nombre": "Comparan mirando solo el número de abajo", "alumnos": con_fallos}]
            if con_fallos else [],
        }

    def _lecturahoja(self, texto):
        return self.hojas.pop(0)

    def _planrefuerzo(self, texto):
        return {"titulo": "¿Cuál pedazo es más grande?", "objetivo": "Comparar fracciones con el mismo numerador.",
                "enfoque": "Empezar con dibujos y luego sin ellos.", "cantidad_preguntas": 4}


def jugar_bien(herramientas, observaciones=(), vistas=None):
    """Juega la vista previa hasta el final eligiendo siempre la primera opción, y luego informa."""
    estado = json.loads(herramientas["mirar"].call({}))
    for _ in range(80):
        if "final" in estado["pantalla"]:
            break
        activos = [b for b in estado["botones"] if not b.startswith("(inactivo)")]
        control = next((b for b in activos if b in ("Probar el juego", "Empezar", "Vamos", "A jugar")), None)
        if control:
            estado = json.loads(herramientas["tocar"].call({"texto": control}))
        else:
            opciones = estado.get("opciones")
            assert "pregunta" in estado["pantalla"] and opciones, estado
            paso = json.loads(herramientas["responder"].call({"opcion": opciones[0]}))
            assert "error" not in paso, paso
            if vistas is not None:
                vistas.append(paso["al_responder"])
            estado = paso["ahora"]
        assert "error" not in estado, estado
    herramientas["informar"].call({"se_puede_jugar": "final" in estado["pantalla"], "observaciones": list(observaciones)})
