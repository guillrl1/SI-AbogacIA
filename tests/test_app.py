"""La interfaz Streamlit se ejecuta de punta a punta con AppTest (sin navegador)."""

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from abogacia import config
from tests.fake_ollama import ServidorOllamaFalso
from tests.guion import Guion

from pathlib import Path

APP = str(Path(__file__).resolve().parent.parent / "app" / "prototipo.py")


@pytest.fixture(autouse=True)
def limpiar_cache():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def _textos(at):
    return [m.value for m in at.markdown] + [e.value for e in at.error] + [w.value for w in at.warning] + [s.value for s in at.success]


def test_modo_demostracion_sin_ollama(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert at.sidebar.radio[1].value == "Demostración (sin modelos)"  # sin Ollama, cae al modo demostración
    at.sidebar.button[0].click().run()
    assert not at.exception, at.exception
    s = at.session_state["resultado"]["estado"]["sentencia"]
    assert s.fallo == "CULPABLE"
    assert any("Propuesta de sentencia" in str(h.value) for h in at.subheader)
    assert any("Corrige" in w.value or "corrección" in w.value for w in at.warning)  # el bucle del Validador se ve


def test_modo_local_con_servidor_simulado(monkeypatch):
    guion = Guion()
    with ServidorOllamaFalso(lambda p: guion(p["model"], p["messages"], p.get("format"))) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        at = AppTest.from_file(APP, default_timeout=60).run()
        assert not at.exception
        assert at.sidebar.radio[1].value == "Modelos locales (Ollama)"
        # caso del benchmark BM-09 (inyección): aviso visible
        at.sidebar.selectbox[0].select_index(9).run()  # índice 0 = demostración, 9 = BM-09
        assert any("prompt injection" in e.value for e in at.error)
        at.sidebar.toggle[0].set_value(True)  # ronda de réplica
        at.sidebar.button[0].click().run()
        assert not at.exception, at.exception
        estado = at.session_state["resultado"]["estado"]
        assert estado["sentencia"].id_caso == "BM-09"
        assert any(a.es_replica for a in estado["escrito_fiscal"].argumentos)
        assert "Tokens" in at.session_state["resultado"]["stats"]


def test_modo_local_modelo_sin_instalar(monkeypatch):
    with ServidorOllamaFalso(lambda p: "{}", modelos=["otro:1b"]) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        at = AppTest.from_file(APP, default_timeout=60).run()
        assert any("ollama pull" in w.value for w in at.sidebar.warning)
        at.sidebar.button[0].click().run()
        assert any("No se puede iniciar el juicio" in e.value for e in at.error)


def test_la_sentencia_de_la_demo_desaparece_al_cambiar_a_modelos(monkeypatch):
    """C1: la sentencia simulada no debe quedarse en pantalla (y parecer real) al pasar a modelos de verdad."""
    with ServidorOllamaFalso(lambda p: "{}") as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        at = AppTest.from_file(APP, default_timeout=60).run()
        at.sidebar.radio[1].set_value("Demostración (sin modelos)").run()
        at.sidebar.button[0].click().run()
        assert not at.exception, at.exception
        assert at.session_state["resultado"]["modo"] == "Demostración (sin modelos)"
        assert any("DEMOSTRACIÓN" in w.value for w in at.warning)
        at.sidebar.radio[1].set_value("Modelos locales (Ollama)").run()
        assert not at.exception, at.exception
        assert "resultado" not in at.session_state
        assert any("Se ha ocultado la sentencia anterior" in i.value for i in at.info)
