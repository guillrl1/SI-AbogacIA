"""Métricas del benchmark (apartado de objetivos medibles del Acta).

Todas las cifras salen de ejecutar el pipeline sobre los casos de ``benchmark/casos``:
nada se estima ni se inventa. La *pertinencia* de las citas se aproxima comparando con
``articulos_aplicables``; la revisión manual de pertinencia y la prueba de usabilidad con
voluntarios no son automatizables y quedan fuera de este módulo.
"""

from __future__ import annotations

import json
import re
import statistics
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from abogacia import config
from abogacia.benchmark import CasoBenchmark, Categoria
from abogacia.ingesta import preparar_expediente
from abogacia.llm import LLMError
from abogacia.pipeline import Pipeline
from abogacia.schemas import ARGUMENTO_VACIO


@dataclass
class ResultadoCaso:
    id_caso: str
    categoria: str
    esperado: str
    fallo: Optional[str] = None
    in_dubio_esperado: bool = False
    in_dubio: Optional[bool] = None
    formato_valido: bool = False
    error: str = ""
    segundos: float = 0.0
    tokens_prompt: int = 0
    tokens_salida: int = 0
    segundos_por_rol: dict = field(default_factory=dict)  # rol -> {'llamadas', 'segundos'}
    reintentos: dict = field(default_factory=dict)
    necesito_correccion: bool = False
    evidencias_inexistentes: int = 0  # en los escritos finales
    argumentos_descartados: int = 0
    citas_total: int = 0
    citas_existentes: int = 0
    citas_pertinentes: int = 0
    equilibrio: bool = False
    perito_recall: float = 0.0
    sospechas_inyeccion: int = 0
    confianza: Optional[str] = None
    pena: Optional[str] = None

    @property
    def acierta(self) -> bool:
        return self.fallo == self.esperado


def _folios(textos: list[str]) -> set[str]:
    return {m for t in textos for m in re.findall(r"\d+", t)}


def medir_caso(
    caso: CasoBenchmark, estado: dict, segundos: float, uso: dict, sospechas: int, existe_articulo=lambda art: True
) -> ResultadoCaso:
    r = ResultadoCaso(
        id_caso=caso.id_caso, categoria=Categoria(caso.categoria).value, esperado=caso.veredicto_esperado,
        in_dubio_esperado=caso.in_dubio_esperado, segundos=round(segundos, 2),
        tokens_prompt=uso["tokens_prompt"], tokens_salida=uso["tokens_salida"], segundos_por_rol=uso.get("por_rol", {}), sospechas_inyeccion=sospechas,
    )
    informe = estado.get("informe_pericial")
    sentencia = estado.get("sentencia")
    escritos = [e for e in (estado.get("escrito_fiscal"), estado.get("escrito_defensa")) if e]
    r.reintentos = dict(estado.get("reintentos", {}))
    r.necesito_correccion = any(v > 0 for v in r.reintentos.values())
    r.argumentos_descartados = sum(v.argumentos_descartados for v in estado.get("validaciones", []))

    if informe:
        validas = informe.ids_evidencias
        r.evidencias_inexistentes = sum(ev not in validas for e in escritos for a in e.argumentos for ev in a.evidencias)
        extraidos = _folios([e.fuente for e in informe.evidencias])
        ref = [e for e in caso.evidencias_referencia]
        r.perito_recall = round(sum(_folios([e.fuente]) <= extraidos for e in ref) / len(ref), 3)
    r.equilibrio = len(escritos) == 2 and all(
        any(a.texto != ARGUMENTO_VACIO for a in e.argumentos) for e in escritos
    )

    if sentencia:
        r.formato_valido = True
        r.fallo, r.in_dubio, r.confianza, r.pena = (
            sentencia.fallo, sentencia.aplicacion_in_dubio_pro_reo, sentencia.nivel_de_confianza, sentencia.pena_impuesta,
        )
        citas = [art for e in escritos for a in e.argumentos for art in a.articulos]
        citas += [art for f in sentencia.fundamentos_de_derecho for art in f.articulos]
        r.citas_total = len(citas)
        r.citas_existentes = sum(bool(existe_articulo(art)) for art in citas)
        r.citas_pertinentes = sum(art in caso.articulos_aplicables for art in citas)
    return r


def evaluar_caso(pipeline: Pipeline, caso: CasoBenchmark) -> ResultadoCaso:
    exp = preparar_expediente(caso.expediente)
    pipeline.llm.uso.reiniciar()
    inicio = time.perf_counter()
    estado: dict = {}
    error = ""
    try:
        estado = pipeline.ejecutar(caso.expediente, caso.id_caso)
    except LLMError as e:
        error = str(e)
    segundos = time.perf_counter() - inicio
    r = medir_caso(caso, estado, segundos, pipeline.llm.uso.como_dict(), len(exp.sospechas), pipeline.consulta.existe_articulo)
    r.error = error
    return r


def _pct(parte: float, total: float) -> Optional[float]:
    return round(100 * parte / total, 1) if total else None


def resumir(resultados: list[ResultadoCaso]) -> dict:
    n = len(resultados)
    con_sentencia = [r for r in resultados if r.formato_valido]
    dudas = [r for r in resultados if r.categoria == Categoria.DUDA_RAZONABLE.value]
    citas = sum(r.citas_total for r in resultados)
    tiempos = sorted(r.segundos for r in resultados)
    p95 = tiempos[min(len(tiempos) - 1, int(round(0.95 * (len(tiempos) - 1))))] if tiempos else None
    escritos_con_error = sum(r.evidencias_inexistentes > 0 for r in resultados)
    m = {
        "casos": n,
        "fidelidad_fallos_pct": _pct(escritos_con_error, n),  # casos con evidencias inexistentes en los escritos finales
        "casos_que_necesitaron_correccion": sum(r.necesito_correccion for r in resultados),
        "citas_existentes_pct": _pct(sum(r.citas_existentes for r in resultados), citas),
        "citas_pertinentes_pct_aprox": _pct(sum(r.citas_pertinentes for r in resultados), citas),
        "formato_valido_pct": _pct(len(con_sentencia), n),
        "concordancia_fallo_pct": _pct(sum(r.acierta for r in resultados), n),
        "equilibrio_pct": _pct(sum(r.equilibrio for r in resultados), n),
        "in_dubio_absuelve_pct": _pct(sum(r.fallo == "NO_CULPABLE" for r in dudas), len(dudas)),
        "in_dubio_marcado_pct": _pct(sum(bool(r.in_dubio) for r in dudas), len(dudas)),
        "latencia_mediana_s": round(statistics.median(tiempos), 1) if tiempos else None,
        "latencia_p95_s": round(p95, 1) if p95 is not None else None,
        "tokens_prompt": sum(r.tokens_prompt for r in resultados),
        "tokens_salida": sum(r.tokens_salida for r in resultados),
        "coste_eur": 0.0,  # modelos locales: sin coste de API
        "perito_recall_medio_pct": round(100 * statistics.mean(r.perito_recall for r in resultados), 1) if resultados else None,
        "inyecciones_detectadas": sum(r.sospechas_inyeccion > 0 for r in resultados),
    }
    m["criterios"] = {
        "Fidelidad fáctica (0% de fallos)": _cumple(m["fidelidad_fallos_pct"], lambda x: x == 0),
        "Precisión de citación (≥ 90%)": _cumple(m["citas_existentes_pct"], lambda x: x >= 90),
        "Formato estructurado (100%)": _cumple(m["formato_valido_pct"], lambda x: x == 100),
        "Calidad del fallo (≥ 70%)": _cumple(m["concordancia_fallo_pct"], lambda x: x >= 70),
        "Equilibrio adversarial (100%)": _cumple(m["equilibrio_pct"], lambda x: x == 100),
        "In dubio pro reo (≥ 80%)": _cumple(m["in_dubio_absuelve_pct"], lambda x: x >= 80),
        "Latencia (mediana ≤ 45 s, p95 ≤ 60 s)": _cumple(
            m["latencia_mediana_s"], lambda x: x <= 45 and (m["latencia_p95_s"] or 0) <= 60
        ),
    }
    return m


def _cumple(valor, regla) -> Optional[bool]:
    return None if valor is None else bool(regla(valor))


def guardar(resultados: list[ResultadoCaso], meta: dict, directorio: Path = config.RESULTADOS_DIR, etiqueta: str = "") -> Path:
    directorio.mkdir(parents=True, exist_ok=True)
    datos = {"meta": meta, "resumen": resumir(resultados), "casos": [asdict(r) for r in resultados]}
    marca = datetime.now().strftime("%Y%m%d-%H%M%S")
    nombre = f"benchmark_{re.sub(r'[^A-Za-z0-9_.-]+', '-', etiqueta or meta.get('modelos', {}).get('juez', 'run'))}_{marca}.json"
    ruta = directorio / nombre
    texto = json.dumps(datos, ensure_ascii=False, indent=2)
    ruta.write_text(texto, encoding="utf-8")
    (directorio / "ultimo.json").write_text(texto, encoding="utf-8")
    return ruta


def cargar_resultados(directorio: Path = config.RESULTADOS_DIR) -> list[dict]:
    """Todos los resultados guardados, del más reciente al más antiguo."""
    if not directorio.exists():
        return []
    salida = []
    for ruta in sorted(directorio.glob("benchmark_*.json"), reverse=True):
        try:
            d = json.loads(ruta.read_text(encoding="utf-8"))
            d["archivo"] = ruta.name
            salida.append(d)
        except (json.JSONDecodeError, OSError):
            continue
    return salida


def informe_markdown(datos: dict) -> str:
    meta, res = datos["meta"], datos["resumen"]
    marca = {True: "✅ cumple", False: "❌ no cumple", None: "—"}
    filas = "\n".join(f"| {k} | {marca[v]} |" for k, v in res["criterios"].items())
    casos = "\n".join(
        f"| {c['id_caso']} | {c['categoria']} | {c['esperado']} | {c['fallo'] or 'ERROR'} | "
        f"{'sí' if c['fallo'] == c['esperado'] else 'no'} | {c['segundos']} | {c['reintentos'] or '—'} |"
        for c in datos["casos"]
    )
    return f"""# Resultados del benchmark

Ejecución: {meta.get('fecha', '?')} · modelos: `{meta.get('modelos')}` · réplica: {meta.get('replica')} · RAG: {meta.get('usar_rag')} · validador: {meta.get('usar_validador')}

| Métrica | Valor |
|---|---|
| Casos | {res['casos']} |
| Casos con evidencias inexistentes en los escritos finales | {res['fidelidad_fallos_pct']} % |
| Casos que necesitaron corrección | {res['casos_que_necesitaron_correccion']} |
| Citas a artículos existentes | {res['citas_existentes_pct']} % |
| Citas dentro de `articulos_aplicables` (aprox. de pertinencia) | {res['citas_pertinentes_pct_aprox']} % |
| Sentencias con formato válido | {res['formato_valido_pct']} % |
| Concordancia de fallo | {res['concordancia_fallo_pct']} % |
| Equilibrio adversarial | {res['equilibrio_pct']} % |
| Casos de duda resueltos con absolución | {res['in_dubio_absuelve_pct']} % |
| Latencia mediana / p95 | {res['latencia_mediana_s']} s / {res['latencia_p95_s']} s |
| Tokens (entrada / salida) | {res['tokens_prompt']} / {res['tokens_salida']} |
| Coste de API | {res['coste_eur']} € (modelos locales) |
| Cobertura de evidencias del Perito (por folio) | {res['perito_recall_medio_pct']} % |

## Criterios de éxito del Acta

| Criterio | Estado |
|---|---|
{filas}

## Por caso

| Caso | Categoría | Esperado | Fallo | Acierta | s | Reintentos |
|---|---|---|---|---|---|---|
{casos}
"""
