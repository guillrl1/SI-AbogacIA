"""Descarga con Ollama los modelos del perfil elegido y el de embeddings.

Uso:  python -m scripts.instalar_modelos [--perfil ligero|estandar|potente] [--sin-embeddings]
Requiere Ollama en marcha (https://ollama.com/download). Los tamaños son de varios GB: la primera vez tarda.
"""

from __future__ import annotations

import argparse
import json

import requests

from abogacia import config


class ErrorDescarga(Exception):
    pass


def descargar(modelo: str) -> None:
    print(f"\n▼ ollama pull {modelo}")
    try:
        with requests.post(f"{config.OLLAMA_URL}/api/pull", json={"model": modelo, "stream": True}, stream=True, timeout=None) as r:
            if r.status_code != 200:
                raise ErrorDescarga(f"Ollama devolvió HTTP {r.status_code}: {r.text[:200]}")
            ultimo = ""
            for linea in r.iter_lines():
                if not linea:
                    continue
                d = json.loads(linea)
                if "error" in d:
                    raise ErrorDescarga(d["error"])
                estado = d.get("status", "")
                if d.get("total"):
                    estado += f" {100 * d.get('completed', 0) / d['total']:.0f}%"
                if estado != ultimo:
                    print(f"  {estado}", flush=True)
                    ultimo = estado
    except requests.ConnectionError:
        raise SystemExit(f"No se puede conectar con Ollama en {config.OLLAMA_URL}. Ábrelo o ejecuta `ollama serve`.")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--perfil", choices=sorted(config.PERFILES), default=config.PERFIL)
    p.add_argument("--sin-embeddings", action="store_true")
    args = p.parse_args()
    modelos = {config.modelo_de(r, args.perfil) for r in ("perito", "partes", "juez")}
    if not args.sin_embeddings and config.EMBEDDING_BACKEND == "ollama":
        modelos.add(config.EMBEDDING_MODEL)
    print(f"Perfil '{args.perfil}': {', '.join(sorted(modelos))}")
    fallidos: dict[str, str] = {}
    for m in sorted(modelos):
        try:
            descargar(m)
        except ErrorDescarga as e:  # un modelo que falla no impide descargar los demás
            fallidos[m] = str(e)
            print(f"  ✗ {m}: {e}")
    if fallidos:
        raise SystemExit(
            "\nNo se pudieron descargar: " + ", ".join(f"{m} ({e})" for m, e in fallidos.items())
            + "\nComprueba el nombre con https://ollama.com/library o cambia MODELO_* / EMBEDDING_MODEL en .env."
        )
    print("\nListo. Siguiente paso: python -m scripts.indexar   (índice vectorial del Código Penal)")


if __name__ == "__main__":
    main()
