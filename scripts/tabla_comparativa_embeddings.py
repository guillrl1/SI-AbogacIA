"""Tabla comparativa de modelos de embeddings a partir de los informes que deja ``comparar_embeddings.bat``.

Uso:  python -m scripts.tabla_comparativa_embeddings etiqueta=carpeta_chroma [etiqueta=carpeta_chroma ...] [--sufijo _cmp]

Para cada etiqueta lee data/processed/evaluacion_recuperacion_<modo>_<etiqueta>.txt (o ``<modo><sufijo>`` si se da
``--sufijo``), el tiempo de indexado de data/log_indexar_<etiqueta>.txt y los metadatos del índice (solo lectura).
Guarda la tabla en data/comparacion_embeddings_<fecha>.txt. No ejecuta ningún modelo.
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from abogacia import config
from abogacia.rag.indice import abrir_coleccion

MODOS = ("vectorial", "hibrido", "palabras")


def leer_metricas(ruta: Path) -> Optional[tuple[float, float, float]]:
    """(acierto@1, acierto@5, MRR) de un informe, o None si no existe o está incompleto."""
    if not ruta.exists():
        return None
    texto = ruta.read_text(encoding="utf-8")
    a1 = re.search(r"Acierto@1: \d+/\d+ \((\d+)%\)", texto)
    ak = re.search(r"Acierto@\d+: \d+/\d+ \((\d+)%\)", texto.split("Acierto@1")[-1])
    mrr = re.search(r"MRR: ([\d.]+)", texto)
    if not (a1 and ak and mrr):
        return None
    return int(a1.group(1)) / 100, int(ak.group(1)) / 100, float(mrr.group(1))


def tiempo_indexado(ruta: Path) -> str:
    if not ruta.exists():
        return "sin medir"
    m = re.search(r"Indexado en (\d+) s", ruta.read_text(encoding="utf-8", errors="replace"))
    return f"{m.group(1)} s" if m else "falló"


def tabla(etiquetas: dict[str, Path], procesado: Path, datos: Path, sufijo: Optional[str] = None) -> list[str]:
    filas = [["modelo (etiqueta)", "dim", "indexado", "vect A@1", "vect A@5", "vect MRR", "híbr A@1", "híbr A@5", "híbr MRR", "bm25 MRR"]]
    for etiqueta, carpeta in etiquetas.items():
        col = abrir_coleccion(carpeta) if Path(carpeta).exists() else None
        dim = str((col.metadata or {}).get("embedding_dim", "?")) if col else "sin índice"
        fila = [etiqueta, dim, tiempo_indexado(datos / f"log_indexar_{etiqueta}.txt")]
        for modo in MODOS:
            m = leer_metricas(procesado / f"evaluacion_recuperacion_{modo}{sufijo if sufijo is not None else '_' + etiqueta}.txt")
            if modo == "palabras":
                fila.append(f"{m[2]:.3f}" if m else "sin medir")
            else:
                fila += [f"{m[0]:.0%}", f"{m[1]:.0%}", f"{m[2]:.3f}"] if m else ["sin medir"] * 3
        filas.append(fila)
    anchos = [max(len(f[i]) for f in filas) for i in range(len(filas[0]))]
    return ["  ".join(c.ljust(a) for c, a in zip(f, anchos)) for f in filas]


def main(argv: Optional[list[str]] = None, procesado: Optional[Path] = None, datos: Optional[Path] = None) -> Path:
    parser = argparse.ArgumentParser()
    parser.add_argument("modelos", nargs="+", help="etiqueta=carpeta_chroma")
    parser.add_argument("--sufijo", default=None, help="sufijo común de los informes (por defecto _<etiqueta>)")
    args = parser.parse_args(argv)
    etiquetas = {}
    for item in args.modelos:
        etiqueta, _, carpeta = item.partition("=")
        etiquetas[etiqueta] = Path(carpeta or config.CHROMA_DIR)
    datos = datos or config.DATA_DIR
    lineas = ["Comparación de modelos de embeddings (23 consultas de data/consultas_prueba.json, k = 5)", ""]
    lineas += tabla(etiquetas, procesado or config.PROCESSED_DIR, datos, args.sufijo)
    lineas += ["", "A@1 / A@5 = acierto en la 1.ª posición / entre las 5 primeras; MRR = media de 1/posición (más alto es mejor).",
               "'sin medir' = ese modelo no llegó a indexarse o evaluarse (mira data/log_indexar_<etiqueta>.txt)."]
    salida = datos / f"comparacion_embeddings_{datetime.now():%Y%m%d_%H%M}.txt"
    salida.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print("\n".join(lineas))
    print(f"\nTabla guardada en {salida}")
    return salida


if __name__ == "__main__":
    main()
