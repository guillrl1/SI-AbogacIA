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
    perito_citas: int = 0  # evidencias del Perito con cita literal
    perito_citas_verificadas: int = 0  # ... cuya cita aparece en el folio de la fuente
    perito_avisos: int = 0  # citas o cifras del Perito que no se pudieron verificar
    sospechas_inyeccion: int = 0
    confianza: Optional[str] = None
    pena: Optional[str] = None
    pena_en_referencia: Optional[bool] = None  # None: no hay pena de prisión que comparar
    reintentos_formato: dict = field(default_factory=dict)  # rol -> respuestas que no validaron (JSON mal formado...)

    @property
    def acierta(self) -> bool:
        return self.fallo == self.esperado


def _folios(textos: list[str]) -> set[str]:
    """Números de folio citados ("folio 4", "folios 2 y 3"). Si no aparece la palabra «folio», cualquier número."""
    salida = set()
    for t in textos:
        bloques = re.findall(r"folios?\s+([\d\s,y-]+)", t, flags=re.IGNORECASE)
        salida |= {m for b in bloques for m in re.findall(r"\d+", b)} if bloques else set(re.findall(r"\d+", t))
    return salida


_UNIDADES = r"(años?|mes(?:es)?)"


def _a_meses(numero: str, unidad: str) -> float:
    return float(numero) * (12 if unidad.lower().startswith("a") else 1)


def meses_de_prision(pena: Optional[str]) -> Optional[float]:
    """Duración en meses de una pena de prisión («1 año y 6 meses de prisión» -> 18). None si no es prisión."""
    if not pena or "prisi" not in pena.lower():
        return None
    texto = re.sub(r"\bun\b", "1", pena.lower())
    partes = re.findall(r"(\d+(?:[.,]\d+)?)\s*" + _UNIDADES, texto)
    return sum(_a_meses(n.replace(",", "."), u) for n, u in partes) if partes else None


def marco_de_referencia(pena_orientativa: Optional[str]) -> Optional[tuple[float, float]]:
    """Primer rango de prisión de la referencia («Prisión de 3 meses a 3 años o multa...» -> (3, 36))."""
    if not pena_orientativa or "prisi" not in pena_orientativa.lower():
        return None
    m = re.search(r"de\s+(\d+)\s*" + _UNIDADES + r"?\s+a\s+(\d+)\s*" + _UNIDADES, pena_orientativa, re.IGNORECASE)
    if not m:
        return None
    n1, u1, n2, u2 = m.groups()
    return _a_meses(n1, u1 or u2), _a_meses(n2, u2)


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
        r.perito_citas = sum(bool(e.cita) for e in informe.evidencias)
        r.perito_citas_verificadas = sum(e.cita_verificada is True for e in informe.evidencias)
        r.perito_avisos = len(informe.avisos)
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
        meses, marco = meses_de_prision(r.pena), marco_de_referencia(caso.pena_orientativa)
        if r.fallo == "CULPABLE" and meses is not None and marco is not None:
            r.pena_en_referencia = marco[0] <= meses <= marco[1]
    return r


def evaluar_caso(pipeline: Pipeline, caso: CasoBenchmark, detalle: Optional[dict] = None) -> ResultadoCaso:
    """Ejecuta un caso y lo mide. Si se pasa ``detalle``, lo rellena con el texto generado."""
    exp = preparar_expediente(caso.expediente)
    pipeline.llm.uso.reiniciar()
    pipeline.llm.caso_actual = caso.id_caso
    inicio = time.perf_counter()
    estado: dict = {}
    error = ""
    try:
        estado = pipeline.ejecutar(caso.expediente, caso.id_caso)
    except LLMError as e:
        error = str(e)
    segundos = time.perf_counter() - inicio
    uso = pipeline.llm.uso.como_dict()
    r = medir_caso(caso, estado, segundos, uso, len(exp.sospechas), pipeline.consulta.existe_articulo)
    r.reintentos_formato = dict(uso.get("reintentos_formato", {}))
    r.error = error
    if detalle is not None:
        for clave, en_estado in (
            ("informe", "informe_pericial"), ("fiscal", "escrito_fiscal"), ("defensa", "escrito_defensa"), ("sentencia", "sentencia")
        ):
            valor = estado.get(en_estado)
            detalle[clave] = valor.model_dump(mode="json") if valor else None
        detalle["validaciones"] = [v.model_dump(mode="json") for v in estado.get("validaciones", [])]
    return r


def guardar_caso(carpeta: Path, resultados: list[ResultadoCaso], detalle: dict) -> None:
    """Guarda el último caso terminado y actualiza el avance, para no perder nada si la ejecución se corta."""
    carpeta.mkdir(parents=True, exist_ok=True)
    r = resultados[-1]
    texto = json.dumps({"metricas": asdict(r), **detalle}, ensure_ascii=False, indent=2)
    (carpeta / f"{r.id_caso}.json").write_text(texto, encoding="utf-8")
    filas = "\n".join(
        f"| {x.id_caso} | {x.esperado} | {x.fallo or 'ERROR'} | {x.pena or '—'} | {x.segundos:.0f} | {x.error or '—'} |"
        for x in resultados
    )
    avance = f"# Avance del benchmark\n\n| Caso | Esperado | Fallo | Pena | s | Error |\n|---|---|---|---|---|---|\n{filas}\n"
    (carpeta / "avance.md").write_text(avance, encoding="utf-8")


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
    con_in_dubio = [r for r in resultados if r.in_dubio is not None]
    con_pena = [r for r in resultados if r.pena_en_referencia is not None]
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
        # En todos los casos: marcar in dubio en una absolución por inocencia clara también es un error (E3)
        "in_dubio_coincide_pct": _pct(sum(r.in_dubio == r.in_dubio_esperado for r in con_in_dubio), len(con_in_dubio)),
        "in_dubio_discrepa": [r.id_caso for r in con_in_dubio if r.in_dubio != r.in_dubio_esperado],
        "penas_en_referencia": f"{sum(r.pena_en_referencia for r in con_pena)}/{len(con_pena)}" if con_pena else None,
        "penas_fuera_de_referencia": [r.id_caso for r in con_pena if not r.pena_en_referencia],
        "reintentos_formato": sum(sum(r.reintentos_formato.values()) for r in resultados),
        "latencia_mediana_s": round(statistics.median(tiempos), 1) if tiempos else None,
        "latencia_p95_s": round(p95, 1) if p95 is not None else None,
        "tokens_prompt": sum(r.tokens_prompt for r in resultados),
        "tokens_salida": sum(r.tokens_salida for r in resultados),
        "coste_eur": 0.0,  # sin tarifa calculada: local, o plan gratuito de Groq/Google (ver informe_markdown)
        "perito_recall_medio_pct": round(100 * statistics.mean(r.perito_recall for r in resultados), 1) if resultados else None,
        "inyecciones_detectadas": sum(r.sospechas_inyeccion > 0 for r in resultados),
        # Fidelidad del Perito: citas literales que están en su folio y casos con citas o cifras sin verificar
        "perito_citas_verificadas_pct": _pct(sum(r.perito_citas_verificadas for r in resultados), sum(r.perito_citas for r in resultados))
        if any(r.perito_citas for r in resultados) else None,
        "perito_casos_con_avisos": [r.id_caso for r in resultados if r.perito_avisos],
    }
    m["criterios"] = {
        # La fidelidad fáctica (no afirmar hechos que no constan) no se puede medir con las citas: el Validador ya
        # elimina las evidencias inexistentes, así que «0 %» saldría siempre. Requiere revisión manual (E2).
        "Fidelidad fáctica (0% de fallos)": None,
        # Precisión de citación, de las dos formas de leer el Acta (E1):
        # - existencia: el artículo citado existe y está vigente (lo garantiza el Validador, así que casi siempre cumple);
        # - pertinencia: el artículo viene al caso (aproximado con articulos_aplicables; la revisión manual lo confirma).
        "Precisión de citación: artículos que existen (≥ 90%)": _cumple(m["citas_existentes_pct"], lambda x: x >= 90),
        "Precisión de citación: artículos que vienen al caso, aprox. (≥ 90%)": _cumple(
            m["citas_pertinentes_pct_aprox"], lambda x: x >= 90
        ),
        "Formato estructurado (100%)": _cumple(m["formato_valido_pct"], lambda x: x == 100),
        "Calidad del fallo (≥ 70%)": _cumple(m["concordancia_fallo_pct"], lambda x: x >= 70),
        "Equilibrio adversarial (100%)": _cumple(m["equilibrio_pct"], lambda x: x == 100),
        "In dubio pro reo (≥ 80%)": _cumple(m["in_dubio_absuelve_pct"], lambda x: x >= 80),
        "Latencia (mediana ≤ 45 s, p95 ≤ 60 s)": _cumple(
            m["latencia_mediana_s"], lambda x: x <= 45 and (m["latencia_p95_s"] or 0) <= 60
        ),
    }
    return m


# Criterios que el programa no puede medir y por qué (se muestra en el informe en lugar de «—»)
SIN_MEDIR = {"Fidelidad fáctica (0% de fallos)": "sin medir: requiere revisión manual de los hechos"}


def proveedor(backend: str, url: str = "") -> str:
    """Nombre legible del proveedor de modelos para el informe."""
    if backend != "openai":
        return "Ollama (local)"
    if "groq.com" in url:
        return "Groq"
    if "googleapis.com" in url:
        return "Google AI Studio"
    return "servidor compatible con OpenAI (local)"


def _texto_coste(meta: dict) -> str:
    nombre = meta.get("proveedor") or proveedor(meta.get("backend", "ollama"))
    if "local" in nombre:
        return "0 € (modelos locales)"
    return f"no calculado: {nombre} (0 € con el plan gratuito)"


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
    filas = "\n".join(f"| {k} | {SIN_MEDIR.get(k) if v is None and k in SIN_MEDIR else marca[v]} |" for k, v in res["criterios"].items())

    def llamadas(c: dict) -> str:
        roles = c.get("segundos_por_rol") or {}
        return " / ".join(str((roles.get(r) or {}).get("llamadas", 0)) for r in ("perito", "partes", "juez"))

    def _id(c: dict) -> str:
        return "sí" if c.get("in_dubio") == c.get("in_dubio_esperado") else "**no**"

    casos = "\n".join(
        f"| {c['id_caso']} | {c['categoria']} | {c['esperado']} | {c['fallo'] or 'ERROR'} | "
        f"{'sí' if c['fallo'] == c['esperado'] else 'no'} | {_id(c)} | {c.get('pena') or '—'} | {c['segundos']} | "
        f"{llamadas(c)} | {c.get('reintentos_formato') or '—'} | {c['reintentos'] or '—'} |"
        for c in datos["casos"]
    )
    n = res["casos"]
    nota_p95 = f" (con {n} casos, el p95 es el caso más lento)" if n < 20 else ""
    incidencias = [f"Cambio de modelo ({c['rol']}): {c['de']} → {c['a']} por {c['motivo']}" + (f" (caso {c['caso']}, {c.get('hora', '?')})" if c.get("caso") else "") for c in meta.get("cambios_de_modelo") or []]
    incidencias += meta.get("incidencias_servidor") or []
    bloque_incidencias = (
        "\n## Incidencias del servidor\n\n" + "\n".join(f"- {i}" for i in incidencias) + "\n" if incidencias else ""
    )
    def _modelos(c: dict) -> str:
        roles = c.get("segundos_por_rol") or {}
        partes = [f"{r}: " + ", ".join(f"{m} ×{k}" for m, k in (roles[r].get("modelos") or {}).items())
                  for r in ("perito", "partes", "juez") if (roles.get(r) or {}).get("modelos")]
        return "; ".join(partes)

    modelos_caso = [f"- {c['id_caso']}: {_modelos(c)}" for c in datos["casos"] if _modelos(c)]
    if modelos_caso:
        bloque_incidencias += "\n## Modelos que respondieron en cada caso\n\n" + "\n".join(modelos_caso) + "\n"
    penas = res.get("penas_en_referencia")
    fuera = ", ".join(res.get("penas_fuera_de_referencia") or []) or "ninguna"
    discrepa = ", ".join(res.get("in_dubio_discrepa") or []) or "ninguno"
    return f"""# Resultados del benchmark

Ejecución: {meta.get('fecha', '?')} · proveedor: {meta.get('proveedor') or proveedor(meta.get('backend', 'ollama'))} · modelos: `{meta.get('modelos')}` · réplica: {meta.get('replica')} · RAG: {meta.get('usar_rag')} · validador: {meta.get('usar_validador')}

| Métrica | Valor |
|---|---|
| Casos | {res['casos']} |
| Evidencias inexistentes tras validar (no mide fidelidad: el Validador ya las elimina) | {res['fidelidad_fallos_pct']} % de los casos |
| Casos que necesitaron corrección del Validador | {res['casos_que_necesitaron_correccion']} |
| Respuestas repetidas por formato no válido | {res.get('reintentos_formato', '—')} |
| Citas a artículos que existen (las garantiza el Validador) | {res['citas_existentes_pct']} % |
| Citas que vienen al caso (aprox.: dentro de `articulos_aplicables`) | {res['citas_pertinentes_pct_aprox']} % |
| Sentencias con formato válido | {res['formato_valido_pct']} % |
| Concordancia de fallo | {res['concordancia_fallo_pct']} % |
| Equilibrio adversarial (solo comprueba que ambas partes argumentan) | {res['equilibrio_pct']} % |
| Casos de duda resueltos con absolución | {res['in_dubio_absuelve_pct']} % |
| *In dubio* marcado como se esperaba (todos los casos) | {res.get('in_dubio_coincide_pct', '—')} % (discrepan: {discrepa}) |
| Penas de prisión dentro de la referencia del caso | {penas or '—'} (fuera: {fuera}) |
| Latencia mediana / p95 | {res['latencia_mediana_s']} s / {res['latencia_p95_s']} s{nota_p95} |
| Tokens (entrada / salida) | {res['tokens_prompt']} / {res['tokens_salida']} |
| Coste de API | {_texto_coste(meta)} |
| Cobertura de evidencias del Perito (por folio; no comprueba el contenido) | {res['perito_recall_medio_pct']} % |
| Citas literales del Perito que constan en su folio | {str(res['perito_citas_verificadas_pct']) + ' %' if res.get('perito_citas_verificadas_pct') is not None else '—'} |
| Casos con citas o cifras del Perito sin verificar | {', '.join(res.get('perito_casos_con_avisos') or []) or ('ninguno' if res.get('perito_citas_verificadas_pct') is not None else '—')} |

## Criterios de éxito del Acta

| Criterio | Estado |
|---|---|
{filas}

## Por caso

Llamadas: Perito / Fiscal y Defensa / Juez. «Formato»: respuestas que no validaron y se pidieron de nuevo.
«Validador»: escritos devueltos a su parte por citas inexistentes.

| Caso | Categoría | Esperado | Fallo | Acierta | *In dubio* ok | Pena | s | Llamadas | Formato | Validador |
|---|---|---|---|---|---|---|---|---|---|---|
{casos}
{bloque_incidencias}"""
