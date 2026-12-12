"""Diagnóstico de los embeddings en el equipo real (hardware, Ollama, índice y recuperación).

Uso:  python -m scripts.diagnosticar_embeddings          (lo lanza ``diagnosticar_embeddings.bat``)
Guarda todo en data/diagnostico_embeddings_<fecha>.txt y los rankings en bruto en
data/diagnostico_rankings_<fecha>.json (para estudiar offline cómo afinar la fusión híbrida).
Los informes de recuperación se guardan con el sufijo ``_diag_<fecha>``: no pisan los existentes.
No modifica el índice. Un fallo en una sección no impide que se ejecuten las demás.
"""

from __future__ import annotations

import json
import platform
import statistics
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import requests

from abogacia import config
from abogacia.rag.consulta import ConsultaLegal
from abogacia.rag.embeddings import EmbeddingError, embedder_por_defecto
from abogacia.rag.indice import abrir_coleccion

N_CONSULTAS_LATENCIA = 10
LOTE_LATENCIA = 16
PROFUNDIDAD = 20  # artículos por ranking en bruto


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------


def ejecutar(orden: list[str], timeout: float = 20) -> str:
    """Salida de un comando externo, o el motivo por el que no se pudo ejecutar."""
    try:
        r = subprocess.run(orden, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return f"(no disponible: `{orden[0]}` no está instalado o no está en el PATH)"
    except subprocess.TimeoutExpired:
        return f"(`{' '.join(orden)}` no respondió en {timeout:.0f} s)"
    except OSError as e:
        return f"(error al ejecutar `{orden[0]}`: {e})"
    salida = (r.stdout or "").strip()
    if r.returncode != 0:
        salida += f"\n(código de salida {r.returncode}) {(r.stderr or '').strip()}"
    return salida.strip() or "(sin salida)"


def powershell(comando: str) -> str:
    return ejecutar(["powershell", "-NoProfile", "-Command", comando])


def resumen_tiempos(segundos: list[float]) -> str:
    if not segundos:
        return "sin datos"
    orden = sorted(segundos)
    p95 = orden[min(len(orden) - 1, int(round(0.95 * (len(orden) - 1))))]
    return (f"media {statistics.mean(segundos) * 1000:.0f} ms | mediana {statistics.median(segundos) * 1000:.0f} ms | "
            f"p95 {p95 * 1000:.0f} ms | mín {orden[0] * 1000:.0f} ms | máx {orden[-1] * 1000:.0f} ms (n={len(segundos)})")


def cronometrar(funcion: Callable[[], object]) -> float:
    inicio = time.perf_counter()
    funcion()
    return time.perf_counter() - inicio


def coseno(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    den = (sum(x * x for x in a) ** 0.5) * (sum(y * y for y in b) ** 0.5) or 1.0
    return num / den


def donde_corre(modelos_ps: list[dict]) -> str:
    """Interpreta /api/ps de Ollama: 'GPU', 'CPU' o 'mixta' (parte en VRAM, parte en RAM)."""
    if not modelos_ps:
        return "ningún modelo cargado en este momento (¿ya caducó el keep_alive?)"
    partes = []
    for m in modelos_ps:
        total, vram = m.get("size") or 0, m.get("size_vram") or 0
        if total <= 0:
            tipo = "desconocido"
        elif vram >= total:
            tipo = "100 % GPU"
        elif vram <= 0:
            tipo = "100 % CPU (nada en VRAM)"
        else:
            tipo = f"mixta: {vram / total:.0%} en GPU / {1 - vram / total:.0%} en CPU"
        partes.append(f"{m.get('name', '?')}: {tipo} ({total / 1e9:.2f} GB, {vram / 1e9:.2f} GB en VRAM)")
    return "; ".join(partes)


def metricas_ranking(rankings: dict[str, list[str]], casos: list[dict], k: int = 5) -> tuple[float, float, float]:
    a1 = ak = mrr = 0.0
    for caso in casos:
        ids = rankings[caso["consulta"]][:k]
        pos = next((i for i, a in enumerate(ids, start=1) if a in caso["esperados"]), None)
        a1 += pos == 1
        ak += pos is not None
        mrr += 1 / pos if pos else 0
    n = len(casos) or 1
    return a1 / n, ak / n, mrr / n


def fusionar(vec: list[str], bm25: list[str], peso_bm25: float = 1.0, k_rrf: int = 60) -> list[str]:
    """RRF ponderado (peso_bm25=1, k_rrf=60 reproduce la búsqueda híbrida actual)."""
    puntos: dict[str, float] = {}
    for pos, a in enumerate(vec, start=1):
        puntos[a] = puntos.get(a, 0.0) + 1.0 / (k_rrf + pos)
    for pos, a in enumerate(bm25, start=1):
        puntos[a] = puntos.get(a, 0.0) + peso_bm25 / (k_rrf + pos)
    return sorted(puntos, key=lambda a: -puntos[a])


def barrido_rrf(vec: dict[str, list[str]], bm25: dict[str, list[str]], casos: list[dict], k: int = 5) -> list[str]:
    lineas = [f"{'peso BM25':>9} {'K':>4}  A@1    A@{k}   MRR"]
    for peso in (0.0, 0.25, 0.5, 0.75, 1.0):
        for k_rrf in (10, 60):
            fus = {c["consulta"]: fusionar(vec[c["consulta"]], bm25[c["consulta"]], peso, k_rrf) for c in casos}
            a1, ak, mrr = metricas_ranking(fus, casos, k)
            marca = "  <- actual" if (peso, k_rrf) == (1.0, 60) else ("  <- solo vectorial" if peso == 0 and k_rrf == 60 else "")
            lineas.append(f"{peso:9.2f} {k_rrf:4d}  {a1:5.0%}  {ak:5.0%}  {mrr:.3f}{marca}")
    return lineas


# ---------------------------------------------------------------------------
# secciones
# ---------------------------------------------------------------------------


def seccion_hardware(url: str) -> list[str]:
    out = [f"Sistema: {platform.platform()} | Python {platform.python_version()}"]
    out += ["", "CPU:", powershell("Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | Format-List")]
    out += ["", "RAM (KB; TotalVisibleMemorySize = total, FreePhysicalMemory = libre ahora):",
            powershell("Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize,FreePhysicalMemory | Format-List")]
    out += ["", "GPU (nvidia-smi):",
            ejecutar(["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv"])]
    out += ["", "GPU (controladores de vídeo; AdapterRAM no es fiable por encima de 4 GB):",
            powershell("Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion | Format-List")]
    out += ["", "Ollama (versión):", ejecutar(["ollama", "--version"])]
    try:
        out.append(f"API /api/version: {requests.get(f'{url}/api/version', timeout=5).json()}")
    except (requests.RequestException, ValueError) as e:
        out.append(f"API /api/version: NO RESPONDE en {url} ({e.__class__.__name__}).")
    out += ["", "ollama list:", ejecutar(["ollama", "list"]), "", "ollama ps (antes de las pruebas):", ejecutar(["ollama", "ps"])]
    return out


def seccion_embeddings(embedder, chunks_muestra: list[dict], consultas: list[str], col) -> tuple[list[str], dict]:
    out: list[str] = []
    datos: dict = {}
    out.append(f"Embedder configurado: {embedder.nombre} (EMBEDDING_BACKEND={config.EMBEDDING_BACKEND}, URL {config.OLLAMA_URL})")
    out.append(f"Prefijos: consulta={getattr(embedder, 'prefijo_consulta', '') !r} documento={getattr(embedder, 'prefijo_documento', '') !r}")
    try:
        frio = cronometrar(lambda: embedder.consulta("prueba de arranque"))  # incluye cargar el modelo en memoria
    except EmbeddingError as e:
        out.append(f"FALLO: {e}")
        out.append("No se pueden medir embeddings. Comprueba que Ollama está abierto y que existe el modelo (`ollama list`).")
        return out, datos
    vector = embedder.consulta("hurto de un teléfono móvil")
    datos["dimension_modelo"] = len(vector)
    out.append(f"bge-m3 responde: SÍ | dimensión del vector: {len(vector)} | norma: {sum(x * x for x in vector) ** 0.5:.4f} (debe ser 1)")
    out.append(f"Primera consulta (con posible carga del modelo): {frio * 1000:.0f} ms")
    similar = coseno(vector, embedder.consulta("quitarle el móvil a alguien sin violencia"))
    distinta = coseno(vector, embedder.consulta("plazos de prescripción de los delitos de terrorismo"))
    out.append(f"Sentido común: coseno(hurto móvil, quitar móvil sin violencia) = {similar:.3f}  vs  (hurto móvil, prescripción terrorismo) = {distinta:.3f}"
               + ("" if similar > distinta else "  <- ¡MAL! lo parecido debería puntuar más"))
    tiempos = []
    for c in consultas[:N_CONSULTAS_LATENCIA]:
        tiempos.append(cronometrar(lambda c=c: embedder.consulta(c)))
    out.append(f"Latencia por consulta ({len(tiempos)} consultas, ya con el modelo cargado): {resumen_tiempos(tiempos)}")
    datos["latencia_consulta_media_ms"] = round(statistics.mean(tiempos) * 1000, 1) if tiempos else None
    textos = [c["documents"] for c in chunks_muestra[:LOTE_LATENCIA]]
    if textos:
        t = cronometrar(lambda: embedder.documentos(textos))
        out.append(f"Latencia por lote de {len(textos)} fragmentos reales: {t:.2f} s ({t / len(textos) * 1000:.0f} ms por fragmento)")
        datos["latencia_lote_s"] = round(t, 3)
    try:
        ps = requests.get(f"{config.OLLAMA_URL}/api/ps", timeout=5).json().get("models", [])
        out.append(f"Dónde se ejecuta (/api/ps): {donde_corre(ps)}")
    except (requests.RequestException, ValueError):
        out.append("Dónde se ejecuta: /api/ps no responde.")
    out += ["ollama ps (después de las pruebas):", ejecutar(["ollama", "ps"])]

    out += ["", "Coherencia con el índice:"]
    if col is None:
        out.append(f"  No hay índice en {config.CHROMA_DIR} (colección {config.CHROMA_COLECCION}): ejecuta scripts.indexar.")
        return out, datos
    meta = col.metadata or {}
    modelo_idx, dim_idx = meta.get("embedding_model"), meta.get("embedding_dim")
    out.append(f"  Fragmentos en el índice: {col.count()} | modelo del índice: {modelo_idx} | dimensión guardada: {dim_idx}")
    out.append(f"  Modelo: {'COINCIDE' if modelo_idx == embedder.nombre else 'NO COINCIDE (índice ' + str(modelo_idx) + ' vs ' + embedder.nombre + ')'}")
    if dim_idx is None:
        out.append("  Dimensión: el índice no la guarda (creado con una versión anterior); se comprueba con un vector real.")
    muestra = col.get(limit=5, include=["embeddings", "documents"])
    vectores = muestra.get("embeddings")
    if vectores is not None and len(vectores) and len(muestra["documents"]):
        dim_real = len(vectores[0])
        out.append(f"  Dimensión del índice (vector almacenado): {dim_real} | del modelo: {len(vector)} -> {'COINCIDE' if dim_real == len(vector) else 'NO COINCIDE: reindexa'}")
        if dim_real == len(vector):
            nuevos = embedder.documentos(list(muestra["documents"]))
            cos = [coseno(list(a), b) for a, b in zip(vectores, nuevos)]
            out.append(f"  Vectores almacenados vs recalculados ahora ({len(cos)} fragmentos): coseno mínimo {min(cos):.4f} "
                       + ("(OK, el índice se creó con este mismo modelo)" if min(cos) > 0.98 else "<- BAJO: el índice se creó con otro modelo/prefijos o con otra versión"))
            datos["coseno_minimo_indice"] = round(min(cos), 4)
    return out, datos


def seccion_recuperacion(cl: ConsultaLegal, casos: list[dict], sufijo: str, salida_dir: Path) -> tuple[list[str], dict]:
    from scripts.evaluar_recuperacion import evaluar, modelo_del_indice

    out: list[str] = []
    crudos: dict = {"vectorial": {}, "palabras": {}}
    for modo in ("palabras", "vectorial", "hibrido"):
        inicio = time.perf_counter()
        try:
            cuerpo, m = evaluar(cl, casos, modo, 5)
        except (EmbeddingError, RuntimeError) as e:
            out.append(f"Modo {modo}: no se pudo evaluar: {e}")
            continue
        seg = time.perf_counter() - inicio
        out.append(f"Modo {modo:9s}: acierto@1 {m['acierto1']:.0%} | acierto@5 {m['aciertok']:.0%} | MRR {m['mrr']:.3f} | {seg:.1f} s en total ({seg / len(casos):.2f} s por consulta)")
        informe = f"Modo: {modo} | embeddings del índice: {modelo_del_indice(config.CHROMA_DIR)} | k = 5\n\n{cuerpo}\n"
        if cl.aviso:
            informe += f"\nAviso: {cl.aviso}\n"
        ruta = salida_dir / f"evaluacion_recuperacion_{modo}{sufijo}.txt"
        ruta.write_text(informe, encoding="utf-8")
        out.append(f"   informe: {ruta}")
        if cl.aviso:
            out.append(f"   AVISO del sistema: {cl.aviso}")
    try:
        if not cl._preparar(obligatorio=False):
            raise RuntimeError(cl.aviso or "no hay índice vectorial")
        for c in casos:
            crudos["vectorial"][c["consulta"]] = [a for a, _ in cl._ranking_vectorial(c["consulta"], PROFUNDIDAD)]
            crudos["palabras"][c["consulta"]] = [a for a, _ in cl._ranking_palabras(c["consulta"], PROFUNDIDAD)]
        out += ["", "Barrido de la fusión (RRF ponderado) con los rankings reales; 'peso BM25 1.00 / K 60' es el método actual:"]
        out += barrido_rrf(crudos["vectorial"], crudos["palabras"], casos)
        sin_bm25 = [c["consulta"] for c in casos if not crudos["palabras"][c["consulta"]] or
                    not set(crudos["palabras"][c["consulta"]][:5]) & set(c["esperados"])]
        out.append(f"Consultas donde BM25 no acierta en su top-5: {len(sin_bm25)}/{len(casos)}")
    except (EmbeddingError, RuntimeError) as e:
        out.append(f"Barrido de fusión omitido: {e}")
        crudos = {}
    return out, crudos


# ---------------------------------------------------------------------------


def main(argv: Optional[list[str]] = None, salida_dir: Optional[Path] = None) -> Path:
    data = salida_dir or config.DATA_DIR
    fecha = datetime.now().strftime("%Y%m%d_%H%M")
    ruta = data / f"diagnostico_embeddings_{fecha}.txt"
    lineas: list[str] = []

    def emitir(titulo: str, cuerpo: list[str]) -> None:
        bloque = ["", "=" * 78, titulo, "=" * 78] + cuerpo
        texto = "\n".join(bloque)
        print(texto, flush=True)
        lineas.append(texto)
        ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")  # se guarda tras cada sección: si algo se cuelga, queda lo anterior

    emitir("DIAGNÓSTICO DE EMBEDDINGS DE ABOGACIA", [f"Fecha: {datetime.now().isoformat(timespec='seconds')}",
                                                    f"Índice: {config.CHROMA_DIR} (colección {config.CHROMA_COLECCION})"])
    try:
        emitir("1. HARDWARE Y OLLAMA", seccion_hardware(config.OLLAMA_URL))
    except Exception as e:  # noqa: BLE001 - el diagnóstico no debe abortar
        emitir("1. HARDWARE Y OLLAMA", [f"Error inesperado: {e!r}"])

    casos = json.loads((config.DATA_DIR / "consultas_prueba.json").read_text(encoding="utf-8"))
    col = abrir_coleccion(config.CHROMA_DIR, config.CHROMA_COLECCION)
    try:
        embedder = embedder_por_defecto()
        muestra = col.get(limit=LOTE_LATENCIA, include=["documents"]) if col else {"documents": []}
        chunks = [{"documents": d} for d in muestra["documents"]]
        cuerpo, _ = seccion_embeddings(embedder, chunks, [c["consulta"] for c in casos], col)
        emitir("2. EMBEDDINGS REALES", cuerpo)
    except Exception as e:  # noqa: BLE001
        emitir("2. EMBEDDINGS REALES", [f"Error inesperado: {e!r}"])

    try:
        cl = ConsultaLegal()
        cuerpo, crudos = seccion_recuperacion(cl, casos, f"_diag_{fecha}", config.PROCESSED_DIR)
        emitir("3. RECUPERACIÓN REAL (23 consultas)", cuerpo)
        if crudos:
            (data / f"diagnostico_rankings_{fecha}.json").write_text(json.dumps(crudos, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        emitir("3. RECUPERACIÓN REAL", [f"Error inesperado: {e!r}"])
    print(f"\nDiagnóstico guardado en {ruta}")
    return ruta


if __name__ == "__main__":
    main()
