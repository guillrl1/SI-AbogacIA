"""Evalúa la recuperación del RAG con un conjunto de consultas de prueba (hito H2).

Uso:  python -m scripts.evaluar_recuperacion [-k 5] [--modo hibrido|vectorial|palabras] [--sufijo _prueba]
Para cada consulta de data/consultas_prueba.json comprueba si alguno de los
artículos esperados aparece entre los k primeros resultados (acierto@k) y en qué
posición (MRR). El informe se guarda también en
data/processed/evaluacion_recuperacion_<modo><sufijo>.txt (con ``--sufijo`` no se pisan los informes existentes).
El índice evaluado es el de CHROMA_DIR (variable de entorno / .env), p. ej. para comparar modelos.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from abogacia.config import CHROMA_DIR, DATA_DIR, PROCESSED_DIR
from abogacia.rag.consulta import ConsultaLegal
from abogacia.rag.embeddings import EmbeddingError


def evaluar(cl: ConsultaLegal, casos: list[dict], modo: str, k: int) -> tuple[str, dict]:
    """Devuelve (informe en texto, métricas). Las métricas son fracciones sobre el total de consultas."""
    aciertos_1 = aciertos_k = 0
    mrr = 0.0
    lineas = []
    for caso in casos:
        ids = [r.articulo_id for r in cl.buscar(caso["consulta"], k, modo)]
        pos = next((i for i, a in enumerate(ids, start=1) if a in caso["esperados"]), None)
        aciertos_1 += pos == 1
        aciertos_k += pos is not None
        mrr += 1 / pos if pos else 0
        marca = f"OK  (pos. {pos})" if pos else "FALLO"
        lineas.append(f"{marca:12s} {caso['consulta'][:60]:60s} esperado {caso['esperados'][0]:12s} -> {ids[:3]}")
    n = len(casos) or 1
    lineas += [
        "",
        f"Acierto@1: {aciertos_1}/{len(casos)} ({aciertos_1 / n:.0%})",
        f"Acierto@{k}: {aciertos_k}/{len(casos)} ({aciertos_k / n:.0%})",
        f"MRR: {mrr / n:.3f}",
    ]
    return "\n".join(lineas), {"acierto1": aciertos_1 / n, "aciertok": aciertos_k / n, "mrr": mrr / n, "n": len(casos)}


def modelo_del_indice(ruta=CHROMA_DIR) -> str:
    from abogacia.rag.indice import abrir_coleccion

    col = abrir_coleccion(ruta)
    return (col.metadata or {}).get("embedding_model", "desconocido") if col else "sin índice"


def main(argv: Optional[list[str]] = None, casos_ruta: Optional[Path] = None, salida_dir: Optional[Path] = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--modo", choices=["hibrido", "vectorial", "palabras"], default="hibrido",
                        help="'palabras' (BM25) no necesita índice ni modelos")
    parser.add_argument("--sufijo", default="", help="se añade al nombre del informe para no pisar los existentes")
    args = parser.parse_args(argv)

    casos = json.loads((casos_ruta or DATA_DIR / "consultas_prueba.json").read_text(encoding="utf-8"))
    cl = ConsultaLegal()
    try:
        cuerpo, _ = evaluar(cl, casos, args.modo, args.k)
    except (EmbeddingError, RuntimeError) as e:
        raise SystemExit(f"\nNo se pudo evaluar el modo '{args.modo}': {e}")
    cabecera = f"Modo: {args.modo}  |  embeddings del índice: {modelo_del_indice(CHROMA_DIR)}  |  k = {args.k}\n"
    informe = cabecera + "\n" + cuerpo
    print(informe)
    if cl.aviso:
        informe += f"\n\nAviso: {cl.aviso}"
        print(f"\nAviso: {cl.aviso}")
    salida = (salida_dir or PROCESSED_DIR) / f"evaluacion_recuperacion_{args.modo}{args.sufijo}.txt"
    salida.write_text(informe + "\n", encoding="utf-8")
    print(f"\nInforme guardado en {salida}")


if __name__ == "__main__":
    main()
