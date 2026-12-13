"""Recalcula las métricas de una ejecución ya guardada con las definiciones actuales, sin volver a llamar a los modelos.

Lee los textos de cada caso (``data/resultados/casos/<ejecución>/BM-XX.json``) y escribe un informe NUEVO con la
etiqueta ``recalculado`` al lado; nunca sobrescribe los resultados originales.

Uso:
  python -m scripts.recalcular_metricas data/resultados/casos/groq10_20261212-171151 --meta data/resultados/benchmark_groq10_20261212-172610.json
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, fields
from pathlib import Path

from abogacia.benchmark import cargar_casos
from abogacia.evaluacion import ResultadoCaso, _folios, informe_markdown, marco_de_referencia, meses_de_prision, proveedor, resumir


def recalcular(carpeta: Path) -> list[ResultadoCaso]:
    casos = {c.id_caso: c for c in cargar_casos()}
    validos = {f.name for f in fields(ResultadoCaso)}
    resultados = []
    for ruta in sorted(carpeta.glob("BM-*.json")):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        r = ResultadoCaso(**{k: v for k, v in d["metricas"].items() if k in validos})
        caso = casos[r.id_caso]
        if d.get("informe"):
            extraidos = _folios([e["fuente"] for e in d["informe"]["evidencias"]])
            ref = caso.evidencias_referencia
            r.perito_recall = round(sum(_folios([e.fuente]) <= extraidos for e in ref) / len(ref), 3)
        meses, marco = meses_de_prision(r.pena), marco_de_referencia(caso.pena_orientativa)
        r.pena_en_referencia = (marco[0] <= meses <= marco[1]) if r.fallo == "CULPABLE" and meses is not None and marco else None
        resultados.append(r)
    return resultados


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("carpeta", type=Path)
    p.add_argument("--meta", type=Path, help="JSON original del benchmark (para copiar fecha, modelos...)")
    args = p.parse_args()
    resultados = recalcular(args.carpeta)
    if not resultados:
        raise SystemExit(f"No hay casos en {args.carpeta}")
    meta = json.loads(args.meta.read_text(encoding="utf-8"))["meta"] if args.meta else {}
    meta.setdefault("proveedor", proveedor(meta.get("backend", "ollama"), "https://api.groq.com" if "groq" in str(args.carpeta) else ""))
    meta["recalculado_desde"] = str(args.carpeta).replace("\\", "/")
    resumen = resumir(resultados)
    resumen["reintentos_formato"] = "sin registrar en esa ejecución"
    datos = {"meta": meta, "resumen": resumen, "casos": [asdict(r) for r in resultados]}
    nota = ("\n\n> Recalculado el 12-12 con las métricas revisadas, a partir de los textos guardados (sin llamar a los modelos). "
            "Esa ejecución no registraba los reintentos de formato ni el motivo de los HTTP 400.")
    salida = args.carpeta.parent.parent / f"{(args.meta.stem if args.meta else args.carpeta.name)}_recalculado.md"
    texto = informe_markdown(datos)
    fin_cabecera = texto.index("\n", texto.index("Ejecución:"))
    salida.write_text(texto[:fin_cabecera] + nota + texto[fin_cabecera:], encoding="utf-8")
    salida.with_suffix(".json").write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Guardado en {salida}")


if __name__ == "__main__":
    main()
