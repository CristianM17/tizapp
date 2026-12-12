"""Hojas respondidas a mano: de lo que leyó el Lector a las respuestas guardadas.

Todo aquí es código sin modelo. El Lector solo dice qué hay en el papel; este módulo lo acomoda
a las preguntas del juego, se lo muestra al profesor, aplica sus correcciones y, cuando confirma,
guarda las respuestas por el mismo camino que usa un niño que juega en el celular.
"""
import re

from sqlalchemy.orm import Session

from tizapp import contrato
from tizapp.db.modelos import Sesion
from tizapp.servicios import juegos, sesiones

LETRAS = "ABCD"
_SIN_MARCAR = r"nada|ninguna|vac[ií]a|blanco|en blanco|sin marcar"
_MARCA = re.compile(rf"(?<![\w])(\d{{1,2}})\s*[-:=.)]?\s*(?:es\s+)?(?:la\s+)?([a-d]|{_SIN_MARCAR})(?![\w])", re.I)
_NOMBRE = re.compile(r"^\s*(?:el\s+)?nombre\s*(?:es)?\s*[:=]?\s*(.+)$", re.I)


def preguntas_de(sesion: Sesion) -> list[dict]:
    completo, _, _ = juegos.cargar(sesion.juego)
    return contrato.preguntas(completo)


def acomodar(lectura: dict, preguntas: list[dict]) -> dict:
    """Lo que leyó el Lector, ajustado al juego: una respuesta (o ninguna) por pregunta y la lista de dudas."""
    por_numero = {m["numero"]: m for m in lectura.get("marcas") or []}
    respuestas: list[int | None] = []
    dudas: dict[str, str] = {}
    for numero, pregunta in enumerate(preguntas, 1):
        marca = por_numero.get(numero)
        letra = (marca or {}).get("marcada", "ninguna")
        if letra in LETRAS and LETRAS.index(letra) < len(pregunta["opciones"]):
            respuestas.append(LETRAS.index(letra))
            continue
        respuestas.append(None)
        if letra == "dudosa":
            dudas[str(numero)] = (marca.get("nota") or "no se distingue cuál marcó").strip()[:80]
        elif letra in LETRAS:
            dudas[str(numero)] = f"leí la {letra} y esa pregunta no la tiene"
    nombre = sesiones._limpio(lectura.get("nombre") or "")
    return {
        "nombre": nombre,
        "nombre_dudoso": bool(nombre and lectura.get("nombre_dudoso")),
        "codigo": (lectura.get("codigo") or "").strip().upper().replace(" ", "")[:12],
        "respuestas": respuestas,
        "dudas": dudas,
    }


def aciertos(hoja: dict, sesion: Sesion) -> int:
    _, _, clave = juegos.cargar(sesion.juego)
    return sum(1 for pregunta, opcion in zip(preguntas_de(sesion), hoja["respuestas"])
               if opcion is not None and opcion == clave["preguntas"][pregunta["id"]]["correcta"])


def ya_termino(sesion: Sesion, nombre: str) -> bool:
    clave = nombre.casefold()
    return any(p.clave == clave and any(i.completo for i in p.intentos) for p in sesion.participantes)


def _las(numeros: list[str]) -> str:
    numeros = [f"la {n}" for n in numeros]
    return numeros[0] if len(numeros) == 1 else ", ".join(numeros[:-1]) + " y " + numeros[-1]


def texto(hoja: dict, sesion: Sesion) -> str:
    """Lo que ve el profesor antes de guardar: qué se leyó, qué quedó en duda y cuánto sacaría."""
    respuestas = hoja["respuestas"]
    lineas = [f"Hoja de «{sesion.juego.titulo}»"]
    if hoja["nombre"]:
        lineas.append(f"Alumno: {hoja['nombre']}" + (" (revisa el nombre: la letra no es clara)" if hoja["nombre_dudoso"] else ""))
    else:
        lineas.append("Alumno: no pude leer el nombre")
    lineas.append("")
    celdas = [f"{n}-{'?' if str(n) in hoja['dudas'] else '·' if r is None else LETRAS[r]}" for n, r in enumerate(respuestas, 1)]
    lineas += ["   ".join(celdas[i:i + 5]) for i in range(0, len(celdas), 5)]
    lineas += ["", f"Aciertos: {aciertos(hoja, sesion)} de {len(respuestas)}"]
    en_blanco = [str(n) for n, r in enumerate(respuestas, 1) if r is None and str(n) not in hoja["dudas"]]
    if en_blanco:
        lineas.append(f"Sin marcar: {_las(en_blanco)}.")
    for numero, nota in hoja["dudas"].items():
        lineas.append(f"No pude leer la {numero}: {nota}.")
    if hoja["codigo"] and hoja["codigo"] != sesion.codigo:
        lineas.append(f"Ojo: en la hoja leí el código {hoja['codigo']} y este juego es el {sesion.codigo}.")
    if hoja["nombre"] and ya_termino(sesion, hoja["nombre"]):
        lineas.append(f"Ya hay un resultado de {hoja['nombre']} en este juego. Si guardas este, cuenta el mejor de los dos.")
    lineas.append("")
    if not hoja["nombre"]:
        lineas.append("Toca Corregir y escríbeme el nombre para poder guardarla.")
    elif hoja["dudas"]:
        lineas.append("Si la guardas así, lo que no pude leer queda sin responder. O toca Corregir y dime qué marcó.")
    else:
        lineas.append("¿La guardo así?")
    return "\n".join(lineas)


def botones(hoja: dict, solicitud_id: int) -> list:
    fila = [("Corregir", f"hc:{solicitud_id}"), ("Descartar", f"hx:{solicitud_id}")]
    return [[("Guardar", f"hg:{solicitud_id}")] + fila] if hoja["nombre"] else [fila]


def corregir(hoja: dict, mensaje: str) -> int:
    """Aplica lo que escribió el profesor («4 C», «7 nada», «nombre Ana Pérez»). Devuelve cuántas cosas cambió."""
    cambios = 0
    for parte in re.split(r"[,;\n]+", mensaje):
        nombre = _NOMBRE.match(parte)
        marcas = [] if nombre else _MARCA.findall(parte)
        if nombre:
            hoja["nombre"], hoja["nombre_dudoso"] = sesiones._limpio(nombre.group(1)), False
            cambios += 1
        elif not marcas and not hoja["nombre"] and parte.strip() and not any(c.isdigit() for c in parte):
            # Cuando falta el nombre, un texto sin números es el nombre.
            hoja["nombre"], hoja["nombre_dudoso"] = sesiones._limpio(parte), False
            cambios += 1
        for numero, valor in marcas:
            indice = int(numero) - 1
            if not 0 <= indice < len(hoja["respuestas"]):
                continue
            letra = valor.upper()
            hoja["respuestas"][indice] = LETRAS.index(letra) if letra in LETRAS else None
            hoja["dudas"].pop(str(indice + 1), None)
            cambios += 1
    return cambios


def guardar(db: Session, sesion: Sesion, hoja: dict) -> tuple[int, int, bool]:
    """Guarda la hoja como un intento terminado. Devuelve (aciertos, preguntas, ya terminaron todos los esperados)."""
    intento = sesiones.registrar_alumno(db, sesion, hoja["nombre"])
    buenas = 0
    for pregunta, opcion in zip(preguntas_de(sesion), hoja["respuestas"]):
        if opcion is not None and opcion < len(pregunta["opciones"]):
            buenas += sesiones.responder(db, sesion, intento, pregunta["id"], opcion).correcta
    todos = sesiones.completar(db, sesion, intento)
    return buenas, len(hoja["respuestas"]), todos
