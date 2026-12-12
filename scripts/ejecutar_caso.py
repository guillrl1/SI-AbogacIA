"""Ejecuta un juicio completo desde la terminal.

Uso:
  python -m scripts.ejecutar_caso BM-01
  python -m scripts.ejecutar_caso ruta/expediente.pdf [--replica] [--pdf sentencia.pdf]
"""

from __future__ import annotations

import argparse
import builtins
import functools
import time
from pathlib import Path

from abogacia import config
from abogacia.benchmark import cargar_casos
from abogacia.ingesta import extraer_texto, preparar_expediente
from abogacia.llm import LLMError
from abogacia.pipeline import Opciones, Pipeline

print = functools.partial(builtins.print, flush=True)  # el progreso debe verse al momento aunque se redirija a un log


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("casos", nargs="+", help="ID(s) del benchmark (BM-01 BM-05...) o ruta a un PDF/TXT")
    p.add_argument("--perfil", choices=sorted(config.PERFILES), default=config.PERFIL)
    p.add_argument("--replica", action="store_true")
    p.add_argument("--pdf", help="Guarda la sentencia en este PDF (solo con un caso)")
    args = p.parse_args()
    if args.pdf and len(args.casos) > 1:
        raise SystemExit("--pdf solo se puede usar con un caso.")
    pipeline = Pipeline(Opciones(perfil=args.perfil, replica=args.replica))
    problemas = pipeline.problemas()
    if problemas:
        raise SystemExit("No se puede ejecutar:\n  - " + "\n  - ".join(problemas))
    for caso in args.casos:
        ejecutar(pipeline, caso, args)


def ejecutar(pipeline: Pipeline, caso_arg: str, args) -> None:

    id_caso = None
    ruta = Path(caso_arg)
    if ruta.exists():
        texto = extraer_texto(ruta.read_bytes(), ruta.name)
    else:
        caso = next((c for c in cargar_casos() if c.id_caso == caso_arg), None)
        if caso is None:
            raise SystemExit(f"'{caso_arg}' no es un archivo ni un caso del benchmark.")
        texto, id_caso = caso.expediente, caso.id_caso

    exp = preparar_expediente(texto)
    for a in exp.avisos:
        print(f"Aviso: {a}")
    if exp.sospechas:
        print(f"⚠ Posible prompt injection en el expediente ({len(exp.sospechas)}): se trata como datos.")

    pipeline.llm.uso.reiniciar()
    inicio = time.perf_counter()
    nombres = {"perito": "Perito", "fiscal": "Fiscal", "defensor": "Defensor", "replica": "Réplica", "validador": "Validador", "juez": "Juez"}
    estado: dict = {}
    for paso in pipeline.stream(texto, id_caso):
        for nodo, upd in paso.items():
            estado.update({k: v for k, v in upd.items() if k != "validaciones"})
            print(f"· {nombres.get(nodo, nodo)} listo")
            for v in upd.get("validaciones", []):
                print(f"    validación {v.rol} (intento {v.intento}): {'OK' if v.valido else [e.referencia for e in v.errores]}")
    s = estado["sentencia"]
    print(f"\n=== {s.id_caso}: {s.fallo} (confianza {s.nivel_de_confianza}; in dubio pro reo: {s.aplicacion_in_dubio_pro_reo}) ===")
    print(f"Pena: {s.pena_impuesta or 'ninguna'}")
    for h in s.hechos_probados:
        print(f"  probado: {h.descripcion} {h.evidencias}")
    for f in s.fundamentos_de_derecho:
        print(f"  fundamento: {f.texto} {f.articulos} {'✓' if f.verificado_rag else ''}")
    print(f"\n{s.aviso}\nTiempo total: {time.perf_counter() - inicio:.0f} s\nUso del modelo: {pipeline.llm.uso.como_dict()}")
    if args.pdf:
        from abogacia.exportar import sentencia_a_pdf

        Path(args.pdf).write_bytes(sentencia_a_pdf(s, estado.get("informe_pericial"), estado.get("escrito_fiscal"), estado.get("escrito_defensa")))
        print(f"PDF guardado en {args.pdf}")


if __name__ == "__main__":
    try:
        main()
    except LLMError as e:
        raise SystemExit(str(e))
