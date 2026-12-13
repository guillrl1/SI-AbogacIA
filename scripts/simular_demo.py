"""Ejecuta varias veces el caso de demostración y elige la mejor ejecución *para enseñarla*.

Uso:
  python -m scripts.simular_demo                       # 5 ejecuciones del caso benchmark/casos_demo/DEMO-02.json
  python -m scripts.simular_demo -n 3                  # 3 ejecuciones
  python -m scripts.simular_demo --caso benchmark/casos_demo/DEMO-02.json --perfil ligero
  python -m scripts.simular_demo --caso BM-03          # también acepta un ID del benchmark

Cada ejecución completa (informe del Perito, escritos, validaciones y sentencia) se guarda en
``data/resultados/demo/<fecha>/run-<n>.json``; el comparativo va a ``resumen.md`` en la misma carpeta y la
ejecución elegida se copia como ``mejor.json``.

Importante: la puntuación NO premia la ejecución más limpia, sino la que mejor *demuestra* el sistema.
Ver PESOS y ``puntuar`` más abajo.
"""

from __future__ import annotations

import argparse
import builtins
import functools
import json
import shutil
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

from abogacia import config
from abogacia.benchmark import CasoBenchmark, cargar_casos
from abogacia.evaluacion import ResultadoCaso, evaluar_caso
from abogacia.llm import LLMError
from abogacia.pipeline import Opciones, Pipeline

print = functools.partial(builtins.print, flush=True)  # el progreso debe verse al momento

CASO_DEMO = config.RAIZ / "benchmark" / "casos_demo" / "DEMO-02.json"
DIR_DEMO = config.RESULTADOS_DIR / "demo"
EJECUCIONES_POR_DEFECTO = 5

# ---------------------------------------------------------------------------
# Puntuación: qué hace que una ejecución sea una BUENA DEMOSTRACIÓN
# ---------------------------------------------------------------------------
# Una demo vale por lo que enseña. Lo primero es que el fallo sea el esperado (si el juicio sale mal, no hay
# nada que presentar), pero a igualdad de acierto se prefiere la ejecución en la que *se ve funcionar el
# mecanismo*: el Validador Fáctico devolviendo un escrito, la parte corrigiéndolo en el intento siguiente y
# alguna cita del Perito marcada como no verificada. Una ejecución impecable y sin incidencias no enseña
# nada del sistema, así que se penaliza explícitamente.
#
# Los pesos están aquí para poder cambiarlos sin tocar la lógica.
PESOS = {
    # Correción del resultado (lo imprescindible)
    "fallo_correcto": 40.0,          # el fallo coincide con veredicto_esperado
    "fallo_incorrecto": -60.0,       # hubo sentencia, pero con el fallo contrario: no sirve como demostración
    "in_dubio_coincide": 10.0,       # aplicacion_in_dubio_pro_reo coincide con in_dubio_esperado
    "formato_valido": 5.0,           # hubo sentencia y validó contra el esquema
    "equilibrio": 5.0,               # ambas partes presentaron argumentos verificables
    # Valor demostrativo (lo que hace que la demo se entienda)
    "validador_devuelve": 20.0,      # el Validador devolvió al menos un escrito a su parte
    "correccion_efectiva": 15.0,     # ...y la parte lo corrigió: el intento siguiente ya validó
    "cita_no_verificada": 15.0,      # alguna cita del Perito no se pudo verificar y quedó marcada
    "avisos": 5.0,                   # el Perito dejó avisos de lo que no pudo comprobar
    # Penalizaciones
    "sin_sentencia": -100.0,         # la ejecución falló: no hay nada que enseñar
    "demo_sin_incidencias": -10.0,   # perfecta y aburrida: ni devolución del Validador ni cita sin verificar
    "ruido_formato": -1.0,           # por cada respuesta que no validó y hubo que repetir (hasta -5)
    "argumento_descartado": -2.0,    # por cada argumento que se tuvo que descartar (hasta -6)
}
# Topes de las penalizaciones acumulativas y peso del desempate por latencia.
TOPE_RUIDO_FORMATO = -5.0
TOPE_ARGUMENTOS_DESCARTADOS = -6.0
PESO_LATENCIA_POR_MINUTO = -0.5  # desempate suave: entre dos demos equivalentes, la más corta


def puntuar(res: dict) -> dict:
    """Puntúa un resumen de ejecución (el dict que devuelve ``resumen_de_ejecucion``).

    Devuelve ``{"total": float, "desglose": [[concepto, puntos], ...]}``. Función pura: no toca
    disco ni modelos, para poder probarla con ejecuciones inventadas.
    """
    desglose: list[list] = []

    def anotar(concepto: str, puntos: float) -> None:
        if round(puntos, 2):  # lo que no suma ni resta no se anota (p. ej. una latencia despreciable)
            desglose.append([concepto, round(puntos, 2)])

    if not res.get("formato_valido") or res.get("error"):
        anotar("sin_sentencia", PESOS["sin_sentencia"])
    else:
        anotar("formato_valido", PESOS["formato_valido"])
    if res.get("acierta"):
        anotar("fallo_correcto", PESOS["fallo_correcto"])
    elif res.get("formato_valido") and not res.get("error"):
        # Enseñar un juicio bien hilado que acaba en el fallo contrario es peor que no enseñar nada:
        # la penalización supera a todo el valor demostrativo junto.
        anotar("fallo_incorrecto", PESOS["fallo_incorrecto"])
    if res.get("in_dubio_coincide"):
        anotar("in_dubio_coincide", PESOS["in_dubio_coincide"])
    if res.get("equilibrio"):
        anotar("equilibrio", PESOS["equilibrio"])

    devoluciones = int(res.get("validador_devoluciones_total") or 0)
    correcciones = list(res.get("correcciones_efectivas") or [])
    sin_verificar = int(res.get("perito_citas_sin_verificar") or 0)
    if devoluciones:
        anotar("validador_devuelve", PESOS["validador_devuelve"])
    if correcciones:
        anotar("correccion_efectiva", PESOS["correccion_efectiva"])
    if sin_verificar:
        anotar("cita_no_verificada", PESOS["cita_no_verificada"])
    if res.get("avisos"):
        anotar("avisos", PESOS["avisos"])
    # Ejecución impecable: acierta, pero no se ve ni el Validador ni la verificación de citas.
    if not devoluciones and not sin_verificar:
        anotar("demo_sin_incidencias", PESOS["demo_sin_incidencias"])

    formato = sum((res.get("reintentos_formato") or {}).values())
    if formato:
        anotar("ruido_formato", max(TOPE_RUIDO_FORMATO, PESOS["ruido_formato"] * formato))
    descartados = int(res.get("argumentos_descartados") or 0)
    if descartados:
        anotar("argumento_descartado", max(TOPE_ARGUMENTOS_DESCARTADOS, PESOS["argumento_descartado"] * descartados))
    segundos = float(res.get("segundos") or 0.0)
    if segundos:
        anotar("latencia", PESO_LATENCIA_POR_MINUTO * segundos / 60.0)

    return {"total": round(sum(p for _, p in desglose), 2), "desglose": desglose}


# ---------------------------------------------------------------------------
# Resumen de una ejecución
# ---------------------------------------------------------------------------


def _correcciones_efectivas(validaciones: list[dict]) -> list[str]:
    """Roles a los que el Validador devolvió el escrito y que lo arreglaron en un intento posterior."""
    por_rol: dict[str, list[dict]] = {}
    for v in validaciones:
        por_rol.setdefault(v.get("rol", "?"), []).append(v)
    salida = []
    for rol, lista in por_rol.items():
        lista = sorted(lista, key=lambda v: v.get("intento", 0))
        fallo_en = [i for i, v in enumerate(lista) if v.get("errores")]
        if fallo_en and any(not v.get("errores") for v in lista[fallo_en[0] + 1:]):
            salida.append(rol)
    return sorted(salida)


def resumen_de_ejecucion(n: int, r: ResultadoCaso, detalle: dict, avisos_llm: Optional[list[str]] = None) -> dict:
    """Las cifras de una ejecución, en un dict plano (es lo que se puntúa y lo que se tabula)."""
    informe = detalle.get("informe") or {}
    evidencias = informe.get("evidencias") or []
    validaciones = detalle.get("validaciones") or []
    devoluciones = {rol: n_ for rol, n_ in (r.reintentos or {}).items() if n_}
    avisos = list(informe.get("avisos") or []) + list(avisos_llm or [])
    return {
        "run": n,
        "error": r.error,
        "formato_valido": r.formato_valido,
        "esperado": r.esperado,
        "fallo": r.fallo,
        "acierta": r.acierta,
        "pena": r.pena,
        "confianza": r.confianza,
        "in_dubio_esperado": r.in_dubio_esperado,
        "in_dubio": r.in_dubio,
        "in_dubio_coincide": r.in_dubio == r.in_dubio_esperado,
        # Perito: citas literales verificadas contra el folio
        "perito_citas": r.perito_citas,
        "perito_citas_verificadas": r.perito_citas_verificadas,
        "perito_citas_sin_verificar": sum(bool(e.get("cita")) and e.get("cita_verificada") is not True for e in evidencias),
        "perito_recall": r.perito_recall,
        # Validador
        "validador_devoluciones": devoluciones,
        "validador_devoluciones_total": sum(devoluciones.values()),
        "correcciones_efectivas": _correcciones_efectivas(validaciones),
        "argumentos_descartados": r.argumentos_descartados,
        "evidencias_inexistentes": r.evidencias_inexistentes,
        "equilibrio": r.equilibrio,
        # Coste
        "llamadas_por_rol": {rol: (d or {}).get("llamadas", 0) for rol, d in (r.segundos_por_rol or {}).items()},
        "reintentos_formato": dict(r.reintentos_formato or {}),
        "segundos": round(r.segundos, 1),
        "tokens_prompt": r.tokens_prompt,
        "tokens_salida": r.tokens_salida,
        "avisos": avisos,
        "sospechas_inyeccion": r.sospechas_inyeccion,
    }


# ---------------------------------------------------------------------------
# Informe comparativo
# ---------------------------------------------------------------------------


def informe_markdown(caso: CasoBenchmark, resumenes: list[dict], meta: dict) -> str:
    def fila(res: dict) -> str:
        p = res["puntuacion"]
        dev = ", ".join(f"{rol} ×{n}" for rol, n in (res.get("validador_devoluciones") or {}).items()) or "—"
        cor = ", ".join(res.get("correcciones_efectivas") or []) or "—"
        fmt = ", ".join(f"{rol} ×{n}" for rol, n in (res.get("reintentos_formato") or {}).items()) or "—"
        llam = ", ".join(f"{rol} {n}" for rol, n in sorted((res.get("llamadas_por_rol") or {}).items())) or "—"
        return (
            f"| {res['run']} | {p['total']} | {res['fallo'] or 'ERROR'} | {'sí' if res['acierta'] else '**no**'} | "
            f"{'sí' if res['in_dubio_coincide'] else '**no**'} | "
            f"{res['perito_citas_verificadas']}/{res['perito_citas']} | {dev} | {cor} | "
            f"{res['argumentos_descartados']} | {llam} | {fmt} | {res['segundos']} | {len(res['avisos'])} |"
        )

    mejor = max(resumenes, key=lambda res: res["puntuacion"]["total"]) if resumenes else None
    filas = "\n".join(fila(res) for res in resumenes)
    pesos = "\n".join(f"| `{k}` | {v:+g} |" for k, v in PESOS.items())
    desglose_mejor = (
        "\n".join(f"- {c}: {p:+g}" for c, p in mejor["puntuacion"]["desglose"]) if mejor else "—"
    )
    avisos_mejor = "\n".join(f"- {a}" for a in (mejor["avisos"] if mejor else [])) or "- (ninguno)"
    return f"""# Simulaciones del caso de demostración

Caso: **{caso.id_caso} — {caso.titulo}** (`{meta['archivo_caso']}`)
Fecha: {meta['fecha']} · backend: {meta['backend']} · perfil: {meta['perfil']} · modelos: `{meta['modelos']}`
Ejecuciones: {len(resumenes)} · réplica: {meta['replica']} · RAG: {meta['usar_rag']} · validador: {meta['usar_validador']}
Veredicto esperado: {caso.veredicto_esperado} (in dubio esperado: {caso.in_dubio_esperado})

## Comparativa

«Perito citas» = citas literales verificadas sobre el total. «Validador» = escritos devueltos a cada parte.
«Corrige» = partes que arreglaron el escrito en el intento siguiente. «Formato» = respuestas repetidas por JSON no válido.

| Run | Puntos | Fallo | Acierta | *In dubio* ok | Perito citas | Validador | Corrige | Argum. descartados | Llamadas | Formato | s | Avisos |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
{filas}

## Ejecución elegida para la demostración

**run-{mejor['run'] if mejor else '—'}** con {mejor['puntuacion']['total'] if mejor else '—'} puntos (copiada como `mejor.json`).

{desglose_mejor}

Avisos de esa ejecución:

{avisos_mejor}

## Cómo se puntúa

La mejor ejecución no es la más limpia, sino la que **mejor demuestra el sistema**: acierta el fallo y, además,
deja ver el mecanismo (el Validador devolviendo un escrito, la parte corrigiéndolo y alguna cita del Perito que
no se pudo verificar). Una ejecución impecable y sin incidencias se penaliza, porque no enseña nada.

| Concepto | Puntos |
|---|---|
{pesos}

Topes: ruido de formato {TOPE_RUIDO_FORMATO:+g}, argumentos descartados {TOPE_ARGUMENTOS_DESCARTADOS:+g}.
Desempate por latencia: {PESO_LATENCIA_POR_MINUTO:+g} por minuto. Los pesos están en `PESOS`, en `scripts/simular_demo.py`.
"""


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def cargar_caso(referencia: str) -> tuple[CasoBenchmark, str]:
    """Carga el caso desde una ruta JSON o, si no existe el archivo, por su ID del benchmark."""
    ruta = Path(referencia)
    if ruta.exists():
        try:  # en el informe se ve mejor la ruta relativa al proyecto
            nombre = str(ruta.resolve().relative_to(config.RAIZ))
        except ValueError:
            nombre = str(ruta)
        return CasoBenchmark(**json.loads(ruta.read_text(encoding="utf-8"))), nombre
    caso = next((c for c in cargar_casos() if c.id_caso == referencia), None)
    if caso is None:
        raise SystemExit(f"'{referencia}' no es un archivo ni un caso de benchmark/casos/.")
    return caso, f"benchmark/casos/{caso.id_caso}.json"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--caso", default=str(CASO_DEMO), help="Ruta del JSON del caso o ID del benchmark")
    p.add_argument("-n", "--ejecuciones", type=int, default=EJECUCIONES_POR_DEFECTO)
    p.add_argument("--perfil", choices=sorted(config.PERFILES), default="ligero")
    p.add_argument("--replica", action="store_true", help="Activa la ronda de réplica (más lento)")
    p.add_argument("--salida", default=None, help="Carpeta de resultados (por defecto data/resultados/demo/<fecha>)")
    args = p.parse_args()
    if args.ejecuciones < 1:
        raise SystemExit("--ejecuciones tiene que ser 1 o más.")

    caso, archivo_caso = cargar_caso(args.caso)
    opciones = Opciones(perfil=args.perfil, replica=args.replica, cache=False)
    pipeline = Pipeline(opciones)
    problemas = pipeline.problemas()
    if problemas:
        raise SystemExit(
            "No se puede ejecutar:\n  - " + "\n  - ".join(problemas)
            + "\nAbre Ollama y comprueba el entorno: python -m scripts.comprobar_entorno"
        )
    if pipeline.consulta.aviso:
        print(f"Aviso: {pipeline.consulta.aviso}")

    carpeta = Path(args.salida) if args.salida else DIR_DEMO / datetime.now().strftime("%Y%m%d-%H%M%S")
    carpeta.mkdir(parents=True, exist_ok=True)
    meta = {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "backend": config.LLM_BACKEND,
        "perfil": args.perfil,
        "modelos": opciones.modelos_efectivos(),
        "replica": args.replica,
        "usar_rag": opciones.usar_rag,
        "usar_validador": opciones.usar_validador,
        "archivo_caso": archivo_caso,
        "id_caso": caso.id_caso,
        "ejecuciones": args.ejecuciones,
    }
    print(f"Caso {caso.id_caso}: {caso.titulo}")
    print(f"Modelos: {meta['modelos']} (perfil {args.perfil})")
    print(f"Resultados en {carpeta}")

    resumenes: list[dict] = []
    for n in range(1, args.ejecuciones + 1):
        print(f"[{n}/{args.ejecuciones}] ejecutando... (con modelos locales son minutos, no segundos)")
        detalle: dict = {}
        r = evaluar_caso(pipeline, caso, detalle)
        res = resumen_de_ejecucion(n, r, detalle, avisos_llm=list(pipeline.llm.uso.avisos))
        res["puntuacion"] = puntuar(res)
        resumenes.append(res)
        (carpeta / f"run-{n}.json").write_text(
            json.dumps({"meta": meta, "resumen": res, "metricas": asdict(r), **detalle}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        estado = f"ERROR: {r.error}" if r.error else f"fallo={r.fallo} (esperado {r.esperado})"
        print(f"      {estado} · {res['puntuacion']['total']} puntos · {res['segundos']} s")
        # El resumen se reescribe tras cada ejecución: si se corta la tanda, lo hecho no se pierde.
        (carpeta / "resumen.md").write_text(informe_markdown(caso, resumenes, meta), encoding="utf-8")

    mejor = max(resumenes, key=lambda res: res["puntuacion"]["total"])
    shutil.copyfile(carpeta / f"run-{mejor['run']}.json", carpeta / "mejor.json")
    print(f"\nMejor ejecución para la demo: run-{mejor['run']} ({mejor['puntuacion']['total']} puntos)")
    print(f"Resumen comparativo: {carpeta / 'resumen.md'}")


if __name__ == "__main__":
    try:
        main()
    except LLMError as e:
        raise SystemExit(str(e))
