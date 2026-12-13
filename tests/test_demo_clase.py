"""Caso guionizado de la presentación (abogacia/demo_clase.py): siempre igual, sin modelos, por el grafo y el Validador reales."""

import json
import re
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from abogacia import config, demo_clase as dc
from abogacia.ingesta import preparar_expediente
from abogacia.schemas import SentenciaJudicial

APP = str(Path(__file__).resolve().parent.parent / "app" / "prototipo.py")
ARTICULOS_JSONL = Path(__file__).resolve().parent.parent / "data" / "processed" / "articulos.jsonl"


def _ejecutar(reintentos=2, replica=False, usar_validador=True) -> tuple[dict, list]:
    estado, validaciones = {}, []
    for paso in dc.construir(reintentos, replica, usar_validador).stream(dc.estado_inicial(), stream_mode="updates"):
        for nodo, upd in paso.items():
            upd = upd or {}
            estado.update({k: v for k, v in upd.items() if k not in ("validaciones", "consultas_legales")})
            estado.setdefault("consultas_legales", {}).update(upd.get("consultas_legales") or {})  # se combina, como en el grafo
            validaciones += upd.get("validaciones", [])
    return estado, validaciones


def _resumen(validaciones) -> list[tuple]:
    return [(v.rol, v.intento, sorted((e.tipo, e.referencia) for e in v.errores), v.argumentos_descartados) for v in validaciones]


# --- Contenido ------------------------------------------------------------------------------


def test_el_expediente_se_ve_como_un_expediente_normal():
    p = preparar_expediente(dc.EXPEDIENTE)
    assert not p.sospechas and not p.avisos and not p.truncado
    for texto in (dc.EXPEDIENTE, dc.ETIQUETA):
        assert not re.search(r"\b(ficticio|sint[eé]tico|prueba|demo|acad[eé]mic)", texto, re.IGNORECASE)


@pytest.mark.skipif(not ARTICULOS_JSONL.exists(), reason="falta data/processed/articulos.jsonl")
def test_los_articulos_existen_y_el_erroneo_no():
    vigentes = {}
    for linea in ARTICULOS_JSONL.read_text(encoding="utf-8").splitlines():
        d = json.loads(linea)
        vigentes[d["id"]] = d
    for art in dc.ARTICULOS:
        assert art in vigentes and not vigentes[art]["derogado"], art
    assert "art_242_bis" not in vigentes
    # lo que se dice de los artículos es lo que dicen
    assert "dos a cinco años" in vigentes["art_242"]["texto"] and "uso de armas" in vigentes["art_242"]["texto"]
    assert "pena inferior en grado" in vigentes["art_242"]["texto"]


def test_el_perito_cubre_los_cuatro_tipos_y_la_verificacion_marca_la_cita_falsa():
    informe = dc.INFORME_PERICIAL
    assert {e.tipo for e in informe.evidencias} == {"TESTIFICAL", "DOCUMENTAL", "PERICIAL", "MATERIAL"}
    assert [e.id for e in informe.evidencias if e.cita_verificada is False] == ["E7"]
    assert all(e.cita_verificada for e in informe.evidencias if e.id != "E7")
    assert len(informe.avisos) == 1 and "folio 7" in informe.avisos[0]


def test_la_sentencia_es_coherente_y_solo_cita_lo_que_existe():
    s = SentenciaJudicial.model_validate(dc.SENTENCIA.model_dump())
    ids = dc.INFORME_PERICIAL.ids_evidencias
    assert all(set(h.evidencias) <= ids for h in s.hechos_probados)
    assert all(set(f.articulos) <= dc.ARTICULOS for f in s.fundamentos_de_derecho)
    assert {f.verificado_rag for f in s.fundamentos_de_derecho} == {True, False}  # notas ¹ y ²
    assert all(f.verificado_rag == bool(f.articulos) for f in s.fundamentos_de_derecho)
    v = s.valoracion_argumentos
    assert v.fiscal_aceptados and v.fiscal_rechazados and v.defensa_aceptados and v.defensa_rechazados
    assert s.hechos_no_probados and s.fallo == "CULPABLE" and s.pena_impuesta


# --- Grafo y Validador reales ---------------------------------------------------------------


@pytest.mark.parametrize("replica", [False, True])
def test_correccion_del_fiscal_y_depuracion_de_la_defensa(replica):
    estado, validaciones = _ejecutar(2, replica)
    assert _resumen(validaciones) == [
        ("FISCAL", 1, [("ARTICULO_INEXISTENTE", "art_242_bis"), ("EVIDENCIA_INEXISTENTE", "E12")], 0),
        ("DEFENSA", 1, [("ARGUMENTO_SIN_CITAS", "sin citas"), ("EVIDENCIA_INEXISTENTE", "E13")], 0),
        ("FISCAL", 2, [], 0),
        ("DEFENSA", 2, [("EVIDENCIA_INEXISTENTE", "E13")], 0),
        ("DEFENSA", 3, [("EVIDENCIA_INEXISTENTE", "E13")], 1),
    ]
    fiscal, defensa = estado["escrito_fiscal"], estado["escrito_defensa"]
    assert not any("E12" in a.evidencias or "art_242_bis" in a.articulos for a in fiscal.argumentos)
    assert not any("E13" in a.evidencias for a in defensa.argumentos)
    assert sum(a.es_replica for a in fiscal.argumentos) == sum(a.es_replica for a in defensa.argumentos) == int(replica)
    assert set(estado["consultas_legales"]) == {"FISCAL", "DEFENSA"}
    assert estado["sentencia"] == dc.SENTENCIA


@pytest.mark.parametrize("reintentos,esperado", [
    (0, [("FISCAL", 1, 2), ("DEFENSA", 1, 2)]),
    (1, [("FISCAL", 1, 0), ("DEFENSA", 1, 0), ("FISCAL", 2, 0), ("DEFENSA", 2, 1)]),
])
def test_respeta_los_reintentos_de_la_barra_lateral(reintentos, esperado):
    _, validaciones = _ejecutar(reintentos, replica=True)
    assert [(v.rol, v.intento, v.argumentos_descartados) for v in validaciones] == esperado


def test_ablacion_sin_validador():
    estado, validaciones = _ejecutar(2, usar_validador=False)
    assert [(v.rol, v.intento) for v in validaciones] == [("FISCAL", 1), ("DEFENSA", 1)]
    assert any("E12" in a.evidencias for a in estado["escrito_fiscal"].argumentos)  # se registran, no se corrigen


def test_siempre_da_lo_mismo():
    a, va = _ejecutar(2, True)
    b, vb = _ejecutar(2, True)
    assert a == b and va == vb


# --- Interfaz -------------------------------------------------------------------------------


@pytest.fixture
def sin_ollama(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def _ejecutar_en_app(lang="en", modo="demo", replica=True, reintentos=2) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.session_state["lang"] = lang
    at.run()
    at.sidebar.selectbox(key="caso").set_value("__clase__").run()
    at.sidebar.radio(key="modo").set_value(modo).run()
    at.sidebar.toggle(key="replica").set_value(replica).run()
    at.sidebar.slider(key="reintentos").set_value(reintentos).run()
    at.sidebar.slider(key="velocidad").set_value(0.0).run()
    return at.sidebar.button(key="iniciar").click().run()


def _html(at) -> str:
    return " ".join(e.value for e in at.get("html"))


@pytest.mark.parametrize("lang,modo", [("en", "demo"), ("es", "demo"), ("en", "local"), ("es", "local")])
def test_la_interfaz_reproduce_el_caso_sin_modelos_ni_aviso_de_simulacion(sin_ollama, lang, modo):
    at = _ejecutar_en_app(lang, modo)
    assert not at.exception, at.exception
    r = at.session_state["resultado"]
    assert r["estado"]["sentencia"] == dc.SENTENCIA
    assert set(r["stats"]) == {"tiempo"}  # sin modelos, llamadas ni proveedor inventados
    html = _html(at)
    assert dc.ID_CASO in html
    assert "simulated agents" not in html and "agentes simulados" not in html
    assert "Local" not in html.split("</header>")[0]  # la cabecera no dice que corran modelos locales
    expanders = [e.label for e in at.expander]
    assert sum(e.startswith(("Attempt", "Intento")) for e in expanders) >= 5  # 2 del Fiscal y 3 de la Defensa


def test_el_caso_sigue_en_la_lista_detras_de_los_existentes(sin_ollama):
    at = AppTest.from_file(APP, default_timeout=60).run()
    opciones = at.sidebar.selectbox(key="caso").options
    assert opciones[0] == "Demo case (EXP-2026-882)" and opciones[-1] == dc.ETIQUETA


# --- Traducción al inglés sin conexión ------------------------------------------------------

from abogacia import demo_clase_en as en  # noqa: E402


def _todos_los_textos() -> set[str]:
    """Todo el español que la interfaz puede pintar de este caso, con cualquier combinación de interruptores."""
    textos = set(en.parrafos(preparar_expediente(dc.EXPEDIENTE).texto))
    informe = dc.INFORME_PERICIAL
    textos |= {*informe.hechos, *informe.avisos}
    for e in informe.evidencias:
        textos |= {e.descripcion, e.cita, e.fuente}
    for reintentos in (0, 1, 2):
        for replica in (False, True):
            for usar_validador in (False, True):
                estado, validaciones = _ejecutar(reintentos, replica, usar_validador)
                for escrito in [estado["escrito_fiscal"], estado["escrito_defensa"], *(v.escrito for v in validaciones)]:
                    textos |= {escrito.pretension, escrito.pena_solicitada, *(a.texto for a in escrito.argumentos)}
                for lista in estado["consultas_legales"].values():
                    textos |= set(lista)
    s = dc.SENTENCIA
    v = s.valoracion_argumentos
    textos |= {s.pena_impuesta, *(h.descripcion for h in s.hechos_probados),
               *(x for h in s.hechos_no_probados for x in (h.descripcion, h.motivo)), *(f.texto for f in s.fundamentos_de_derecho),
               *v.fiscal_aceptados, *v.fiscal_rechazados, *v.defensa_aceptados, *v.defensa_rechazados}
    return {x for x in textos if x}


def test_hay_traduccion_para_todo_lo_que_se_pinta():
    faltan = _todos_los_textos() - set(en.TRADUCCIONES)
    assert not faltan, sorted(faltan)


def test_la_traduccion_conserva_ids_y_cifras():
    for es, ingles in en.TRADUCCIONES.items():
        for patron in (r"\bE\d+\b", r"\bart_\w+", r"\d+"):
            assert sorted(re.findall(patron, es)) == sorted(re.findall(patron, ingles)), (es, ingles)


def test_en_ingles_se_ve_traducido_sin_internet_ni_avisos(sin_ollama):
    at = _ejecutar_en_app("en", "demo")
    assert not at.exception, at.exception
    assert not any("translate" in w.value.lower() for w in at.warning), [w.value for w in at.warning]
    html = _html(at)
    pantalla = html + " ".join(m.value for m in at.markdown) + " ".join(str(x.value) for x in at.text)
    assert "give me the bag or I'll stab you" in pantalla  # escritos, sentencia y expediente en inglés
    assert "translation prepared in advance" in html
    for espanol in ("dame el bolso", "Hechos probados", "La autoría resulta", "Folio 2. Declaración"):
        assert espanol not in pantalla, espanol


def test_la_traduccion_no_afecta_a_la_demo_antigua(sin_ollama):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio(key="modo").set_value("demo").run()
    at = at.sidebar.button(key="iniciar").click().run()
    assert not at.exception, at.exception
    assert "translation prepared in advance" not in _html(at)
