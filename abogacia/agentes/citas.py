"""Normalización de citas escritas por el LLM antes de validarlas.

Los modelos locales escriben "art. 234.1 CP", "Artículo 570 quáter" o "E 3"; el esquema
estricto solo admite ``art_234`` y ``E3``. Se normaliza ANTES de construir el modelo
estricto para que el Validador Fáctico vea la cita (y pueda comprobar si existe) en
lugar de que Pydantic descarte el escrito entero.
"""

from __future__ import annotations

import re

from abogacia.ids import normalizar_id_articulo

_RE_EVIDENCIA = re.compile(r"\bE\s*0*(\d+)\b", re.IGNORECASE)
_RE_SEPARADOR = re.compile(r"\s*(?:[,;/]|\by\b|\be\b)\s*", re.IGNORECASE)


def normalizar_evidencias(citas: list[str]) -> list[str]:
    """['e1', 'E 2.', 'E3, E4', '5'] -> ['E1', 'E2', 'E3', 'E4', 'E5'] (sin repetidos)."""
    salida: list[str] = []
    for cita in citas:
        cita = str(cita).strip()
        numeros = _RE_EVIDENCIA.findall(cita) or ([cita] if cita.isdigit() else [])
        for n in numeros:
            if int(n) >= 1 and f"E{int(n)}" not in salida:
                salida.append(f"E{int(n)}")
    return salida


def normalizar_articulos(citas: list[str]) -> list[str]:
    """['art. 234.1 CP', 'Artículo 570 quáter', 'arts. 20, 21'] -> ['art_234', 'art_570_quater', 'art_20', 'art_21'].

    Lo que no se reconoce como artículo se descarta (no es una cita utilizable).
    """
    salida: list[str] = []
    for cita in citas:
        # "arts. 20, 21 y 22": cada número es un artículo; si no hay lista, se normaliza la cita entera
        partes = [p for p in _RE_SEPARADOR.split(str(cita)) if p.strip()]
        for parte in partes or [str(cita)]:
            try:
                id_art = normalizar_id_articulo(parte)
            except ValueError:
                continue
            if id_art not in salida:
                salida.append(id_art)
    return salida
