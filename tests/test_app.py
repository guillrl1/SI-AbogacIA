"""La interfaz Streamlit se ejecuta de punta a punta con AppTest (sin navegador).

La lógica de la app usa claves internas estables ("local", "demo"...), así que los tests manejan los widgets por
``key`` y comprueban los textos fijando el idioma (inglés por defecto).
"""

import re
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from abogacia import config
from abogacia.llm import FakeBackend, LLMError
from app import i18n
from tests.fake_ollama import ServidorOllamaFalso
from tests.guion import Guion

APP = str(Path(__file__).resolve().parent.parent / "app" / "prototipo.py")

# Palabras españolas que no existen (o casi) en inglés: si salen en la interfaz inglesa, hay un texto sin traducir.
PALABRAS_ES = re.compile(
    r"\b(sentencia|expediente|caso|casos|juicio|modelos|modelo|fiscal|defensa|acusaci[oó]n|perito|juez|"
    r"iniciar|subir|pegar|elige|opciones|r[eé]plica|reintentos|validador|c[oó]digo penal|con|para|una|los|las|del|"
    r"y|el|la|de|por|sin|solo|puede|falta|instala|usa|demostraci[oó]n|propuesta|hechos|pena|fallo|confianza)\b",
    re.IGNORECASE,
)


@pytest.fixture(autouse=True)
def limpiar_cache():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture
def sin_ollama(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")


def _app() -> AppTest:
    return AppTest.from_file(APP, default_timeout=60).run()


def _elegir_idioma(at: AppTest, lang: str) -> AppTest:
    # Se fija en session_state y no con radio.set_value: AppTest conserva el format_func del primer idioma en los radios
    # que no se tocan y falla al cambiar de idioma por segunda vez (limitación del test, no de la app).
    at.session_state["lang"] = lang
    return at.run()


def _textos(bloque) -> list[str]:
    """Todo el texto visible de un bloque (barra lateral o cuerpo): valores, etiquetas y opciones de los widgets."""
    salida: list[str] = []
    for el in bloque.children.values():
        for atributo in ("value", "label", "help", "placeholder", "body"):
            v = getattr(el, atributo, None)
            if isinstance(v, str) and v:
                salida.append(v)
        if type(el).__name__ in ("Radio", "Selectbox") and el.key != "caso":  # los títulos de los casos son datos en español
            salida += [str(o) for o in el.options]
        if getattr(el, "children", None):
            salida += _textos(el)
    return salida


def _avisos(at, nombre: str) -> list[str]:
    return [e.value for e in getattr(at, nombre)]


def _html(at) -> str:
    """Texto de todos los bloques st.html (pie de página, registro de validación, escritos, notas de la sentencia)."""
    return " ".join(e.value for e in at.get("html"))


def _iniciar_demo(at: AppTest) -> AppTest:
    at.sidebar.radio(key="modo").set_value("demo").run()
    return at.sidebar.button(key="iniciar").click().run()


# ---------------------------------------------------------------------------
# Idioma
# ---------------------------------------------------------------------------


def test_catalogos_de_textos_con_las_mismas_claves():
    assert set(i18n.TEXTOS["es"]) == set(i18n.TEXTOS["en"])


def test_arranca_en_ingles_sin_textos_en_espanol_en_la_barra_lateral(sin_ollama):
    at = _app()
    assert not at.exception
    assert at.sidebar.radio(key="lang").value == "en"
    assert at.sidebar.radio(key="lang").options == ["English", "Español"]
    visibles = _textos(at.sidebar)
    assert "Case file" in visibles and "Start trial" in visibles
    for texto in visibles:
        # la etiqueta «Language / Idioma» y los nombres de idioma son bilingües a propósito
        if texto in ("Language / Idioma", "Español", "English"):
            continue
        assert not PALABRAS_ES.search(texto), f"texto sin traducir en la barra lateral: {texto!r}"
    # y tampoco en el cuerpo (el error de Ollama viene del backend, en español, y se traduce)
    cuerpo = [m.value for m in at.markdown] + _avisos(at, "warning") + _avisos(at, "error") + _avisos(at, "info") + [c.value for c in at.caption]
    for texto in cuerpo:
        assert not PALABRAS_ES.search(texto), f"texto sin traducir: {texto!r}"


def test_cambiar_a_espanol(sin_ollama):
    at = _elegir_idioma(_app(), "es")
    assert not at.exception, at.exception
    assert at.sidebar.radio(key="lang").value == "es"
    assert at.session_state["lang"] == "es"
    visibles = _textos(at.sidebar)
    assert "Expediente" in visibles and "Iniciar juicio" in visibles
    assert any("Sin" in t or "sin" in t for t in at.sidebar.radio(key="modo").options)  # «Demostración (sin modelos)»
    assert "validez jurídica" in _html(at)  # aviso del pie de página
    _elegir_idioma(at, "en")
    assert "Case file" in _textos(at.sidebar)


@pytest.mark.parametrize("lang", ["en", "es"])
def test_modo_demostracion_completo_en_los_dos_idiomas(sin_ollama, lang):
    at = _app()
    if lang != "en":
        at = _elegir_idioma(at, lang)
    at = _iniciar_demo(at)
    assert not at.exception, at.exception
    s = at.session_state["resultado"]["estado"]["sentencia"]
    assert s.fallo == "CULPABLE"  # el valor interno no cambia con el idioma
    assert at.session_state["resultado"]["modo"] == "demo"
    esperado = {"en": ("Proposed judgment", "Guilty", "Corrected brief"), "es": ("Propuesta de sentencia", "Culpable", "Escrito corregido")}[lang]
    assert any(esperado[0] in str(h.value) for h in at.subheader)
    assert any(m.value == esperado[1] for m in at.metric)
    assert "corrección" in _html(at) or "correction" in _html(at)  # el bucle del Validador se ve en el registro
    assert any(m.label in ("Verdict", "Fallo") for m in at.metric)
    if lang == "en":
        for texto in _avisos(at, "warning") + _avisos(at, "error") + _avisos(at, "success") + _avisos(at, "info"):
            assert not PALABRAS_ES.search(texto), f"texto sin traducir: {texto!r}"
        assert "generated in Spanish" in _html(at)  # nota sobre el idioma del razonamiento (pie de la hoja)
        assert "no tiene validez" not in _html(at)
        assert "no legal validity" in _html(at)
        assert "Demo: judgment generated with simulated agents" in _html(at)
    else:
        assert s.aviso in _html(at)  # aviso legal del código
        assert "generated in Spanish" not in _html(at)
        assert "Demostración: sentencia generada con agentes simulados" in _html(at)


def test_cambiar_de_idioma_no_pierde_la_sentencia(sin_ollama):
    at = _iniciar_demo(_app())
    assert "resultado" in at.session_state
    at = _elegir_idioma(at, "es")
    assert not at.exception, at.exception
    assert "resultado" in at.session_state
    assert any("Propuesta de sentencia" in str(h.value) for h in at.subheader)
    assert any(m.value == "Culpable" for m in at.metric)
    at = _elegir_idioma(at, "en")
    assert any("Proposed judgment" in str(h.value) for h in at.subheader)
    assert any(m.value == "Guilty" for m in at.metric)


def test_cambiar_de_idioma_no_pierde_el_texto_pegado(sin_ollama):
    at = _app()
    at.sidebar.radio(key="origen").set_value("pegar").run()
    at.sidebar.text_area(key="texto").set_value("Folio 1. Atestado policial de prueba.").run()
    at = _elegir_idioma(at, "es")
    assert at.sidebar.text_area(key="texto").value == "Folio 1. Atestado policial de prueba."


# ---------------------------------------------------------------------------
# Privacidad
# ---------------------------------------------------------------------------


def _backend_simulado(monkeypatch, url: str, backend: str = "openai"):
    monkeypatch.setattr(config, "LLM_BACKEND", backend)
    monkeypatch.setattr(config, "LLM_URL", url)
    monkeypatch.setattr("abogacia.llm.crear_backend", lambda: FakeBackend(lambda *a: "{}", modelos=["m1"]))


@pytest.mark.parametrize("lang,texto", [("en", "sent to an external service (Groq)"), ("es", "se envía a un servicio externo (Groq)")])
def test_aviso_de_privacidad_con_backend_en_la_nube(monkeypatch, lang, texto):
    _backend_simulado(monkeypatch, "https://api.groq.com/openai/v1")
    at = _app()
    if lang != "en":
        at = _elegir_idioma(at, lang)
    # al subir un PDF o pegar texto, el aviso está junto a la carga (barra lateral)
    for origen in ("subir", "pegar"):
        at.sidebar.radio(key="origen").set_value(origen).run()
        assert not at.exception, at.exception
        assert any(texto in w.value for w in at.sidebar.warning), origen
    assert any(texto in w.value for w in at.warning)  # y en el cuerpo, con modelos de verdad
    assert any("Groq" in o for o in at.sidebar.radio(key="modo").options)


@pytest.mark.parametrize("url", ["http://localhost:1234/v1", "http://127.0.0.1:1234/v1"])
def test_sin_aviso_de_privacidad_con_servidor_openai_local(monkeypatch, url):
    _backend_simulado(monkeypatch, url)
    at = _app()
    at.sidebar.radio(key="origen").set_value("pegar").run()
    assert not any("external service" in w.value for w in at.warning)


def test_sin_aviso_de_privacidad_con_ollama(monkeypatch):
    with ServidorOllamaFalso(lambda p: "{}") as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        monkeypatch.setattr(config, "LLM_URL", "https://api.groq.com/openai/v1")  # da igual: el backend es Ollama
        at = _app()
        at.sidebar.radio(key="origen").set_value("subir").run()
        assert not any("external service" in w.value or "servicio externo" in w.value for w in at.warning)
        assert not any("external service" in w.value for w in at.sidebar.warning)


def test_backend_en_nube_detecta_hosts():
    assert i18n.backend_en_nube("openai", "https://api.groq.com/openai/v1")
    assert not i18n.backend_en_nube("openai", "http://localhost:1234/v1")
    assert not i18n.backend_en_nube("openai", "http://127.0.0.1:8000/v1")
    assert not i18n.backend_en_nube("ollama", "https://api.groq.com/openai/v1")


# ---------------------------------------------------------------------------
# Flujos (como antes, con claves en vez de textos)
# ---------------------------------------------------------------------------


def test_modo_demostracion_sin_ollama(sin_ollama):
    at = _app()
    assert not at.exception
    assert at.sidebar.radio(key="modo").value == "demo"  # sin Ollama, cae al modo demostración
    at.sidebar.button[0].click().run()
    assert not at.exception, at.exception
    s = at.session_state["resultado"]["estado"]["sentencia"]
    assert s.fallo == "CULPABLE"
    assert any("Proposed judgment" in str(h.value) for h in at.subheader)
    assert "correction" in _html(at)  # el bucle del Validador se ve en el registro


def test_modo_local_con_servidor_simulado(monkeypatch):
    guion = Guion()
    with ServidorOllamaFalso(lambda p: guion(p["model"], p["messages"], p.get("format"))) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        at = _app()
        assert not at.exception
        assert at.sidebar.radio(key="modo").value == "local"
        # caso del benchmark BM-09 (inyección): aviso visible
        at.sidebar.selectbox(key="caso").select_index(9).run()  # índice 0 = demostración, 9 = BM-09
        assert any("prompt injection" in e.value for e in at.error)
        at.sidebar.toggle(key="replica").set_value(True)  # ronda de réplica
        at.sidebar.button[0].click().run()
        assert not at.exception, at.exception
        estado = at.session_state["resultado"]["estado"]
        assert estado["sentencia"].id_caso == "BM-09"
        assert any(a.es_replica for a in estado["escrito_fiscal"].argumentos)
        assert "tokens" in at.session_state["resultado"]["stats"]
        assert any("Tokens:" in c.value for c in at.caption)  # las claves internas se muestran traducidas


def test_modo_local_modelo_sin_instalar(monkeypatch):
    with ServidorOllamaFalso(lambda p: "{}", modelos=["otro:1b"]) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        at = _app()
        assert any("ollama pull" in w.value and "Missing model" in w.value for w in at.sidebar.warning)
        at.sidebar.button[0].click().run()
        assert any("The trial cannot start" in e.value and "Missing model" in e.value for e in at.error)


def test_error_del_servidor_se_traduce(sin_ollama):
    at = _app()
    at.sidebar.radio(key="modo").set_value("local").run()
    assert any(e.value.startswith("Cannot connect to Ollama at") for e in at.sidebar.error)
    at = _elegir_idioma(at, "es")
    assert any(e.value.startswith("No se puede conectar con Ollama") for e in at.sidebar.error)


def test_la_sentencia_de_la_demo_desaparece_al_cambiar_a_modelos(monkeypatch):
    """C1: la sentencia simulada no debe quedarse en pantalla (y parecer real) al pasar a modelos de verdad."""
    with ServidorOllamaFalso(lambda p: "{}") as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        at = _app()
        at.sidebar.radio(key="modo").set_value("demo").run()
        at.sidebar.button[0].click().run()
        assert not at.exception, at.exception
        assert at.session_state["resultado"]["modo"] == "demo"
        assert "Demo: judgment generated with simulated agents" in _html(at)
        at.sidebar.radio(key="modo").set_value("local").run()
        assert not at.exception, at.exception
        assert "resultado" not in at.session_state
        assert any("previous judgment was hidden" in i.value for i in at.info)


def test_la_sentencia_de_la_demo_desaparece_tambien_en_espanol(monkeypatch):
    with ServidorOllamaFalso(lambda p: "{}") as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        at = _elegir_idioma(_app(), "es")
        at.sidebar.radio(key="modo").set_value("demo").run()
        at.sidebar.button[0].click().run()
        assert "Demostración: sentencia generada con agentes simulados" in _html(at)
        at.sidebar.radio(key="modo").set_value("local").run()
        assert "resultado" not in at.session_state
        assert any("Se ha ocultado la sentencia anterior" in i.value for i in at.info)


MENSAJES_BACKEND_ES = [
    "No hay índice: ejecuta antes `python -m scripts.indexar`.",
    "Falta PyMuPDF: pip install pymupdf",
    "El índice se creó con arctic2 y se está consultando con gemma-300m.",
    "El modelo gemma-300m da vectores de dimensión 768 y el índice es de 1024: reindexa con `python -m scripts.indexar`.",
    "Las dimensiones del modelo (1024) y del índice no coinciden: reindexa con `python -m scripts.indexar`.",
    "El índice vectorial está vacío: reindexa con `python -m scripts.indexar`.",
    "No se puede conectar con el servidor de modelos en http://localhost:1234/v1.",
    "Sin índice vectorial (`python -m scripts.indexar`): búsqueda solo por palabras clave.",
]


@pytest.mark.parametrize("mensaje", MENSAJES_BACKEND_ES)
def test_mensajes_del_backend_se_traducen_al_ingles(monkeypatch, mensaje):
    monkeypatch.setattr(i18n, "idioma", lambda: "en")
    salida = i18n.mensaje_backend(mensaje)
    assert salida != mensaje
    assert not re.search(r"[áéíóúñ¿¡]", salida)
    assert i18n.mensaje_backend(mensaje) == salida


def test_mensajes_del_backend_en_espanol_no_cambian(monkeypatch):
    monkeypatch.setattr(i18n, "idioma", lambda: "es")
    for mensaje in MENSAJES_BACKEND_ES:
        assert i18n.mensaje_backend(mensaje) == mensaje


def _expanders(at):
    return [e.label for e in at.expander]


def test_verificacion_muestra_el_intento_fallido_y_el_corregido(sin_ollama):
    at = _iniciar_demo(_app())
    assert not at.exception, at.exception
    etiquetas = _expanders(at)
    assert any(e.startswith("Attempt 1: returned by the Validator") for e in etiquetas)
    assert "Attempt 2: verified" in etiquetas
    assert sum(e.startswith("Attempt") for e in etiquetas) == 2  # la Defensa pasó a la primera: sin desplegables
    textos = " ".join(_textos(at.main))
    assert "Verification" in textos and "Corrected after 2 attempt(s)." in textos and "(Verified on the first attempt)" in textos
    # el escrito exacto de cada parte: el intento fallido con el argumento tachado y su motivo, y marca en los que pasaron
    html = _html(at)
    assert "non-existent" in html and 'class="arg bad"' in html and "✓ Verified" in html
    # va antes del Juez y el registro en vivo ya no queda en pantalla
    cuerpo = " ".join(m.value for m in at.main.subheader)  # los títulos de sección, en orden
    assert "Validation log" not in cuerpo and "Validation log" not in textos
    orden = [s.value for s in at.main.subheader]
    assert orden.index("Verification") < orden.index("Proposed judgment")


def test_verificacion_en_espanol(sin_ollama):
    at = _elegir_idioma(_iniciar_demo(_app()), "es")
    assert not at.exception, at.exception
    assert any(e.startswith("Intento 1: devuelto") for e in _expanders(at))
    textos = " ".join(_textos(at.main))
    assert "Corregido tras 2 intento(s)." in textos and "(Verificado a la primera)" in textos


def test_un_resultado_de_traduccion_antiguo_no_rompe_la_interfaz(sin_ollama):
    """Streamlit conserva en session_state objetos creados con el código anterior (sin el campo ``validaciones``)."""
    at = _iniciar_demo(_app())
    for res in at.session_state["traducciones"].values():
        if hasattr(res, "validaciones"):
            del res.validaciones
    at.run()
    assert not at.exception, at.exception


def test_verificacion_del_perito_lista_las_citas_no_verificadas(sin_ollama):
    at = _iniciar_demo(_app())
    estado = at.session_state["resultado"]["estado"]
    informe = estado["informe_pericial"].model_copy(deep=True)  # no se toca el objeto compartido de la demostración
    informe.evidencias[0].cita_verificada = False
    informe.avisos = ["Cifra sin base en el expediente: 3.000 €"]
    estado["informe_pericial"] = informe
    at.run()
    assert not at.exception, at.exception
    assert "Expert notices" in _expanders(at)
    assert any("Cifra sin base" in m.value for m in at.markdown)
