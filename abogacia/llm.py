"""Cliente de modelos de lenguaje LOCALES (sin claves de API ni coste).

* ``OllamaBackend``: API HTTP de Ollama (``/api/chat``) con salida estructurada
  (``format`` = JSON Schema). Es el backend por defecto.
* ``OpenAICompatBackend``: cualquier servidor con API compatible con OpenAI: local (LM Studio,
  llama.cpp ``llama-server``, vLLM, NVIDIA NIM...) u opcional en la nube (Groq, Google AI Studio).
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


class LLMLimiteError(LLMError):
    """El modelo agotó su cuota (HTTP 429 que no se resuelve esperando). ``diario``: el límite es por día."""

    def __init__(self, mensaje: str, modelo: str = "", diario: bool = False):
        super().__init__(mensaje)
        self.modelo = modelo
        self.diario = diario


# Familias de modelo: el Juez debe ser de una familia distinta a la de Fiscal y Defensa («otro proveedor» del Acta).
_FAMILIAS = ("gpt-oss", "qwen", "llama", "gemma", "gemini", "mistral", "mixtral", "allam", "kimi", "deepseek", "glm",
             "phi", "nemotron", "claude", "command")


def familia(modelo: str) -> str:
    """Familia de un modelo por su nombre: 'openai/gpt-oss-120b' -> 'gpt-oss', 'qwen2.5:3b' -> 'qwen'."""
    nombre = modelo.lower().rsplit("/", 1)[-1]
    for f in _FAMILIAS:
        if nombre.startswith(f):
            return f
    return re.split(r"[-:._\d]", nombre, maxsplit=1)[0] or nombre


_LIMITE_DIARIO = re.compile(r"per day|\b[TR]PD\b|per_?day|PerDay", re.IGNORECASE)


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
    por_rol: dict = field(default_factory=dict)  # rol -> {'llamadas', 'segundos', 'tokens'}
    reintentos_formato: dict = field(default_factory=dict)  # rol -> respuestas que no validaron
    avisos: list[str] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def sumar(self, tokens_prompt: int, tokens_salida: int, segundos: float, cache: bool = False, rol: str = "", modelo: str = "") -> None:
        with self._lock:
            self.llamadas += 1
            self.cache_hits += int(cache)
            self.tokens_prompt += tokens_prompt
            self.tokens_salida += tokens_salida
            self.segundos += segundos
            if rol:
                d = self.por_rol.setdefault(rol, {"llamadas": 0, "segundos": 0.0, "tokens": 0})
                d["llamadas"] += 1
                d["segundos"] = round(d["segundos"] + segundos, 2)
                d["tokens"] = d.get("tokens", 0) + tokens_prompt + tokens_salida
                if modelo:  # qué modelo respondió de verdad (cambia si hay modelo de reserva)
                    ms = d.setdefault("modelos", {})
                    ms[modelo] = ms.get(modelo, 0) + 1

    def reintento_formato(self, rol: str) -> None:
        with self._lock:
            self.reintentos_formato[rol] = self.reintentos_formato.get(rol, 0) + 1

    def aviso(self, texto: str) -> None:
        with self._lock:
            if texto not in self.avisos:
                self.avisos.append(texto)

    def reiniciar(self) -> None:
        with self._lock:
            self.llamadas = self.cache_hits = self.tokens_prompt = self.tokens_salida = 0
            self.segundos = 0.0
            self.por_rol = {}
            self.reintentos_formato = {}
            self.avisos = []

    def como_dict(self) -> dict:
        return {
            "llamadas": self.llamadas,
            "cache_hits": self.cache_hits,
            "tokens_prompt": self.tokens_prompt,
            "tokens_salida": self.tokens_salida,
            "segundos_modelo": round(self.segundos, 2),
            "por_rol": {k: {**v, **({"modelos": dict(v["modelos"])} if "modelos" in v else {})} for k, v in self.por_rol.items()},
            "reintentos_formato": dict(self.reintentos_formato),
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
    """API compatible con OpenAI: servidor local (LM Studio, llama.cpp, vLLM, NIM) o, opcionalmente, Groq o
    Google AI Studio (Gemini)."""

    nombre = "openai"

    ESPERA_BASE = 2.0         # s; se duplica en cada intento
    ESPERA_MAX = 60.0         # tope de espera entre intentos (s)
    _MODOS = ("json_schema", "json_object", "ninguno")  # de más a menos estricto
    VACIOS_PARA_BAJAR = 2  # json_validate_failed sin nada generado, seguidos, para bajar de modo
    # Parámetros opcionales que se quitan si el servidor los rechaza con HTTP 400 (no todos los admiten).
    _OPCIONALES = ("seed", "reasoning_effort")
    _CABECERAS_LIMITE = (
        "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests",
        "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens",
    )

    def __init__(
        self,
        url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: Optional[float] = None,
        max_intentos: Optional[int] = None,
        reasoning_effort: Optional[str] = None,
    ):
        self.url = (url or config.LLM_URL).rstrip("/")
        self.cabeceras = {"Authorization": f"Bearer {api_key or config.LLM_API_KEY}"}
        self.timeout = timeout or config.LLM_TIMEOUT
        self.max_intentos = max(1, max_intentos or config.LLM_MAX_INTENTOS)
        self.reasoning_effort = config.LLM_REASONING_EFFORT if reasoning_effort is None else reasoning_effort
        # Nivel de salida estructurada que funciona, POR MODELO: que un modelo rechace json_schema no debe
        # degradar a los demás roles (antes era un solo valor para todo el backend).
        self._modos: dict[str, int] = {}
        self._quitados: set[str] = set()  # parámetros opcionales que el servidor ya rechazó
        self._vacios: dict[str, int] = {}  # modelo -> 400 json_validate_failed seguidos sin generar nada
        self.incidencias: list[str] = []  # 400 y límites vistos, para el informe (sin la clave)
        self._lock = threading.Lock()

    @property
    def _modo(self) -> int:  # compatibilidad: nivel más degradado entre los modelos usados
        return max(self._modos.values(), default=0)

    def _anotar(self, texto: str) -> None:
        with self._lock:
            if texto not in self.incidencias:
                self.incidencias.append(texto)

    @staticmethod
    def _formato(modo: str, esquema: dict) -> Optional[dict]:
        if modo == "json_schema":
            return {"type": "json_schema", "json_schema": {"name": "respuesta", "schema": _esquema_estricto(esquema), "strict": True}}
        if modo == "json_object":
            return {"type": "json_object"}
        return None

    @staticmethod
    def _cuerpo(r: requests.Response, n: int = 400) -> str:
        """Texto del error del servidor, recortado y en una línea (nunca contiene la clave: es la respuesta)."""
        return " ".join((r.text or "").split())[:n]

    def _espera(self, r: requests.Response, intento: int) -> float:
        """Segundos a esperar: Retry-After, o lo que diga el cuerpo (Groq: 'try again in 7.6s'; Gemini:
        'retryDelay': '37s'), o espera exponencial."""
        try:
            return min(float(r.headers["Retry-After"]), self.ESPERA_MAX)
        except (KeyError, ValueError):
            pass
        texto = r.text or ""
        m = re.search(r'retryDelay"?\s*:\s*"?(\d+(?:\.\d+)?)s', texto) or re.search(
            r"try again in (?:(\d+)m)?(\d+(?:\.\d+)?)s", texto, re.IGNORECASE
        )
        if m:
            if m.re.pattern.startswith("retryDelay"):
                segundos = float(m.group(1))
            else:
                segundos = 60 * float(m.group(1) or 0) + float(m.group(2))
            return min(segundos + 0.5, self.ESPERA_MAX)
        return min(self.ESPERA_BASE * 2**intento, self.ESPERA_MAX)

    def _limites(self, r: requests.Response) -> str:
        valores = [f"{k.removeprefix('x-ratelimit-')}={r.headers[k]}" for k in self._CABECERAS_LIMITE if k in r.headers]
        return ", ".join(valores)

    def _enviar(self, payload: dict) -> requests.Response:
        """POST con reintentos y espera ante 429/5xx (respeta Retry-After y el retraso indicado en el cuerpo)."""
        r = None
        for intento in range(self.max_intentos):
            try:
                r = requests.post(f"{self.url}/chat/completions", json=payload, headers=self.cabeceras, timeout=self.timeout)
            except requests.RequestException as e:
                raise LLMError(f"No se puede conectar con el servidor de modelos en {self.url}.") from e
            if r.status_code != 429 and r.status_code < 500:
                return r
            limites = self._limites(r)
            if r.status_code == 429:
                self._anotar(f"429 {payload.get('model')}: {limites or self._cuerpo(r, 160)}")
                if _LIMITE_DIARIO.search(r.text or ""):
                    # Cuota diaria agotada: esperar no sirve (Groq pide 10 minutos o más). Se avisa ya, para que
                    # LLM pase a un modelo de reserva si lo hay.
                    raise LLMLimiteError(
                        f"El modelo '{payload.get('model')}' agotó su cuota diaria (HTTP 429): {self._cuerpo(r, 600)}",
                        modelo=payload.get("model", ""), diario=True,
                    )
            if intento < self.max_intentos - 1:
                espera = self._espera(r, intento)
                log.warning(
                    "HTTP %s del servidor de modelos (%s); reintento %d/%d en %.1f s%s",
                    r.status_code, payload.get("model"), intento + 1, self.max_intentos - 1, espera,
                    f" | límites: {limites}" if limites else "",
                )
                time.sleep(espera)
        mensaje = (
            f"El servidor de modelos siguió devolviendo HTTP {r.status_code} tras {self.max_intentos} intentos "
            f"(límite de uso o servicio caído): {self._cuerpo(r, 600)}"
        )
        if r.status_code == 429:
            raise LLMLimiteError(mensaje, modelo=payload.get("model", ""))
        raise LLMError(mensaje)

    def chat(self, modelo, mensajes, *, esquema, temperatura, num_ctx) -> Respuesta:
        payload: dict[str, Any] = {
            "model": modelo,
            "messages": mensajes,
            "temperature": temperatura,
            "seed": config.LLM_SEED,
            "stream": False,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        while True:
            for p in self._quitados:
                payload.pop(p, None)
            nivel = self._modos.get(modelo, 0)
            modo = self._MODOS[nivel] if esquema is not None else "ninguno"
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
            if r.status_code == 400:
                cuerpo = self._cuerpo(r)
                texto = cuerpo.lower()
                rechazado = next((p for p in self._OPCIONALES if p in payload and p in texto), None)
                if rechazado:
                    log.warning("El servidor rechazó el parámetro '%s' (HTTP 400): %s. Se reintenta sin él.", rechazado, cuerpo)
                    self._anotar(f"400 {modelo}: sin '{rechazado}' ({cuerpo[:200]})")
                    with self._lock:
                        self._quitados.add(rechazado)
                    continue
                if "json_validate_failed" in texto:
                    # Groq: el servidor SÍ admite el esquema, pero lo que generó el modelo no lo cumple. No es motivo
                    # para bajar de modo: se devuelve lo generado y LLM.estructurado lo reintenta con el error (cuenta
                    # como reintento de formato).
                    try:
                        generado = (r.json().get("error") or {}).get("failed_generation") or ""
                    except ValueError:
                        generado = ""
                    log.warning("El modelo %s generó un JSON que no cumple el esquema (HTTP 400 json_validate_failed): %s",
                                modelo, cuerpo[:300])
                    with self._lock:
                        self._vacios[modelo] = self._vacios.get(modelo, 0) + 1 if not generado.strip() else 0
                        sin_salida = self._vacios[modelo] >= self.VACIOS_PARA_BAJAR
                    if sin_salida and formato is not None and nivel < len(self._MODOS) - 1:
                        # Un modelo flojo (p. ej. gpt-oss-20b) puede no generar nada bajo el esquema estricto: ahí
                        # reintentar en el mismo modo no sirve. Se baja un escalón solo para ese modelo.
                        log.warning("%s no generó nada %d veces seguidas con %s: se prueba un modo menos estricto.",
                                    modelo, self._vacios[modelo], modo)
                        self._anotar(f"400 {modelo}: sin salida con {modo} -> {self._MODOS[nivel + 1]}")
                        with self._lock:
                            self._modos[modelo] = max(self._modos.get(modelo, 0), nivel + 1)
                            self._vacios[modelo] = 0
                        continue
                    self._anotar(f"400 {modelo}: JSON generado no cumple el esquema (se reintenta)")
                    return Respuesta(generado, 0, 0)
                if formato is not None and nivel < len(self._MODOS) - 1:
                    # Salida estructurada no soportada: bajar un escalón (el esquema ya va en el prompt)
                    log.warning(
                        "El servidor rechazó response_format=%s para %s (HTTP 400): %s. Se prueba un modo menos estricto.",
                        modo, modelo, cuerpo,
                    )
                    self._anotar(f"400 {modelo}: {modo} -> {self._MODOS[nivel + 1]} ({cuerpo[:200]})")
                    with self._lock:
                        self._modos[modelo] = max(self._modos.get(modelo, 0), nivel + 1)
                    continue
            break
        if r.status_code != 200:
            raise LLMError(f"El servidor de modelos devolvió HTTP {r.status_code}: {self._cuerpo(r, 600)}")
        datos = r.json()
        texto = _THINK.sub("", datos["choices"][0]["message"].get("content") or "").strip()
        uso = datos.get("usage") or {}
        return Respuesta(texto, uso.get("prompt_tokens", 0) or 0, uso.get("completion_tokens", 0) or 0)

    def modelos(self) -> list[str]:
        try:
            r = requests.get(f"{self.url}/models", headers=self.cabeceras, timeout=5)
            r.raise_for_status()
        except requests.RequestException as e:
            raise LLMError(f"No se puede conectar con el servidor de modelos en {self.url}.") from e
        # Gemini devuelve los ids como "models/gemini-...": se quita el prefijo
        return sorted(m["id"].removeprefix("models/") for m in r.json().get("data", []))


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


_CLAVES_NO_ESTRICTAS = {"minLength", "maxLength", "minItems", "maxItems"}


def _esquema_estricto(nodo: Any) -> Any:
    """Copia del esquema para el modo ``strict`` (Groq, OpenAI): todo en ``required`` y sin propiedades extra."""
    if isinstance(nodo, list):
        return [_esquema_estricto(v) for v in nodo]
    if not isinstance(nodo, dict):
        return nodo
    # Las restricciones de longitud no se mandan en modo estricto (posible causa del HTTP 400 de Groq, B5);
    # Pydantic las sigue comprobando después, en Python.
    copia = {k: _esquema_estricto(v) for k, v in nodo.items() if k not in _CLAVES_NO_ESTRICTAS}
    if copia.get("type") == "object" and "properties" in copia:
        copia["required"] = list(copia["properties"])
        copia["additionalProperties"] = False
    return copia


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
        reservas: Optional[dict[str, list[str]]] = None,
    ):
        self.backend = backend
        self.modelos = dict(modelos or {r: config.modelo_de(r) for r in ("perito", "partes", "juez")})
        # Modelos de reserva por rol (MODELO_RESERVA_<ROL>): se usan cuando el modelo del rol agota su cuota.
        self.reservas = {r: list(v) for r, v in (reservas if reservas is not None else
                                                 {r: config.reservas_de(r) for r in self.modelos}).items()}
        self.agotados: set[str] = set()
        self.caso_actual: str = ""  # lo rellena el benchmark para anotar en qué caso ocurre un cambio
        self.cambios: list[dict] = []  # cambios de modelo en esta ejecución (para el informe)
        self._lock_modelos = threading.Lock()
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
                self.uso.sumar(0, 0, 0.0, cache=True, rol=rol, modelo=modelo)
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
        while True:
            try:
                resp = self.backend.chat(modelo, mensajes, esquema=esquema, temperatura=temperatura, num_ctx=self.num_ctx)
                break
            except LLMLimiteError as e:
                siguiente = self._pasar_a_reserva(rol, modelo, e)
                if siguiente is None:
                    raise
                modelo = siguiente
        self.uso.sumar(resp.tokens_prompt, resp.tokens_salida, time.perf_counter() - inicio, rol=rol, modelo=modelo)
        if ruta is not None and resp.texto:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(json.dumps({"texto": resp.texto}, ensure_ascii=False), encoding="utf-8")
        return resp.texto

    # --- modelos de reserva ----------------------------------------------------

    def _rival(self, rol: str) -> Optional[str]:
        """Rol cuya familia de modelo no puede coincidir con la de ``rol`` (Juez frente a partes)."""
        return {"juez": "partes", "partes": "juez"}.get(rol)

    def _pasar_a_reserva(self, rol: str, agotado: str, error: LLMLimiteError) -> Optional[str]:
        """Cambia el modelo de ``rol`` por su primera reserva válida; None si no queda ninguna.

        El cambio dura el resto de la ejecución (la cuota diaria no vuelve en minutos). Es seguro con Fiscal y
        Defensa en paralelo: si el otro hilo ya cambió el modelo, se usa el nuevo.
        """
        with self._lock_modelos:
            if self.modelos.get(rol) != agotado:
                return self.modelos.get(rol)
            self.agotados.add(agotado)
            rival = self._rival(rol)
            familia_rival = familia(self.modelos[rival]) if rival and rival in self.modelos else None
            for candidato in self.reservas.get(rol, []):
                if candidato in self.agotados or candidato == agotado:
                    continue
                if familia_rival and familia(candidato) == familia_rival:
                    log.warning("Reserva %s descartada para %s: misma familia que %s (%s).", candidato, rol, rival, familia_rival)
                    continue
                self.modelos[rol] = candidato
                motivo = "cuota diaria" if error.diario else "límite de uso"
                self.cambios.append({"rol": rol, "de": agotado, "a": candidato, "motivo": motivo,
                                 "caso": self.caso_actual, "hora": time.strftime("%H:%M:%S")})
                aviso = f"{rol}: {agotado} agotó su {motivo}; se sigue con {candidato}."
                log.warning(aviso)
                self.uso.aviso(aviso)
                return candidato
            aviso = (f"{rol}: {agotado} agotó su cuota y no queda ningún modelo de reserva válido"
                     + (f" (el Juez y las partes deben ser de familias distintas)" if rival else "") + ".")
            log.warning(aviso)
            self.uso.aviso(aviso)
            return None

    def avisos_de_diseno(self) -> list[str]:
        """Comprobaciones del diseño que no impiden ejecutar (se muestran como aviso)."""
        if "juez" in self.modelos and "partes" in self.modelos and familia(self.modelos["juez"]) == familia(self.modelos["partes"]):
            return [f"El Juez ({self.modelos['juez']}) es de la misma familia que Fiscal y Defensa "
                    f"({self.modelos['partes']}): el Acta pide un Juez de otro proveedor."]
        return []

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
                self.uso.reintento_formato(rol)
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
