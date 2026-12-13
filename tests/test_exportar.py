"""El PDF sigue el idioma elegido en las etiquetas fijas; el contenido generado sigue en español."""

import pytest

from abogacia import demo
from abogacia.exportar import sentencia_a_pdf
from abogacia.grafo import construir_grafo
from abogacia.ingesta import extraer_texto


@pytest.fixture(scope="module")
def estado():
    final: dict = {}
    for paso in construir_grafo().stream({"expediente": demo.EXPEDIENTE}, stream_mode="updates"):
        for upd in paso.values():
            final.update({k: v for k, v in (upd or {}).items() if k != "validaciones"})
    return final


def _texto(datos: bytes) -> str:
    return " ".join(extraer_texto(datos, "sentencia.pdf").split())


def _pdf(estado, **kw) -> str:
    return _texto(sentencia_a_pdf(estado["sentencia"], estado.get("informe_pericial"), estado.get("escrito_fiscal"),
                                  estado.get("escrito_defensa"), **kw))


def test_pdf_por_defecto_en_espanol(estado):
    texto = _pdf(estado)
    assert "Propuesta de sentencia" in texto and "Hechos probados" in texto and "Culpable" in texto
    assert "Proposed judgment" not in texto


def test_pdf_en_ingles_traduce_etiquetas_y_conserva_el_aviso_legal(estado):
    texto = _pdf(estado, idioma="en")
    assert "Proposed judgment" in texto and "Proven facts" in texto and "Legal grounds" in texto
    assert "Guilty" in texto and "Annex A. Expert witness evidence matrix" in texto
    assert "no legal validity" in texto
    assert "Hechos probados" not in texto and "Fundamentos de derecho" not in texto
    assert estado["sentencia"].aviso.split(".")[0][:30] in texto  # el aviso en español de la sentencia sigue ahí
    assert estado["sentencia"].hechos_probados[0].descripcion[:25] in texto  # contenido generado, en español


def test_idioma_desconocido_cae_al_espanol(estado):
    assert "Propuesta de sentencia" in _pdf(estado, idioma="fr")
