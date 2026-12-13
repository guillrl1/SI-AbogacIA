"""Ejecuta el pipeline completo sobre los casos del benchmark y calcula las métricas del Acta.

Uso:
  python -m scripts.evaluar_benchmark                       # los 10 casos con el perfil de .env
  python -m scripts.evaluar_benchmark --casos BM-01 BM-09   # solo algunos
  python -m scripts.evaluar_benchmark --modelo-juez gemma3:12b --etiqueta juez-gemma   # comparar jueces
  python -m scripts.evaluar_benchmark --sin-rag --etiqueta ablacion-sin-rag
  python -m scripts.evaluar_benchmark --sin-validador --etiqueta ablacion-sin-validador
  python -m scripts.evaluar_benchmark --cita-articulo --etiqueta con-cita-articulo   # con el arnés de la cita

Los resultados se guardan en data/resultados/ (JSON + informe Markdown) y se ven en el panel
de métricas de la interfaz. Además, cada caso se guarda al terminar en data/resultados/casos/. Con modelos locales cada caso tarda minutos, no segundos.
"""

from __future__ import annotations

import argparse
import builtins
import logging
from datetime import datetime
from pathlib import Path

from abogacia import config
from abogacia.benchmark import cargar_casos
from abogacia.evaluacion import evaluar_caso, guardar, guardar_caso, informe_markdown, proveedor, resumir
from abogacia.llm import LLMError
from abogacia.pipeline import Opciones, Pipeline

_LOG: Path | None = None  # copia de la salida de consola (avisos 429/400 incluidos) junto a los casos


def print(*args, **kwargs) -> None:  # noqa: A001 - se escribe también en el log de la ejecución
    builtins.print(*args, **kwargs, flush=True)
    if _LOG is not None:
        with _LOG.open("a", encoding="utf-8") as f:
            builtins.print(*args, **{k: v for k, v in kwargs.items() if k != "flush"}, file=f)


def _registrar_log(carpeta: Path) -> None:
    """Los avisos del cliente (429, 400 con su motivo) van a la consola y a ``carpeta/consola.log``."""
    global _LOG
    carpeta.mkdir(parents=True, exist_ok=True)
    _LOG = carpeta / "consola.log"
    raiz = logging.getLogger()
    raiz.setLevel(logging.WARNING)
    formato = logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S")
    for h in (logging.StreamHandler(), logging.FileHandler(_LOG, encoding="utf-8")):
        h.setFormatter(formato)
        raiz.addHandler(h)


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
    g = p.add_mutually_exclusive_group()
    g.add_argument("--cita-articulo", action="store_true",
                   help="Exige a las partes una cita literal del artículo que invocan")
    g.add_argument("--sin-cita-articulo", action="store_true",
                   help="No la exige (por defecto; con VERIFICAR_CITA_ARTICULO=1 en el .env, la desactiva)")
    p.add_argument("--cache", action="store_true", help="Usa la caché de respuestas (falsea la latencia)")
    p.add_argument("--etiqueta", default="", help="Nombre de la ejecución en los resultados")
    args = p.parse_args()

    # El grafo lee el flag al construirse, así que se fija antes de crear el Pipeline.
    if args.cita_articulo:
        config.VERIFICAR_CITA_ARTICULO = True
    elif args.sin_cita_articulo:
        config.VERIFICAR_CITA_ARTICULO = False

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
    for aviso in pipeline.llm.avisos_de_diseno():
        print(f"Aviso: {aviso}")
    reservas = {r: v for r, v in pipeline.llm.reservas.items() if v}
    if reservas:
        print(f"Modelos de reserva: {reservas}")

    print(
        f"Modelos: {opciones.modelos_efectivos()}  |  réplica={args.replica} rag={not args.sin_rag} "
        f"validador={not args.sin_validador} cita_articulo={config.VERIFICAR_CITA_ARTICULO}"
    )
    etiqueta = args.etiqueta or "run"
    carpeta = config.RESULTADOS_DIR / "casos" / f"{etiqueta}_{datetime.now():%Y%m%d-%H%M%S}"
    _registrar_log(carpeta)
    print(f"Cada caso se guarda al terminar en {carpeta} (salida de consola en consola.log)")
    resultados = []
    for i, caso in enumerate(casos, start=1):
        print(f"[{i}/{len(casos)}] {caso.id_caso} {caso.titulo} ...")
        detalle: dict = {}
        r = evaluar_caso(pipeline, caso, detalle)
        resultados.append(r)
        guardar_caso(carpeta, resultados, detalle)
        estado = "ERROR: " + r.error if r.error else f"fallo={r.fallo} (esperado {r.esperado}) en {r.segundos:.0f} s"
        print(f"      {estado}")

    meta = {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "backend": config.LLM_BACKEND, "perfil": args.perfil,
        "modelos": opciones.modelos_efectivos(), "replica": args.replica, "usar_rag": not args.sin_rag,
        "usar_validador": not args.sin_validador, "cache": args.cache, "num_ctx": config.NUM_CTX,
        "verificar_cita_articulo": config.VERIFICAR_CITA_ARTICULO,
        "etiqueta": args.etiqueta, "casos": [c.id_caso for c in casos],
        "proveedor": proveedor(config.LLM_BACKEND, config.LLM_URL),
        "reasoning_effort": config.LLM_REASONING_EFFORT or None,
        "incidencias_servidor": list(getattr(pipeline.llm.backend, "incidencias", [])),
        "reservas": {r: v for r, v in pipeline.llm.reservas.items() if v},
        "cambios_de_modelo": list(pipeline.llm.cambios),
    }
    ruta = guardar(resultados, meta, config.RESULTADOS_DIR, etiqueta=args.etiqueta)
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
