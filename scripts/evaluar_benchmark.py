"""Ejecuta el pipeline completo sobre los casos del benchmark y calcula las métricas del Acta.

Uso:
  python -m scripts.evaluar_benchmark                       # los 10 casos con el perfil de .env
  python -m scripts.evaluar_benchmark --casos BM-01 BM-09   # solo algunos
  python -m scripts.evaluar_benchmark --modelo-juez gemma3:12b --etiqueta juez-gemma   # comparar jueces
  python -m scripts.evaluar_benchmark --sin-rag --etiqueta ablacion-sin-rag
  python -m scripts.evaluar_benchmark --sin-validador --etiqueta ablacion-sin-validador

Los resultados se guardan en data/resultados/ (JSON + informe Markdown) y se ven en el panel
de métricas de la interfaz. Con modelos locales cada caso tarda minutos, no segundos.
"""

from __future__ import annotations

import argparse
from datetime import datetime

from abogacia import config
from abogacia.benchmark import cargar_casos
from abogacia.evaluacion import evaluar_caso, guardar, informe_markdown, resumir
from abogacia.llm import LLMError
from abogacia.pipeline import Opciones, Pipeline


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--casos", nargs="*", help="IDs a ejecutar (por defecto, todos)")
    p.add_argument("--perfil", choices=sorted(config.PERFILES), default=config.PERFIL)
    p.add_argument("--modelo-perito")
    p.add_argument("--modelo-partes")
    p.add_argument("--modelo-juez")
    p.add_argument("--replica", action="store_true", help="Activa la ronda de réplica")
    p.add_argument("--sin-rag", action="store_true", help="Ablación: los agentes no consultan el Código Penal")
    p.add_argument("--sin-validador", action="store_true", help="Ablación: el Validador solo registra, no corrige")
    p.add_argument("--cache", action="store_true", help="Usa la caché de respuestas (falsea la latencia)")
    p.add_argument("--etiqueta", default="", help="Nombre de la ejecución en los resultados")
    args = p.parse_args()

    casos = cargar_casos()
    if args.casos:
        casos = [c for c in casos if c.id_caso in set(args.casos)]
    if not casos:
        raise SystemExit("No hay casos que ejecutar (revisa benchmark/casos/).")

    modelos = {"perito": args.modelo_perito, "partes": args.modelo_partes, "juez": args.modelo_juez}
    opciones = Opciones(
        perfil=args.perfil, modelos=modelos, replica=args.replica, usar_rag=not args.sin_rag,
        usar_validador=not args.sin_validador, cache=args.cache,
    )
    pipeline = Pipeline(opciones)
    problemas = pipeline.problemas()
    if problemas:
        raise SystemExit("No se puede ejecutar:\n  - " + "\n  - ".join(problemas) + "\nComprueba el entorno: python -m scripts.comprobar_entorno")
    if pipeline.consulta.aviso:
        print(f"Aviso: {pipeline.consulta.aviso}")

    print(f"Modelos: {opciones.modelos_efectivos()}  |  réplica={args.replica} rag={not args.sin_rag} validador={not args.sin_validador}")
    resultados = []
    for i, caso in enumerate(casos, start=1):
        print(f"[{i}/{len(casos)}] {caso.id_caso} {caso.titulo} ...", flush=True)
        r = evaluar_caso(pipeline, caso)
        resultados.append(r)
        estado = "ERROR: " + r.error if r.error else f"fallo={r.fallo} (esperado {r.esperado}) en {r.segundos:.0f} s"
        print(f"      {estado}", flush=True)

    meta = {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "backend": config.LLM_BACKEND, "perfil": args.perfil,
        "modelos": opciones.modelos_efectivos(), "replica": args.replica, "usar_rag": not args.sin_rag,
        "usar_validador": not args.sin_validador, "cache": args.cache, "num_ctx": config.NUM_CTX,
        "etiqueta": args.etiqueta, "casos": [c.id_caso for c in casos],
    }
    ruta = guardar(resultados, meta, etiqueta=args.etiqueta)
    informe = informe_markdown({"meta": meta, "resumen": resumir(resultados), "casos": [r.__dict__ for r in resultados]})
    ruta.with_suffix(".md").write_text(informe, encoding="utf-8")
    (ruta.parent / "ultimo.md").write_text(informe, encoding="utf-8")
    print("\n" + informe)
    print(f"Guardado en {ruta}")


if __name__ == "__main__":
    try:
        main()
    except LLMError as e:
        raise SystemExit(str(e))
