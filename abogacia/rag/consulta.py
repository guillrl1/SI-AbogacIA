"""Consulta del Código Penal: búsqueda semántica y acceso por ID.

Base de la herramienta de consulta legal (tarea 3.2) que usarán Fiscal,
Defensor y Juez, y del Validador Fáctico (``existe_articulo``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from abogacia.config import ARTICULOS_JSONL, CHROMA_COLECCION, CHROMA_DIR
from abogacia.ids import normalizar_id_articulo
from abogacia.rag.boe_parser import Articulo
from abogacia.rag.embeddings import Embedder, embedder_por_defecto
from abogacia.rag.indice import abrir_coleccion, leer_articulos


@dataclass
class Resultado:
    articulo_id: str
    numero: str
    ubicacion: str
    texto: str
    similitud: float


class ConsultaLegal:
    def __init__(
        self,
        ruta_indice: Path | str = CHROMA_DIR,
        coleccion: str = CHROMA_COLECCION,
        ruta_articulos: Path = ARTICULOS_JSONL,
        embedder: Optional[Embedder] = None,
    ):
        self._articulos: dict[str, Articulo] = {a.id: a for a in leer_articulos(ruta_articulos)}
        self._ruta_indice = ruta_indice
        self._coleccion_nombre = coleccion
        self._embedder = embedder
        self._coleccion = None

    # --- acceso por ID (no necesita el modelo de embeddings) ---------------

    def articulo(self, cita: str) -> Optional[Articulo]:
        """Devuelve el artículo citado ("art. 234", "art_234_bis"...) o None."""
        try:
            return self._articulos.get(normalizar_id_articulo(cita))
        except ValueError:
            return self._articulos.get(cita)

    def existe_articulo(self, cita: str) -> bool:
        """True si el artículo existe y está vigente (lo usa el Validador Fáctico)."""
        art = self.articulo(cita)
        return art is not None and not art.derogado

    # --- búsqueda semántica --------------------------------------------------

    def _preparar(self) -> None:
        if self._coleccion is None:
            self._coleccion = abrir_coleccion(self._ruta_indice, self._coleccion_nombre)
            if self._coleccion is None:
                raise RuntimeError("No hay índice: ejecuta antes `python -m scripts.indexar`.")
            modelo_indice = (self._coleccion.metadata or {}).get("embedding_model")
            if self._embedder is None:
                from abogacia.rag.embeddings import SentenceTransformerEmbedder

                self._embedder = (
                    SentenceTransformerEmbedder(modelo_indice) if modelo_indice else embedder_por_defecto()
                )
            elif modelo_indice and modelo_indice != self._embedder.nombre:
                raise RuntimeError(
                    f"El índice se creó con {modelo_indice} y se está consultando con {self._embedder.nombre}."
                )

    def buscar(self, consulta: str, k: int = 5) -> list[Resultado]:
        """Los ``k`` artículos más relevantes (sin repetir artículo)."""
        self._preparar()
        res = self._coleccion.query(
            query_embeddings=[self._embedder.consulta(consulta)],
            n_results=min(k * 3, self._coleccion.count()),
            include=["metadatas", "distances"],
        )
        vistos: dict[str, Resultado] = {}
        for meta, dist in zip(res["metadatas"][0], res["distances"][0]):
            art_id = meta["articulo_id"]
            if art_id in vistos:
                continue
            art = self._articulos[art_id]
            vistos[art_id] = Resultado(
                articulo_id=art_id,
                numero=art.numero,
                ubicacion=art.ruta,
                texto=art.texto,
                similitud=round(1 - dist, 4),
            )
            if len(vistos) == k:
                break
        return list(vistos.values())
