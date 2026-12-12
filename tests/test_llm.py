import json

import pytest
from pydantic import BaseModel

from abogacia.llm import (
    LLM, FakeBackend, LLMError, OllamaBackend, esquema_para_llm, extraer_json,
)
from abogacia.schemas import Escrito, SentenciaJudicial
from tests.fake_ollama import ServidorOllamaFalso


class Saludo(BaseModel):
    texto: str
    veces: int


def _llm(responder, **kw):
    return LLM(FakeBackend(responder), {"perito": "m", "partes": "m", "juez": "m"}, **kw)


def test_esquema_sin_refs_ni_patrones():
    for modelo in (Escrito, SentenciaJudicial):
        txt = json.dumps(esquema_para_llm(modelo))
        assert "$ref" not in txt and "$defs" not in txt and '"pattern"' not in txt


def test_extraer_json_tolerante():
    assert extraer_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extraer_json('Claro, aquí tienes: {"a": [1, 2]} ¡listo!') == {"a": [1, 2]}
    with pytest.raises(ValueError):
        extraer_json("sin json")


def test_estructurado_reintenta_con_feedback():
    respuestas = iter(['{"texto": "hola"}', "no es json", '{"texto": "hola", "veces": 2}'])
    llm = _llm(lambda m, msgs, esq: next(respuestas))
    r = llm.estructurado("partes", "sys", "usr", Saludo)
    assert r.veces == 2
    ultimos = llm.backend.llamadas[-1][1]
    assert "no es válida" in ultimos[-1]["content"]
    assert llm.uso.llamadas == 3


def test_estructurado_agota_reintentos():
    llm = _llm(lambda *a: "basura", reintentos_formato=1)
    with pytest.raises(LLMError, match="no devolvió una respuesta válida"):
        llm.estructurado("juez", "s", "u", Saludo)
    assert llm.uso.llamadas == 2


def test_convertir_puede_pedir_correccion():
    respuestas = iter(['{"texto": "a", "veces": 0}', '{"texto": "a", "veces": 5}'])

    def convertir(s: Saludo):
        if s.veces < 1:
            raise ValueError("veces debe ser al menos 1")
        return s.veces

    llm = _llm(lambda *a: next(respuestas))
    assert llm.estructurado("partes", "s", "u", Saludo, convertir) == 5


def test_cache_en_disco(tmp_path):
    llm = _llm(lambda *a: '{"texto": "x", "veces": 1}', cache=True, cache_dir=tmp_path)
    llm.estructurado("partes", "s", "u", Saludo)
    llm.estructurado("partes", "s", "u", Saludo)
    assert len(llm.backend.llamadas) == 1 and llm.uso.cache_hits == 1


def test_aviso_de_contexto_excedido():
    llm = _llm(lambda *a: '{"texto": "x", "veces": 1}', num_ctx=100)
    llm.estructurado("partes", "s", "u" * 1000, Saludo)
    assert any("ventana" in a for a in llm.uso.avisos)


def test_ollama_backend_contra_servidor_http():
    vistos = []

    def responder(payload):
        vistos.append(payload)
        return '{"texto": "ok", "veces": 3}'

    with ServidorOllamaFalso(responder) as srv:
        llm = LLM(OllamaBackend(srv.url, timeout=5), {"perito": "llama3.2:3b", "partes": "qwen2.5:7b", "juez": "llama3.1:8b"})
        assert llm.estructurado("partes", "s", "u", Saludo).veces == 3
        p = vistos[0]
        assert p["model"] == "qwen2.5:7b" and p["stream"] is False
        assert p["options"]["num_ctx"] >= 8192  # no se deja el contexto por defecto de Ollama
        assert p["format"]["type"] == "object" and "veces" in p["format"]["properties"]
        assert llm.uso.tokens_prompt == 120 and llm.uso.tokens_salida == 60
        assert llm.comprobar() == []
        llm.modelos["juez"] = "no-existe:7b"
        assert "ollama pull no-existe:7b" in llm.comprobar()[0]
        with pytest.raises(LLMError, match="ollama pull"):
            llm.estructurado("juez", "s", "u", Saludo)


def test_ollama_apagado_da_mensaje_claro():
    llm = LLM(OllamaBackend("http://127.0.0.1:9", timeout=2), {"perito": "a", "partes": "a", "juez": "a"})
    assert "Ollama" in llm.comprobar()[0]
    with pytest.raises(LLMError, match="ollama serve"):
        llm.estructurado("partes", "s", "u", Saludo)
