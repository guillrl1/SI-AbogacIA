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
# IDs de evidencia colados en una lista de artículos ("E1", "E 3", "e4"). Con espacio solo en mayúscula: en "20 e 21" la "e" es conjunción.
_RE_EVIDENCIA_COLADA = re.compile(r"\bE\s*\d+\b|\be\d+\b")
# Referencias a otras normas ("LO 10/1995, de 23 de noviembre", "Ley 1/2000", "RD 39/2015"): no son artículos.
_RE_NORMA = re.compile(
    r"\b(?:ley\s+org[aá]nica|ley|l\.?\s?o\.?|real\s+decreto(?:[- ]ley)?|r\.?\s?d\.?(?:l\.?)?|lecrim|lec)\s*(?:n[uú]m\.?\s*)?"
    r"\d+\s*/\s*\d{2,4}(?:\s*,?\s*de\s+\d{1,2}\s+de\s+[a-záéíóúñ]+(?:\s+de\s+\d{4})?)?|\b\d+\s*/\s*\d{2,4}\b",
    re.IGNORECASE,
)
# Artículos de otras normas: no se pueden confundir con artículos del Código Penal.
_RE_OTRA_NORMA = re.compile(
    r"enjuiciamiento|\blecrim\b|\blec\b|constituci[oó]n|\bce\b|c[oó]digo\s+civil|\bcc\b|estatuto|\bltsv\b|ley\s+de\b",
    re.IGNORECASE,
)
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
        if _RE_OTRA_NORMA.search(str(cita)):
            continue
        cita = _RE_EVIDENCIA_COLADA.sub(" ", str(cita))  # "E1" no es el artículo 1
        cita = _RE_NORMA.sub(" ", cita)  # fuera las referencias a otras leyes antes de buscar números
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


_RE_NUM_ARTICULO = re.compile(
    r"\b(?:art[íi]culos?|arts?)[\s._]*\d{1,3}(?:\.\d+)*(?:[\s_]*(?:bis|ter|qu[áa]ter|quinquies|sexies|septies|octies|nonies|decies)\b)?",
    re.IGNORECASE,
)
_RE_SIGLAS = re.compile(r"\b(?:del\s+)?(?:c[óo]digo\s+(?:penal|civil)|cp|cc)\b", re.IGNORECASE)
_RE_PALABRA = re.compile(r"[a-záéíóúüñ]{4,}", re.IGNORECASE)


def limpiar_consulta(consulta: str) -> str:
    """Quita de una consulta al Código Penal los números de artículo, que no sirven para buscar por contenido.

    'art_22 CC (eximentes)' -> 'eximentes'. Devuelve '' si no queda nada que describa una conducta o figura.
    """
    texto = _RE_SIGLAS.sub(" ", _RE_NUM_ARTICULO.sub(" ", consulta))
    texto = " ".join(texto.split()).strip(" ()[]{}.,;:-–—·")
    return texto if _RE_PALABRA.search(texto) else ""
