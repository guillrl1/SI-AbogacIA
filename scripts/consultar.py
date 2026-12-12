"""Consulta rápida del índice desde la terminal.

Uso:  python -m scripts.consultar "entrar en la vivienda de otro sin su permiso" [-k 5]
      python -m scripts.consultar --articulo "art. 234"
"""

from __future__ import annotations

import argparse

from abogacia.rag.consulta import ConsultaLegal


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("consulta", nargs="?", help="Texto a buscar")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--modo", choices=["hibrido", "vectorial", "palabras"], default="hibrido")
    parser.add_argument("--articulo", help="Mostrar un artículo por su número (ej. 'art. 234 bis')")
    args = parser.parse_args()

    cl = ConsultaLegal()
    if args.articulo:
        art = cl.articulo(args.articulo)
        if not art:
            raise SystemExit("No existe ese artículo.")
        estado = " (DEROGADO/SUPRIMIDO)" if art.derogado else ""
        print(f"{art.id}{estado}\n{art.ruta}\n\n{art.texto}")
        return
    if not args.consulta:
        parser.error("Indica una consulta o --articulo")
    resultados = cl.buscar(args.consulta, args.k, args.modo)
    if cl.aviso:
        print(f"Aviso: {cl.aviso}\n")
    for i, r in enumerate(resultados, start=1):
        print(f"{i}. {r.articulo_id}  (puntuación {r.puntuacion:.4f}, similitud {r.similitud:.3f})\n   {r.ubicacion}\n   {r.texto[:220]}...\n")


if __name__ == "__main__":
    main()
