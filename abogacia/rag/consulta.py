"""Consulta del Código Penal: búsqueda semántica y acceso por ID.

Base de la herramienta de consulta legal (tarea 3.2) que usarán Fiscal,
Defensor y Juez, y del Validador Fáctico (``existe_articulo``).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from abogacia.config import ARTICULOS_JSONL, CHROMA_COLECCION, CHROMA_DIR
from abogacia.ids import normalizar_id_articulo
from abogacia.rag.boe_parser import Articulo
from abogacia.rag.bm25 import BM25
from abogacia.rag.embeddings import Embedder, EmbeddingError, crear_embedder, embedder_por_defecto
from abogacia.rag.indice import abrir_coleccion, leer_articulos

K_RRF = 60  # constante de la fusión por rangos recíprocos (Reciprocal Rank Fusion)


@dataclass
class Resultado:
    articulo_id: str
    numero: str
    ubicacion: str
    texto: str
    similitud: float  # similitud vectorial (0 si el artículo solo salió por palabras clave)
    puntuacion: float = 0.0  # puntuación de la fusión híbrida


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
        self._bm25: Optional[BM25] = None
        self._cerrojo = threading.RLock()  # Fiscal y Defensor consultan en paralelo
        self.aviso: str = ""  # explica por qué se degradó a solo palabras clave, si ocurre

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

    # --- búsqueda -------------------------------------------------------------

    def _preparar(self, obligatorio: bool) -> bool:
        """Abre el índice vectorial. Devuelve False si no se puede usar y no es obligatorio."""
        if self._coleccion is not None:
            return True
        coleccion = abrir_coleccion(self._ruta_indice, self._coleccion_nombre)
        if coleccion is None:
            if obligatorio:
                raise RuntimeError("No hay índice: ejecuta antes `python -m scripts.indexar`.")
            self.aviso = "Sin índice vectorial (`python -m scripts.indexar`): búsqueda solo por palabras clave."
            return False
        modelo_indice = (coleccion.metadata or {}).get("embedding_model")
        embedder = self._embedder
        if embedder is None:
            try:
                if modelo_indice:
                    meta = coleccion.metadata or {}
                    prefijos = {k: meta[k] for k in ("prefijo_consulta", "prefijo_documento") if k in meta}
                    embedder = crear_embedder(modelo_indice, **prefijos)
                else:
                    embedder = embedder_por_defecto()
            except ImportError:  # índice creado con sentence-transformers y esa librería no está instalada
                if obligatorio:
                    raise
                self.aviso = (
                    f"El índice se creó con {modelo_indice} (sentence-transformers), que no está instalado: se usa solo "
                    "la búsqueda por palabras clave. Reindexa con Ollama: `python -m scripts.indexar`."
                )
                return False
        elif modelo_indice and modelo_indice != embedder.nombre:
            raise RuntimeError(f"El índice se creó con {modelo_indice} y se está consultando con {embedder.nombre}.")
        # Solo se guarda el estado cuando todo ha ido bien: una llamada posterior no se salta la preparación.
        self._embedder, self._coleccion = embedder, coleccion
        return True

    def _ranking_vectorial(self, consulta: str, n: int) -> list[tuple[str, float]]:
        total = self._coleccion.count()
        if total == 0:
            self.aviso = "El índice vectorial está vacío: reindexa con `python -m scripts.indexar`."
            return []
        vector = self._embedder.consulta(consulta)
        dim_indice = (self._coleccion.metadata or {}).get("embedding_dim")
        if dim_indice and len(vector) != dim_indice:
            raise RuntimeError(
                f"El modelo {self._embedder.nombre} da vectores de dimensión {len(vector)} y el índice es de {dim_indice}: "
                "reindexa con `python -m scripts.indexar`."
            )
        try:
            res = self._coleccion.query(
                query_embeddings=[vector], n_results=min(n * 3, total), include=["metadatas", "distances"]
            )
        except Exception as e:  # índices antiguos sin embedding_dim: Chroma protesta por la dimensión
            if "dimension" in str(e).lower():
                raise RuntimeError(
                    f"Las dimensiones del modelo ({len(vector)}) y del índice no coinciden: reindexa con `python -m scripts.indexar`."
                ) from e
            raise
        vistos: dict[str, float] = {}
        for meta, dist in zip(res["metadatas"][0], res["distances"][0]):
            vistos.setdefault(meta["articulo_id"], round(1 - dist, 4))
        return list(vistos.items())[:n]

    def _ranking_palabras(self, consulta: str, n: int) -> list[tuple[str, float]]:
        if self._bm25 is None:
            vigentes = [a for a in self._articulos.values() if not a.derogado]
            self._bm25 = BM25([a.id for a in vigentes], [f"{a.ruta} {a.texto}" for a in vigentes])
        return self._bm25.buscar(consulta, n)

    def buscar(self, consulta: str, k: int = 5, modo: str = "hibrido") -> list[Resultado]:
        """Los ``k`` artículos más relevantes (sin repetir artículo).

        ``modo``: "hibrido" (vectorial + BM25 fusionados con RRF; si falta el índice o el
        servidor de embeddings, solo palabras clave), "vectorial", "palabras" o "auto" (vectorial y,
        solo si no se puede usar, palabras clave).
        """
        with self._cerrojo:
            return self._buscar(consulta, k, modo)

    def _buscar(self, consulta: str, k: int, modo: str) -> list[Resultado]:
        if k <= 0 or not consulta.strip():
            return []
        n = max(k * 4, 20)
        vectorial: list[tuple[str, float]] = []
        if modo in ("hibrido", "vectorial", "auto"):
            try:
                if self._preparar(obligatorio=(modo == "vectorial")):
                    vectorial = self._ranking_vectorial(consulta, n)
            except EmbeddingError as e:
                if modo == "vectorial":
                    raise
                self.aviso = f"{e} Se usa solo la búsqueda por palabras clave."
        con_palabras = modo in ("hibrido", "palabras") or (modo == "auto" and not vectorial)
        palabras = self._ranking_palabras(consulta, n) if con_palabras else []

        sim = dict(vectorial)
        fusion: dict[str, float] = {}
        for ranking in (vectorial, palabras):
            for pos, (art_id, _) in enumerate(ranking, start=1):
                fusion[art_id] = fusion.get(art_id, 0.0) + 1.0 / (K_RRF + pos)
        orden = sorted(fusion, key=lambda a: -fusion[a])[:k]
        resultados = []
        for art_id in orden:
            art = self._articulos[art_id]
            resultados.append(
                Resultado(art_id, art.numero, art.ruta, art.texto, sim.get(art_id, 0.0), round(fusion[art_id], 5))
            )
        return resultados

    def buscar_varias(self, consultas: list[str], k_por_consulta: int = 3, maximo: int = 8) -> list[Resultado]:
        """Une los resultados de varias consultas (herramienta de consulta legal de los agentes).

        Se reparten por turnos entre las consultas para que cada una aporte sus mejores artículos.
        Busca solo en vectorial: en las consultas de prueba el modo híbrido acierta menos (docs/rag.md).
        """
        listas = [self.buscar(c, k_por_consulta, modo="auto") for c in consultas if c.strip()]
        unidos: dict[str, Resultado] = {}
        for pos in range(k_por_consulta):
            for lista in listas:
                if pos < len(lista) and lista[pos].articulo_id not in unidos:
                    unidos[lista[pos].articulo_id] = lista[pos]
        return list(unidos.values())[:maximo]
