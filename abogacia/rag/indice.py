"""Índice vectorial del Código Penal en ChromaDB.

Los embeddings se calculan con nuestro propio ``Embedder`` y se pasan a Chroma
ya calculados, así el índice no depende de la función de embeddings interna de
Chroma. El modelo usado se guarda en los metadatos de la colección para evitar
consultar con un modelo distinto al de indexación.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Iterable, Optional

import chromadb

from abogacia.config import ARTICULOS_JSONL, CHROMA_COLECCION, CHROMA_DIR
from abogacia.rag.boe_parser import Articulo
from abogacia.rag.chunking import Chunk
from abogacia.rag.embeddings import Embedder


# ---------------------------------------------------------------------------
# JSONL intermedios
# ---------------------------------------------------------------------------


def guardar_jsonl(registros: Iterable[dict], ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def leer_jsonl(ruta: Path) -> list[dict]:
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(linea) for linea in f if linea.strip()]


def leer_articulos(ruta: Path = ARTICULOS_JSONL) -> list[Articulo]:
    return [Articulo(**d) for d in leer_jsonl(ruta)]


# ---------------------------------------------------------------------------
# Indexación
# ---------------------------------------------------------------------------


def cliente(ruta: Path | str = CHROMA_DIR) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(ruta))


def construir_indice(
    chunks: list[Chunk],
    embedder: Embedder,
    ruta: Path | str = CHROMA_DIR,
    coleccion: str = CHROMA_COLECCION,
    lote: int = 32,
    verbose: bool = True,
) -> chromadb.Collection:
    """(Re)crea la colección y la llena con los fragmentos.

    Los embeddings se calculan ANTES de tocar la colección existente: si Ollama falla a mitad
    (apagado, sin memoria...) el índice anterior queda intacto en vez de perderse o quedar a medias.
    """
    if not chunks:
        raise ValueError("No hay fragmentos que indexar (¿está vacío articulos.jsonl?).")
    inicio = time.time()
    vectores: list[list[float]] = []
    for i in range(0, len(chunks), lote):
        vectores += embedder.documentos([c.texto for c in chunks[i : i + lote]])
        if verbose:
            print(f"  {min(i + lote, len(chunks))}/{len(chunks)} fragmentos calculados ({time.time() - inicio:.0f} s)", flush=True)
    dimension = len(vectores[0])
    db = cliente(ruta)
    try:
        db.delete_collection(coleccion)
    except Exception:  # no existía
        pass
    metadatos = {"hnsw:space": "cosine", "embedding_model": embedder.nombre, "embedding_dim": dimension}
    for atributo in ("prefijo_consulta", "prefijo_documento"):
        if getattr(embedder, atributo, ""):
            metadatos[atributo] = getattr(embedder, atributo)
    col = db.create_collection(coleccion, metadata=metadatos)
    for i in range(0, len(chunks), lote):
        grupo = chunks[i : i + lote]
        col.add(
            ids=[c.id for c in grupo],
            documents=[c.texto for c in grupo],
            metadatas=[c.metadatos() for c in grupo],
            embeddings=vectores[i : i + lote],
        )
    if verbose:
        print(f"  {len(chunks)} fragmentos indexados ({time.time() - inicio:.0f} s)", flush=True)
    return col


def abrir_coleccion(
    ruta: Path | str = CHROMA_DIR, coleccion: str = CHROMA_COLECCION
) -> Optional[chromadb.Collection]:
    try:
        return cliente(ruta).get_collection(coleccion)
    except Exception:
        return None
