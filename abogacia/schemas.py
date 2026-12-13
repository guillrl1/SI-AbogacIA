"""Esquemas de datos (Pydantic) compartidos por todos los agentes.

* Anexo C del Acta: matriz de evidencias del Perito (``InformePericial``).
* Escritos de Fiscal y Defensor (``Escrito``) y resultado del Validador Fáctico.
* Anexo B del Acta: sentencia del Juez (``SentenciaJudicial``).

Estos modelos se usan como *structured outputs* de los LLM: el modelo debe
devolver un JSON que valide contra el esquema o se reintenta la llamada.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from abogacia.ids import es_id_articulo

AVISO_SENTENCIA = (
    "Propuesta de sentencia generada por un sistema de IA con fines exclusivamente "
    "académicos. No tiene validez jurídica y debe ser revisada por un profesional."
)

PATRON_EVIDENCIA = r"^E[1-9]\d*$"


class Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)


# ---------------------------------------------------------------------------
# Perito (Anexo C)
# ---------------------------------------------------------------------------


class TipoEvidencia(str, Enum):
    TESTIFICAL = "TESTIFICAL"
    DOCUMENTAL = "DOCUMENTAL"
    PERICIAL = "PERICIAL"
    MATERIAL = "MATERIAL"


class Favorece(str, Enum):
    ACUSACION = "ACUSACION"
    DEFENSA = "DEFENSA"
    NEUTRA = "NEUTRA"


class Evidencia(Modelo):
    id: str = Field(pattern=PATRON_EVIDENCIA, description="Identificador: E1, E2...")
    tipo: TipoEvidencia
    descripcion: str = Field(min_length=1, description="Qué dice la prueba.")
    fuente: str = Field(min_length=1, description="Dónde aparece en el expediente (ej. folio 4).")
    # favorece: Favorece  # OCULTO (12-12): el Perito ya no lo produce y no se muestra. Para revertir: descomentar esta línea,
    # quitar la siguiente y buscar «OCULTO (12-12)» en prompts.py, esquemas.py, prototipo.py y exportar.py.
    favorece: Optional[Favorece] = Field(default=None, description="(Oculto) Lo que antes opinaba el Perito; ya no se usa.")
    cita: Optional[str] = Field(default=None, description="Fragmento copiado literalmente del folio de la fuente.")
    cita_verificada: Optional[bool] = Field(
        default=None, description="El código comprobó que la cita aparece en el folio (None: sin comprobar)."
    )


class InformePericial(Modelo):
    """Salida del Perito: hechos objetivos y matriz de evidencias."""

    id_caso: str = Field(min_length=1, examples=["EXP-2026-882"])
    hechos: list[str] = Field(min_length=1)
    evidencias: list[Evidencia] = Field(min_length=1)
    avisos: list[str] = Field(default_factory=list, description="Lo que el código no pudo verificar contra el expediente.")

    @field_validator("evidencias")
    @classmethod
    def ids_unicos(cls, evidencias: list[Evidencia]) -> list[Evidencia]:
        ids = [e.id for e in evidencias]
        repetidos = {i for i in ids if ids.count(i) > 1}
        if repetidos:
            raise ValueError(f"IDs de evidencia repetidos: {sorted(repetidos)}")
        return evidencias

    @property
    def ids_evidencias(self) -> set[str]:
        return {e.id for e in self.evidencias}


# ---------------------------------------------------------------------------
# Fiscal y Defensor
# ---------------------------------------------------------------------------

Rol = Literal["FISCAL", "DEFENSA"]


class Argumento(Modelo):
    texto: str = Field(min_length=1)
    evidencias: list[str] = Field(
        default_factory=list, description="IDs de evidencia citados (E1, E2...)."
    )
    articulos: list[str] = Field(
        default_factory=list, description="IDs de artículo citados (art_234, art_234_bis...)."
    )
    es_replica: bool = Field(default=False, description="True si el argumento procede de la ronda de réplica.")
    cita_articulo: Optional[str] = Field(
        default=None, description="Fragmento copiado literalmente del artículo que sostiene el argumento."
    )

    @field_validator("evidencias")
    @classmethod
    def formato_evidencias(cls, valores: list[str]) -> list[str]:
        malos = [v for v in valores if not re.match(PATRON_EVIDENCIA, v)]
        if malos:
            raise ValueError(f"IDs de evidencia con formato no válido: {malos}")
        return valores

    @field_validator("articulos")
    @classmethod
    def formato_articulos(cls, valores: list[str]) -> list[str]:
        malos = [v for v in valores if not es_id_articulo(v)]
        if malos:
            raise ValueError(f"IDs de artículo con formato no válido: {malos}")
        return valores


ARGUMENTO_VACIO = "La parte no presentó argumentos verificables."


class Escrito(Modelo):
    """Escrito de acusación (Fiscal) o de defensa (Defensor)."""

    rol: Rol
    id_caso: str
    pretension: str = Field(description="Qué pide la parte (condena por X / absolución).")
    argumentos: list[Argumento] = Field(min_length=1)
    pena_solicitada: Optional[str] = None


# ---------------------------------------------------------------------------
# Validador Fáctico
# ---------------------------------------------------------------------------


class ErrorValidacion(Modelo):
    tipo: Literal[
        "EVIDENCIA_INEXISTENTE", "ARTICULO_INEXISTENTE", "ARGUMENTO_SIN_CITAS", "CITA_ARTICULO_NO_VERIFICADA"
    ]
    referencia: str = Field(description="El ID citado que no existe (o 'sin citas').")
    argumento: int = Field(ge=0, description="Índice del argumento dentro del escrito.")


class ResultadoValidacion(Modelo):
    rol: Rol
    intento: int = Field(ge=1)
    errores: list[ErrorValidacion] = Field(default_factory=list)
    argumentos_descartados: int = 0
    # Copia del escrito tal y como llegó a este intento (antes de depurarlo): permite mostrar el historial de correcciones
    escrito: Optional[Escrito] = None

    @property
    def valido(self) -> bool:
        return not self.errores


# ---------------------------------------------------------------------------
# Juez (Anexo B)
# ---------------------------------------------------------------------------


class Fallo(str, Enum):
    CULPABLE = "CULPABLE"
    NO_CULPABLE = "NO_CULPABLE"


class NivelConfianza(str, Enum):
    ALTO = "ALTO"
    MEDIO = "MEDIO"
    BAJO = "BAJO"


class HechoProbado(Modelo):
    descripcion: str
    evidencias: list[str] = Field(min_length=1, description="IDs que acreditan el hecho.")


class HechoNoProbado(Modelo):
    descripcion: str
    motivo: str


class FundamentoDerecho(Modelo):
    texto: str
    articulos: list[str] = Field(default_factory=list)
    verificado_rag: bool = False


class ValoracionArgumentos(Modelo):
    fiscal_aceptados: list[str] = Field(default_factory=list)
    fiscal_rechazados: list[str] = Field(default_factory=list)
    defensa_aceptados: list[str] = Field(default_factory=list)
    defensa_rechazados: list[str] = Field(default_factory=list)


class SentenciaJudicial(Modelo):
    id_caso: str
    hechos_probados: list[HechoProbado]
    hechos_no_probados: list[HechoNoProbado] = Field(default_factory=list)
    fundamentos_de_derecho: list[FundamentoDerecho] = Field(min_length=1)
    valoracion_argumentos: ValoracionArgumentos
    fallo: Fallo
    pena_impuesta: Optional[str] = None
    aplicacion_in_dubio_pro_reo: bool
    nivel_de_confianza: NivelConfianza
    aviso: str = AVISO_SENTENCIA

    @model_validator(mode="after")
    def coherencia(self) -> "SentenciaJudicial":
        if self.fallo == Fallo.NO_CULPABLE and self.pena_impuesta:
            raise ValueError("Una absolución no puede imponer pena.")
        if self.fallo == Fallo.CULPABLE and not self.pena_impuesta:
            raise ValueError("Una condena debe indicar la pena impuesta.")
        if self.aplicacion_in_dubio_pro_reo and self.fallo == Fallo.CULPABLE:
            raise ValueError("Si se aplica in dubio pro reo el fallo debe ser NO_CULPABLE.")
        if self.aviso != AVISO_SENTENCIA:
            raise ValueError("El aviso de la sentencia es un texto fijo y no puede cambiarse.")
        return self
