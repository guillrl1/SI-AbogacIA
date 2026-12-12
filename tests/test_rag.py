from pathlib import Path

import pytest

from abogacia.rag.boe_parser import cargar_articulos
from abogacia.rag.chunking import trocear, trocear_articulo
from abogacia.rag.consulta import ConsultaLegal
from abogacia.rag.embeddings import EmbeddingError, HashEmbedder
from abogacia.rag.indice import construir_indice, guardar_jsonl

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


def test_indice_y_consulta(tmp_path, articulos):
    ruta_jsonl = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta_jsonl)
    embedder = HashEmbedder()
    col = construir_indice(trocear(articulos), embedder, tmp_path / "chroma", "test", verbose=False)
    assert col.count() == 5  # arts. 10, 234, 234 bis, 236 quater y la disposición (sin derogados)
    assert col.metadata["embedding_model"] == embedder.nombre

    cl = ConsultaLegal(tmp_path / "chroma", "test", ruta_jsonl, embedder)
    resultados = cl.buscar("tomare las cosas muebles ajenas con ánimo de lucro hurto", k=2)
    assert resultados[0].articulo_id == "art_234"
    assert len({r.articulo_id for r in resultados}) == len(resultados)

    assert cl.existe_articulo("Artículo 234 bis")
    assert not cl.existe_articulo("art. 235")  # suprimido
    assert not cl.existe_articulo("art. 999")
    assert cl.articulo("art. 236 quáter").id == "art_236_quater"


def test_modelo_distinto_al_del_indice(tmp_path, articulos):
    ruta_jsonl = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta_jsonl)
    construir_indice(trocear(articulos), HashEmbedder(128), tmp_path / "chroma", "test", verbose=False)
    cl = ConsultaLegal(tmp_path / "chroma", "test", ruta_jsonl, HashEmbedder(256))
    with pytest.raises(RuntimeError):
        cl.buscar("hurto")


# --- búsqueda híbrida, respaldo por palabras clave y embeddings de Ollama ------------


def _consulta_sin_indice(tmp_path, articulos):
    ruta_jsonl = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta_jsonl)
    return ConsultaLegal(tmp_path / "no_existe", "test", ruta_jsonl, HashEmbedder())


def test_sin_indice_se_busca_por_palabras_clave(tmp_path, articulos):
    cl = _consulta_sin_indice(tmp_path, articulos)
    r = cl.buscar("hurto de cosas muebles ajenas", k=2)
    assert r and r[0].articulo_id == "art_234"
    assert "Sin índice vectorial" in cl.aviso
    with pytest.raises(RuntimeError, match="No hay índice"):
        cl.buscar("hurto", modo="vectorial")


def test_hibrido_fusiona_y_no_repite(tmp_path, articulos):
    ruta_jsonl = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta_jsonl)
    emb = HashEmbedder()
    construir_indice(trocear(articulos), emb, tmp_path / "chroma", "test", verbose=False)
    cl = ConsultaLegal(tmp_path / "chroma", "test", ruta_jsonl, emb)
    r = cl.buscar("tomar cosas muebles ajenas con ánimo de lucro", k=3)
    ids = [x.articulo_id for x in r]
    assert ids[0] == "art_234" and len(ids) == len(set(ids))
    assert r[0].puntuacion > r[-1].puntuacion and r[0].similitud > 0
    assert cl.aviso == ""
    varios = cl.buscar_varias(["hurto de cosas muebles", "agravante hurto bis"], k_por_consulta=2, maximo=3)
    assert len(varios) <= 3 and len({x.articulo_id for x in varios}) == len(varios)


def test_embedder_ollama_e_indice(tmp_path, articulos):
    from abogacia.rag.embeddings import OllamaEmbedder, crear_embedder
    from tests.fake_ollama import ServidorOllamaFalso

    ruta_jsonl = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta_jsonl)
    with ServidorOllamaFalso(lambda p: "") as srv:
        emb = OllamaEmbedder("bge-m3", srv.url)
        assert emb.nombre == "ollama:bge-m3"
        col = construir_indice(trocear(articulos), emb, tmp_path / "chroma", "test", verbose=False)
        assert col.metadata["embedding_model"] == "ollama:bge-m3"
        cl = ConsultaLegal(tmp_path / "chroma", "test", ruta_jsonl, emb)
        assert cl.buscar("hurto cosas muebles ajenas", 1)[0].articulo_id == "art_234"
        assert crear_embedder("ollama:bge-m3").nombre == "ollama:bge-m3"
    # Ollama apagado: el modo híbrido sigue funcionando con palabras clave; el vectorial avisa
    cl2 = ConsultaLegal(tmp_path / "chroma", "test", ruta_jsonl, OllamaEmbedder("bge-m3", "http://127.0.0.1:9", timeout=1))
    assert cl2.buscar("hurto cosas muebles ajenas", 1)[0].articulo_id == "art_234"
    assert "palabras clave" in cl2.aviso


def test_indice_de_sentence_transformers_sin_la_libreria_degrada_a_palabras_clave(tmp_path, articulos, monkeypatch):
    ruta_jsonl = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta_jsonl)
    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "chroma", "test", verbose=False)

    def sin_libreria(nombre):
        raise ImportError("No module named 'sentence_transformers'")

    monkeypatch.setattr("abogacia.rag.consulta.crear_embedder", sin_libreria)
    cl = ConsultaLegal(tmp_path / "chroma", "test", ruta_jsonl)  # sin embedder: lo reconstruye desde el índice
    for _ in range(2):  # la segunda llamada no debe saltarse la preparación ni fallar con AttributeError
        assert cl.buscar("hurto de cosas muebles ajenas", k=2)[0].articulo_id == "art_234"
    assert "sentence-transformers" in cl.aviso and "scripts.indexar" in cl.aviso
    with pytest.raises(ImportError):
        cl.buscar("hurto", modo="vectorial")


def _consulta_con_indice(tmp_path, articulos, embedder):
    ruta_jsonl = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta_jsonl)
    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "chroma", "test", verbose=False)
    return ConsultaLegal(tmp_path / "chroma", "test", ruta_jsonl, embedder)


def test_los_agentes_buscan_solo_en_vectorial_si_hay_indice(tmp_path, articulos, monkeypatch):
    cl = _consulta_con_indice(tmp_path, articulos, HashEmbedder())

    def no_usar(*_):
        raise AssertionError("con índice vectorial no se deben mezclar palabras clave")

    monkeypatch.setattr(cl, "_ranking_palabras", no_usar)
    assert cl.buscar_varias(["tomar cosas muebles ajenas con ánimo de lucro"], k_por_consulta=2)


def test_los_agentes_sin_indice_buscan_por_palabras_clave(tmp_path, articulos):
    cl = _consulta_sin_indice(tmp_path, articulos)
    assert cl.buscar_varias(["hurto de cosas muebles ajenas"])[0].articulo_id == "art_234"
    assert "Sin índice vectorial" in cl.aviso


def test_los_agentes_si_fallan_los_embeddings_buscan_por_palabras_clave(tmp_path, articulos):
    class EmbedderCaido(HashEmbedder):
        def consulta(self, texto):
            raise EmbeddingError("Ollama no responde.")

    cl = _consulta_con_indice(tmp_path, articulos, EmbedderCaido())
    assert cl.buscar_varias(["hurto de cosas muebles ajenas"])[0].articulo_id == "art_234"
    assert "solo la búsqueda por palabras clave" in cl.aviso
