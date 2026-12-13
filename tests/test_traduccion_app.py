"""Botón de traducir la sentencia en la interfaz (AppTest) y PDF con la versión traducida."""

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


def _botones(at):
    return [b for b in at.button if b.key == "traducir"]


def _visible(at) -> str:
    return " ".join(_textos(at.main))


def test_la_traduccion_es_automatica_solo_en_ingles(ollama):
    at = _iniciar_demo(_app())
    assert not at.exception, at.exception
    assert "TRANSLATED" in _visible(at) and not _botones(at)  # sin botón: se traduce sola
    assert len(ollama.peticiones) > 0
    at = _elegir_idioma(at, "es")
    assert "TRANSLATED" not in _visible(at) and not any(r.key == "vista_sentencia" for r in at.radio)


def test_traduce_solo_la_sentencia_y_permite_volver_al_original(ollama):
    at = _iniciar_demo(_app())
    estado = at.session_state["resultado"]["estado"]
    original = estado["sentencia"]
    visible = _visible(at)
    assert not at.exception, at.exception
    assert f"TRANSLATED {original.hechos_probados[0].descripcion}" in visible  # el veredicto, traducido
    # el informe del Perito, los escritos y la verificación se quedan en español
    assert estado["informe_pericial"].hechos[0] in visible and estado["escrito_fiscal"].pretension in _html(at)
    assert f"TRANSLATED {estado['escrito_fiscal'].pretension}" not in _html(at)
    assert any("Automatic translation by a local model" in c.value and "Spanish original" in c.value for c in at.caption)
    assert any(m.value == "Guilty" for m in at.metric)  # el fallo no cambia
    n = len(ollama.peticiones)
    at.radio(key="vista_sentencia").set_value("orig").run()  # volver al original
    assert "TRANSLATED" not in _visible(at) and original.hechos_probados[0].descripcion in _visible(at)
    at = _elegir_idioma(at, "es")
    assert "TRANSLATED" not in _visible(at)
    at = _elegir_idioma(at, "en")
    at.radio(key="vista_sentencia").set_value("trad").run()
    assert "TRANSLATED" in _visible(at) and len(ollama.peticiones) == n  # no se repite la traducción


def test_si_la_traduccion_falla_avisa_y_muestra_el_original(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    at = _iniciar_demo(_app())
    original = at.session_state["resultado"]["estado"]["sentencia"]
    assert not at.exception, at.exception
    assert any("Could not translate" in w.value for w in at.warning)
    assert original.hechos_probados[0].descripcion in _visible(at)
    assert _botones(at)  # se puede reintentar


def test_pdf_con_la_version_traducida_lleva_la_nota():
    s = sentencia()
    traducida = s.model_copy(deep=True)
    traducida.hechos_probados[0].descripcion = "Proven fact translated (E1, E2)."
    texto = " ".join(extraer_texto(sentencia_a_pdf(traducida, idioma="en", traducida=True), "s.pdf").split())
    assert "Proven fact translated" in texto and "automatic translation by a local model" in texto
    sin = " ".join(extraer_texto(sentencia_a_pdf(s, idioma="en"), "s.pdf").split())
    assert "automatic translation" not in sin
    es = " ".join(extraer_texto(sentencia_a_pdf(s, idioma="es", traducida=True), "s.pdf").split())
    assert "automatic translation" not in es
