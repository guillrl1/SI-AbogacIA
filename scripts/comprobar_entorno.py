"""Comprueba que el equipo está listo para ejecutar AbogacIA en local y sugiere un perfil.

Uso:  python -m scripts.comprobar_entorno
"""

from __future__ import annotations

import ctypes
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from abogacia import config
from abogacia.llm import LLMError, crear_backend
from abogacia.rag.indice import abrir_coleccion

OK, MAL, AV = "✓", "✗", "!"


def memoria_ram_gb() -> float | None:
    try:
        if sys.platform.startswith("linux"):
            for linea in Path("/proc/meminfo").read_text().splitlines():
                if linea.startswith("MemTotal"):
                    return int(linea.split()[1]) / 1024 / 1024
        if sys.platform == "darwin":
            return int(subprocess.check_output(["sysctl", "-n", "hw.memsize"]).strip()) / 1024**3
        if sys.platform == "win32":
            class Estado(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            e = Estado()
            e.dwLength = ctypes.sizeof(Estado)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
            return e.ullTotalPhys / 1024**3
    except Exception:
        pass
    return None


def vram_gpu_gb() -> float | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        salida = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], text=True, timeout=10)
        return max(int(x) for x in salida.split()) / 1024
    except Exception:
        return None


def perfil_sugerido(ram: float | None, vram: float | None, apple_silicon: bool) -> str:
    if apple_silicon and ram:
        return "potente" if ram >= 24 else "estandar" if ram >= 16 else "ligero"
    if vram and vram >= 12 and (ram or 0) >= 24:
        return "potente"
    if (ram or 0) >= 16:
        return "estandar"
    return "ligero"


def main() -> None:
    fallos = 0
    print(f"Python {platform.python_version()} en {platform.system()} {platform.machine()}")
    if sys.version_info < (3, 11):
        print(f"{MAL} Se necesita Python 3.11 o superior")
        fallos += 1

    ram, vram = memoria_ram_gb(), vram_gpu_gb()
    apple = sys.platform == "darwin" and platform.machine() == "arm64"
    print(f"  RAM: {ram:.0f} GB" if ram else "  RAM: desconocida", f"| GPU NVIDIA: {vram:.0f} GB de VRAM" if vram else ("| Apple Silicon (memoria unificada)" if apple else "| sin GPU NVIDIA detectada"))
    sug = perfil_sugerido(ram, vram, apple)
    print(f"  Perfil sugerido: {sug}   (en uso: {config.PERFIL}; cámbialo con PERFIL=... en .env)")

    for modulo in ("pydantic", "langgraph", "chromadb", "streamlit", "pymupdf", "requests", "reportlab", "pandas"):
        try:
            __import__(modulo)
            print(f"{OK} {modulo}")
        except ImportError:
            print(f"{MAL} {modulo}: pip install -r requirements.txt")
            fallos += 1

    backend = crear_backend()
    try:
        instalados = backend.modelos()
        print(f"{OK} Servidor de modelos ({config.LLM_BACKEND}) responde. Modelos instalados: {', '.join(instalados) or 'ninguno'}")
    except LLMError as e:
        print(f"{MAL} {e}\n    Instala Ollama (https://ollama.com/download) y ábrelo; luego: python -m scripts.instalar_modelos")
        raise SystemExit(1)

    necesarios = {r: config.modelo_de(r) for r in ("perito", "partes", "juez")}
    if config.EMBEDDING_BACKEND == "ollama":
        necesarios["embeddings"] = config.EMBEDDING_MODEL
    for rol, modelo in necesarios.items():
        esta = modelo in instalados or f"{modelo}:latest" in instalados
        print(f"{OK if esta else MAL} {rol:11s} {modelo}" + ("" if esta else f"   -> ollama pull {modelo}"))
        fallos += not esta

    col = abrir_coleccion(config.CHROMA_DIR, config.CHROMA_COLECCION)
    if col is None:
        print(f"{AV} Sin índice vectorial: la búsqueda legal usará solo palabras clave. Para crearlo: python -m scripts.indexar")
    else:
        print(f"{OK} Índice vectorial: {col.count()} fragmentos ({(col.metadata or {}).get('embedding_model')})")

    from abogacia.benchmark import cargar_casos

    print(f"{OK} Benchmark: {len(cargar_casos())} casos en benchmark/casos/")
    print("\nTodo listo." if not fallos else f"\nFaltan {fallos} cosa(s) por resolver (ver arriba).")
    raise SystemExit(1 if fallos else 0)


if __name__ == "__main__":
    main()
