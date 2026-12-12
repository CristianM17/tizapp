"""El SDK de verdad contra una API simulada: qué se envía y cómo se lee la respuesta.

No llama a OpenAI. Sirve para que un cambio de versión del SDK, o un parámetro que la API ya
no acepta, se note aquí y no en clase.
"""
import json

import httpx
import pytest

import falso

openai = pytest.importorskip("openai")


def _respuesta(mensaje, motivo="stop"):
    return {"id": "chatcmpl-prueba", "object": "chat.completion", "created": 1, "model": "gpt-5.5",
            "choices": [{"index": 0, "finish_reason": motivo, "message": {"role": "assistant", **mensaje}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150}}


def _texto(contenido, motivo="stop", rechazo=None):
    return _respuesta({"content": contenido, "refusal": rechazo}, motivo)


def _herramienta(id_, nombre, argumentos):
    return _respuesta({"content": None, "tool_calls": [
        {"id": id_, "type": "function", "function": {"name": nombre, "arguments": json.dumps(argumentos)}}]}, "tool_calls")


@pytest.fixture
def api(entorno):
    """api(respuestas) instala un cliente real cuya red es simulada. Devuelve la lista de peticiones vistas."""
    from tizapp.agents import modelo

    def instalar(respuestas):
        vistas, cola = [], list(respuestas)

        def responder(peticion: httpx.Request):
            vistas.append({"ruta": peticion.url.path, "cuerpo": json.loads(peticion.read())})
            siguiente = cola.pop(0)
            if isinstance(siguiente, int):
                return httpx.Response(siguiente, json={"error": {"message": "no", "type": "invalid_request_error"}})
            return httpx.Response(200, json=siguiente)

        modelo.usar_cliente(openai.OpenAI(api_key="clave-de-prueba", max_retries=0,
                                          http_client=httpx.Client(transport=httpx.MockTransport(responder))))
        return vistas

    yield instalar
    modelo.usar_cliente(None)


def test_una_llamada_pide_salida_estructurada_con_esfuerzo(api):
    from tizapp.agents import orquestador

    vistas = api([_texto(json.dumps(falso.pedido(edad=None)))])
    pedido, uso = orquestador.interpretar("Quiero un juego de fracciones", imagen=b"\xff\xd8foto")

    assert pedido["tema"] == "fracciones" and pedido["edad"] is None and orquestador.falta(pedido) == ["edad"]
    assert (uso.entrada, uso.salida) == (120, 30)
    assert vistas[0]["ruta"].endswith("/chat/completions")
    cuerpo = vistas[0]["cuerpo"]
    assert cuerpo["model"] == "gpt-5.5" and cuerpo["reasoning_effort"] == "low"
    assert cuerpo["response_format"]["type"] == "json_schema" and cuerpo["response_format"]["json_schema"]["strict"] is True
    assert not {"temperature", "top_p", "tool_choice"} & set(cuerpo)
    assert [m["role"] for m in cuerpo["messages"]] == ["system", "user"]                  # sin turno del asistente prellenado
    imagen, texto = cuerpo["messages"][1]["content"]
    assert imagen == {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,/9hmb3Rv"}}
    assert "solo envió la foto" not in texto["text"]


def test_un_error_de_la_api_es_un_paso_fallido(api):
    from tizapp.agents import modelo, orquestador

    api([400])
    with pytest.raises(modelo.PasoFallido):
        orquestador.interpretar("Evaluación de fracciones para niños de 9 años")


@pytest.mark.parametrize("motivo", ["refusal", "length"])
def test_un_rechazo_o_un_corte_es_un_paso_fallido(api, motivo):
    from tizapp.agents import modelo, orquestador

    api([_texto(None, rechazo="No puedo ayudar con eso.") if motivo == "refusal" else _texto("{", motivo="length")])
    with pytest.raises(modelo.PasoFallido):
        orquestador.interpretar("Evaluación de fracciones")


def test_el_probador_usa_el_ciclo_de_herramientas(api):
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
        _herramienta("t1", "mirar", {}),
        _herramienta("t2", "tocar", {"texto": "Probar el juego"}),
        _herramienta("t3", "informar", {"se_puede_jugar": True, "observaciones": ["Pregunta 2: la pista dice la respuesta."]}),
        _texto("Listo."),
    ])
    partida = Partida()
    uso = probador._como_agente(partida, edad=9)

    assert partida.informe == {"se_puede_jugar": True, "observaciones": ["Pregunta 2: la pista dice la respuesta."]}
    assert partida.pagina.tocados == ["Probar el juego"] and uso.entrada == 360       # tres llamadas; la cuarta no hizo falta
    assert len(vistas) == 3
    primera = vistas[0]["cuerpo"]
    assert [h["function"]["name"] for h in primera["tools"]] == ["mirar", "tocar", "responder", "escribir", "informar"]
    assert primera["tools"][1]["function"]["parameters"]["required"] == ["texto"]
    assert primera["reasoning_effort"] == "low" and "tool_choice" not in primera and "temperature" not in primera
    resultado = vistas[1]["cuerpo"]["messages"][-1]                                        # lo que vio el modelo tras mirar
    assert resultado["role"] == "tool" and resultado["tool_call_id"] == "t1" and '"pantalla": "bienvenida"' in resultado["content"]
    assert '"pantalla": "final"' in vistas[2]["cuerpo"]["messages"][-1]["content"]
