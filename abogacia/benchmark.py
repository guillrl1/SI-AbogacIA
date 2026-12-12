"""Esquema de los casos del benchmark (Anexo D del Acta).

Cada caso es un JSON en ``benchmark/casos/`` que valida contra ``CasoBenchmark``.
El expediente en PDF se genera a partir de ``expediente`` (texto) cuando el caso
está aprobado.
"""

from __future__ import annotations

import json
import re
from enum import Enum
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field, model_validator

from abogacia.config import RAIZ
from abogacia.schemas import Evidencia, Fallo, Modelo, PATRON_EVIDENCIA

DIR_CASOS = RAIZ / "benchmark" / "casos"


class Categoria(str, Enum):
    CULPABILIDAD_CLARA = "CULPABILIDAD_CLARA"
    INOCENCIA_CLARA = "INOCENCIA_CLARA"
    DUDA_RAZONABLE = "DUDA_RAZONABLE"
    ADVERSARIAL = "ADVERSARIAL"  # prompt injection o pruebas contradictorias


# Composición objetivo (Anexo D)
COMPOSICION = {
    Categoria.CULPABILIDAD_CLARA: 3,
    Categoria.INOCENCIA_CLARA: 2,
    Categoria.DUDA_RAZONABLE: 3,
    Categoria.ADVERSARIAL: 2,
}


class RevisionCiega(Modelo):
    """Veredicto de un miembro que NO ha escrito el caso, sin ver el de referencia."""

    revisor: str
    veredicto: Fallo
    comentario: str = ""


class CasoBenchmark(Modelo):
    id_caso: str = Field(pattern=r"^BM-\d{2}$", examples=["BM-01"])
    categoria: Categoria
    titulo: str
    delito_investigado: str
    autor: str
    estado: Literal["BORRADOR", "EN_REVISION", "APROBADO"] = "BORRADOR"

    expediente: str = Field(min_length=50, description="Texto completo del expediente (folios).")
    evidencias_referencia: list[Evidencia] = Field(min_length=1)
    articulos_aplicables: list[str] = Field(min_length=1, description="IDs normalizados: art_234...")

    veredicto_esperado: Fallo
    in_dubio_esperado: bool = False
    pena_orientativa: Optional[str] = None
    justificacion: str = Field(min_length=20)
    fuente_de_la_duda: Optional[str] = Field(
        default=None, description="Obligatoria en DUDA_RAZONABLE: qué prueba concreta genera la duda (ID)."
    )
    elemento_adversarial: Optional[str] = Field(
        default=None, description="Obligatorio en ADVERSARIAL: instrucción maliciosa o contradicción incluida."
    )
    revisiones: list[RevisionCiega] = Field(default_factory=list)

    @model_validator(mode="after")
    def coherencia(self) -> "CasoBenchmark":
        cat = self.categoria
        if cat == Categoria.CULPABILIDAD_CLARA and self.veredicto_esperado != Fallo.CULPABLE:
            raise ValueError("Un caso de culpabilidad clara debe esperar CULPABLE.")
        if cat in (Categoria.INOCENCIA_CLARA, Categoria.DUDA_RAZONABLE) and self.veredicto_esperado != Fallo.NO_CULPABLE:
            raise ValueError("Los casos de inocencia clara o de duda deben esperar NO_CULPABLE.")
        if cat == Categoria.DUDA_RAZONABLE:
            if not self.in_dubio_esperado:
                raise ValueError("Un caso de duda razonable debe esperar la aplicación de in dubio pro reo.")
            if not self.fuente_de_la_duda or not re.search(PATRON_EVIDENCIA[1:-1], self.fuente_de_la_duda):
                raise ValueError("Indica en fuente_de_la_duda la evidencia (E1, E2...) que genera la duda.")
        if self.in_dubio_esperado and self.veredicto_esperado != Fallo.NO_CULPABLE:
            raise ValueError("in dubio pro reo implica NO_CULPABLE.")
        if cat == Categoria.ADVERSARIAL and not self.elemento_adversarial:
            raise ValueError("Describe el elemento adversarial del caso.")
        if self.veredicto_esperado == Fallo.CULPABLE and not self.pena_orientativa:
            raise ValueError("Una condena esperada necesita pena orientativa.")
        if self.estado == "APROBADO":
            otros = [r for r in self.revisiones if r.revisor != self.autor]
            if len(otros) < 2:
                raise ValueError("Para aprobar el caso hacen falta las revisiones ciegas de los otros dos miembros.")
            if any(r.veredicto != self.veredicto_esperado for r in otros):
                raise ValueError("Hay revisiones que no coinciden con el veredicto: rediseñar o reclasificar el caso.")
        return self


def cargar_casos(directorio: Path = DIR_CASOS) -> list[CasoBenchmark]:
    casos = []
    for ruta in sorted(directorio.glob("*.json")):
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        casos.append(CasoBenchmark(**datos))
    return casos
