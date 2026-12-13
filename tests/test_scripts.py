import pytest

from abogacia import config
from scripts import comprobar_entorno, instalar_modelos
from tests.fake_ollama import ServidorOllamaFalso


def test_perfil_sugerido():
    assert comprobar_entorno.perfil_sugerido(8, None, True) == "ligero"
    assert comprobar_entorno.perfil_sugerido(16, None, True) == "estandar"
    assert comprobar_entorno.perfil_sugerido(32, None, True) == "potente"
    assert comprobar_entorno.perfil_sugerido(16, 4, False) == "estandar"  # portátil RTX 3050, 4 GB de VRAM
    assert comprobar_entorno.perfil_sugerido(8, 4, False) == "ligero"
    assert comprobar_entorno.perfil_sugerido(32, 16, False) == "potente"


def test_instalar_modelos_contra_servidor_simulado(monkeypatch, capsys):
    with ServidorOllamaFalso(lambda p: "") as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        monkeypatch.setattr("sys.argv", ["instalar_modelos", "--perfil", "ligero"])
        instalar_modelos.main()
        pulls = [p["model"] for ruta, p in srv.peticiones if ruta == "/api/pull"]
        assert set(pulls) == {"llama3.2:3b", "qwen2.5:3b", "gemma3:4b", config.EMBEDDING_MODEL}
    assert "success" in capsys.readouterr().out


def test_comprobar_entorno_sin_ollama(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    with pytest.raises(SystemExit) as e:
        comprobar_entorno.main()
    assert e.value.code == 1


def test_comprobar_entorno_con_modelos_instalados(monkeypatch, capsys):
    with ServidorOllamaFalso(lambda p: "") as srv:  # trae los modelos del perfil estándar y bge-m3
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        with pytest.raises(SystemExit) as e:
            comprobar_entorno.main()
    salida = capsys.readouterr().out
    assert e.value.code == 0 and "Todo listo" in salida and "Benchmark: 10 casos" in salida


def test_env_antiguo_con_nombre_de_hugging_face():
    # El .env.example anterior traía EMBEDDING_MODEL=BAAI/bge-m3: con Ollama el modelo se llama bge-m3
    assert config.nombre_embeddings("ollama", "BAAI/bge-m3") == "bge-m3"
    assert config.nombre_embeddings("ollama", "bge-m3") == "bge-m3"
    assert config.nombre_embeddings("ollama", None) == "bge-m3"
    assert config.nombre_embeddings("sentence-transformers", "BAAI/bge-m3") == "BAAI/bge-m3"
    assert config.nombre_embeddings("sentence-transformers", None) == "BAAI/bge-m3"


def test_instalar_modelos_sigue_si_falla_uno(monkeypatch, capsys):
    with ServidorOllamaFalso(lambda p: "") as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        monkeypatch.setattr(config, "EMBEDDING_MODEL", "modelo-roto:1b")  # el servidor simulado lo rechaza
        monkeypatch.setattr("sys.argv", ["instalar_modelos", "--perfil", "ligero"])
        with pytest.raises(SystemExit) as e:
            instalar_modelos.main()
        pulls = [p["model"] for ruta, p in srv.peticiones if ruta == "/api/pull"]
    assert {"llama3.2:3b", "qwen2.5:3b", "gemma3:4b"} <= set(pulls)  # los LLM se descargaron igualmente
    assert "modelo-roto:1b" in str(e.value)


def test_reservas_de_lee_la_lista_del_entorno(monkeypatch):
    monkeypatch.setenv("MODELO_RESERVA_JUEZ", " openai/gpt-oss-20b , qwen/qwen3.8-27b ,")
    assert config.reservas_de("juez") == ["openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
    monkeypatch.delenv("MODELO_RESERVA_JUEZ")
    assert config.reservas_de("juez") == []
