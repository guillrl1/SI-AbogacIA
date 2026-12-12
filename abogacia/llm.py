"""Cliente de modelos de lenguaje LOCALES (sin claves de API ni coste).

* ``OllamaBackend``: API HTTP de Ollama (``/api/chat``) con salida estructurada
  (``format`` = JSON Schema). Es el backend por defecto.
* ``OpenAICompatBackend``: cualquier servidor local con API compatible con OpenAI
  (LM Studio, llama.cpp ``llama-server``, vLLM, NVIDIA NIM...).
* ``FakeBackend``: respuestas guionizadas para los tests (no necesita ningún modelo).

``LLM.estructurado`` pide al modelo un JSON conforme a un esquema Pydantic. Si la
respuesta no valida, se la devuelve al modelo con la lista de errores (máx.
``reintentos_formato`` veces), de modo que los modelos pequeños puedan corregirse.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional, Protocol, TypeVar

import requests
from pydantic import BaseModel

from abogacia import config

log = logging.getLogger(__name__)

T = TypeVar("T")
Mensajes = list[dict[str, str]]


class LLMError(RuntimeError):
    """Fallo del modelo o del servidor (con un mensaje pensado para el usuario)."""


# ---------------------------------------------------------------------------
# Contabilidad de uso (tokens y tiempo)
# ---------------------------------------------------------------------------


@dataclass
class Uso:
    llamadas: int = 0
    cache_hits: int = 0
    tokens_prompt: int = 0
    tokens_salida: int = 0
    segundos: float = 0.0  # suma de tiempos de llamada (las llamadas en paralelo se solapan)
    por_rol: dict = field(default_factory=dict)  # rol -> {'llamadas', 'segundos'}
    avisos: list[str] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def sumar(self, tokens_prompt: int, tokens_salida: int, segundos: float, cache: bool = False, rol: str = "") -> None:
        with self._lock:
            self.llamadas += 1
            self.cache_hits += int(cache)
            self.tokens_prompt += tokens_prompt
            self.tokens_salida += tokens_salida
            self.segundos += segundos
            if rol:
                d = self.por_rol.setdefault(rol, {"llamadas": 0, "segundos": 0.0})
                d["llamadas"] += 1
                d["segundos"] = round(d["segundos"] + segundos, 2)

    def aviso(self, texto: str) -> None:
        with self._lock:
            if texto not in self.avisos:
                self.avisos.append(texto)

    def reiniciar(self) -> None:
        with self._lock:
            self.llamadas = self.cache_hits = self.tokens_prompt = self.tokens_salida = 0
            self.segundos = 0.0
            self.por_rol = {}
            self.avisos = []

    def como_dict(self) -> dict:
        return {
            "llamadas": self.llamadas,
            "cache_hits": self.cache_hits,
            "tokens_prompt": self.tokens_prompt,
            "tokens_salida": self.tokens_salida,
            "segundos_modelo": round(self.segundos, 2),
            "por_rol": {k: dict(v) for k, v in self.por_rol.items()},
        }


@dataclass
class Respuesta:
    texto: str
    tokens_prompt: int = 0
    tokens_salida: int = 0


# ---------------------------------------------------------------------------
# Backends
# ---------------------------------------------------------------------------


class Backend(Protocol):
    nombre: str

    def chat(
        self, modelo: str, mensajes: Mensajes, *, esquema: Optional[dict], temperatura: float, num_ctx: int
    ) -> Respuesta: ...

    def modelos(self) -> list[str]: ...


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


class OllamaBackend:
    nombre = "ollama"

    def __init__(self, url: Optional[str] = None, timeout: Optional[float] = None):
        self.url = (url or config.OLLAMA_URL).rstrip("/")
        self.timeout = timeout or config.LLM_TIMEOUT

    def _post(self, ruta: str, payload: dict) -> requests.Response:
        try:
            return requests.post(f"{self.url}{ruta}", json=payload, timeout=self.timeout)
        except requests.ConnectionError as e:
            raise LLMError(
                f"No se puede conectar con Ollama en {self.url}. ¿Está en marcha? "
                "Abre la aplicación de Ollama o ejecuta `ollama serve`."
            ) from e
        except requests.Timeout as e:
            raise LLMError(
                f"Ollama no respondió en {self.timeout:.0f} s. El modelo es demasiado grande para este "
                "equipo: prueba un perfil más ligero (PERFIL=ligero en .env)."
            ) from e

    def chat(self, modelo, mensajes, *, esquema, temperatura, num_ctx) -> Respuesta:
        payload: dict[str, Any] = {
            "model": modelo,
            "messages": mensajes,
            "stream": False,
            "options": {"temperature": temperatura, "num_ctx": num_ctx, "seed": config.LLM_SEED},
            "keep_alive": config.KEEP_ALIVE,
        }
        if esquema is not None:
            payload["format"] = esquema
        if modelo.lower().startswith("qwen3"):
            payload["think"] = False  # sin razonamiento largo: más rápido y JSON limpio
        r = self._post("/api/chat", payload)
        if r.status_code == 400 and "think" in payload and "think" in r.text.lower():
            payload.pop("think")
            r = self._post("/api/chat", payload)
        if r.status_code == 404:
            raise LLMError(f"El modelo '{modelo}' no está instalado. Ejecuta: ollama pull {modelo}")
        if r.status_code != 200:
            raise LLMError(f"Ollama devolvió HTTP {r.status_code}: {r.text[:300]}")
        datos = r.json()
        texto = _THINK.sub("", (datos.get("message") or {}).get("content", "")).strip()
        return Respuesta(texto, datos.get("prompt_eval_count", 0) or 0, datos.get("eval_count", 0) or 0)

    def modelos(self) -> list[str]:
        try:
            r = requests.get(f"{self.url}/api/tags", timeout=5)
            r.raise_for_status()
        except requests.RequestException as e:
            raise LLMError(f"No se puede conectar con Ollama en {self.url}.") from e
        return sorted(m["name"] for m in r.json().get("models", []))


class OpenAICompatBackend:
    """Servidor LOCAL con API compatible con OpenAI (LM Studio, llama.cpp, vLLM, NVIDIA NIM)."""

    nombre = "openai"

    MAX_INTENTOS = 5          # ante HTTP 429 y 5xx
    ESPERA_BASE = 2.0         # s; se duplica en cada intento
    ESPERA_MAX = 60.0         # tope de espera entre intentos (s)
    _MODOS = ("json_schema", "json_object", "ninguno")  # de más a menos estricto

    def __init__(self, url: Optional[str] = None, api_key: Optional[str] = None, timeout: Optional[float] = None):
        self.url = (url or config.LLM_URL).rstrip("/")
        self.cabeceras = {"Authorization": f"Bearer {api_key or config.LLM_API_KEY}"}
        self.timeout = timeout or config.LLM_TIMEOUT
        self._modo = 0  # índice en _MODOS; se recuerda el que funciona para no repetir el fallo

    @staticmethod
    def _formato(modo: str, esquema: dict) -> Optional[dict]:
        if modo == "json_schema":
            return {"type": "json_schema", "json_schema": {"name": "respuesta", "schema": esquema, "strict": True}}
        if modo == "json_object":
            return {"type": "json_object"}
        return None

    def _espera(self, r: requests.Response, intento: int) -> float:
        try:
            return min(float(r.headers["Retry-After"]), self.ESPERA_MAX)
        except (KeyError, ValueError):
            return min(self.ESPERA_BASE * 2**intento, self.ESPERA_MAX)

    def _enviar(self, payload: dict) -> requests.Response:
        """POST con reintentos y espera exponencial ante 429/5xx (respeta Retry-After)."""
        r = None
        for intento in range(self.MAX_INTENTOS):
            try:
                r = requests.post(f"{self.url}/chat/completions", json=payload, headers=self.cabeceras, timeout=self.timeout)
            except requests.RequestException as e:
                raise LLMError(f"No se puede conectar con el servidor de modelos en {self.url}.") from e
            if r.status_code != 429 and r.status_code < 500:
                return r
            if intento < self.MAX_INTENTOS - 1:
                espera = self._espera(r, intento)
                log.warning("HTTP %s del servidor de modelos; reintento %d/%d en %.1f s", r.status_code, intento + 1, self.MAX_INTENTOS - 1, espera)
                time.sleep(espera)
        raise LLMError(
            f"El servidor de modelos siguió devolviendo HTTP {r.status_code} tras {self.MAX_INTENTOS} intentos "
            f"(límite de uso o servicio caído): {r.text[:200]}"
        )

    def chat(self, modelo, mensajes, *, esquema, temperatura, num_ctx) -> Respuesta:
        payload: dict[str, Any] = {
            "model": modelo,
            "messages": mensajes,
            "temperature": temperatura,
            "seed": config.LLM_SEED,
            "stream": False,
        }
        while True:
            modo = self._MODOS[self._modo] if esquema is not None else "ninguno"
            formato = self._formato(modo, esquema) if esquema is not None else None
            payload["messages"] = mensajes
            if esquema is not None and modo != "json_schema":
                # Sin salida estructurada del servidor, el esquema debe ir en el propio prompt
                aviso = "\n\nResponde SOLO con un objeto JSON que cumpla este esquema JSON:\n" + json.dumps(esquema, ensure_ascii=False)
                payload["messages"] = [*mensajes[:-1], {**mensajes[-1], "content": mensajes[-1]["content"] + aviso}]
            if formato is not None:
                payload["response_format"] = formato
            else:
                payload.pop("response_format", None)
            r = self._enviar(payload)
            if r.status_code == 400 and formato is not None and self._modo < len(self._MODOS) - 1:
                # Salida estructurada no soportada: bajar un escalón (el esquema ya va en el prompt)
                log.warning("El servidor rechazó response_format=%s (HTTP 400); se prueba un modo menos estricto.", modo)
                self._modo += 1
                continue
            break
        if r.status_code != 200:
            raise LLMError(f"El servidor de modelos devolvió HTTP {r.status_code}: {r.text[:300]}")
        datos = r.json()
        texto = _THINK.sub("", datos["choices"][0]["message"].get("content") or "").strip()
        uso = datos.get("usage") or {}
        return Respuesta(texto, uso.get("prompt_tokens", 0), uso.get("completion_tokens", 0))

    def modelos(self) -> list[str]:
        try:
            r = requests.get(f"{self.url}/models", headers=self.cabeceras, timeout=5)
            r.raise_for_status()
        except requests.RequestException as e:
            raise LLMError(f"No se puede conectar con el servidor de modelos en {self.url}.") from e
        return sorted(m["id"] for m in r.json().get("data", []))


class FakeBackend:
    """Backend para tests: ``responder(modelo, mensajes, esquema) -> str`` (JSON o texto)."""

    nombre = "fake"

    def __init__(self, responder: Callable[[str, Mensajes, Optional[dict]], str], modelos: Optional[list[str]] = None):
        self.responder = responder
        self._modelos = modelos or ["fake"]
        self.llamadas: list[tuple[str, Mensajes, Optional[dict]]] = []
        self._lock = threading.Lock()

    def chat(self, modelo, mensajes, *, esquema, temperatura, num_ctx) -> Respuesta:
        with self._lock:
            self.llamadas.append((modelo, mensajes, esquema))
        texto = self.responder(modelo, mensajes, esquema)
        return Respuesta(texto, sum(len(m["content"]) for m in mensajes) // 4, len(texto) // 4)

    def modelos(self) -> list[str]:
        return list(self._modelos)


# ---------------------------------------------------------------------------
# Esquemas JSON para el modelo
# ---------------------------------------------------------------------------

_CLAVES_IGNORADAS = {"title", "pattern", "examples", "default", "$defs", "format"}


def esquema_para_llm(modelo: type[BaseModel]) -> dict:
    """JSON Schema de un modelo Pydantic apto para decodificación restringida.

    Resuelve los ``$ref`` en línea y quita las palabras clave que los motores de
    gramática (llama.cpp) no soportan bien (``pattern``, ``format``...). La
    validación estricta se hace después, en Python.
    """
    bruto = modelo.model_json_schema(mode="validation")
    defs = bruto.get("$defs", {})

    def limpiar(nodo: Any) -> Any:
        if isinstance(nodo, dict):
            if "$ref" in nodo:
                return limpiar(defs[nodo["$ref"].split("/")[-1]])
            return {k: limpiar(v) for k, v in nodo.items() if k not in _CLAVES_IGNORADAS}
        if isinstance(nodo, list):
            return [limpiar(v) for v in nodo]
        return nodo

    return limpiar(bruto)


def extraer_json(texto: str) -> Any:
    """Extrae un objeto JSON de la respuesta (admite bloques ```json y texto alrededor)."""
    t = texto.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.IGNORECASE)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    ini, fin = t.find("{"), t.rfind("}")
    if ini != -1 and fin > ini:
        try:
            return json.loads(t[ini : fin + 1])
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON mal formado: {e}") from e
    raise ValueError("La respuesta no contiene un objeto JSON.")


def _resumir_error(e: Exception) -> str:
    from pydantic import ValidationError

    if isinstance(e, ValidationError):
        partes = [f"{'.'.join(str(x) for x in err['loc']) or 'raíz'}: {err['msg']}" for err in e.errors()]
        return "; ".join(partes)[:700]
    return str(e)[:700]


# ---------------------------------------------------------------------------
# Cliente de alto nivel
# ---------------------------------------------------------------------------


class LLM:
    def __init__(
        self,
        backend: Backend,
        modelos: Optional[dict[str, str]] = None,
        *,
        cache: bool = config.LLM_CACHE,
        cache_dir: Path = config.CACHE_DIR,
        reintentos_formato: int = config.LLM_REINTENTOS_FORMATO,
        num_ctx: int = config.NUM_CTX,
    ):
        self.backend = backend
        self.modelos = modelos or {r: config.modelo_de(r) for r in ("perito", "partes", "juez")}
        self.cache = cache
        self.cache_dir = Path(cache_dir)
        self.reintentos_formato = reintentos_formato
        self.num_ctx = num_ctx
        self.uso = Uso()

    # --- llamada básica con caché ---------------------------------------

    def _llamar(self, rol: str, mensajes: Mensajes, esquema: Optional[dict]) -> str:
        modelo = self.modelos[rol]
        temperatura = config.TEMPERATURAS.get(rol, 0.2)
        ruta = None
        if self.cache:
            clave = hashlib.sha256(
                json.dumps([self.backend.nombre, modelo, mensajes, esquema, temperatura, self.num_ctx, config.LLM_SEED],
                           sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            ruta = self.cache_dir / f"{clave}.json"
            if ruta.exists():
                self.uso.sumar(0, 0, 0.0, cache=True, rol=rol)
                return json.loads(ruta.read_text(encoding="utf-8"))["texto"]

        estimados = sum(len(m["content"]) for m in mensajes) // 3
        if estimados > self.num_ctx * 0.9:
            aviso = (
                f"El mensaje ocupa ~{estimados} tokens y la ventana es de {self.num_ctx}: el modelo podría "
                "truncarlo. Sube NUM_CTX en .env o usa un expediente más corto."
            )
            log.warning(aviso)
            self.uso.aviso(aviso)

        inicio = time.perf_counter()
        resp = self.backend.chat(modelo, mensajes, esquema=esquema, temperatura=temperatura, num_ctx=self.num_ctx)
        self.uso.sumar(resp.tokens_prompt, resp.tokens_salida, time.perf_counter() - inicio, rol=rol)
        if ruta is not None and resp.texto:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(json.dumps({"texto": resp.texto}, ensure_ascii=False), encoding="utf-8")
        return resp.texto

    # --- salida estructurada con reintentos --------------------------------

    def estructurado(
        self,
        rol: str,
        sistema: str,
        usuario: str,
        esquema: type[BaseModel],
        convertir: Optional[Callable[[Any], T]] = None,
    ) -> T | Any:
        """Devuelve ``esquema`` validado (o ``convertir(objeto)`` si se indica).

        ``convertir`` puede lanzar ``ValueError`` con un mensaje comprensible: se le
        devuelve al modelo como feedback, igual que los errores de validación.
        """
        formato = esquema_para_llm(esquema)
        mensajes: Mensajes = [
            {"role": "system", "content": sistema},
            {"role": "user", "content": usuario},
        ]
        ultimo_error = ""
        for intento in range(self.reintentos_formato + 1):
            texto = self._llamar(rol, mensajes, formato)
            try:
                objeto = esquema.model_validate(extraer_json(texto))
                return convertir(objeto) if convertir else objeto
            except ValueError as e:
                ultimo_error = _resumir_error(e)
                log.info("Respuesta de %s no válida (intento %d): %s", rol, intento + 1, ultimo_error)
                mensajes = mensajes + [
                    {"role": "assistant", "content": texto or "(respuesta vacía)"},
                    {
                        "role": "user",
                        "content": "Tu respuesta anterior no es válida: "
                        f"{ultimo_error}\nResponde de nuevo SOLO con el JSON corregido.",
                    },
                ]
        raise LLMError(
            f"El modelo '{self.modelos[rol]}' ({rol}) no devolvió una respuesta válida tras "
            f"{self.reintentos_formato + 1} intentos. Último error: {ultimo_error}"
        )

    # --- utilidades -----------------------------------------------------------

    def presupuesto_chars(self) -> int:
        """Caracteres de prompt que caben en la ventana dejando sitio a la respuesta del modelo."""
        return int((self.num_ctx - config.RESERVA_SALIDA_TOKENS) * config.CHARS_POR_TOKEN)

    def modelos_instalados(self) -> list[str]:
        return self.backend.modelos()

    def comprobar(self) -> list[str]:
        """Lista de problemas (vacía si todo está listo): servidor caído o modelos sin instalar."""
        try:
            instalados = set(self.backend.modelos())
        except LLMError as e:
            return [str(e)]
        problemas = []
        for modelo in sorted(set(self.modelos.values())):
            if modelo not in instalados and f"{modelo}:latest" not in instalados:
                problemas.append(f"Falta el modelo '{modelo}': ejecuta `ollama pull {modelo}`")
        return problemas


def crear_backend() -> Backend:
    if config.LLM_BACKEND == "openai":
        return OpenAICompatBackend()
    return OllamaBackend()


def crear_llm(perfil: Optional[str] = None, modelos: Optional[dict[str, str]] = None, **kwargs) -> LLM:
    """LLM con el backend de ``.env`` y los modelos del perfil (``modelos`` los sobrescribe)."""
    base = {r: config.modelo_de(r, perfil) for r in ("perito", "partes", "juez")}
    base.update(modelos or {})
    return LLM(crear_backend(), base, **kwargs)
