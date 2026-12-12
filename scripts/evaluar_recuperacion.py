"""Evalúa la recuperación del RAG con un conjunto de consultas de prueba (hito H2).

Uso:  python -m scripts.evaluar_recuperacion [-k 5]
Para cada consulta de data/consultas_prueba.json comprueba si alguno de los
artículos esperados aparece entre los k primeros resultados (acierto@k) y en qué
posición (MRR). El informe se guarda también en
data/processed/evaluacion_recuperacion.txt.
"""

from __future__ import annotations

import argparse
import json

from abogacia.config import DATA_DIR, EMBEDDING_BACKEND, EMBEDDING_MODEL, PROCESSED_DIR
from abogacia.rag.consulta import ConsultaLegal


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--modo", choices=["hibrido", "vectorial", "palabras"], default="hibrido",
                        help="'palabras' (BM25) no necesita índice ni modelos")
    args = parser.parse_args()

    casos = json.loads((DATA_DIR / "consultas_prueba.json").read_text(encoding="utf-8"))
    cl = ConsultaLegal()
    aciertos_1 = aciertos_k = 0
    mrr = 0.0
    lineas = [f"Modo: {args.modo}  |  embeddings: {EMBEDDING_BACKEND}:{EMBEDDING_MODEL}  |  k = {args.k}", ""]
    for caso in casos:
        ids = [r.articulo_id for r in cl.buscar(caso["consulta"], args.k, args.modo)]
        pos = next((i for i, a in enumerate(ids, start=1) if a in caso["esperados"]), None)
        aciertos_1 += pos == 1
        aciertos_k += pos is not None
        mrr += 1 / pos if pos else 0
        marca = f"OK  (pos. {pos})" if pos else "FALLO"
        lineas.append(f"{marca:12s} {caso['consulta'][:60]:60s} esperado {caso['esperados'][0]:12s} -> {ids[:3]}")
    n = len(casos)
    lineas += [
        "",
        f"Acierto@1: {aciertos_1}/{n} ({aciertos_1 / n:.0%})",
        f"Acierto@{args.k}: {aciertos_k}/{n} ({aciertos_k / n:.0%})",
        f"MRR: {mrr / n:.3f}",
    ]
    informe = "\n".join(lineas)
    print(informe)
    if cl.aviso:
        informe += f"\n\nAviso: {cl.aviso}"
    salida = PROCESSED_DIR / f"evaluacion_recuperacion_{args.modo}.txt"
    salida.write_text(informe + "\n", encoding="utf-8")
    print(f"\nInforme guardado en {salida}")


if __name__ == "__main__":
    main()
