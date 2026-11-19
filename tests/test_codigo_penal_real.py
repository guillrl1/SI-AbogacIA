"""Pruebas sobre el Código Penal real descargado del BOE.

Se omiten si todavía no se ha ejecutado scripts.descargar_codigo_penal.
"""

import pytest

from abogacia.config import XML_CODIGO_PENAL
from abogacia.rag.boe_parser import cargar_articulos
from abogacia.rag.chunking import trocear

pytestmark = pytest.mark.skipif(not XML_CODIGO_PENAL.exists(), reason="Falta data/raw/codigo_penal_boe.xml")


@pytest.fixture(scope="module")
def articulos():
    return {a.id: a for a in cargar_articulos(XML_CODIGO_PENAL)}


def test_numeracion_completa(articulos):
    numeros = {int(i.split("_")[1]) for i, a in articulos.items() if a.tipo == "articulo"}
    assert numeros == set(range(1, 640))


def test_volumen(articulos):
    vigentes = [a for a in articulos.values() if a.tipo == "articulo" and not a.derogado]
    assert len(vigentes) >= 650


@pytest.mark.parametrize(
    "id_art, fragmento",
    [
        ("art_138", "El que matare a otro"),
        ("art_234", "tomare las cosas muebles ajenas"),
        ("art_248", "engaño bastante"),
        ("art_31_bis", "personas jurídicas"),
    ],
)
def test_articulos_conocidos(articulos, id_art, fragmento):
    assert fragmento in articulos[id_art].texto
    assert not articulos[id_art].derogado


def test_sin_notas_de_reforma(articulos):
    for a in articulos.values():
        assert "Ref. BOE-" not in a.texto, a.id


def test_faltas_derogadas(articulos):
    assert all(articulos[f"art_{n}"].derogado for n in range(617, 640))


def test_jerarquia_hurto(articulos):
    a = articulos["art_234"]
    assert a.libro.startswith("LIBRO II")
    assert a.titulo.startswith("TÍTULO XIII")
    assert a.capitulo == "CAPÍTULO I. De los hurtos"


def test_fragmentos_unicos(articulos):
    chunks = trocear(list(articulos.values()))
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids))
    assert all(len(c.texto) <= 4000 + 400 for c in chunks)
