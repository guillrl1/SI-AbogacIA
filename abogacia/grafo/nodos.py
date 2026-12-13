"""Nodos del grafo.

* Agentes **de demostración** (``AGENTES_DEMO``): devuelven el caso sintético de
  ``abogacia.demo``. Sirven para probar la interfaz y el grafo sin ningún modelo.
* Agentes **con LLM local**: ``abogacia.agentes.crear_agentes_llm``.
* El Validador Fáctico es determinista (sin IA) y es el mismo en ambos modos.
"""

from __future__ import annotations

from abogacia import demo
from abogacia.config import MAX_REINTENTOS
from abogacia.grafo.estado import Agentes, EstadoJuicio
from abogacia.grafo.validador import VerificadorArticulos, depurar_escrito, validar_escrito
from abogacia.schemas import ResultadoValidacion

ROL_A_CLAVE = {"FISCAL": "escrito_fiscal", "DEFENSA": "escrito_defensa"}
ROL_A_NODO = {"FISCAL": "fiscal", "DEFENSA": "defensor"}


# ---------------------------------------------------------------------------
# Agentes de demostración (sin LLM)
# ---------------------------------------------------------------------------


def perito(estado: EstadoJuicio) -> dict:
    """Lee el expediente y genera hechos y matriz de evidencias (TODO 4.2: LLM ligero)."""
    return {"informe_pericial": demo.INFORME_PERICIAL}


def fiscal(estado: EstadoJuicio) -> dict:
    """Redacta (o corrige) el escrito de acusación (TODO 4.2: LLM + herramienta RAG)."""
    errores = estado.get("errores_pendientes", {}).get("FISCAL")
    escrito = demo.ESCRITO_FISCAL if errores else demo.ESCRITO_FISCAL_CON_ERROR
    return {
        "escrito_fiscal": escrito,
        "pendiente_validacion": {"FISCAL": True},
        "errores_pendientes": {"FISCAL": []},
    }


def defensor(estado: EstadoJuicio) -> dict:
    """Redacta (o corrige) el escrito de defensa (TODO 4.2: LLM + herramienta RAG)."""
    return {
        "escrito_defensa": demo.ESCRITO_DEFENSA,
        "pendiente_validacion": {"DEFENSA": True},
        "errores_pendientes": {"DEFENSA": []},
    }


def juez(estado: EstadoJuicio) -> dict:
    """Delibera solo con material verificado (TODO 5.2: LLM de otro proveedor)."""
    return {"sentencia": demo.SENTENCIA}


AGENTES_DEMO = Agentes(perito=perito, fiscal=fiscal, defensor=defensor, juez=juez)


# ---------------------------------------------------------------------------
# Validador Fáctico (determinista)
# ---------------------------------------------------------------------------


def crear_validador(
    existe_articulo: VerificadorArticulos,
    max_reintentos: int = MAX_REINTENTOS,
    depurar: bool = True,
    texto_articulo=None,
):
    """``depurar=False`` registra los errores pero no devuelve ni descarta nada (modo ablación)."""

    def validador(estado: EstadoJuicio) -> dict:
        informe = estado["informe_pericial"]
        pendientes = estado.get("pendiente_validacion", {})
        reintentos = dict(estado.get("reintentos", {}))
        actualizacion: dict = {
            "pendiente_validacion": {},
            "errores_pendientes": {},
            "validaciones": [],
            "reintentos": {},
        }

        for rol, clave in ROL_A_CLAVE.items():
            if not pendientes.get(rol):
                continue
            escrito = estado[clave]
            errores = validar_escrito(escrito, informe, existe_articulo, texto_articulo)
            hechos = reintentos.get(rol, 0)
            resultado = ResultadoValidacion(rol=rol, intento=hechos + 1, errores=errores, escrito=escrito)
            actualizacion["pendiente_validacion"][rol] = False

            if errores and not depurar:
                pass  # ablación: los errores solo quedan registrados
            elif errores and hechos < max_reintentos:
                # Se devuelve el escrito a la parte con la lista de fallos.
                actualizacion["errores_pendientes"][rol] = errores
                actualizacion["reintentos"][rol] = hechos + 1
            elif errores:
                # Reintentos agotados: se descartan los argumentos no verificables.
                depurado, descartados = depurar_escrito(escrito, errores)
                actualizacion[clave] = depurado
                resultado = resultado.model_copy(update={"argumentos_descartados": descartados})

            actualizacion["validaciones"].append(resultado)
        return actualizacion

    return validador


def ruta_tras_validar(estado: EstadoJuicio) -> list[str] | str:
    """Arista condicional: vuelve a las partes con errores o pasa al Juez."""
    pendientes = estado.get("errores_pendientes", {})
    destinos = [ROL_A_NODO[rol] for rol, errores in pendientes.items() if errores]
    return destinos or "juez"
