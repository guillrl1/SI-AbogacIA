"""Construcción del grafo de estados con LangGraph (Anexo A del Acta).

    START -> perito -> (fiscal || defensor) -> validador -> juez -> END
                              ^                    |
                              +--- corrección -----+   (máx. 2 reintentos por parte)
"""

from __future__ import annotations

from typing import Optional

from langgraph.graph import END, START, StateGraph

from abogacia import demo
from abogacia.config import MAX_REINTENTOS
from abogacia.grafo.estado import EstadoJuicio
from abogacia.grafo.nodos import crear_validador, defensor, fiscal, juez, perito, ruta_tras_validar
from abogacia.grafo.validador import VerificadorArticulos


def construir_grafo(
    existe_articulo: Optional[VerificadorArticulos] = None,
    max_reintentos: int = MAX_REINTENTOS,
):
    """Devuelve el grafo compilado, listo para ``invoke`` o ``stream``.

    ``existe_articulo`` decide si un ID de artículo existe. Por defecto usa la
    lista del caso de demostración; con el índice construido se puede pasar
    ``abogacia.rag.consulta.ConsultaLegal().existe_articulo``.
    """
    if existe_articulo is None:
        existe_articulo = demo.ARTICULOS_CONOCIDOS.__contains__

    g = StateGraph(EstadoJuicio)
    g.add_node("perito", perito)
    g.add_node("fiscal", fiscal)
    g.add_node("defensor", defensor)
    g.add_node("validador", crear_validador(existe_articulo, max_reintentos))
    g.add_node("juez", juez)

    g.add_edge(START, "perito")
    # Fiscal y Defensor en paralelo
    g.add_edge("perito", "fiscal")
    g.add_edge("perito", "defensor")
    # Ambos escritos pasan por el Validador (se ejecuta una vez por paso)
    g.add_edge("fiscal", "validador")
    g.add_edge("defensor", "validador")
    # Bucle de corrección o paso al Juez
    g.add_conditional_edges("validador", ruta_tras_validar, ["fiscal", "defensor", "juez"])
    g.add_edge("juez", END)
    return g.compile()


def diagrama_mermaid() -> str:
    """Diagrama del grafo en Mermaid, generado a partir del propio código."""
    return construir_grafo().get_graph().draw_mermaid()
