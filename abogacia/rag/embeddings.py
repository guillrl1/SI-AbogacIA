"""Modelos de embeddings.

Por defecto se usa **bge-m3** a través de **Ollama** (``ollama pull bge-m3``): gratuito,
local, multilingüe (muy bueno en español) y con contexto de hasta 8192 tokens, sin
necesidad de PyTorch. Alternativa: ``EMBEDDING_BACKEND=sentence-transformers`` con
BAAI/bge-m3, que se descarga de Hugging Face la primera vez (~2,3 GB).

Alternativas configurables con ``EMBEDDING_MODEL`` en ``.env``:

* ``intfloat/multilingual-e5-base`` (~1,1 GB, más rápido; máx. 512 tokens).
* ``intfloat/multilingual-e5-large`` (~2,2 GB).

Los modelos E5 necesitan los prefijos "query: " / "passage: ", que se añaden solos.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Optional, Protocol

import requests

from abogacia import config
from abogacia.config import EMBEDDING_DEVICE, EMBEDDING_MODEL


class EmbeddingError(RuntimeError):
    """No se pudieron calcular los embeddings (servidor apagado, modelo sin instalar...)."""


class Embedder(Protocol):
    nombre: str

    def documentos(self, textos: list[str]) -> list[list[float]]: ...

    def consulta(self, texto: str) -> list[float]: ...


class OllamaEmbedder:
    """Embeddings con un modelo de Ollama (por defecto ``bge-m3``: ``ollama pull bge-m3``).

    No requiere PyTorch ni sentence-transformers. Es el mismo bge-m3, así que la calidad
    de recuperación es equivalente. El nombre lleva el prefijo ``ollama:`` para que el
    índice recuerde con qué backend se creó.
    """

    def __init__(
        self,
        modelo: str = "bge-m3",
        url: Optional[str] = None,
        lote: int = 16,
        timeout: float = 300,
        prefijo_consulta: Optional[str] = None,
        prefijo_documento: Optional[str] = None,
    ):
        self.modelo = modelo
        self.nombre = f"ollama:{modelo}"
        self.url = (url or config.OLLAMA_URL).rstrip("/")
        self.lote = lote
        self.timeout = timeout
        # Algunos modelos (e5, qwen3-embedding...) piden un prefijo/instrucción distinto en consultas y documentos.
        # bge-m3 no lo necesita: por defecto no se añade nada. Se guardan en el índice para reutilizarlos al consultar.
        self.prefijo_consulta = config.EMBEDDING_PREFIJO_CONSULTA if prefijo_consulta is None else prefijo_consulta
        self.prefijo_documento = config.EMBEDDING_PREFIJO_DOCUMENTO if prefijo_documento is None else prefijo_documento

    def _embed(self, textos: list[str]) -> list[list[float]]:
        try:
            r = requests.post(
                f"{self.url}/api/embed",
                json={"model": self.modelo, "input": textos, "keep_alive": config.KEEP_ALIVE},
                timeout=self.timeout,
            )
        except requests.RequestException as e:
            raise EmbeddingError(f"No se puede conectar con Ollama en {self.url} para calcular embeddings.") from e
        if r.status_code == 404:
            raise EmbeddingError(f"Falta el modelo de embeddings: ejecuta `ollama pull {self.modelo}`")
        if r.status_code != 200:
            raise EmbeddingError(f"Ollama devolvió HTTP {r.status_code} al calcular embeddings: {r.text[:200]}")
        try:
            vectores = r.json()["embeddings"]
        except (ValueError, KeyError, TypeError) as e:
            raise EmbeddingError(f"Respuesta de Ollama no válida al calcular embeddings con {self.modelo}.") from e
        if not isinstance(vectores, list) or len(vectores) != len(textos) or any(not v for v in vectores):
            raise EmbeddingError(
                f"Ollama devolvió embeddings vacíos o incompletos con {self.modelo} "
                f"({len(vectores) if isinstance(vectores, list) else '?'} para {len(textos)} textos)."
            )
        salida = []
        for v in vectores:
            norma = math.sqrt(sum(x * x for x in v)) or 1.0
            salida.append([x / norma for x in v])
        return salida

    def documentos(self, textos: list[str]) -> list[list[float]]:
        if self.prefijo_documento:
            textos = [self.prefijo_documento + t for t in textos]
        return [v for i in range(0, len(textos), self.lote) for v in self._embed(textos[i : i + self.lote])]

    def consulta(self, texto: str) -> list[float]:
        return self._embed([self.prefijo_consulta + texto])[0]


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


def crear_embedder(nombre: str, prefijo_consulta: Optional[str] = None, prefijo_documento: Optional[str] = None) -> Embedder:
    """Reconstruye el embedder a partir del nombre guardado en el índice (``ollama:bge-m3`` o un modelo HF).

    Los prefijos (si el índice los guardó) tienen prioridad sobre los de ``.env``.
    """
    if nombre.startswith("ollama:"):
        return OllamaEmbedder(nombre.split(":", 1)[1], prefijo_consulta=prefijo_consulta, prefijo_documento=prefijo_documento)
    return SentenceTransformerEmbedder(nombre)


def embedder_por_defecto() -> Embedder:
    """Embedder según ``EMBEDDING_BACKEND`` / ``EMBEDDING_MODEL`` de .env."""
    if config.EMBEDDING_BACKEND == "ollama":
        return OllamaEmbedder(config.EMBEDDING_MODEL)
    return SentenceTransformerEmbedder(config.EMBEDDING_MODEL)
