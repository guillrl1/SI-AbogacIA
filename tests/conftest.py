"""Aísla los tests del índice vectorial real (data/chroma) y del Ollama real del equipo."""

import pytest

from abogacia.rag.consulta import ConsultaLegal


@pytest.fixture(autouse=True)
def indice_aislado(tmp_path_factory, monkeypatch):
    """Si un test no indica ``ruta_indice``, usa una carpeta vacía (búsqueda por palabras clave)."""
    vacio = tmp_path_factory.mktemp("sin_indice")
    original = ConsultaLegal.__init__

    def init(self, ruta_indice=None, *args, **kw):
        original(self, vacio if ruta_indice is None else ruta_indice, *args, **kw)

    monkeypatch.setattr(ConsultaLegal, "__init__", init)
