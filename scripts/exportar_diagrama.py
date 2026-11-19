"""Genera el diagrama Mermaid del grafo a partir del código (siempre alineado con él).

Uso:  python -m scripts.exportar_diagrama
Salida: docs/grafo_langgraph.mmd (se puede pegar en https://mermaid.live o verse en GitHub)
"""

from __future__ import annotations

from abogacia.config import RAIZ
from abogacia.grafo import diagrama_mermaid


def main() -> None:
    salida = RAIZ / "docs" / "grafo_langgraph.mmd"
    salida.write_text(diagrama_mermaid(), encoding="utf-8")
    print(f"Diagrama guardado en {salida}")


if __name__ == "__main__":
    main()
