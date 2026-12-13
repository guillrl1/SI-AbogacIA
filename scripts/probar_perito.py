"""Prueba solo al Perito sobre los casos del benchmark y comprueba sus citas y cifras contra el expediente.

Es mucho más barato que el benchmark completo: una llamada por caso (y hasta 2 más si la verificación falla), sin
Fiscal, Defensa, Juez ni búsqueda en el Código Penal, así que no necesita Ollama.

Uso:
  python -m scripts.probar_perito                       # BM-01, BM-04 y BM-09
  python -m scripts.probar_perito --todos
  python -m scripts.probar_perito --casos BM-02 BM-07
  python -m scripts.probar_perito --sin-verificar       # sin llamadas de corrección: ve qué inventa el Perito a la primera
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime

from abogacia import config
from abogacia.agentes import crear_agentes_llm
from abogacia.benchmark import cargar_casos
from abogacia.ingesta import preparar_expediente
from abogacia.llm import LLM, LLMError, crear_backend
from abogacia.pipeline import Opciones

PREDETERMINADOS = ["BM-01", "BM-04", "BM-09"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--casos", nargs="*")
    p.add_argument("--todos", action="store_true")
    p.add_argument("--sin-verificar", action="store_true", help="PERITO_REINTENTOS_VERIFICACION=0")
    args = p.parse_args()
    if args.sin_verificar:
        config.PERITO_REINTENTOS_VERIFICACION = 0

    casos = cargar_casos()
    if not args.todos:
        elegidos = set(args.casos or PREDETERMINADOS)
        casos = [c for c in casos if c.id_caso in elegidos]
    if not casos:
        raise SystemExit("No hay casos que ejecutar (revisa benchmark/casos/).")

    modelos = Opciones().modelos_efectivos()
    llm = LLM(crear_backend(), modelos, cache=False)
    perito = crear_agentes_llm(llm, None, lambda art: True).perito
    print(f"Perito: {modelos['perito']}  |  correcciones de verificación permitidas: {config.PERITO_REINTENTOS_VERIFICACION}\n")

    lineas = [f"# Prueba del Perito ({datetime.now():%Y-%m-%d %H:%M})", "",
              f"Modelo: `{modelos['perito']}`. Correcciones permitidas: {config.PERITO_REINTENTOS_VERIFICACION}.", "",
              "| Caso | Modelo | Llamadas | Segundos | Evidencias (ref.) | Citas verificadas | Avisos |", "|---|---|---:|---:|---:|---:|---|"]
    detalle: list[str] = []
    for caso in casos:
        llm.uso.reiniciar()
        llm.caso_actual = caso.id_caso
        inicio = time.perf_counter()
        try:
            informe = perito({"expediente": preparar_expediente(caso.expediente).texto, "id_caso": caso.id_caso})["informe_pericial"]
        except LLMError as e:
            print(f"{caso.id_caso}: ERROR {e}")
            lineas.append(f"| {caso.id_caso} | — | — | — | — | — | ERROR: {str(e)[:120]} |")
            continue
        seg = time.perf_counter() - inicio
        por_rol = llm.uso.por_rol.get("perito", {})
        llamadas = por_rol.get("llamadas", "?")
        modelo = ", ".join(f"{m} x{n}" for m, n in (por_rol.get("modelos") or {}).items()) or modelos["perito"]
        ok = sum(e.cita_verificada is True for e in informe.evidencias)
        n = len(informe.evidencias)
        resumen = (f"{caso.id_caso}: {modelo}, {llamadas} llamada(s), {seg:.0f} s, citas verificadas {ok}/{n}, "
                   f"evidencias {n} (ref. {len(caso.evidencias_referencia)}), avisos {len(informe.avisos)}")
        print(resumen)
        for a in informe.avisos:
            print(f"    ! {a}")
        lineas.append(f"| {caso.id_caso} | {modelo} | {llamadas} | {seg:.0f} | {n} ({len(caso.evidencias_referencia)}) | {ok}/{n} | "
                      f"{len(informe.avisos)} |")
        detalle += [f"## {caso.id_caso}", ""] + [f"- **{e.id}** ({e.fuente}, {'✓' if e.cita_verificada else '✗'}) {e.descripcion} — «{e.cita}»"
                                                  for e in informe.evidencias]
        detalle += [f"- Aviso: {a}" for a in informe.avisos] + [""]

    for c in llm.cambios:
        msg = f"Cambio de modelo ({c['rol']}): {c['de']} -> {c['a']} por {c['motivo']}, en {c['caso'] or '?'} a las {c['hora']}"
        print(msg)
        detalle.append(f"- {msg}")
    ruta = config.RESULTADOS_DIR / f"probar_perito_{datetime.now():%Y%m%d-%H%M%S}.md"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(lineas + [""] + detalle), encoding="utf-8")
    print(f"\nGuardado en {ruta}")


if __name__ == "__main__":
    try:
        main()
    except LLMError as e:
        raise SystemExit(f"Error del modelo: {e}")
