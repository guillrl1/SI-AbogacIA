"""Construcción del grafo de estados con LangGraph (Anexo A del Acta).

    START -> perito -> (fiscal || defensor) -> [replica] -> validador -> juez -> END
                              ^                              |
                              +------- corrección ----------+   (máx. 2 reintentos por parte)
"""

from __future__ import annotations

from typing import Optional

from langgraph.graph import END, START, StateGraph

from abogacia import config, demo
from abogacia.config import MAX_REINTENTOS
from abogacia.grafo.estado import Agentes, EstadoJuicio
from abogacia.grafo.nodos import AGENTES_DEMO, crear_validador, ruta_tras_validar
from abogacia.grafo.validador import VerificadorArticulos


def construir_grafo(
    existe_articulo: Optional[VerificadorArticulos] = None,
    max_reintentos: int = MAX_REINTENTOS,
    agentes: Optional[Agentes] = None,
    replica: bool = False,
    usar_validador: bool = True,
    texto_articulo=None,
):
    """Devuelve el grafo compilado, listo para ``invoke`` o ``stream``.

    * ``agentes``: nodos de los agentes (por defecto los de demostración, sin LLM).
    * ``existe_articulo``: decide si un ID de artículo existe. Por defecto usa la lista del
      caso de demostración; con el Código Penal indexado se pasa ``ConsultaLegal().existe_articulo``.
    * ``replica``: añade la ronda de réplica entre los escritos y el Validador (requiere
      ``agentes.replica``).
    * ``usar_validador=False``: modo ablación. El Validador solo registra los errores, sin
      corregir ni descartar nada.
    * ``texto_articulo``: devuelve el texto de un artículo por su ID. Si se pasa y
      ``config.VERIFICAR_CITA_ARTICULO`` está activo, el Validador comprueba además que la cita
      literal del argumento aparece en el artículo que invoca.
    """
    agentes = agentes or AGENTES_DEMO
    if existe_articulo is None:
        existe_articulo = demo.ARTICULOS_CONOCIDOS.__contains__
    if replica and agentes.replica is None:
        raise ValueError("Estos agentes no tienen ronda de réplica.")

    g = StateGraph(EstadoJuicio)
    g.add_node("perito", agentes.perito)
    g.add_node("fiscal", agentes.fiscal)
    g.add_node("defensor", agentes.defensor)
    verificar_cita = texto_articulo if config.VERIFICAR_CITA_ARTICULO else None
    g.add_node(
        "validador",
        crear_validador(existe_articulo, max_reintentos, depurar=usar_validador, texto_articulo=verificar_cita),
    )
    g.add_node("juez", agentes.juez)

    g.add_edge(START, "perito")
    # Fiscal y Defensor en paralelo
    g.add_edge("perito", "fiscal")
    g.add_edge("perito", "defensor")
    if replica:
        # La réplica se ejecuta una vez, cuando ambos escritos están listos
        g.add_node("replica", agentes.replica)
        g.add_edge("fiscal", "replica")
        g.add_edge("defensor", "replica")
        g.add_edge("replica", "validador")
    else:
        # Ambos escritos pasan por el Validador (se ejecuta una vez por paso)
        g.add_edge("fiscal", "validador")
        g.add_edge("defensor", "validador")
    # Bucle de corrección o paso al Juez
    g.add_conditional_edges("validador", ruta_tras_validar, ["fiscal", "defensor", "juez"])
    g.add_edge("juez", END)
    return g.compile()


def diagrama_mermaid(replica: bool = False) -> str:
    """Diagrama del grafo en Mermaid, generado a partir del propio código."""
    agentes = AGENTES_DEMO
    if replica:
        agentes = Agentes(agentes.perito, agentes.fiscal, agentes.defensor, agentes.juez, replica=lambda estado: {})
    return construir_grafo(agentes=agentes, replica=replica).get_graph().draw_mermaid()
