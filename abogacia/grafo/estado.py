"""Estado compartido del grafo (Anexo A del Acta).

Cada nodo recibe el estado completo y devuelve solo las claves que modifica.
Fiscal y Defensor se ejecutan en paralelo y escriben en claves distintas, por lo
que no hay conflictos al combinar sus actualizaciones.
"""

from __future__ import annotations

import operator
from typing import Annotated, Optional, TypedDict

from abogacia.schemas import Escrito, ErrorValidacion, InformePericial, ResultadoValidacion, SentenciaJudicial


def _combinar_dict(a: dict, b: dict) -> dict:
    return {**(a or {}), **(b or {})}


class EstadoJuicio(TypedDict, total=False):
    # Entrada
    expediente: str

    # Perito
    informe_pericial: Optional[InformePericial]

    # Partes
    escrito_fiscal: Optional[Escrito]
    escrito_defensa: Optional[Escrito]

    # Partes cuyo escrito es nuevo o corregido y aún no se ha validado
    pendiente_validacion: Annotated[dict[str, bool], _combinar_dict]
    # Validador: errores pendientes de corregir por rol ({"FISCAL": [...], "DEFENSA": [...]})
    errores_pendientes: Annotated[dict[str, list[ErrorValidacion]], _combinar_dict]
    # Número de veces que se ha devuelto el escrito a cada parte
    reintentos: Annotated[dict[str, int], _combinar_dict]
    # Historial de validaciones (se acumula)
    validaciones: Annotated[list[ResultadoValidacion], operator.add]

    # Juez
    sentencia: Optional[SentenciaJudicial]
