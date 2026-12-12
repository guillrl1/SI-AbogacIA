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
