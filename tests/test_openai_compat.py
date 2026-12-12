"""Backend compatible con OpenAI (modo nube opcional, p. ej. Groq) contra un servidor simulado."""

import pytest

from abogacia import llm as modulo_llm
from abogacia.benchmark import cargar_casos
from abogacia.evaluacion import evaluar_caso
from abogacia.llm import LLM, LLMError, OpenAICompatBackend
from abogacia.pipeline import Opciones, Pipeline
from tests.fake_openai import ServidorOpenAIFalso
from tests.guion import Guion

ESQ = {"type": "object", "properties": {"x": {"type": "string"}}}
MSGS = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]


@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch):
    esperas = []
    monkeypatch.setattr(modulo_llm.time, "sleep", lambda s: esperas.append(s))
    return esperas


def _chat(srv):
    b = OpenAICompatBackend(srv.url, api_key="k", timeout=5)
    return b, b.chat("m", MSGS, esquema=ESQ, temperatura=0.0, num_ctx=4096)


def test_429_respeta_retry_after(sin_esperas):
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', fallos=[(429, {"Retry-After": "3"}), (503, {})]) as srv:
        _, r = _chat(srv)
    assert r.texto == '{"x": "ok"}'
    assert sin_esperas == [3.0, 4.0]  # Retry-After, y luego exponencial (2 * 2**1)
    assert len(srv.peticiones) == 3


def test_reintentos_agotados_da_mensaje_claro():
    with ServidorOpenAIFalso(lambda p: "{}", fallos=[(429, {})] * 10) as srv:
        with pytest.raises(LLMError, match="tras 5 intentos"):
            _chat(srv)
        assert len(srv.peticiones) == 5


def test_modo_reserva_json_object_y_se_recuerda():
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', rechaza_formatos={"json_schema"}) as srv:
        b, _ = _chat(srv)
        n = len(srv.peticiones)
        b.chat("m", MSGS, esquema=ESQ, temperatura=0.0, num_ctx=4096)
        assert len(srv.peticiones) == n + 1  # no repite el fallo
    tipos = [(p.get("response_format") or {}).get("type") for p in srv.peticiones]
    assert tipos == ["json_schema", "json_object", "json_object"]
    assert "esquema JSON" in srv.peticiones[1]["messages"][-1]["content"]  # el esquema va en el prompt


def test_modo_reserva_sin_response_format():
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', rechaza_formatos={"json_schema", "json_object"}) as srv:
        _chat(srv)
    assert "response_format" not in srv.peticiones[-1]


def test_pipeline_completo_con_429_y_json_schema_rechazado():
    guion = Guion()
    modelos = {"perito": "m1", "partes": "m2", "juez": "m3"}

    def responder(payload):
        esq = None  # el guion decide por el contenido del prompt
        return guion(payload["model"], payload["messages"], esq)

    with ServidorOpenAIFalso(responder, fallos=[(429, {"Retry-After": "1"})], rechaza_formatos={"json_schema"}) as srv:
        opciones = Opciones(perfil="estandar", cache=False, modelos=modelos)
        pipeline = Pipeline(opciones, backend=OpenAICompatBackend(srv.url, api_key="k", timeout=10))
        caso = next(c for c in cargar_casos() if c.id_caso == "BM-01")
        r = evaluar_caso(pipeline, caso)
    assert r.error == "" and r.formato_valido
