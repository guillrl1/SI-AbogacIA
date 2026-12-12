"""Robustez del RAG: embeddings de Ollama (simulado), coherencia modelo/índice, degradación a palabras clave."""

import json
import sys
from pathlib import Path

import chromadb
import pytest

from abogacia import config
from abogacia.rag.boe_parser import cargar_articulos
from abogacia.rag.chunking import trocear
from abogacia.rag.consulta import ConsultaLegal
from abogacia.rag.embeddings import EmbeddingError, HashEmbedder, OllamaEmbedder, crear_embedder, embedder_por_defecto
from abogacia.rag.indice import abrir_coleccion, construir_indice, guardar_jsonl
from tests.fake_ollama import ServidorOllamaFalso

FIXTURE = Path(__file__).parent / "fixtures" / "mini_codigo_penal.xml"


@pytest.fixture(scope="module")
def articulos():
    return cargar_articulos(FIXTURE, fecha="20261119")


@pytest.fixture
def jsonl(tmp_path, articulos):
    ruta = tmp_path / "articulos.jsonl"
    guardar_jsonl((a.to_dict() for a in articulos), ruta)
    return ruta


# --- OllamaEmbedder: errores --------------------------------------------------------


def test_ollama_apagado_da_embedding_error():
    with pytest.raises(EmbeddingError, match="No se puede conectar"):
        OllamaEmbedder("bge-m3", "http://127.0.0.1:9", timeout=1).consulta("hola")


def test_modelo_no_instalado_404():
    with ServidorOllamaFalso(lambda p: "") as srv:
        srv.embed_hook = lambda p: (404, {"error": "model not found"})
        with pytest.raises(EmbeddingError, match="ollama pull bge-m3"):
            OllamaEmbedder("bge-m3", srv.url).consulta("hola")


def test_error_http_500():
    with ServidorOllamaFalso(lambda p: "") as srv:
        srv.embed_hook = lambda p: (500, {"error": "out of memory"})
        with pytest.raises(EmbeddingError, match="HTTP 500"):
            OllamaEmbedder("bge-m3", srv.url).consulta("hola")


@pytest.mark.parametrize(
    "cuerpo",
    [{}, {"embeddings": []}, {"embeddings": [[]]}, {"embeddings": "x"}, {"embeddings": [[1.0], [2.0]]}],
    ids=["sin_clave", "lista_vacia", "vector_vacio", "tipo_raro", "vectores_de_mas"],
)
def test_respuesta_vacia_o_rara(cuerpo):
    with ServidorOllamaFalso(lambda p: "") as srv:
        srv.embed_hook = lambda p: (200, cuerpo)
        with pytest.raises(EmbeddingError):
            OllamaEmbedder("bge-m3", srv.url).consulta("hola")


def test_respuesta_no_json(monkeypatch):
    class R:
        status_code = 200
        text = "<html>"

        def json(self):
            raise ValueError("no json")

    monkeypatch.setattr("abogacia.rag.embeddings.requests.post", lambda *a, **k: R())
    with pytest.raises(EmbeddingError, match="no válida"):
        OllamaEmbedder("bge-m3", "http://x").consulta("hola")


def test_timeout(monkeypatch):
    import requests

    def tarda(*a, **k):
        raise requests.Timeout("lento")

    monkeypatch.setattr("abogacia.rag.embeddings.requests.post", tarda)
    with pytest.raises(EmbeddingError, match="No se puede conectar"):
        OllamaEmbedder("bge-m3", "http://x").documentos(["a"])


def test_lotes_y_normalizacion():
    with ServidorOllamaFalso(lambda p: "") as srv:
        emb = OllamaEmbedder("bge-m3", srv.url, lote=2)
        v = emb.documentos(["uno", "dos", "tres", "cuatro", "cinco"])
        assert len(v) == 5
        assert [len(p["input"]) for ruta, p in srv.peticiones if ruta == "/api/embed"] == [2, 2, 1]
        assert abs(sum(x * x for x in v[0]) - 1) < 1e-6


def test_prefijos_en_consulta_y_documento_no_alteran_bge_m3():
    with ServidorOllamaFalso(lambda p: "") as srv:
        OllamaEmbedder("qwen3-embedding:0.6b", srv.url, prefijo_consulta="Instruct: x\nQuery:", prefijo_documento="D: ").consulta("hurto")
        OllamaEmbedder("qwen3-embedding:0.6b", srv.url, prefijo_consulta="Q: ", prefijo_documento="D: ").documentos(["texto"])
        OllamaEmbedder("bge-m3", srv.url).consulta("hurto")
        enviados = [p["input"][0] for ruta, p in srv.peticiones if ruta == "/api/embed"]
        assert enviados == ["Instruct: x\nQuery:hurto", "D: texto", "hurto"]


def test_prefijos_desde_config(monkeypatch):
    monkeypatch.setattr(config, "EMBEDDING_PREFIJO_CONSULTA", "query: ")
    monkeypatch.setattr(config, "EMBEDDING_PREFIJO_DOCUMENTO", "passage: ")
    e = OllamaEmbedder("m")
    assert (e.prefijo_consulta, e.prefijo_documento) == ("query: ", "passage: ")
    monkeypatch.setattr(config, "EMBEDDING_BACKEND", "ollama")
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "m2")
    assert embedder_por_defecto().nombre == "ollama:m2"


def test_crear_embedder_con_tag_de_ollama():
    e = crear_embedder("ollama:qwen3-embedding:0.6b", "Q: ", "D: ")
    assert e.modelo == "qwen3-embedding:0.6b" and e.prefijo_consulta == "Q: " and e.prefijo_documento == "D: "


def test_hash_embedder_y_sentence_transformers_e5(monkeypatch):
    import sys
    import types

    class FakeST:
        def __init__(self, nombre, device=None):
            self.vistos = []

        def encode(self, textos, **kw):
            import numpy as np

            self.vistos += list(textos)
            return np.ones((len(textos), 3))

    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeST))
    from abogacia.rag.embeddings import SentenceTransformerEmbedder

    e = SentenceTransformerEmbedder("intfloat/multilingual-e5-base")
    assert e.documentos(["a"]) == [[1.0, 1.0, 1.0]]
    e.consulta("b")
    assert e._modelo.vistos == ["passage: a", "query: b"]
    assert crear_embedder("intfloat/multilingual-e5-base").nombre == "intfloat/multilingual-e5-base"
    h = HashEmbedder(8)
    assert len(h.consulta("x y")) == 8 and len(h.documentos(["x"])) == 1


# --- índice: metadatos y fallo a mitad de indexación ---------------------------------


def test_metadatos_del_indice_guardan_modelo_dimension_y_prefijos(tmp_path, articulos):
    with ServidorOllamaFalso(lambda p: "") as srv:
        emb = OllamaEmbedder("bge-m3", srv.url, prefijo_consulta="Q: ")
        col = construir_indice(trocear(articulos), emb, tmp_path / "c", "test", verbose=False)
        assert col.metadata["embedding_model"] == "ollama:bge-m3"
        assert col.metadata["embedding_dim"] == 128
        assert col.metadata["prefijo_consulta"] == "Q: " and "prefijo_documento" not in col.metadata


def test_indexar_con_progreso(tmp_path, articulos, capsys):
    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "c", "test", lote=2, verbose=True)
    assert "fragmentos calculados" in capsys.readouterr().out


def test_sin_fragmentos_no_borra_el_indice(tmp_path, articulos):
    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "c", "test", verbose=False)
    with pytest.raises(ValueError):
        construir_indice([], HashEmbedder(), tmp_path / "c", "test", verbose=False)
    assert abrir_coleccion(tmp_path / "c", "test").count() == 5


def test_fallo_de_ollama_a_mitad_de_indexar_conserva_el_indice_anterior(tmp_path, articulos):
    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "c", "test", verbose=False)
    with ServidorOllamaFalso(lambda p: "") as srv:
        llamadas = []

        def hook(payload):
            llamadas.append(1)
            return (500, {"error": "boom"}) if len(llamadas) > 1 else (200, {"embeddings": [[1.0, 0.0]] * len(payload["input"])})

        srv.embed_hook = hook
        with pytest.raises(EmbeddingError):
            construir_indice(trocear(articulos), OllamaEmbedder("bge-m3", srv.url, lote=2), tmp_path / "c", "test", lote=2, verbose=False)
    col = abrir_coleccion(tmp_path / "c", "test")
    assert col.count() == 5 and col.metadata["embedding_model"] == "hash-256"


def test_abrir_coleccion_inexistente(tmp_path):
    assert abrir_coleccion(tmp_path / "nada", "test") is None


# --- consulta: coherencia modelo/índice -------------------------------------------------


def test_modelo_distinto_se_detecta_con_mensaje_claro(tmp_path, articulos, jsonl):
    construir_indice(trocear(articulos), HashEmbedder(128), tmp_path / "c", "test", verbose=False)
    cl = ConsultaLegal(tmp_path / "c", "test", jsonl, HashEmbedder(256))
    for modo in ("hibrido", "vectorial", "auto"):
        with pytest.raises(RuntimeError, match="hash-128 y se está consultando con hash-256"):
            cl.buscar("hurto", modo=modo)


def test_misma_etiqueta_pero_otra_dimension_se_detecta(tmp_path, articulos, jsonl):
    """Mismo nombre de modelo y distinta dimensión (p. ej. el tag de Ollama cambió de modelo): error claro, no basura."""
    with ServidorOllamaFalso(lambda p: "") as srv:
        emb = OllamaEmbedder("bge-m3", srv.url)
        construir_indice(trocear(articulos), emb, tmp_path / "c", "test", verbose=False)
        srv.dimension_embed = 64
        cl = ConsultaLegal(tmp_path / "c", "test", jsonl, emb)
        with pytest.raises(RuntimeError, match="dimensión 64 y el índice es de 128"):
            cl.buscar("hurto", modo="vectorial")


def test_indice_antiguo_sin_dimension_en_metadatos(tmp_path, articulos, jsonl):
    """Índices creados antes de guardar embedding_dim: Chroma protesta y se traduce a un error claro."""
    construir_indice(trocear(articulos), HashEmbedder(128), tmp_path / "c", "test", verbose=False)
    col = abrir_coleccion(tmp_path / "c", "test")
    meta = {k: v for k, v in col.metadata.items() if k not in ("embedding_dim", "hnsw:space")}
    col.modify(metadata=meta)
    emb = HashEmbedder(128)
    emb.nombre = "hash-128"
    emb.consulta = lambda t: [0.1] * 64  # dimensión incorrecta
    cl = ConsultaLegal(tmp_path / "c", "test", jsonl, emb)
    with pytest.raises(RuntimeError, match="no coinciden"):
        cl.buscar("hurto", modo="vectorial")


def test_consulta_reconstruye_embedder_con_prefijos_del_indice(tmp_path, articulos, jsonl):
    with ServidorOllamaFalso(lambda p: "") as srv:
        construir_indice(
            trocear(articulos), OllamaEmbedder("bge-m3", srv.url, prefijo_consulta="Q: "), tmp_path / "c", "test", verbose=False
        )
        import abogacia.rag.consulta as mod

        original = mod.crear_embedder
        mod.crear_embedder = lambda n, prefijo_consulta="", prefijo_documento="": OllamaEmbedder(n.split(":", 1)[1], srv.url, prefijo_consulta=prefijo_consulta, prefijo_documento=prefijo_documento)
        try:
            cl = ConsultaLegal(tmp_path / "c", "test", jsonl)
            cl.buscar("hurto", modo="vectorial")
        finally:
            mod.crear_embedder = original
        assert [p["input"][0] for r, p in srv.peticiones if r == "/api/embed"][-1] == "Q: hurto"


def test_indice_sin_metadato_de_modelo_usa_el_por_defecto(tmp_path, articulos, jsonl, monkeypatch):
    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "c", "test", verbose=False)
    col = abrir_coleccion(tmp_path / "c", "test")
    col.modify(metadata={k: v for k, v in col.metadata.items() if k not in ("embedding_model", "hnsw:space")})
    monkeypatch.setattr("abogacia.rag.consulta.embedder_por_defecto", lambda: HashEmbedder())
    assert ConsultaLegal(tmp_path / "c", "test", jsonl).buscar("hurto cosas muebles", 1)[0].articulo_id == "art_234"


# --- consulta: casos límite -------------------------------------------------------------


def test_ollama_caido_degrada_a_palabras_clave_con_aviso(tmp_path, articulos, jsonl):
    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "c", "test", verbose=False)
    caido = OllamaEmbedder("hash-256", "http://127.0.0.1:9", timeout=1)
    caido.nombre = "hash-256"
    for modo in ("hibrido", "auto"):
        cl = ConsultaLegal(tmp_path / "c", "test", jsonl, caido)
        assert cl.buscar("hurto de cosas muebles ajenas", 2, modo=modo)[0].articulo_id == "art_234"
        assert "No se puede conectar" in cl.aviso and "palabras clave" in cl.aviso
    with pytest.raises(EmbeddingError):
        ConsultaLegal(tmp_path / "c", "test", jsonl, caido).buscar("hurto", modo="vectorial")


def test_modelo_sin_instalar_degrada_con_aviso_que_dice_que_hacer(tmp_path, articulos, jsonl):
    with ServidorOllamaFalso(lambda p: "") as srv:
        emb = OllamaEmbedder("bge-m3", srv.url)
        construir_indice(trocear(articulos), emb, tmp_path / "c", "test", verbose=False)
        srv.embed_hook = lambda p: (404, {"error": "model not found"})
        cl = ConsultaLegal(tmp_path / "c", "test", jsonl, emb)
        assert cl.buscar("hurto cosas muebles", 1)[0].articulo_id == "art_234"
        assert "ollama pull bge-m3" in cl.aviso


def test_indice_vacio(tmp_path, articulos, jsonl):
    chromadb.PersistentClient(path=str(tmp_path / "c")).create_collection("test", metadata={"embedding_model": "hash-256"})
    cl = ConsultaLegal(tmp_path / "c", "test", jsonl, HashEmbedder())
    assert cl.buscar("hurto", 3, modo="vectorial") == []
    assert "vacío" in cl.aviso
    assert cl.buscar("hurto de cosas muebles ajenas", 3, modo="hibrido")[0].articulo_id == "art_234"  # BM25 sigue valiendo


def test_consulta_vacia_y_k_extremos(tmp_path, articulos, jsonl):
    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "c", "test", verbose=False)
    cl = ConsultaLegal(tmp_path / "c", "test", jsonl, HashEmbedder())
    for modo in ("hibrido", "vectorial", "palabras", "auto"):
        assert cl.buscar("", 3, modo=modo) == []
        assert cl.buscar("   ", 3, modo=modo) == []
        assert cl.buscar("hurto", 0, modo=modo) == []
        grande = cl.buscar("hurto cosas muebles ajenas", 500, modo=modo)
        assert 0 < len(grande) <= 5 and len({r.articulo_id for r in grande}) == len(grande)
    assert cl.buscar_varias(["", "  "]) == []


def test_consulta_sin_ninguna_coincidencia_en_palabras(tmp_path, jsonl):
    cl = ConsultaLegal(tmp_path / "nada", "test", jsonl, HashEmbedder())
    assert cl.buscar("zzzz qqqq", 3, modo="palabras") == []


# --- scripts ------------------------------------------------------------------------------


def test_script_indexar(tmp_path, articulos, jsonl, monkeypatch, capsys):
    from scripts import indexar

    with ServidorOllamaFalso(lambda p: "") as srv:
        monkeypatch.setattr(indexar, "ARTICULOS_JSONL", jsonl)
        monkeypatch.setattr(indexar, "leer_articulos", lambda: articulos)
        monkeypatch.setattr(indexar, "CHROMA_DIR", tmp_path / "c")
        monkeypatch.setattr(indexar, "CHROMA_COLECCION", "test")
        monkeypatch.setattr(indexar, "embedder_por_defecto", lambda: OllamaEmbedder("bge-m3", srv.url))
        indexar.main()
        assert "Listo: colección 'test' con 5 fragmentos" in capsys.readouterr().out
        assert abrir_coleccion(tmp_path / "c", "test").metadata["embedding_model"] == "ollama:bge-m3"
        # Ollama sin modelo: mensaje claro y salida limpia
        srv.embed_hook = lambda p: (404, {"error": "x"})
        with pytest.raises(SystemExit, match="ollama pull bge-m3"):
            indexar.main()
    monkeypatch.setattr(indexar, "ARTICULOS_JSONL", tmp_path / "no_existe.jsonl")
    with pytest.raises(SystemExit, match="procesar_codigo_penal"):
        indexar.main()


@pytest.fixture
def entorno_evaluacion(tmp_path, articulos, jsonl, monkeypatch):
    from scripts import evaluar_recuperacion as ev

    construir_indice(trocear(articulos), HashEmbedder(), tmp_path / "c", "codigo_penal", verbose=False)
    casos = tmp_path / "casos.json"
    casos.write_text(json.dumps([
        {"consulta": "hurto de cosas muebles ajenas", "esperados": ["art_234"]},
        {"consulta": "tema que no existe en el fixture", "esperados": ["art_999"]},
    ]), encoding="utf-8")
    monkeypatch.setattr(ev, "CHROMA_DIR", tmp_path / "c")
    monkeypatch.setattr(ev, "ConsultaLegal", lambda: ConsultaLegal(tmp_path / "c", "codigo_penal", jsonl, HashEmbedder()))
    return ev, casos


def test_script_evaluar_no_pisa_informes_con_sufijo(tmp_path, entorno_evaluacion, capsys):
    ev, casos = entorno_evaluacion
    salida = tmp_path / "out"
    salida.mkdir()
    (salida / "evaluacion_recuperacion_hibrido.txt").write_text("ORIGINAL", encoding="utf-8")
    ev.main(["--modo", "hibrido", "--sufijo", "_nuevo"], casos, salida)
    assert (salida / "evaluacion_recuperacion_hibrido.txt").read_text(encoding="utf-8") == "ORIGINAL"
    texto = (salida / "evaluacion_recuperacion_hibrido_nuevo.txt").read_text(encoding="utf-8")
    assert "embeddings del índice: hash-256" in texto and "Acierto@1: 1/2" in texto and "MRR: 0.500" in texto
    ev.main(["--modo", "palabras"], casos, salida)
    assert (salida / "evaluacion_recuperacion_palabras.txt").exists()


def test_script_evaluar_vectorial_sin_ollama_sale_con_mensaje(tmp_path, entorno_evaluacion, jsonl, monkeypatch):
    ev, casos = entorno_evaluacion
    caido = OllamaEmbedder("hash-256", "http://127.0.0.1:9", timeout=1)
    caido.nombre = "hash-256"
    monkeypatch.setattr(ev, "ConsultaLegal", lambda: ConsultaLegal(tmp_path / "c", "codigo_penal", jsonl, caido))
    with pytest.raises(SystemExit, match="No se pudo evaluar"):
        ev.main(["--modo", "vectorial"], casos, tmp_path)
    ev.main(["--modo", "hibrido", "--sufijo", "_x"], casos, tmp_path)  # degrada a palabras clave
    assert "Aviso:" in (tmp_path / "evaluacion_recuperacion_hibrido_x.txt").read_text(encoding="utf-8")


def test_modelo_del_indice_sin_indice(tmp_path, monkeypatch):
    from scripts import evaluar_recuperacion as ev

    assert ev.modelo_del_indice(tmp_path / "nada") == "sin índice"


# --- diagnóstico y utilidades de comparación --------------------------------------------


def test_diagnostico_completo_con_ollama_simulado(tmp_path, articulos, jsonl, monkeypatch):
    from scripts import diagnosticar_embeddings as dg

    with ServidorOllamaFalso(lambda p: "") as srv:
        emb = OllamaEmbedder("bge-m3", srv.url)
        construir_indice(trocear(articulos), emb, tmp_path / "c", "test", verbose=False)
        casos = tmp_path / "data" / "consultas_prueba.json"
        casos.parent.mkdir()
        casos.write_text(json.dumps([{"consulta": f"hurto de cosas muebles ajenas {i}", "esperados": ["art_234"]} for i in range(12)]), encoding="utf-8")
        monkeypatch.setattr(config, "DATA_DIR", casos.parent)
        monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path / "proc")
        (tmp_path / "proc").mkdir()
        monkeypatch.setattr(config, "CHROMA_DIR", tmp_path / "c")
        monkeypatch.setattr(config, "CHROMA_COLECCION", "test")
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        monkeypatch.setattr("scripts.evaluar_recuperacion.CHROMA_DIR", tmp_path / "c")
        monkeypatch.setattr(dg, "embedder_por_defecto", lambda: emb)
        monkeypatch.setattr(dg, "ConsultaLegal", lambda: ConsultaLegal(tmp_path / "c", "test", jsonl, emb))
        monkeypatch.setattr(dg, "ejecutar", lambda orden, timeout=20: "(simulado)")
        ruta = dg.main(salida_dir=casos.parent)
    texto = ruta.read_text(encoding="utf-8")
    assert "bge-m3 responde: SÍ | dimensión del vector: 128" in texto
    assert "Modelo: COINCIDE" in texto and "COINCIDE" in texto.split("Dimensión del índice")[1]
    assert "Latencia por consulta (10 consultas" in texto and "Latencia por lote de 5 fragmentos" in texto
    assert "coseno mínimo 1.0000" in texto and "Barrido de la fusión" in texto
    assert len(list((tmp_path / "proc").glob("evaluacion_recuperacion_*_diag_*.txt"))) == 3
    assert list(casos.parent.glob("diagnostico_rankings_*.json"))


def test_diagnostico_con_ollama_apagado_no_aborta(tmp_path, articulos, jsonl, monkeypatch):
    from scripts import diagnosticar_embeddings as dg

    casos = tmp_path / "consultas_prueba.json"
    casos.write_text(json.dumps([{"consulta": "hurto de cosas muebles", "esperados": ["art_234"]}]), encoding="utf-8")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(config, "CHROMA_DIR", tmp_path / "nada")
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(dg, "embedder_por_defecto", lambda: OllamaEmbedder("bge-m3", "http://127.0.0.1:9", timeout=1))
    monkeypatch.setattr(dg, "ConsultaLegal", lambda: ConsultaLegal(tmp_path / "nada", "test", jsonl, HashEmbedder()))
    monkeypatch.setattr(dg, "ejecutar", lambda orden, timeout=20: "(simulado)")
    texto = dg.main(salida_dir=tmp_path).read_text(encoding="utf-8")
    assert "FALLO" in texto and "NO RESPONDE" in texto and "Modo palabras" in texto


def test_diagnostico_utilidades(monkeypatch):
    from scripts import diagnosticar_embeddings as dg

    assert dg.donde_corre([]).startswith("ningún")
    assert "100 % GPU" in dg.donde_corre([{"name": "m", "size": 10, "size_vram": 10}])
    assert "100 % CPU" in dg.donde_corre([{"name": "m", "size": 10, "size_vram": 0}])
    assert "mixta: 40%" in dg.donde_corre([{"name": "m", "size": 10, "size_vram": 4}])
    assert "desconocido" in dg.donde_corre([{"name": "m"}])
    assert dg.resumen_tiempos([]) == "sin datos" and "n=3" in dg.resumen_tiempos([0.1, 0.2, 0.3])
    assert dg.fusionar(["a", "b"], ["b", "c"])[0] == "b"
    assert dg.fusionar(["a", "b"], ["b", "c"], peso_bm25=0.0)[:2] == ["a", "b"]
    casos = [{"consulta": "q", "esperados": ["a"]}]
    assert dg.metricas_ranking({"q": ["b", "a"]}, casos) == (0.0, 1.0, 0.5)
    assert len(dg.barrido_rrf({"q": ["a"]}, {"q": ["b"]}, casos)) == 11
    assert dg.ejecutar(["comando-que-no-existe-xyz"]).startswith("(no disponible")
    assert dg.ejecutar([sys.executable, "-c", "print('hola')"]) == "hola"
    assert "código de salida 3" in dg.ejecutar([sys.executable, "-c", "import sys; sys.exit(3)"])
    assert "no respondió" in dg.ejecutar([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.2)
    assert dg.coseno([1, 0], [1, 0]) == 1.0


def test_seccion_embeddings_detecta_indice_de_otro_modelo(tmp_path, articulos):
    from scripts import diagnosticar_embeddings as dg

    col = construir_indice(trocear(articulos), HashEmbedder(64), tmp_path / "c", "test", verbose=False)
    with ServidorOllamaFalso(lambda p: "") as srv:
        out, datos = dg.seccion_embeddings(OllamaEmbedder("bge-m3", srv.url), [], ["hurto"], col)
    texto = "\n".join(out)
    assert "NO COINCIDE (índice hash-64" in texto and "NO COINCIDE: reindexa" in texto
    assert datos["dimension_modelo"] == 128


def test_tabla_comparativa(tmp_path, articulos):
    from scripts import tabla_comparativa_embeddings as tc

    proc, datos = tmp_path / "proc", tmp_path
    proc.mkdir()
    construir_indice(trocear(articulos), HashEmbedder(64), tmp_path / "chroma_a", "codigo_penal", verbose=False)
    informe = "Acierto@1: 15/23 (65%)\nAcierto@5: 20/23 (87%)\nMRR: 0.739\n"
    (proc / "evaluacion_recuperacion_vectorial_a.txt").write_text("Modo\n" + informe, encoding="utf-8")
    (proc / "evaluacion_recuperacion_palabras_a.txt").write_text("Acierto@1: 11/23 (48%)\nAcierto@5: 16/23 (70%)\nMRR: 0.552\n", encoding="utf-8")
    (datos / "log_indexar_a.txt").write_text("Indexado en 42 s.\n", encoding="utf-8")
    (datos / "log_indexar_b.txt").write_text("Traceback...\n", encoding="utf-8")
    ruta = tc.main(["a=" + str(tmp_path / "chroma_a"), "b=" + str(tmp_path / "no_hay")], proc, datos)
    texto = ruta.read_text(encoding="utf-8")
    assert "65%  87%  0.739" in texto.replace("   ", "  ") or "0.739" in texto
    assert "42 s" in texto and "falló" in texto and "sin índice" in texto and "sin medir" in texto and "0.552" in texto
    assert tc.leer_metricas(proc / "no_existe.txt") is None
    (proc / "roto.txt").write_text("nada", encoding="utf-8")
    assert tc.leer_metricas(proc / "roto.txt") is None
    assert tc.tiempo_indexado(tmp_path / "no.txt") == "sin medir"
