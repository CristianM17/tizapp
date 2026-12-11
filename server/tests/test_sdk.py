"""El SDK de verdad contra una API simulada: qué se envía y cómo se lee la respuesta.

No llama a Anthropic. Sirve para que un cambio de versión del SDK, o un parámetro que la API ya
no acepta (temperatura, herramienta forzada, razonamiento configurado), se note aquí y no en clase.
"""
import json

import httpx
import pytest

import falso

anthropic = pytest.importorskip("anthropic")


def _respuesta(contenido, motivo="end_turn"):
    return {"id": "msg_prueba", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": contenido,
            "stop_reason": motivo, "stop_sequence": None, "usage": {"input_tokens": 120, "output_tokens": 30}}


@pytest.fixture
def api(entorno):
    """api(respuestas) instala un cliente real cuya red es simulada. Devuelve la lista de peticiones vistas."""
    from tizapp.agents import modelo

    def instalar(respuestas):
        vistas, cola = [], list(respuestas)

        def responder(peticion: httpx.Request):
            vistas.append({"ruta": peticion.url.path, "beta": peticion.headers.get("anthropic-beta", ""), "cuerpo": json.loads(peticion.read())})
            siguiente = cola.pop(0)
            if isinstance(siguiente, int):
                return httpx.Response(siguiente, json={"type": "error", "error": {"type": "invalid_request_error", "message": "no"}})
            return httpx.Response(200, json=siguiente)

        modelo.usar_cliente(anthropic.Anthropic(api_key="clave-de-prueba", max_retries=0,
                                                http_client=httpx.Client(transport=httpx.MockTransport(responder))))
        return vistas

    yield instalar
    modelo.usar_cliente(None)


def test_una_llamada_pide_salida_estructurada_con_esfuerzo_y_respaldo(api):
    from tizapp.agents import modelo, orquestador

    vistas = api([_respuesta([{"type": "text", "text": json.dumps(falso.pedido(edad=None))}])])
    pedido, uso = orquestador.interpretar("Quiero un juego de fracciones", imagen=b"\xff\xd8foto")

    assert pedido["tema"] == "fracciones" and pedido["edad"] is None and orquestador.falta(pedido) == ["edad"]
    assert (uso.entrada, uso.salida) == (120, 30)
    cuerpo = vistas[0]["cuerpo"]
    assert cuerpo["model"] == "claude-opus-5-5" and cuerpo["fallbacks"] == "default"
    assert modelo.BETA_RESPALDO in vistas[0]["beta"]
    assert cuerpo["output_config"]["effort"] == "low" and cuerpo["output_config"]["format"]["type"] == "json_schema"
    assert not {"temperature", "top_p", "top_k", "thinking", "tool_choice"} & set(cuerpo)
    assert all(m["role"] == "user" for m in cuerpo["messages"])                         # sin turno del asistente prellenado
    imagen, texto = cuerpo["messages"][0]["content"]
    assert imagen["source"] == {"type": "base64", "media_type": "image/jpeg", "data": "/9hmb3Rv"}
    assert "solo envió la foto" not in texto["text"]


def test_sin_respaldo_disponible_se_reintenta_sin_el(api):
    from tizapp.agents import modelo, orquestador

    vistas = api([400, _respuesta([{"type": "text", "text": json.dumps(falso.pedido())}])])
    pedido, _ = orquestador.interpretar("Evaluación de fracciones para niños de 9 años")
    assert pedido["edad"] == 9
    assert "fallbacks" in vistas[0]["cuerpo"] and "fallbacks" not in vistas[1]["cuerpo"]
    assert modelo.BETA_RESPALDO not in vistas[1]["beta"]


@pytest.mark.parametrize("motivo", ["refusal", "max_tokens"])
def test_un_rechazo_o_un_corte_es_un_paso_fallido(api, motivo):
    from tizapp.agents import modelo, orquestador

    api([_respuesta([{"type": "text", "text": "{"}] if motivo == "max_tokens" else [], motivo)])
    with pytest.raises(modelo.PasoFallido):
        orquestador.interpretar("Evaluación de fracciones")


def test_el_probador_usa_el_ciclo_de_herramientas_del_sdk(api):
    from tizapp.agents import probador

    class Pagina:
        tocados = []

        def evaluate(self, guion, argumento=None):
            self.tocados.append(argumento)
            return True

        def wait_for_timeout(self, ms):
            pass

    class Partida:
        pagina, capturas, informe = Pagina(), ["ya"], None

        def leer(self):
            return {"pantalla": "final" if self.pagina.tocados else "bienvenida", "texto": "…", "botones": ["Probar el juego"]}

        def sin_tiempo(self):
            return False

    vistas = api([
        _respuesta([{"type": "tool_use", "id": "t1", "name": "mirar", "input": {}}], "tool_use"),
        _respuesta([{"type": "tool_use", "id": "t2", "name": "tocar", "input": {"texto": "Probar el juego"}}], "tool_use"),
        _respuesta([{"type": "tool_use", "id": "t3", "name": "informar",
                     "input": {"se_puede_jugar": True, "observaciones": ["Pregunta 2: la pista dice la respuesta."]}}], "tool_use"),
        _respuesta([{"type": "text", "text": "Listo."}]),
    ])
    partida = Partida()
    uso = probador._como_agente(partida, edad=9)

    assert partida.informe == {"se_puede_jugar": True, "observaciones": ["Pregunta 2: la pista dice la respuesta."]}
    assert partida.pagina.tocados == ["Probar el juego"] and uso.entrada == 480
    primera = vistas[0]["cuerpo"]
    assert [h["name"] for h in primera["tools"]] == ["mirar", "tocar", "responder", "escribir", "informar"]
    assert primera["cache_control"] == {"type": "ephemeral"}
    assert primera["tools"][1]["input_schema"]["required"] == ["texto"]
    assert primera["output_config"] == {"effort": "low"} and "tool_choice" not in primera and "temperature" not in primera
    resultado = vistas[1]["cuerpo"]["messages"][-1]["content"][0]                        # lo que vio el modelo tras mirar
    assert resultado["type"] == "tool_result" and '"pantalla": "bienvenida"' in str(resultado["content"])
    assert '"pantalla": "final"' in str(vistas[2]["cuerpo"]["messages"][-1]["content"][0]["content"])
