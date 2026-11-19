"""XML del BOE -> artículos y fragmentos en JSONL (sin embeddings).

Uso:  python -m scripts.procesar_codigo_penal
Salida: data/processed/articulos.jsonl y data/processed/chunks.jsonl
"""

from __future__ import annotations

from collections import Counter

from abogacia.config import ARTICULOS_JSONL, CHUNK_MAX_CHARS, CHUNKS_JSONL, XML_CODIGO_PENAL
from abogacia.rag.boe_parser import cargar_articulos
from abogacia.rag.chunking import trocear
from abogacia.rag.indice import guardar_jsonl


def main() -> None:
    if not XML_CODIGO_PENAL.exists():
        raise SystemExit(f"No existe {XML_CODIGO_PENAL}. Ejecuta antes: python -m scripts.descargar_codigo_penal")
    articulos = cargar_articulos(XML_CODIGO_PENAL)
    chunks = trocear(articulos, CHUNK_MAX_CHARS)
    guardar_jsonl((a.to_dict() for a in articulos), ARTICULOS_JSONL)
    guardar_jsonl(({**c.metadatos(), "id": c.id, "texto": c.texto} for c in chunks), CHUNKS_JSONL)

    resumen = Counter((a.tipo, "derogado" if a.derogado else "vigente") for a in articulos)
    divididos = sum(1 for c in chunks if c.parte == 2)
    print(f"Artículos y disposiciones: {len(articulos)}")
    for (tipo, estado), n in sorted(resumen.items()):
        print(f"  {tipo:12s} {estado:9s} {n}")
    print(f"Fragmentos para indexar: {len(chunks)} ({divididos} artículos divididos en varias partes)")
    print(f"-> {ARTICULOS_JSONL}\n-> {CHUNKS_JSONL}")


if __name__ == "__main__":
    main()
