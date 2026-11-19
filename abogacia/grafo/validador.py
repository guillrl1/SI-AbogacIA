"""Validador Fáctico: comprobación determinista (sin LLM) de las citas.

Comprueba que cada evidencia citada existe en la matriz del Perito y que cada
artículo citado existe en el Código Penal indexado. Versión inicial para que el
grafo funcione de extremo a extremo; se completa en la tarea 5.1.
"""

from __future__ import annotations

from typing import Callable

from abogacia.schemas import Argumento, ErrorValidacion, Escrito, InformePericial

VerificadorArticulos = Callable[[str], bool]


def validar_escrito(
    escrito: Escrito,
    informe: InformePericial,
    existe_articulo: VerificadorArticulos,
) -> list[ErrorValidacion]:
    ids_validos = informe.ids_evidencias
    errores: list[ErrorValidacion] = []
    for i, argumento in enumerate(escrito.argumentos):
        for ev in argumento.evidencias:
            if ev not in ids_validos:
                errores.append(ErrorValidacion(tipo="EVIDENCIA_INEXISTENTE", referencia=ev, argumento=i))
        for art in argumento.articulos:
            if not existe_articulo(art):
                errores.append(ErrorValidacion(tipo="ARTICULO_INEXISTENTE", referencia=art, argumento=i))
    return errores


def depurar_escrito(escrito: Escrito, errores: list[ErrorValidacion]) -> tuple[Escrito, int]:
    """Elimina los argumentos no verificables (tras agotar los reintentos).

    Devuelve el escrito depurado y el número de argumentos descartados. Si no
    queda ningún argumento, se conserva un argumento vacío de cita para que el
    Juez sepa que la parte no aportó argumentos verificables.
    """
    malos = {e.argumento for e in errores}
    buenos = [a for i, a in enumerate(escrito.argumentos) if i not in malos]
    if not buenos:
        buenos = [Argumento(texto="La parte no presentó argumentos verificables.")]
    return escrito.model_copy(update={"argumentos": buenos}), len(malos)
