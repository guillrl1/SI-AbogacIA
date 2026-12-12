"""Troceado (chunking) del Código Penal por artículos.

Regla: **un fragmento por artículo**. Solo si un artículo supera ``max_chars`` se
divide por párrafos (apartados), y todos sus fragmentos conservan el mismo
``articulo_id``. Cada fragmento empieza con una cabecera (número de artículo y
ubicación en el Código) para que el embedding tenga ese contexto.

Los artículos derogados o suprimidos no se indexan.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from abogacia.config import CHUNK_MAX_CHARS
from abogacia.rag.boe_parser import Articulo


@dataclass
class Chunk:
    id: str  # art_234 o art_234#2 si el artículo se divide
    articulo_id: str
    texto: str  # cabecera + contenido (lo que se convierte en embedding)
    numero: str
    tipo: str
    libro: str
    titulo: str
    capitulo: str
    seccion: str
    parte: int
    total_partes: int
    fecha_vigencia: str

    def metadatos(self) -> dict:
        """Metadatos para ChromaDB (solo str/int/float/bool)."""
        datos = asdict(self)
        datos.pop("id")
        datos.pop("texto")
        return datos


def cabecera(articulo: Articulo) -> str:
    nombre = f"Artículo {articulo.numero}" if articulo.tipo == "articulo" else articulo.numero
    return f"Código Penal. {nombre}" + (f" ({articulo.ruta})" if articulo.ruta else "")


def _agrupar_parrafos(parrafos: list[str], max_chars: int) -> list[str]:
    grupos: list[str] = []
    actual: list[str] = []
    tam = 0
    for p in parrafos:
        if actual and tam + len(p) + 1 > max_chars:
            grupos.append("\n".join(actual))
            actual, tam = [], 0
        actual.append(p)
        tam += len(p) + 1
    if actual:
        grupos.append("\n".join(actual))
    return grupos


def trocear_articulo(articulo: Articulo, max_chars: int = CHUNK_MAX_CHARS) -> list[Chunk]:
    if articulo.derogado:
        return []
    partes = _agrupar_parrafos(articulo.texto.split("\n"), max_chars)
    total = len(partes)
    cab = cabecera(articulo)
    chunks = []
    for i, contenido in enumerate(partes, start=1):
        sufijo = f" [parte {i} de {total}]" if total > 1 else ""
        chunks.append(
            Chunk(
                id=articulo.id if total == 1 else f"{articulo.id}#{i}",
                articulo_id=articulo.id,
                texto=f"{cab}{sufijo}\n{contenido}",
                numero=articulo.numero,
                tipo=articulo.tipo,
                libro=articulo.libro,
                titulo=articulo.titulo,
                capitulo=articulo.capitulo,
                seccion=articulo.seccion,
                parte=i,
                total_partes=total,
                fecha_vigencia=articulo.fecha_vigencia,
            )
        )
    return chunks


def trocear(articulos: list[Articulo], max_chars: int = CHUNK_MAX_CHARS) -> list[Chunk]:
    return [c for a in articulos for c in trocear_articulo(a, max_chars)]
