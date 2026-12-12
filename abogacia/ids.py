"""Identificadores normalizados de artículos del Código Penal.

Un mismo artículo puede aparecer escrito de muchas formas ("Artículo 234 bis",
"art. 234bis", "234 BIS"...). Todo el sistema (RAG, agentes y Validador Fáctico)
usa una única forma canónica: ``art_234``, ``art_234_bis``, ``art_570_quater``.
"""

from __future__ import annotations

import re
import unicodedata

SUFIJOS_LATINOS = (
    "bis",
    "ter",
    "quater",
    "quinquies",
    "sexies",
    "septies",
    "octies",
    "nonies",
    "decies",
)

_SUFIJO = "|".join(SUFIJOS_LATINOS)

# "Artículo 234 bis", "art. 234bis", "arts 234", "234 BIS"...
PATRON_CITA = re.compile(
    rf"(?:art(?:[íi]culo|s)?\.?\s*)?(?<!\d)(\d{{1,3}})\s*(?:\.\s*)?({_SUFIJO})?\b",
    re.IGNORECASE,
)

PATRON_ID = re.compile(rf"^art_\d{{1,3}}(?:_(?:{_SUFIJO}))?$")


def quitar_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


def normalizar_id_articulo(cita: str) -> str:
    """Convierte una cita libre en el ID canónico.

    >>> normalizar_id_articulo("Artículo 234 bis")
    'art_234_bis'
    >>> normalizar_id_articulo("art. 138")
    'art_138'
    >>> normalizar_id_articulo("art_570_quater")
    'art_570_quater'
    """
    limpio = cita.strip()
    if PATRON_ID.match(limpio.lower()):
        return limpio.lower()
    limpio = quitar_tildes(limpio).replace("_", " ")
    m = PATRON_CITA.search(limpio)
    if not m:
        raise ValueError(f"No se reconoce un número de artículo en: {cita!r}")
    numero, sufijo = m.group(1), m.group(2)
    numero = str(int(numero))  # quita ceros a la izquierda
    return f"art_{numero}_{sufijo.lower()}" if sufijo else f"art_{numero}"


def es_id_articulo(valor: str) -> bool:
    return bool(PATRON_ID.match(valor))


def numero_legible(id_articulo: str) -> str:
    """``art_234_bis`` -> ``234 bis``."""
    return id_articulo.removeprefix("art_").replace("_", " ")
