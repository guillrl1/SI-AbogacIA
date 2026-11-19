"""Configuración centralizada: rutas del proyecto y variables de entorno.

Los valores se leen del archivo ``.env`` (ver ``.env.example``) si existe.
"""

from __future__ import annotations

import os
from pathlib import Path

try:  # python-dotenv es opcional: si no está, se usan las variables del sistema.
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

RAIZ = Path(__file__).resolve().parent.parent

DATA_DIR = RAIZ / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

# Código Penal: Ley Orgánica 10/1995, de 23 de noviembre (texto consolidado del BOE).
ID_CODIGO_PENAL = "BOE-A-1995-25444"
URL_API_BOE = (
    "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/"
    f"{ID_CODIGO_PENAL}/texto"
)
XML_CODIGO_PENAL = RAW_DIR / "codigo_penal_boe.xml"
ARTICULOS_JSONL = PROCESSED_DIR / "articulos.jsonl"
CHUNKS_JSONL = PROCESSED_DIR / "chunks.jsonl"

# ChromaDB
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", str(DATA_DIR / "chroma")))
CHROMA_COLECCION = os.getenv("CHROMA_COLECCION", "codigo_penal")

# Embeddings (modelo local y gratuito, descargado de Hugging Face la primera vez)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
EMBEDDING_DEVICE = os.getenv("EMBEDDING_DEVICE", "cpu")  # "cuda" si hay GPU NVIDIA

# Troceado: un fragmento por artículo salvo que supere este tamaño (en caracteres).
CHUNK_MAX_CHARS = int(os.getenv("CHUNK_MAX_CHARS", "4000"))

# Juicio
MAX_REINTENTOS = int(os.getenv("MAX_REINTENTOS", "2"))
