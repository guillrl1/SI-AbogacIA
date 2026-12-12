from pathlib import Path

import pytest

from abogacia.rag.boe_parser import cargar_articulos

FIXTURE = Path(__file__).parent / "fixtures" / "mini_codigo_penal.xml"
FECHA = "20261119"


@pytest.fixture(scope="module")
def articulos():
    return {a.id: a for a in cargar_articulos(FIXTURE, fecha=FECHA)}


def test_ids_esperados(articulos):
    assert set(articulos) == {
        "art_10", "art_234", "art_234_bis", "art_235", "art_236_quater",
        "art_617", "art_618", "art_619", "disp_daprimera",
    }


def test_toma_la_version_vigente(articulos):
    texto = articulos["art_234"].texto
    assert texto.startswith("1. El que, con ánimo de lucro")
    assert "ANTIGUA" not in texto
    assert "FUTURA" not in texto


def test_descarta_notas_de_reforma_y_encabezado(articulos):
    texto = articulos["art_234"].texto
    assert "Se modifica" not in texto
    assert "Artículo 234." not in texto
    assert texto.count("\n") == 1  # dos párrafos


def test_jerarquia(articulos):
    a = articulos["art_234"]
    assert a.libro == "LIBRO II. Delitos y sus penas"
    assert a.titulo == "TÍTULO XIII. Delitos contra el patrimonio"
    assert a.capitulo == "CAPÍTULO I. De los hurtos"
    # Un nuevo LIBRO reinicia los niveles inferiores
    assert articulos["art_10"].capitulo == ""
    # "CAPÍTULO II bis" llega como precepto pero es un encabezado
    assert articulos["art_236_quater"].capitulo.startswith("CAPÍTULO II bis")


def test_derogados_y_suprimidos(articulos):
    assert articulos["art_235"].derogado
    assert not articulos["art_234"].derogado
    for n in (617, 618, 619):
        art = articulos[f"art_{n}"]
        assert art.derogado
        assert art.articulos_agrupados == ["art_617", "art_618", "art_619"]


def test_bloque_caducado_se_omite(articulos):
    # El art. 617 original (caducado) no debe aparecer: solo el del grupo derogado.
    assert articulos["art_617"].bloque_id == "as617a619"


def test_disposiciones(articulos):
    d = articulos["disp_daprimera"]
    assert d.tipo == "disposicion"
    assert d.numero == "Disposición adicional primera"


def test_fecha_anterior_usa_redaccion_antigua():
    antiguos = {a.id: a for a in cargar_articulos(FIXTURE, fecha="20000101")}
    assert "ANTIGUA" in antiguos["art_234"].texto
    assert "art_234_bis" not in antiguos  # aún no existía
