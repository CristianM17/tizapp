"""Constructor: organiza las preguntas en niveles, elige cómo se juega cada uno y arma el game.json.

El modelo decide lo que es criterio (cómo agrupar, qué mascota). El ensamblado y la comprobación
contra el contrato son código: un juego que no cumple el contrato no sale de aquí.
"""
import json
import logging

from tizapp import contrato
from tizapp.agents import modelo
from tizapp.agents.esquemas import Armado

SISTEMA = """Eres el Constructor de Tizapp. Recibes las preguntas ya validadas de un juego escolar y decides \
cómo se juega: en qué niveles se agrupan, con qué minijuego se responde cada nivel y con qué ambiente visual. \
El niño tiene que sentir que está jugando, no llenando un cuestionario.

- niveles: entre 1 y 4, cada uno con 2 a 5 preguntas (un juego de 3 preguntas puede ir en un solo nivel). \
Agrupa por subtema y ordena de lo más fácil a lo más difícil, para que el niño gane confianza al empezar. \
"numeros" lleva los números de las preguntas de ese nivel; cada pregunta aparece exactamente una vez.
- titulo de cada nivel: corto y que un niño entienda ("¿Cuál es mayor?"), no el nombre técnico del subtema.
- explicacion de cada nivel: dos frases sencillas que recuerdan la idea antes de empezar. Se muestra en los \
juegos de refuerzo; no debe contener la respuesta de ninguna pregunta.
- minijuego de cada nivel: cómo responde el niño. "atrapar": las opciones caen del cielo y el niño mueve la \
mascota para recibir la correcta y esquivar las demás. "globos": las opciones suben en globos y el niño toca el \
que lleva la correcta. "botones": una lista para tocar, sin movimiento. Prefiere atrapar o globos siempre que \
las opciones del nivel sean cortas (un número, una fracción, una o dos palabras, Verdadero y Falso) y alterna \
entre los dos de un nivel al siguiente para que cada nivel se sienta distinto. Deja "botones" para los niveles \
cuyas opciones son frases, o donde hay que leer con calma para decidir. No hace falta contar letras: si una \
opción no cabe en la pieza, esa pregunta se responde con botones.
- titulo del juego: hasta 60 caracteres, atractivo para la edad.
- mascota, escenario y paleta: los que mejor acompañen el tema y la edad. Si las preguntas hablan de un lugar \
(una granja, el mar), que el escenario coincida. "noche" es una paleta oscura: úsala solo si el tema lo pide \
(el espacio)."""


log = logging.getLogger("tizapp.agentes")


class JuegoInvalido(ValueError):
    def __init__(self, problemas: list[str]):
        super().__init__("; ".join(problemas))
        self.problemas = problemas


def revisar_forma(propuesta: dict) -> list[dict]:
    """Problemas que impiden armar el juego. Van al Pedagogo igual que las objeciones del Validador."""
    observaciones = []
    if not propuesta["preguntas"]:
        raise JuegoInvalido(["El Pedagogo no escribió preguntas"])
    for n, p in enumerate(propuesta["preguntas"], 1):
        opciones = [o.strip() for o in p["opciones"]]
        problema = None
        if p["tipo"] == "verdadero_falso":
            if len(opciones) != 2 or not (0 <= p["correcta"] < 2):
                problema = "Una pregunta de verdadero o falso lleva las opciones Verdadero y Falso."
        elif not 2 <= len(opciones) <= 4:
            problema = "Debe tener entre 2 y 4 opciones."
        elif len({o.casefold() for o in opciones}) != len(opciones):
            problema = "Tiene opciones repetidas."
        elif any(not o or len(o) > 60 for o in opciones):
            problema = "Cada opción debe tener entre 1 y 60 caracteres."
        elif not 0 <= p["correcta"] < len(opciones):
            problema = "La respuesta marcada no corresponde a ninguna opción."
        if problema is None and not 5 <= len(p["enunciado"].strip()) <= 240:
            problema = "El enunciado debe tener entre 5 y 240 caracteres."
        if problema:
            observaciones.append({"numero": n, "problema": problema})
    return observaciones


def _dibujo(d: dict) -> dict | None:
    """El dibujo en la forma del contrato, o None si no es válido (un dibujo malo es peor que ninguno)."""
    try:
        if d["tipo"] == "fraccion" and d["forma"] and 1 <= d["partes"] <= 12 and 0 <= d["resaltadas"] <= d["partes"]:
            return {"tipo": "fraccion", "forma": d["forma"], "partes": int(d["partes"]), "resaltadas": int(d["resaltadas"])}
        if d["tipo"] == "conjunto" and d["objeto"] and 1 <= d["cantidad"] <= 20 and 0 <= d["resaltados"] <= d["cantidad"]:
            return {"tipo": "conjunto", "objeto": d["objeto"], "cantidad": int(d["cantidad"]), "resaltados": int(d["resaltados"])}
        if d["tipo"] == "recta" and d["desde"] < d["hasta"] and 1 <= d["divisiones"] <= 20:
            punto = d["punto"] if d["punto"] is not None and d["desde"] <= d["punto"] <= d["hasta"] else None
            return {"tipo": "recta", "desde": d["desde"], "hasta": d["hasta"], "divisiones": int(d["divisiones"]), "punto": punto}
    except (TypeError, KeyError):
        pass
    return None


def _subtemas(propuesta: dict) -> list[str]:
    vistos = []
    for s in propuesta["subtemas"] + [p["subtema"] for p in propuesta["preguntas"]]:
        s = " ".join(s.split())[:60]
        if len(s) >= 2 and s.casefold() not in [v.casefold() for v in vistos]:
            vistos.append(s)
    usados = {p["subtema"].casefold() for p in propuesta["preguntas"]}
    return [s for s in vistos if s.casefold() in usados][:6] or vistos[:1]


def _pregunta(p: dict, n: int, subtemas: list[str]) -> dict:
    por_nombre = {s.casefold(): s for s in subtemas}
    subtema = por_nombre.get(" ".join(p["subtema"].split())[:60].casefold(), subtemas[0])
    if p["tipo"] == "verdadero_falso":
        # El contrato pide Verdadero y Falso en ese orden; la correcta se reubica por su texto.
        es_verdadero = p["opciones"][p["correcta"]].strip().casefold().startswith("v")
        opciones, correcta = ["Verdadero", "Falso"], 0 if es_verdadero else 1
    else:
        opciones, correcta = [o.strip() for o in p["opciones"]], p["correcta"]
    pregunta = {
        "id": f"p{n}", "subtema": subtema, "enunciado": p["enunciado"].strip()[:240],
        "tipo": p["tipo"], "opciones": opciones, "correcta": correcta, "peso": 1,
        "pistas": [h.strip()[:160] for h in p["pistas"] if len(h.strip()) >= 5][:3],
        "retroalimentacion_acierto": p["al_acertar"].strip()[:160],
        "retroalimentacion_error": p["al_fallar"].strip()[:200],
    }
    dibujo = _dibujo(p["dibujo"])
    if dibujo:
        pregunta["ilustracion"] = dibujo
    return pregunta


def _niveles(armado: dict, total: int) -> list[dict]:
    """Los niveles que propuso el modelo, corregidos para que cada pregunta salga una sola vez."""
    vistos, niveles = set(), []
    for nivel in armado["niveles"]:
        numeros = [n for n in nivel["numeros"] if 1 <= n <= total and not (n in vistos or vistos.add(n))]
        for i in range(0, len(numeros), 8):                      # el contrato admite hasta 8 por nivel
            niveles.append({"titulo": nivel["titulo"], "explicacion": nivel["explicacion"], "numeros": numeros[i:i + 8],
                            "minijuego": nivel.get("minijuego", "botones")})
    faltan = [n for n in range(1, total + 1) if n not in vistos]
    if faltan and niveles and len(niveles[-1]["numeros"]) + len(faltan) <= 8:
        niveles[-1]["numeros"] += faltan
    else:
        for i in range(0, len(faltan), 8):
            niveles.append({"titulo": "Reto final", "explicacion": "", "numeros": faltan[i:i + 8], "minijuego": "botones"})
    return [n for n in niveles if n["numeros"]]


def _minijuego(pedido: str, preguntas: list[dict]) -> str:
    """El minijuego del nivel si sirve para sus preguntas; si no, el otro; si ninguno, botones.

    Sirve cuando al menos la mitad de las preguntas del nivel caben en sus piezas: las que no caben
    las muestra el juego con botones, pero un nivel casi todo de botones no es un minijuego.
    """
    if pedido not in contrato.LIMITE_MINIJUEGO:
        return "botones"
    for nombre in (pedido, *(n for n in contrato.LIMITE_MINIJUEGO if n != pedido)):
        if 2 * sum(contrato.cabe_en_minijuego(nombre, p) for p in preguntas) >= len(preguntas):
            return nombre
    return "botones"


def armado_simple(propuesta: dict) -> dict:
    """Sin modelo: un nivel por subtema, en el orden en que se escribieron, alternando los minijuegos."""
    niveles = []
    for subtema in _subtemas(propuesta):
        numeros = [n for n, p in enumerate(propuesta["preguntas"], 1) if p["subtema"].casefold() == subtema.casefold()]
        if numeros:
            niveles.append({"titulo": subtema[:1].upper() + subtema[1:], "explicacion": "", "numeros": numeros,
                            "minijuego": ("atrapar", "globos")[len(niveles) % 2]})
    return {"titulo": propuesta["titulo"], "mascota": "zorro", "escenario": "selva", "paleta": "fresca", "niveles": niveles}


def orden_de_juego(propuesta: dict, armado: dict) -> list[int]:
    """Los números de las preguntas de la propuesta, en el orden en que se van a jugar."""
    return [n for nivel in _niveles(armado, len(propuesta["preguntas"])) for n in nivel["numeros"]]


def ensamblar(pedido: dict, propuesta: dict, armado: dict, origen: dict, dudosas: list[int]) -> dict:
    """El game.json. Lanza JuegoInvalido si no cumple el contrato.

    Las preguntas se numeran (p1, p2…) en el orden en que se juegan, que es el número que ven el
    niño, el profesor y el Probador en pantalla. `dudosas` llega con los números de la propuesta.
    """
    tema = pedido["tema"].strip()[:80] if len(pedido["tema"].strip()) >= 2 else f"Tema {pedido['tema'].strip()}"
    subtemas = _subtemas(propuesta) or [tema[:60]]
    titulo = next((t.strip() for t in (armado["titulo"], propuesta["titulo"]) if len(t.strip()) >= 3), f"Juego de {tema}")
    armados = _niveles(armado, len(propuesta["preguntas"]))
    if len(armados) > 6:
        raise JuegoInvalido([f"El armado tiene {len(armados)} niveles y el juego admite 6"])
    en_juego = {viejo: nuevo for nuevo, viejo in enumerate((n for nivel in armados for n in nivel["numeros"]), 1)}
    preguntas = {viejo: _pregunta(propuesta["preguntas"][viejo - 1], nuevo, subtemas) for viejo, nuevo in en_juego.items()}
    dudosas = [en_juego[n] for n in dudosas if n in en_juego]
    niveles = []
    for i, nivel in enumerate(armados, 1):
        suyas = [preguntas[n] for n in nivel["numeros"]]
        fila = {"id": f"n{i}", "titulo": (nivel["titulo"].strip() if len(nivel["titulo"].strip()) >= 2 else f"Nivel {i}")[:60]}
        if nivel["explicacion"].strip():
            fila["explicacion"] = nivel["explicacion"].strip()[:300]
        fila["minijuego"] = _minijuego(nivel["minijuego"], suyas)
        fila["preguntas"] = suyas
        niveles.append(fila)
    refuerzo = pedido["categoria"] == "refuerzo"
    juego = {
        "version": 1,
        "meta": {
            "titulo": titulo[:80],
            "tema": tema,
            "subtemas": subtemas,
            "edad": pedido["edad"],
            "idioma": "es",
            "categoria": pedido["categoria"],
            "formato": "mixto",
            "mecanica": "aventura_por_niveles",
            "modo": pedido["modo"],
            "escala": {"min": pedido["escala_min"], "max": pedido["escala_max"], "aprueba": pedido["escala_aprueba"]},
            "pide_nombre": True,
            "tiempo_limite_seg": None,
            "lectura_en_voz_alta": refuerzo or pedido["edad"] <= 9,
            "origen": origen,
        },
        "tema_visual": {"mascota": armado["mascota"], "escenario": armado["escenario"], "paleta": armado["paleta"]},
        "niveles": niveles,
        "validacion": {
            "validador": {"total": len(preguntas), "coinciden": len(preguntas) - len(dudosas),
                          "dudosas": [f"p{n}" for n in sorted(dudosas)]},
            "probador": {"ok": True, "fallos": []},
            "aprobado_por_profesor": False,
            "aprobado_en": None,
        },
    }
    errores = contrato.validar(juego)
    if errores:
        raise JuegoInvalido(errores)
    return juego


def construir(pedido: dict, propuesta: dict, origen: dict, dudosas: list[int]):
    """(game.json, armado, uso). Si la organización del modelo no sirve, se usa la simple."""
    resumen = [{"numero": n, "subtema": p["subtema"], "enunciado": p["enunciado"]} for n, p in enumerate(propuesta["preguntas"], 1)]
    contenido = (f"Tema: {pedido['tema']}. Edad: {pedido['edad']} años. "
                 f"Tipo: {pedido['categoria']}. Título provisional: {propuesta['titulo']}\n\nPreguntas:\n"
                 + json.dumps(resumen, ensure_ascii=False, indent=1))
    uso = modelo.Uso()
    try:
        armado, uso = modelo.pedir(Armado, SISTEMA, contenido, esfuerzo="low", max_tokens=4000)
        armado = armado.model_dump()
        juego = ensamblar(pedido, propuesta, armado, origen, dudosas)
    except (modelo.PasoFallido, JuegoInvalido) as e:
        log.warning("El armado del modelo no sirvió (%s); se usa el armado simple", str(e)[:200])
        armado = armado_simple(propuesta)
        juego = ensamblar(pedido, propuesta, armado, origen, dudosas)
    armado["orden"] = orden_de_juego(propuesta, armado)
    return juego, armado, uso
