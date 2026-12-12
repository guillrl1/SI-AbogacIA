"""Prueba rápida de un proveedor compatible con OpenAI (Groq, Google AI Studio...) sin lanzar un juicio.

Lista los modelos disponibles y manda a cada modelo indicado una petición pequeña con salida estructurada
(el mismo tipo de petición que hacen los agentes). No envía ningún expediente: solo un texto de prueba.
La clave se lee del .env (LLM_API_KEY o la variable que indique LLM_API_KEY_VAR) y nunca se muestra.

Uso:
  python -m scripts.probar_proveedor gemini-3.8-flash gemini-3.1-flash-lite
  python -m scripts.probar_proveedor --solo-listar
"""

from __future__ import annotations

import argparse
import builtins
import functools
import logging
import time

from abogacia import config
from abogacia.agentes.esquemas import ConsultasLLM
from abogacia.llm import LLM, LLMError, OpenAICompatBackend

print = functools.partial(builtins.print, flush=True)

SISTEMA = "Eres un asistente jurídico. Responde solo con el JSON pedido."
USUARIO = "Formula entre 1 y 3 consultas breves al Código Penal español para un hurto de un portátil de 689 euros."


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("modelos", nargs="*", help="Modelos a probar (por defecto, los de MODELO_PERITO/PARTES/JUEZ)")
    p.add_argument("--solo-listar", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.WARNING, format="  %(message)s")

    if config.LLM_BACKEND != "openai":
        raise SystemExit("Pon LLM_BACKEND=openai (lo hacen los .bat de Groq y Google).")
    if config.LLM_API_KEY in ("", "local"):
        raise SystemExit(f"Falta la clave: no hay valor en la variable {config.LLM_API_KEY_VAR} del .env.")
    print(f"Servidor: {config.LLM_URL}  |  clave: {config.LLM_API_KEY_VAR} ({len(config.LLM_API_KEY)} caracteres)")
    backend = OpenAICompatBackend()
    try:
        disponibles = backend.modelos()
        print(f"Modelos disponibles ({len(disponibles)}):")
        for m in disponibles:
            print(f"  - {m}")
    except LLMError as e:
        disponibles = []
        print(f"No se pudo listar los modelos: {e}")
    if args.solo_listar:
        return

    modelos = args.modelos or sorted({config.modelo_de(r) for r in ("perito", "partes", "juez")})
    fallos = 0
    for modelo in modelos:
        if disponibles and modelo not in disponibles:
            print(f"\n{modelo}: AVISO, no aparece en la lista; se prueba igualmente.")
        llm = LLM(backend, {"perito": modelo, "partes": modelo, "juez": modelo}, cache=False)
        inicio = time.perf_counter()
        try:
            r = llm.estructurado("partes", SISTEMA, USUARIO, ConsultasLLM)
            nivel = OpenAICompatBackend._MODOS[backend._modos.get(modelo, 0)]
            print(f"\n{modelo}: OK en {time.perf_counter() - inicio:.1f} s, {llm.uso.llamadas} llamada(s), "
                  f"salida estructurada '{nivel}', tokens {llm.uso.tokens_prompt}/{llm.uso.tokens_salida}")
            print(f"  consultas: {r.consultas}")
        except LLMError as e:
            fallos += 1
            print(f"\n{modelo}: FALLO tras {time.perf_counter() - inicio:.1f} s: {e}")
    if backend.incidencias:
        print("\nIncidencias del servidor (400, límites):")
        for i in backend.incidencias:
            print(f"  - {i}")
    raise SystemExit(1 if fallos else 0)


if __name__ == "__main__":
    main()
