"""Validador Fáctico: comprobación determinista (sin LLM) de las citas.

Comprueba que cada evidencia citada existe en la matriz del Perito, que cada
artículo citado existe (y está vigente) en el Código Penal indexado y que cada
argumento cita al menos una evidencia o un artículo (trazabilidad).
"""

from __future__ import annotations

from typing import Callable, Optional

from abogacia.schemas import ARGUMENTO_VACIO, Argumento, ErrorValidacion, Escrito, InformePericial
from abogacia.verificacion import cita_en_articulo

VerificadorArticulos = Callable[[str], bool]
TextoArticulo = Callable[[str], Optional[str]]


def validar_escrito(
    escrito: Escrito,
    informe: InformePericial,
    existe_articulo: VerificadorArticulos,
    texto_articulo: Optional[TextoArticulo] = None,
) -> list[ErrorValidacion]:
    ids_validos = informe.ids_evidencias
    errores: list[ErrorValidacion] = []
    for i, argumento in enumerate(escrito.argumentos):
        if not argumento.evidencias and not argumento.articulos:
            errores.append(ErrorValidacion(tipo="ARGUMENTO_SIN_CITAS", referencia="sin citas", argumento=i))
        for ev in argumento.evidencias:
            if ev not in ids_validos:
                errores.append(ErrorValidacion(tipo="EVIDENCIA_INEXISTENTE", referencia=ev, argumento=i))
        malos = [art for art in argumento.articulos if not existe_articulo(art)]
        for art in malos:
            errores.append(ErrorValidacion(tipo="ARTICULO_INEXISTENTE", referencia=art, argumento=i))
        # Con el artículo ya comprobado, la cita literal dice si la parte lo ha leído (VERIFICAR_CITA_ARTICULO).
        if texto_articulo is not None and argumento.articulos and not malos:
            textos = [t for art in argumento.articulos if (t := texto_articulo(art))]
            if not cita_en_articulo(argumento.cita_articulo or "", textos):
                errores.append(
                    ErrorValidacion(
                        tipo="CITA_ARTICULO_NO_VERIFICADA", referencia=argumento.articulos[0], argumento=i
                    )
                )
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
        buenos = [Argumento(texto=ARGUMENTO_VACIO)]
    return escrito.model_copy(update={"argumentos": buenos}), len(malos)
