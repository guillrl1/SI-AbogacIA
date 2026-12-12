"""Construye el índice ChromaDB del Código Penal con embeddings locales.

Uso:  python -m scripts.indexar
Por defecto usa bge-m3 a través de Ollama (`ollama pull bge-m3`); con
EMBEDDING_BACKEND=sentence-transformers descarga BAAI/bge-m3 (~2,3 GB).
"""

from __future__ import annotations

import time

from abogacia.config import ARTICULOS_JSONL, CHROMA_COLECCION, CHROMA_DIR, CHUNK_MAX_CHARS
from abogacia.rag.chunking import trocear
from abogacia.rag.embeddings import EmbeddingError, embedder_por_defecto
from abogacia.rag.indice import construir_indice, leer_articulos


def main() -> None:
    if not ARTICULOS_JSONL.exists():
        raise SystemExit("Falta data/processed/articulos.jsonl. Ejecuta antes: python -m scripts.procesar_codigo_penal")
    chunks = trocear(leer_articulos(), CHUNK_MAX_CHARS)
    embedder = embedder_por_defecto()
    print(f"Embeddings: {embedder.nombre}. Indexando {len(chunks)} fragmentos...")
    inicio = time.time()
    try:
        col = construir_indice(chunks, embedder, CHROMA_DIR, CHROMA_COLECCION)
    except EmbeddingError as e:
        raise SystemExit(f"\n{e}\nSin índice vectorial el sistema funciona igualmente con búsqueda por palabras clave.")
    print(f"Indexado en {time.time() - inicio:.0f} s.")
    print(f"Listo: colección '{CHROMA_COLECCION}' con {col.count()} fragmentos en {CHROMA_DIR}")


if __name__ == "__main__":
    main()
