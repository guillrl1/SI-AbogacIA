"""Construye el índice ChromaDB del Código Penal con embeddings locales.

Uso:  python -m scripts.indexar
La primera vez descarga el modelo de embeddings (BAAI/bge-m3, ~2,3 GB).
"""

from __future__ import annotations

import time

from abogacia.config import ARTICULOS_JSONL, CHROMA_COLECCION, CHROMA_DIR, CHUNK_MAX_CHARS, EMBEDDING_MODEL
from abogacia.rag.chunking import trocear
from abogacia.rag.embeddings import SentenceTransformerEmbedder
from abogacia.rag.indice import construir_indice, leer_articulos


def main() -> None:
    if not ARTICULOS_JSONL.exists():
        raise SystemExit("Falta data/processed/articulos.jsonl. Ejecuta antes: python -m scripts.procesar_codigo_penal")
    chunks = trocear(leer_articulos(), CHUNK_MAX_CHARS)
    print(f"Cargando modelo de embeddings {EMBEDDING_MODEL} (la primera vez se descarga)...")
    inicio = time.time()
    embedder = SentenceTransformerEmbedder(EMBEDDING_MODEL)
    print(f"Modelo cargado en {time.time() - inicio:.0f} s. Indexando {len(chunks)} fragmentos...")
    col = construir_indice(chunks, embedder, CHROMA_DIR, CHROMA_COLECCION)
    print(f"Listo: colección '{CHROMA_COLECCION}' con {col.count()} fragmentos en {CHROMA_DIR}")


if __name__ == "__main__":
    main()
