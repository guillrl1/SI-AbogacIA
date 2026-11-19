"""Modelos de embeddings.

Por defecto se usa **BAAI/bge-m3** con ``sentence-transformers``: gratuito, local,
multilingüe (muy bueno en español) y con contexto de hasta 8192 tokens. Se descarga
de Hugging Face la primera vez (~2,3 GB) y queda en caché.

Alternativas configurables con ``EMBEDDING_MODEL`` en ``.env``:

* ``intfloat/multilingual-e5-base`` (~1,1 GB, más rápido; máx. 512 tokens).
* ``intfloat/multilingual-e5-large`` (~2,2 GB).

Los modelos E5 necesitan los prefijos "query: " / "passage: ", que se añaden solos.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

from abogacia.config import EMBEDDING_DEVICE, EMBEDDING_MODEL


class Embedder(Protocol):
    nombre: str

    def documentos(self, textos: list[str]) -> list[list[float]]: ...

    def consulta(self, texto: str) -> list[float]: ...


class SentenceTransformerEmbedder:
    def __init__(self, modelo: str = EMBEDDING_MODEL, device: str = EMBEDDING_DEVICE, batch_size: int = 8):
        from sentence_transformers import SentenceTransformer  # import perezoso: es pesado

        self.nombre = modelo
        self.batch_size = batch_size
        self._modelo = SentenceTransformer(modelo, device=device)
        self._e5 = "e5" in modelo.lower()

    def _codificar(self, textos: list[str], mostrar_progreso: bool = False) -> list[list[float]]:
        vectores = self._modelo.encode(
            textos,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=mostrar_progreso,
        )
        return vectores.tolist()

    def documentos(self, textos: list[str]) -> list[list[float]]:
        if self._e5:
            textos = [f"passage: {t}" for t in textos]
        return self._codificar(textos)

    def consulta(self, texto: str) -> list[float]:
        if self._e5:
            texto = f"query: {texto}"
        return self._codificar([texto])[0]


class HashEmbedder:
    """Embedder determinista sin modelo (bolsa de palabras con *hashing*).

    Solo para tests: permite probar el troceado, el índice y las consultas sin
    descargar nada. Su calidad de recuperación es muy baja.
    """

    def __init__(self, dimension: int = 256):
        self.nombre = f"hash-{dimension}"
        self.dimension = dimension

    def _vector(self, texto: str) -> list[float]:
        v = [0.0] * self.dimension
        for palabra in re.findall(r"\w+", texto.lower()):
            h = int(hashlib.md5(palabra.encode()).hexdigest(), 16)
            v[h % self.dimension] += 1.0
        norma = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norma for x in v]

    def documentos(self, textos: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in textos]

    def consulta(self, texto: str) -> list[float]:
        return self._vector(texto)


def embedder_por_defecto() -> Embedder:
    return SentenceTransformerEmbedder()
