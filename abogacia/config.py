"""Configuración centralizada: rutas del proyecto y variables de entorno.

Los valores se leen del archivo ``.env`` (ver ``.env.example``) si existe.
"""

from __future__ import annotations

import os
from pathlib import Path

try:  # python-dotenv es opcional: si no está, se usan las variables del sistema.
    from dotenv import load_dotenv

    # Los tests no leen el .env del equipo: sus resultados no deben depender del perfil o el backend locales.
    if os.getenv("ABOGACIA_TESTS") != "1":
        load_dotenv()
except ImportError:  # pragma: no cover
    pass

RAIZ = Path(__file__).resolve().parent.parent

DATA_DIR = RAIZ / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

# Código Penal: Ley Orgánica 10/1995, de 23 de noviembre (texto consolidado del BOE).
ID_CODIGO_PENAL = "BOE-A-1995-25444"
URL_API_BOE = (
    "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/"
    f"{ID_CODIGO_PENAL}/texto"
)
XML_CODIGO_PENAL = RAW_DIR / "codigo_penal_boe.xml"
ARTICULOS_JSONL = PROCESSED_DIR / "articulos.jsonl"
CHUNKS_JSONL = PROCESSED_DIR / "chunks.jsonl"

# ChromaDB
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", str(DATA_DIR / "chroma")))
CHROMA_COLECCION = os.getenv("CHROMA_COLECCION", "codigo_penal")

# Embeddings (siempre locales y gratuitos).
#   ollama (por defecto): `ollama pull bge-m3`; no necesita PyTorch.
#   sentence-transformers: descarga BAAI/bge-m3 (~2,3 GB) de Hugging Face; requiere `pip install sentence-transformers`.
EMBEDDING_BACKEND = os.getenv("EMBEDDING_BACKEND", "ollama").strip().lower()


def nombre_embeddings(backend: str, modelo: str | None) -> str:
    """Nombre del modelo de embeddings para el backend elegido.

    Un ``.env`` antiguo trae ``EMBEDDING_MODEL=BAAI/bge-m3`` (nombre de Hugging Face); con Ollama el mismo
    modelo se llama ``bge-m3``, así que se traduce en lugar de intentar ``ollama pull BAAI/bge-m3``.
    """
    if not modelo:
        return "bge-m3" if backend == "ollama" else "BAAI/bge-m3"
    if backend == "ollama" and "/" in modelo:
        return modelo.rsplit("/", 1)[-1].lower()
    return modelo


EMBEDDING_MODEL = nombre_embeddings(EMBEDDING_BACKEND, os.getenv("EMBEDDING_MODEL"))
# Prefijos opcionales para modelos que los exigen (solo backend ollama). bge-m3: vacíos. Se guardan en el índice al indexar.
EMBEDDING_PREFIJO_CONSULTA = os.getenv("EMBEDDING_PREFIJO_CONSULTA", "").replace("\\n", "\n")
EMBEDDING_PREFIJO_DOCUMENTO = os.getenv("EMBEDDING_PREFIJO_DOCUMENTO", "").replace("\\n", "\n")
EMBEDDING_DEVICE = os.getenv("EMBEDDING_DEVICE", "cpu")  # "cuda"/"mps" solo con sentence-transformers

# Troceado: un fragmento por artículo salvo que supere este tamaño (en caracteres).
CHUNK_MAX_CHARS = int(os.getenv("CHUNK_MAX_CHARS", "4000"))

# Juicio
MAX_REINTENTOS = int(os.getenv("MAX_REINTENTOS", "2"))

# ---------------------------------------------------------------------------
# Modelos de lenguaje locales (sin claves de API ni coste)
# ---------------------------------------------------------------------------

# Backend: "ollama" (por defecto) o "openai" = servidor local compatible con la API de OpenAI
# (LM Studio, llama.cpp server, vLLM, NVIDIA NIM...). Solo se usan servidores locales.
LLM_BACKEND = os.getenv("LLM_BACKEND", "ollama").strip().lower()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
LLM_URL = os.getenv("LLM_URL", "http://localhost:1234/v1").rstrip("/")  # solo backend "openai"
# La clave se lee de LLM_API_KEY o, si se indica LLM_API_KEY_VAR, de la variable con ese nombre
# (por ejemplo GOOGLE_AI_STUDIO_API_KEY). Así pueden convivir en el .env las claves de Groq y de Google.
LLM_API_KEY_VAR = os.getenv("LLM_API_KEY_VAR", "LLM_API_KEY").strip() or "LLM_API_KEY"
LLM_API_KEY = os.getenv(LLM_API_KEY_VAR) or "local"
# Solo backend "openai": esfuerzo de razonamiento (low/medium/high) para modelos que piensan (Gemini, gpt-oss).
LLM_REASONING_EFFORT = os.getenv("LLM_REASONING_EFFORT", "").strip().lower()
# Intentos ante HTTP 429/5xx. El plan gratuito de Gemini limita peticiones por minuto: conviene subirlo.
LLM_MAX_INTENTOS = int(os.getenv("LLM_MAX_INTENTOS", "5"))

# Perfiles según el equipo. Los nombres son valores por defecto de la biblioteca de Ollama:
# compruébalos con `ollama list` y cámbialos en .env si prefieres otros.
# El Juez usa una familia distinta a la de las partes (equivale a "otro proveedor").
PERFILES: dict[str, dict[str, str]] = {
    # MacBook Air de 8 GB o portátil con GPU de 4 GB de VRAM
    "ligero": {"perito": "llama3.2:3b", "partes": "qwen2.5:3b", "juez": "gemma3:4b"},
    # 16 GB de RAM (MacBook Air M-series, portátil RTX 3050 con descarga parcial a CPU)
    "estandar": {"perito": "llama3.2:3b", "partes": "qwen2.5:7b", "juez": "llama3.1:8b"},
    # 24 GB o más de memoria unificada / GPU de 12 GB o más
    "potente": {"perito": "qwen2.5:7b", "partes": "qwen2.5:14b", "juez": "gemma3:12b"},
}
PERFIL = os.getenv("PERFIL", "estandar").strip().lower()
if PERFIL not in PERFILES:  # pragma: no cover
    PERFIL = "estandar"


def modelo_de(rol: str, perfil: str | None = None) -> str:
    """Modelo para un rol ("perito", "partes" o "juez"); MODELO_<ROL> en .env tiene prioridad."""
    return os.getenv(f"MODELO_{rol.upper()}") or PERFILES[perfil or PERFIL][rol]


def reservas_de(rol: str) -> list[str]:
    """Modelos de reserva de un rol (MODELO_RESERVA_<ROL>, separados por comas), en orden de preferencia.

    Se usan cuando el modelo del rol agota su cuota (por ejemplo, los 200.000 tokens diarios de Groq). Nunca se
    elige una reserva que deje al Juez en la misma familia de modelo que Fiscal y Defensa.
    """
    return [m.strip() for m in os.getenv(f"MODELO_RESERVA_{rol.upper()}", "").split(",") if m.strip()]


# Ventana de contexto. El valor por defecto de Ollama (2048-4096) truncaría el expediente en silencio.
NUM_CTX = int(os.getenv("NUM_CTX", "8192"))
KEEP_ALIVE = os.getenv("KEEP_ALIVE", "15m")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "600"))  # s; los modelos locales son lentos
LLM_SEED = int(os.getenv("LLM_SEED", "42"))
TEMPERATURAS = {"perito": 0.0, "partes": 0.3, "juez": 0.1}
LLM_REINTENTOS_FORMATO = int(os.getenv("LLM_REINTENTOS_FORMATO", "2"))
# Veces que se le devuelve al Perito su informe si la cita literal o las cifras no están en el expediente (0: no verificar)
PERITO_REINTENTOS_VERIFICACION = int(os.getenv("PERITO_REINTENTOS_VERIFICACION", "2"))
# Exigir a las partes una cita literal del artículo que invocan, comprobada contra su texto (13-12).
# Apagado por defecto para poder medir el antes y el después; se enciende con VERIFICAR_CITA_ARTICULO=1.
VERIFICAR_CITA_ARTICULO = os.getenv("VERIFICAR_CITA_ARTICULO", "0") == "1"

# Caché en disco de las respuestas (útil al repetir benchmarks o demos).
LLM_CACHE = os.getenv("LLM_CACHE", "0") == "1"
CACHE_DIR = DATA_DIR / "cache"

# Presupuesto de contexto (el español ocupa ~3-3,5 caracteres por token; se usa 3 para ir del lado seguro).
CHARS_POR_TOKEN = 3.0
RESERVA_SALIDA_TOKENS = 1500  # la ventana (num_ctx) también cuenta lo que el modelo escribe

# Ingesta: el expediente puede ocupar como mucho ~45 % de la ventana; el resto es para matriz, artículos e instrucciones.
MAX_CHARS_EXPEDIENTE = int(
    os.getenv("MAX_CHARS_EXPEDIENTE", str(int((NUM_CTX - RESERVA_SALIDA_TOKENS) * CHARS_POR_TOKEN * 0.45)))
)

# Resultados de la evaluación del benchmark
RESULTADOS_DIR = DATA_DIR / "resultados"
