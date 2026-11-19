from pathlib import Path

import pytest

from abogacia.rag.boe_parser import cargar_articulos
from abogacia.rag.chunking import trocear, trocear_articulo
from abogacia.rag.embeddings import HashEmbedder
from abogacia.rag.indice import construir_indice, guardar_jsonl, leer_articulos

FIXTURE = Path(__file__).parent / "fixtures" / "mini_codigo_penal.xml"


@pytest.fixture(scope="module")
def articulos():
    return cargar_articulos(FIXTURE, fecha="20261119")


def test_un_fragmento_por_articulo_y_sin_derogados(articulos):
    chunks = trocear(articulos, max_chars=4000)
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids))
    assert "art_234" in ids
    assert not any(c.articulo_id in {"art_235", "art_617"} for c in chunks)


def test_cabecera_con_contexto(articulos):
    art = next(a for a in articulos if a.id == "art_234")
    texto = trocear_articulo(art)[0].texto
    assert texto.startswith("Código Penal. Artículo 234 (LIBRO II")
    assert "De los hurtos" in texto.splitlines()[0]


def test_articulo_largo_se_divide_conservando_id(articulos):
    art = next(a for a in articulos if a.id == "art_234")
    partes = trocear_articulo(art, max_chars=60)
    assert len(partes) == 2
    assert {p.articulo_id for p in partes} == {"art_234"}
    assert [p.id for p in partes] == ["art_234#1", "art_234#2"]
    assert all(p.total_partes == 2 for p in partes)


def test_jsonl_ida_y_vuelta(tmp_path, articulos):
    ruta = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta)
    assert leer_articulos(ruta) == articulos


def test_indice(tmp_path, articulos):
    embedder = HashEmbedder()
    col = construir_indice(trocear(articulos), embedder, tmp_path / "chroma", "test", verbose=False)
    assert col.count() == 5  # arts. 10, 234, 234 bis, 236 quater y la disposición (sin derogados)
    assert col.metadata["embedding_model"] == embedder.nombre

    # El índice responde a una búsqueda y devuelve los metadatos del artículo
    res = col.query(
        query_embeddings=[embedder.consulta("tomare las cosas muebles ajenas con ánimo de lucro hurto")],
        n_results=1,
    )
    assert res["metadatas"][0][0]["articulo_id"] == "art_234"
    assert res["metadatas"][0][0]["capitulo"] == "CAPÍTULO I. De los hurtos"
