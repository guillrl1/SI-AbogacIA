"""La traducción en la interfaz (AppTest): capa de presentación sobre todo lo que se pinta.

El estado del juicio y el PDF se quedan en español. En inglés se traduce lo que se muestra,
en una sola pasada y cacheado por texto; si falla, se ve el español y se avisa.
"""

import json

import pytest
import streamlit as st

from abogacia import config
from abogacia.exportar import sentencia_a_pdf
from abogacia.ingesta import extraer_texto
from tests.fake_ollama import ServidorOllamaFalso
from tests.test_app import _app, _elegir_idioma, _html, _iniciar_demo, _textos
from tests.test_traduccion import MODELOS, sentencia


def responder(payload):
    textos = json.loads(payload["messages"][-1]["content"])["textos"]
    return json.dumps({"traducciones": [f"TRANSLATED {x}" for x in textos]})


@pytest.fixture(autouse=True)
def limpiar_cache():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture
def ollama(monkeypatch):
    with ServidorOllamaFalso(responder, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        yield srv


def _visible(at) -> str:
    return " ".join(_textos(at.main)) + " " + _html(at)


def test_la_traduccion_es_automatica_y_solo_en_ingles(ollama):
    at = _iniciar_demo(_app())
    assert not at.exception, at.exception
    assert "TRANSLATED" in _visible(at)
    assert len(ollama.peticiones) > 0
    at = _elegir_idioma(at, "es")
    assert "TRANSLATED" not in _visible(at)


def test_se_traduce_toda_la_pantalla_no_solo_la_sentencia(ollama):
    at = _iniciar_demo(_app())
    estado = at.session_state["resultado"]["estado"]
    visible = _visible(at)
    assert not at.exception, at.exception
    # la sentencia
    assert f"TRANSLATED {estado['sentencia'].hechos_probados[0].descripcion}" in visible
    # y también el escrito del Fiscal y la matriz del Perito, que antes se quedaban en español
    assert f"TRANSLATED {estado['escrito_fiscal'].pretension}" in visible
    assert f"TRANSLATED {estado['informe_pericial'].evidencias[0].descripcion}" in visible
    assert any(m.value == "Guilty" for m in at.metric)  # el valor del dominio no cambia


def test_el_estado_del_juicio_nunca_se_toca(ollama):
    at = _iniciar_demo(_app())
    estado = at.session_state["resultado"]["estado"]
    assert "TRANSLATED" not in estado["sentencia"].hechos_probados[0].descripcion
    assert "TRANSLATED" not in estado["escrito_fiscal"].pretension
    assert "TRANSLATED" not in estado["informe_pericial"].evidencias[0].descripcion


def test_el_pie_dice_que_la_traduccion_se_anade_despues(ollama):
    at = _iniciar_demo(_app())
    assert "translation is added at the end" in _html(at)
    assert "Spanish original is the one that counts" in _html(at)
    assert "checked against the Spanish case file" in _visible(at)


def test_no_se_retraduce_al_ir_y_volver_de_idioma(ollama):
    at = _iniciar_demo(_app())
    n = len(ollama.peticiones)
    at = _elegir_idioma(at, "es")
    at = _elegir_idioma(at, "en")
    assert "TRANSLATED" in _visible(at)
    assert len(ollama.peticiones) == n  # la caché por texto evita repetir


def test_si_la_traduccion_falla_avisa_en_ingles_y_muestra_el_original(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    at = _iniciar_demo(_app())
    original = at.session_state["resultado"]["estado"]["sentencia"]
    assert not at.exception, at.exception
    assert any("Spanish original is shown" in w.value for w in at.warning)
    assert original.hechos_probados[0].descripcion in _visible(at)


def test_una_cache_antigua_en_session_state_no_rompe_nada(ollama):
    """Streamlit conserva lo que dejó el código anterior: la clave vieja ya no se usa."""
    at = _iniciar_demo(_app())
    at.session_state["traducciones"] = {"lo que fuera": object()}
    at.run()
    assert not at.exception, at.exception


def test_pdf_con_la_version_traducida_lleva_la_nota():
    s = sentencia()
    traducida = s.model_copy(deep=True)
    traducida.hechos_probados[0].descripcion = "Proven fact translated (E1, E2)."
    texto = " ".join(extraer_texto(sentencia_a_pdf(traducida, idioma="en", traducida=True), "s.pdf").split())
    assert "Proven fact translated" in texto and "automatic translation by a local model" in texto
    sin = " ".join(extraer_texto(sentencia_a_pdf(s, idioma="en"), "s.pdf").split())
    assert "automatic translation" not in sin
