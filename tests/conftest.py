"""Aísla los tests del índice vectorial real (data/chroma), del Ollama real y del .env del equipo."""

import os
import re

# Antes de importar abogacia: config.py no debe leer el .env ni heredar variables puestas por un .bat
# (PERFIL=ligero, LLM_BACKEND=openai...). Si no, los tests dependen del equipo en el que se ejecutan.
os.environ["ABOGACIA_TESTS"] = "1"
_VARIABLES_DEL_PROYECTO = re.compile(
    r"^(PERFIL|MODELO_\w+|LLM_\w+|OLLAMA_URL|NUM_CTX|KEEP_ALIVE|EMBEDDING_\w+|CHROMA_\w+|CHUNK_MAX_CHARS|"
    r"MAX_REINTENTOS|MAX_CHARS_EXPEDIENTE)$"
)
for _clave in [k for k in os.environ if _VARIABLES_DEL_PROYECTO.match(k)]:
    del os.environ[_clave]

import pytest  # noqa: E402

from abogacia.rag.consulta import ConsultaLegal  # noqa: E402


@pytest.fixture(autouse=True)
def indice_aislado(tmp_path_factory, monkeypatch):
    """Si un test no indica ``ruta_indice``, usa una carpeta vacía (búsqueda por palabras clave)."""
    vacio = tmp_path_factory.mktemp("sin_indice")
    original = ConsultaLegal.__init__

    def init(self, ruta_indice=None, *args, **kw):
        original(self, vacio if ruta_indice is None else ruta_indice, *args, **kw)

    monkeypatch.setattr(ConsultaLegal, "__init__", init)
