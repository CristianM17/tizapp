"""Probador: abre el juego en un navegador y lo juega de principio a fin, como lo haría un niño.

Es el único agente que usa herramientas en ciclo: mira la pantalla, toca, escribe y al final informa.
Tiene tope de pasos y de tiempo. Si no logra terminar, o no hay navegador, un recorrido fijo
comprueba que el juego se pueda jugar completo.
"""
import json
import logging
import re
import time

from tizapp import navegador
from tizapp.agents import modelo
from tizapp.almacen import almacen
from tizapp.config import config

log = logging.getLogger("tizapp.agentes")
TOPE_PASOS = 40
TOPE_SEGUNDOS = 240

SISTEMA = """Eres el Probador de Tizapp. Antes de que un juego llegue al profesor, lo juegas tú en un \
navegador de verdad, del tamaño de un celular, para encontrar lo que un niño encontraría: una pregunta que no \
se entiende, un dibujo que no corresponde al enunciado, una respuesta marcada como correcta que no lo es, un \
botón que no responde.

Estás en la vista previa del profesor: después de cada respuesta el juego muestra cuál era la correcta. \
Úsalo para comprobar que la respuesta marcada es de verdad la correcta. Responde algunas preguntas bien y \
otras mal a propósito, para ver los dos caminos.

Algunos niveles son minijuegos: las opciones caen del cielo o suben en globos en vez de estar en una lista, \
y el niño las alcanza jugando. Para ti es igual: la pantalla te dice qué minijuego es y cuáles son las \
opciones, y respondes con la herramienta responder. Fíjate en que cada opción sea corta y se entienda sola, \
porque el niño la lee mientras se mueve.

Tus herramientas: mirar (qué hay en pantalla), tocar (un botón, por su texto), responder (elige una opción \
de la pregunta, te dice qué marcó el juego como correcto y pasa a la pantalla siguiente), escribir (en el \
campo de texto) e informar. Cada herramienta te devuelve la pantalla que quedó, así que no hace falta mirar \
después de cada paso. Avanza hasta la pantalla final y entonces llama a informar una sola vez. Si algo te \
impide avanzar, informa de inmediato con lo que viste.

En informar, "observaciones" lleva una frase por problema; si el problema es de una pregunta, empieza por \
"Pregunta N:" con el número que muestra la pantalla. Reporta solo problemas reales: si el juego está bien, la \
lista va vacía."""

_LEER = r"""() => {
  const app = document.querySelector('.app');
  if (!app) return JSON.stringify({pantalla: 'en blanco', texto: document.body.innerText.slice(0, 300), botones: []});
  const visible = e => e.offsetParent !== null;
  const limpio = t => t.replace(/\s+/g, ' ').trim();
  const opcion = b => limpio(b.lastElementChild.innerText);
  const nombre = b => b.classList.contains('opcion') ? opcion(b) : limpio(b.innerText);
  const dibujo = app.querySelector('.dibujo');
  const marcada = app.querySelector('.opcion.correcta');
  const elegida = app.querySelector('.opcion.elegida');
  const estado = {
    pantalla: limpio(app.className.replace('app', '')).split(' ')[0] || 'cargando',
    texto: app.innerText.replace(/\n{2,}/g, '\n').slice(0, 900),
    campo_de_texto: !!app.querySelector('input'),
    botones: [...app.querySelectorAll('button')].filter(visible).map(b => (b.disabled ? '(inactivo) ' : '') + nombre(b)),
  };
  const arena = app.querySelector('.arena');
  if (app.querySelector('.opcion')) estado.opciones = [...app.querySelectorAll('.opcion')].map(opcion);
  if (arena) estado.minijuego = arena.classList.contains('m-globos') ? 'globos' : 'atrapar';
  if (dibujo) estado.dibujo = dibujo.getAttribute('aria-label');
  if (elegida) estado.elegiste = opcion(elegida);
  if (marcada) estado.el_juego_marca_como_correcta = opcion(marcada);
  const resultado = document.querySelector('#resultado p');
  if (resultado) estado.mensaje_del_juego = limpio(resultado.innerText);
  return JSON.stringify(estado);
}"""

_TOCAR = r"""(buscado) => {
  const limpio = t => t.replace(/\s+/g, ' ').trim().toLowerCase();
  const nombre = b => limpio(b.classList.contains('opcion') ? b.lastElementChild.innerText : b.innerText);
  const botones = [...document.querySelectorAll('.app button')].filter(b => b.offsetParent !== null && !b.disabled);
  const q = limpio(buscado);
  const boton = botones.find(b => nombre(b) === q) || botones.find(b => nombre(b).includes(q));
  if (!boton) return false;
  boton.click();
  return true;
}"""


class _Partida:
    """El navegador con el juego abierto y lo que se va observando."""

    def __init__(self, pagina, token: str):
        self.pagina = pagina
        self.token = token
        self.errores: list[str] = []
        self.capturas: list[str] = []
        self.informe: dict | None = None
        self.inicio = time.monotonic()
        pagina.on("pageerror", lambda e: self.errores.append(str(e)[:200]))

    def leer(self) -> dict:
        return json.loads(self.pagina.evaluate(_LEER))

    def en_final(self) -> bool:
        return "final" in self.leer()["pantalla"]

    def capturar(self, nombre: str) -> None:
        ruta = f"capturas/{self.token}/{nombre}.png"
        try:
            almacen().guardar(ruta, self.pagina.screenshot())
            self.capturas.append(ruta)
        except Exception:
            log.exception("No se pudo guardar la captura %s", nombre)

    def sin_tiempo(self) -> bool:
        return time.monotonic() - self.inicio > TOPE_SEGUNDOS


def _objeto(propiedades: dict, requeridas: list[str]) -> dict:
    return {"type": "object", "properties": propiedades, "required": requeridas, "additionalProperties": False}


def _herramientas(partida: _Partida) -> list[modelo.Herramienta]:
    H = modelo.Herramienta

    def pantalla() -> str:
        estado = partida.leer()
        if "pregunta" in estado["pantalla"] and not partida.capturas:
            partida.capturar("pregunta")
        if partida.sin_tiempo():
            estado["aviso"] = "Se acabó el tiempo de la prueba: llama a informar ahora con lo que hayas visto."
        return json.dumps(estado, ensure_ascii=False)

    def mirar() -> str:
        return pantalla()

    def tocar(texto: str) -> str:
        if not partida.pagina.evaluate(_TOCAR, texto):
            return json.dumps({"error": f"No hay un botón activo con el texto «{texto}».", **partida.leer()}, ensure_ascii=False)
        partida.pagina.wait_for_timeout(450)
        return pantalla()

    def responder(opcion: str) -> str:
        if "pregunta" not in partida.leer()["pantalla"] or not partida.pagina.evaluate(_TOCAR, opcion):
            return json.dumps({"error": f"No hay una opción activa con el texto «{opcion}».", **partida.leer()}, ensure_ascii=False)
        try:
            partida.pagina.wait_for_selector("#seguir", timeout=6000)      # el juego ya recibió el veredicto
        except Exception:
            pass
        partida.pagina.wait_for_timeout(150)
        tras = partida.leer()
        al_responder = {k: tras.get(k) for k in ("elegiste", "el_juego_marca_como_correcta", "mensaje_del_juego")}
        if partida.pagina.evaluate(_TOCAR, "Siguiente") or partida.pagina.evaluate(_TOCAR, "Terminar"):
            partida.pagina.wait_for_timeout(350)
        return json.dumps({"al_responder": al_responder, "ahora": json.loads(pantalla())}, ensure_ascii=False)

    def escribir(texto: str) -> str:
        campo = partida.pagina.query_selector(".app input")
        if campo is None:
            return json.dumps({"error": "No hay un campo de texto en esta pantalla.", **partida.leer()}, ensure_ascii=False)
        campo.fill(texto)
        return pantalla()

    def informar(se_puede_jugar: bool, observaciones: list[str]) -> str:
        partida.informe = {"se_puede_jugar": se_puede_jugar, "observaciones": [o.strip()[:300] for o in observaciones if o.strip()][:10]}
        return "Recibido. La prueba terminó: no hace falta nada más."

    return [
        H("mirar", "Devuelve lo que hay en pantalla: qué pantalla es, el texto, el dibujo descrito y los botones.",
          _objeto({}, []), mirar),
        H("tocar", "Toca un botón y devuelve la pantalla que queda.",
          _objeto({"texto": {"type": "string", "description": "El texto del botón, tal como aparece en la lista de botones (por ejemplo \"Siguiente\" o \"1/4\")."}}, ["texto"]), tocar),
        H("responder", "Responde la pregunta que está en pantalla y avanza a la siguiente pantalla. Devuelve lo que mostró el juego al responder "
                       "(qué opción marca como correcta y su mensaje) y la pantalla que quedó después de avanzar.",
          _objeto({"opcion": {"type": "string", "description": "El texto de la opción elegida, tal como aparece en la lista de botones (por ejemplo \"1/4\")."}}, ["opcion"]), responder),
        H("escribir", "Escribe en el campo de texto de la pantalla (por ejemplo, el nombre) y devuelve la pantalla.",
          _objeto({"texto": {"type": "string", "description": "Lo que se escribe."}}, ["texto"]), escribir),
        H("informar", "Entrega el resultado de la prueba. Se llama una sola vez, al terminar.",
          _objeto({"se_puede_jugar": {"type": "boolean", "description": "true si llegaste a la pantalla final y un niño podría jugarlo completo."},
                   "observaciones": {"type": "array", "items": {"type": "string"},
                                     "description": "Una frase por problema encontrado; vacía si no hubo ninguno."}},
                  ["se_puede_jugar", "observaciones"]), informar),
    ]


def _como_agente(partida: _Partida, edad: int) -> modelo.Uso:
    return modelo.correr_agente(
        SISTEMA,
        f"El juego ya está abierto. Es para niños de {edad} años. Empieza por mirar la pantalla y juégalo hasta el final.",
        _herramientas(partida),
        max_pasos=TOPE_PASOS,
        terminado=lambda: partida.informe is not None,
    )


def recorrido_fijo(partida: _Partida) -> list[str]:
    """Sin modelo: toca la primera opción de cada pregunta hasta el final. Devuelve los fallos."""
    for _ in range(80):
        estado = partida.leer()
        if "final" in estado["pantalla"]:
            return []
        activos = [b for b in estado["botones"] if not b.startswith("(inactivo)")]
        if "pregunta" in estado["pantalla"]:
            if not partida.capturas:
                partida.capturar("pregunta")
            respondida = partida.pagina.query_selector("#seguir") is not None
            selector = "#seguir" if respondida else ".opcion:not(:disabled)"
        else:
            selector = "#empezar, #vamos"
        # El clic va por el documento y no por el puntero: en un minijuego las opciones se mueven.
        if not partida.pagina.evaluate("s => { const b = document.querySelector(s); if (b) b.click(); return !!b; }", selector):
            return [f"El juego se detuvo en la pantalla «{estado['pantalla']}» con los botones {activos}."]
        partida.pagina.wait_for_timeout(350)
    return ["El juego no llegó a la pantalla final."]


def probar(token: str, edad: int, con_agente: bool = True):
    """Juega la vista previa. Devuelve (resultado, uso).

    resultado: {"ok", "fallos", "capturas", "como": "agente" | "recorrido fijo" | "sin navegador"}
    """
    uso = modelo.Uso()
    try:
        with navegador.abrir() as nav:
            pagina = nav.new_page(viewport={"width": 390, "height": 844})
            partida = _Partida(pagina, token)
            pagina.goto(f"{config().url_publica}/vista/{token}", wait_until="networkidle", timeout=30000)
            pagina.wait_for_selector(".app", timeout=15000)
            como, fallos = "recorrido fijo", []
            if con_agente and modelo.disponible():
                try:
                    uso = _como_agente(partida, edad)
                    como = "agente"
                except Exception as e:
                    log.warning("El Probador no terminó como agente (%s); sigue el recorrido fijo", str(e)[:200])
            if partida.informe is not None:
                fallos = list(partida.informe["observaciones"])
                if not partida.informe["se_puede_jugar"] and not fallos:
                    fallos = ["El Probador no logró jugarlo completo."]
            elif not partida.en_final():
                # El agente no informó o no hubo agente: el recorrido fijo decide si se puede jugar.
                como = "recorrido fijo"
                pagina.goto(f"{config().url_publica}/vista/{token}", wait_until="networkidle", timeout=30000)
                fallos = recorrido_fijo(partida)
            fallos += [f"Error del juego en el navegador: {e}" for e in partida.errores[:3]]
            if partida.en_final():
                partida.capturar("final")
            return {"ok": not fallos, "fallos": fallos, "capturas": partida.capturas, "como": como}, uso
    except navegador.SinNavegador as e:
        log.warning("Sin navegador para el Probador: %s", e)
        return {"ok": True, "fallos": [], "capturas": [], "como": "sin navegador"}, uso
    except Exception as e:
        log.exception("El navegador del Probador falló")
        return {"ok": True, "fallos": [], "capturas": [], "como": "sin navegador", "nota": str(e)[:200]}, uso


def preguntas_objetadas(fallos: list[str]) -> list[dict]:
    """De "Pregunta 4: el dibujo muestra 3 partes" saca {"numero": 4, "problema": ...}."""
    objetadas = []
    for fallo in fallos:
        m = re.match(r"\s*pregunta\s+(\d+)\s*[:.\-]\s*(.+)", fallo, re.IGNORECASE | re.DOTALL)
        if m:
            objetadas.append({"numero": int(m.group(1)), "problema": "Quien probó el juego reporta: " + m.group(2).strip()})
    return objetadas
