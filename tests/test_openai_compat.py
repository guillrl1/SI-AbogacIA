"""Backend compatible con OpenAI (modo nube opcional, p. ej. Groq) contra un servidor simulado."""

import copy

import pytest

from abogacia import llm as modulo_llm
from abogacia.benchmark import cargar_casos
from abogacia.agentes.esquemas import ConsultasLLM, EscritoLLM, InformeLLM, ReplicaLLM, SentenciaLLM
from abogacia.evaluacion import evaluar_caso
from abogacia.llm import LLM, LLMError, OpenAICompatBackend, esquema_para_llm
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


def _objetos(nodo):
    if isinstance(nodo, dict):
        if nodo.get("type") == "object":
            yield nodo
        for v in nodo.values():
            yield from _objetos(v)
    elif isinstance(nodo, list):
        for v in nodo:
            yield from _objetos(v)


@pytest.mark.parametrize("modelo", [InformeLLM, ConsultasLLM, EscritoLLM, ReplicaLLM, SentenciaLLM])
def test_el_esquema_estricto_cumple_lo_que_exige_groq(modelo):
    """En modo estricto cada objeto lista todas sus propiedades en ``required`` y no admite otras."""
    esquema = esquema_para_llm(modelo)
    original = copy.deepcopy(esquema)
    enviado = OpenAICompatBackend._formato("json_schema", esquema)["json_schema"]["schema"]
    for objeto in _objetos(enviado):
        assert objeto["additionalProperties"] is False
        assert set(objeto["required"]) == set(objeto["properties"])
    assert esquema == original  # el esquema original se reutiliza en el prompt de reserva


# --- Revisión del 12-12: diagnóstico del 400, límites y Google AI Studio --------------------------


def test_el_400_se_registra_con_el_motivo_y_solo_degrada_ese_modelo(caplog):
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', rechaza_formatos={"json_schema"}, rechaza_formatos_de={"m1"}) as srv:
        b = OpenAICompatBackend(srv.url, api_key="k", timeout=5)
        with caplog.at_level("WARNING"):
            b.chat("m1", MSGS, esquema=ESQ, temperatura=0.0, num_ctx=4096)
        b.chat("m2", MSGS, esquema=ESQ, temperatura=0.0, num_ctx=4096)
    tipos = [(p["model"], p["response_format"]["type"]) for p in srv.peticiones]
    assert tipos == [("m1", "json_schema"), ("m1", "json_object"), ("m2", "json_schema")]
    assert "no soportado (json_schema strict)" in caplog.text  # el motivo del servidor queda en el log
    assert any("m1" in i and "json_schema -> json_object" in i for i in b.incidencias)


def test_parametro_rechazado_se_quita_y_se_recuerda():
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', rechaza_params={"seed"}) as srv:
        b, r = _chat(srv)
        b.chat("m", MSGS, esquema=ESQ, temperatura=0.0, num_ctx=4096)
    assert r.texto == '{"x": "ok"}'
    assert ["seed" in p for p in srv.peticiones] == [True, False, False]
    assert srv.peticiones[1]["response_format"]["type"] == "json_schema"  # no se degrada el formato por el seed


def test_espera_que_indica_gemini_en_el_cuerpo(sin_esperas):
    cuerpo = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [{"retryDelay": "37s"}]}}
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', fallos=[(429, {}, cuerpo)]) as srv:
        _chat(srv)
    assert sin_esperas == [37.5]


def test_espera_que_indica_groq_en_el_cuerpo_y_cabeceras_de_limite(sin_esperas, caplog):
    cuerpo = {"error": {"message": "Rate limit reached for model on tokens per minute (TPM): Limit 8000, Used 7900. Please try again in 1m2.5s."}}
    cab = {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "100"}
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', fallos=[(429, cab, cuerpo)]) as srv:
        with caplog.at_level("WARNING"):
            b, _ = _chat(srv)
    assert sin_esperas == [60.0]  # 62,5 s recortados al tope de 60
    assert "limit-tokens=8000" in caplog.text and "remaining-tokens=100" in caplog.text
    assert any("limit-tokens=8000" in i for i in b.incidencias)


def test_max_intentos_configurable():
    with ServidorOpenAIFalso(lambda p: "{}", fallos=[(429, {})] * 10) as srv:
        b = OpenAICompatBackend(srv.url, api_key="k", timeout=5, max_intentos=8)
        with pytest.raises(LLMError, match="tras 8 intentos"):
            b.chat("m", MSGS, esquema=ESQ, temperatura=0.0, num_ctx=4096)
        assert len(srv.peticiones) == 8


def test_reasoning_effort_se_envia_si_se_configura():
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}') as srv:
        OpenAICompatBackend(srv.url, api_key="k", timeout=5, reasoning_effort="low").chat(
            "m", MSGS, esquema=ESQ, temperatura=0.0, num_ctx=4096)
        OpenAICompatBackend(srv.url, api_key="k", timeout=5, reasoning_effort="").chat(
            "m", MSGS, esquema=ESQ, temperatura=0.0, num_ctx=4096)
    assert srv.peticiones[0]["reasoning_effort"] == "low" and "reasoning_effort" not in srv.peticiones[1]


def test_esquema_estricto_sin_restricciones_de_longitud():
    estricto = OpenAICompatBackend._formato("json_schema", esquema_para_llm(InformeLLM))["json_schema"]["schema"]
    texto = str(estricto)
    for clave in ("minLength", "maxLength", "minItems", "maxItems"):
        assert f"'{clave}'" not in texto


def test_modelos_de_gemini_sin_prefijo(monkeypatch):
    class R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"data": [{"id": "models/gemini-x-flash"}, {"id": "otro"}]}
    monkeypatch.setattr(modulo_llm.requests, "get", lambda *a, **k: R())
    assert OpenAICompatBackend("http://x/v1", api_key="k").modelos() == ["gemini-x-flash", "otro"]


def test_la_clave_se_lee_de_la_variable_indicada(monkeypatch):
    import importlib

    from abogacia import config
    monkeypatch.setenv("LLM_API_KEY_VAR", "GOOGLE_AI_STUDIO_API_KEY")
    monkeypatch.setenv("GOOGLE_AI_STUDIO_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("LLM_API_KEY", "otra")
    try:
        assert importlib.reload(config).LLM_API_KEY == "clave-de-prueba"
    finally:
        monkeypatch.delenv("LLM_API_KEY_VAR")
        monkeypatch.delenv("GOOGLE_AI_STUDIO_API_KEY")
        monkeypatch.delenv("LLM_API_KEY")
        importlib.reload(config)


def test_json_generado_que_no_cumple_el_esquema_no_baja_de_modo():
    """Groq devuelve 400 json_validate_failed cuando el MODELO falla al generar: se reintenta en el mismo modo."""
    cuerpo = {"error": {"message": "Generated JSON does not match the expected schema.", "type": "invalid_request_error",
                        "code": "json_validate_failed", "failed_generation": '{"x": '}}
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', fallos=[(400, {}, cuerpo)]) as srv:
        b = OpenAICompatBackend(srv.url, api_key="k", timeout=5)
        llm = LLM(b, {"perito": "m", "partes": "m", "juez": "m"}, cache=False)
        from pydantic import BaseModel

        class X(BaseModel):
            x: str

        assert llm.estructurado("perito", "s", "u", X).x == "ok"
    assert [p["response_format"]["type"] for p in srv.peticiones] == ["json_schema", "json_schema"]
    assert b._modos.get("m", 0) == 0
    assert llm.uso.como_dict()["reintentos_formato"] == {"perito": 1}
    assert any("no cumple el esquema" in i for i in b.incidencias)


def test_modelo_que_no_genera_nada_baja_de_modo_solo_el():
    """Si el 400 json_validate_failed llega con la generación vacía dos veces seguidas, se baja a json_object (solo ese modelo)."""
    vacio = {"error": {"message": "Failed to validate JSON.", "code": "json_validate_failed", "failed_generation": ""}}
    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', fallos=[(400, {}, vacio), (400, {}, vacio)]) as srv:
        b = OpenAICompatBackend(srv.url, api_key="k", timeout=5)
        llm = LLM(b, {"perito": "flojo", "partes": "otro", "juez": "otro"}, cache=False, reintentos_formato=3)
        from pydantic import BaseModel

        class X(BaseModel):
            x: str

        assert llm.estructurado("perito", "s", "u", X).x == "ok"
    assert [p["response_format"]["type"] for p in srv.peticiones] == ["json_schema", "json_schema", "json_object"]
    assert b._modos == {"flojo": 1}
    assert any("sin salida" in i for i in b.incidencias)


# --- Modelos de reserva (12-12) -------------------------------------------------------------------

from abogacia.llm import LLMLimiteError, familia  # noqa: E402

_TPD = {"error": {"message": "Rate limit reached for model `qwen/qwen3.8-27b` on tokens per day (TPD): Limit 200000, "
                             "Used 198573, Requested 2942. Please try again in 10m54.48s."}}


@pytest.mark.parametrize("modelo,fam", [("openai/gpt-oss-120b", "gpt-oss"), ("openai/gpt-oss-20b", "gpt-oss"),
                                        ("qwen/qwen3.8-27b", "qwen"), ("qwen2.5:3b", "qwen"), ("llama3.2:3b", "llama"),
                                        ("gemma3:4b", "gemma"), ("gemini-3.8-flash", "gemini"), ("allam-2-7b", "allam")])
def test_familia(modelo, fam):
    assert familia(modelo) == fam


def test_limite_diario_no_espera(sin_esperas):
    with ServidorOpenAIFalso(lambda p: "{}", fallos=[(429, {}, _TPD)]) as srv:
        with pytest.raises(LLMLimiteError) as e:
            _chat(srv)
    assert e.value.diario and sin_esperas == [] and len(srv.peticiones) == 1


def _llm_con_reservas(srv, modelos, reservas):
    return LLM(OpenAICompatBackend(srv.url, api_key="k", timeout=5), modelos, cache=False, reservas=reservas)


def test_pasa_a_la_reserva_y_se_queda_en_ella():
    from pydantic import BaseModel

    class X(BaseModel):
        x: str

    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', fallos=[(429, {}, _TPD)]) as srv:
        llm = _llm_con_reservas(srv, {"perito": "openai/gpt-oss-120b", "partes": "openai/gpt-oss-120b", "juez": "qwen/qwen3.8-27b"},
                                {"partes": ["openai/gpt-oss-20b"]})
        assert llm.estructurado("partes", "s", "u", X).x == "ok"
        llm.estructurado("partes", "s", "u", X)
    assert [p["model"] for p in srv.peticiones] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "openai/gpt-oss-20b"]
    assert llm.modelos["partes"] == "openai/gpt-oss-20b" and llm.modelos["perito"] == "openai/gpt-oss-120b"
    assert len(llm.cambios) == 1
    assert {k: llm.cambios[0][k] for k in ("rol", "de", "a", "motivo")} == {
        "rol": "partes", "de": "openai/gpt-oss-120b", "a": "openai/gpt-oss-20b", "motivo": "cuota diaria"}
    assert "caso" in llm.cambios[0] and llm.cambios[0]["hora"]
    # para depurar: el uso anota qué modelo respondió de verdad (solo cuentan las llamadas que terminan bien)
    assert llm.uso.como_dict()["por_rol"]["partes"]["modelos"] == {"openai/gpt-oss-20b": 2}
    assert any("se sigue con openai/gpt-oss-20b" in a for a in llm.uso.avisos)


def test_reserva_de_la_misma_familia_que_el_juez_se_descarta():
    from pydantic import BaseModel

    class X(BaseModel):
        x: str

    with ServidorOpenAIFalso(lambda p: '{"x": "ok"}', fallos=[(429, {}, _TPD)]) as srv:
        llm = _llm_con_reservas(srv, {"perito": "a", "partes": "qwen/qwen3.8-27b", "juez": "openai/gpt-oss-120b"},
                                {"partes": ["openai/gpt-oss-20b"]})
        with pytest.raises(LLMLimiteError):
            llm.estructurado("partes", "s", "u", X)
    assert llm.modelos["partes"] == "qwen/qwen3.8-27b" and llm.cambios == []
    assert any("no queda ningún modelo de reserva válido" in a for a in llm.uso.avisos)


def test_sin_reservas_el_error_llega_como_antes():
    with ServidorOpenAIFalso(lambda p: "{}", fallos=[(429, {}, _TPD)]) as srv:
        llm = _llm_con_reservas(srv, {"perito": "m", "partes": "m", "juez": "j"}, {})
        with pytest.raises(LLMError, match="cuota diaria"):
            llm._llamar("partes", MSGS, ESQ)


def test_aviso_si_juez_y_partes_son_de_la_misma_familia():
    llm = LLM(OpenAICompatBackend("http://x/v1", api_key="k"), {"perito": "a", "partes": "gemini-3.8-flash", "juez": "gemini-3.8-flash"},
              reservas={})
    assert llm.avisos_de_diseno() and "misma familia" in llm.avisos_de_diseno()[0]
    llm2 = LLM(OpenAICompatBackend("http://x/v1", api_key="k"), {"perito": "a", "partes": "qwen/qwen3.8-27b", "juez": "openai/gpt-oss-120b"},
               reservas={})
    assert llm2.avisos_de_diseno() == []
