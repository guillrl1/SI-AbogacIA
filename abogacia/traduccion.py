"""Traducción al inglés de la sentencia, solo para mostrarla (modelo LOCAL de Ollama).

* El razonamiento de los agentes se genera en español y es el texto que vale; esta traducción es una ayuda de lectura.
* Siempre va a Ollama local (``config.OLLAMA_URL``), aunque los agentes usen Groq u otro proveedor en la nube:
  traducir no gasta cuota ni envía la sentencia fuera del equipo.
* Solo se traducen TEXTOS. Nunca cambian: IDs de evidencia (E1...), IDs de artículo (art_234...), el fallo, el nivel de
  confianza, in dubio pro reo, las listas de citas ni el aviso legal. Si un texto traducido pierde algún ID o número del
  original, ese texto se queda en español.
* Nunca lanza: si Ollama no está, el modelo no está instalado o la respuesta no es válida, devuelve la sentencia original
  y un aviso (``ResultadoTraduccion.avisos`` y ``codigo``).

Variables de entorno (se leen en cada llamada): ``TRADUCCION_MODELO`` (por defecto ``gemma3:4b``) y
``TRADUCCION_ACTIVA`` (1 por defecto; 0 la desactiva).
"""

from __future__ import annotations

import json
import logging
import os
import re

import requests
from dataclasses import dataclass, field
from typing import Optional

from abogacia import config
from abogacia.llm import LLMError, OllamaBackend
from abogacia.schemas import Escrito, InformePericial, SentenciaJudicial

log = logging.getLogger(__name__)

MODELO_POR_DEFECTO = "gemma3:4b"
MAX_CHARS_LOTE = 3000   # caracteres de texto original por petición
MAX_TEXTOS_LOTE = 10    # textos por petición
REINTENTOS = 1          # reintentos por lote si la respuesta no es válida

ESQUEMA_SALIDA = {
    "type": "object",
    "properties": {"traducciones": {"type": "array", "items": {"type": "string"}}},
    "required": ["traducciones"],
}

GLOSARIO = {
    "sentencia": "judgment",
    "hechos probados": "proven facts",
    "hechos no probados": "facts not proven",
    "fundamentos de derecho": "legal grounds",
    "Ministerio Fiscal": "Public Prosecutor",
    "Fiscal": "Prosecutor",
    "defensa": "defence",
    "acusado": "defendant",
    "denunciante": "complainant",
    "atenuante": "mitigating circumstance",
    "agravante": "aggravating circumstance",
    "eximente": "exemption from criminal liability",
    "pena": "sentence / penalty",
    "prisión": "imprisonment",
    "multa": "fine",
    "absolución": "acquittal",
    "condena": "conviction",
    "dolo": "criminal intent",
    "autoría": "perpetration",
    "prueba indiciaria": "circumstantial evidence",
    "Código Penal": "Spanish Criminal Code",
    "in dubio pro reo": "in dubio pro reo (se deja en latín)",
}

_ID_EVIDENCIA = re.compile(r"\bE[1-9]\d*\b")
_ID_ARTICULO = re.compile(r"\bart_\d{1,3}(?:_[a-z]+)?\b")
_NUMERO = re.compile(r"\d+")


_ETIQUETA = "noxlate"
# El folio va primero: es una referencia, como E1 o art_234, y el código la usa para comprobar
# las citas (`folios_de_fuente`). Traducido sale «Exhibit 1» aquí y «Page 1» allá, y deja de casar
# con lo que dice la matriz de evidencias.
_RE_PROTEGIDO = re.compile(
    rf"[Ff]olios?\s+\d+|{_ID_EVIDENCIA.pattern}|{_ID_ARTICULO.pattern}|\d+(?:[.,]\d+)*(?:\s?[%€])?"
)


def proteger(texto: str) -> str:
    """Envuelve IDs, cifras e importes en una etiqueta que DeepL no traduce (tag_handling=xml).

    Es la diferencia con un modelo generativo: aquí no se confía en que respete los
    identificadores, se le impide tocarlos.
    """
    escapado = texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return _RE_PROTEGIDO.sub(lambda m: f"<{_ETIQUETA}>{m.group(0)}</{_ETIQUETA}>", escapado)


def desproteger(texto: str) -> str:
    sin_etiquetas = texto.replace(f"<{_ETIQUETA}>", "").replace(f"</{_ETIQUETA}>", "")
    return sin_etiquetas.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


@dataclass
class ResultadoTraduccion:
    sentencia: SentenciaJudicial          # la traducida (o la original si no se tradujo nada)
    traducida: bool = False               # True si al menos un texto se tradujo
    modelo: str = ""
    avisos: list[str] = field(default_factory=list)   # mensajes claros para el usuario (en español)
    codigo: str = ""                      # "", "desactivada", "ollama", "modelo", "formato", "otro"
    textos_total: int = 0
    textos_traducidos: int = 0
    textos_conservados: list[str] = field(default_factory=list)  # originales que se dejaron en español


def modelo_traduccion() -> str:
    return os.getenv("TRADUCCION_MODELO", "").strip() or MODELO_POR_DEFECTO


def motor_traduccion() -> str:
    """Motor de traducción: "ollama" (modelo local, por defecto) o "deepl"."""
    return os.getenv("TRADUCCION_MOTOR", "ollama").strip().lower() or "ollama"


def deepl_api_key() -> str:
    return os.getenv("DEEPL_API_KEY", "").strip()


def deepl_url() -> str:
    """Las claves gratuitas acaban en «:fx» y usan otro servidor."""
    base = "https://api-free.deepl.com" if deepl_api_key().endswith(":fx") else "https://api.deepl.com"
    return os.getenv("DEEPL_URL", base).rstrip("/") + "/v2/translate"


def traduccion_activa() -> bool:
    return os.getenv("TRADUCCION_ACTIVA", "1").strip().lower() not in {"0", "false", "no", "off", ""}


def _prompt_sistema() -> str:
    glosario = "\n".join(f"- {es} -> {en}" for es, en in GLOSARIO.items())
    return (
        "You are a legal translator (Spanish to English) for Spanish criminal-court documents.\n"
        "You receive a JSON object {\"textos\": [...]} with Spanish texts. Reply ONLY with a JSON object "
        "{\"traducciones\": [...]} with exactly the same number of items, in the same order, each one the English "
        "translation of the text at the same position.\n"
        "Rules:\n"
        "- Translate faithfully. Do not add, remove, summarise or explain anything.\n"
        "- Keep unchanged, character for character, every identifier such as E1, E2, art_234, art_31_bis, and every "
        "number, date and amount.\n"
        "- Do not translate the names of laws or articles (e.g. 'art. 234.1 CP', 'Código Penal' only as "
        "'Spanish Criminal Code' when it refers to the code in general).\n"
        "- Use this glossary:\n" + glosario
    )


def _firma(texto: str) -> tuple[list[str], list[str], list[str]]:
    return (sorted(_ID_EVIDENCIA.findall(texto)), sorted(_ID_ARTICULO.findall(texto)), sorted(_NUMERO.findall(texto)))


def conserva_ids(original: str, traducido: str) -> bool:
    """True si todos los IDs (evidencias y artículos) y números del original siguen en la traducción."""
    for a, b in zip(_firma(original), _firma(traducido)):
        restante = list(b)
        for x in a:
            if x in restante:
                restante.remove(x)
            else:
                return False
    return True


def _lotes(textos: list[str]) -> list[list[int]]:
    lotes: list[list[int]] = []
    actual: list[int] = []
    chars = 0
    for i, tx in enumerate(textos):
        if actual and (chars + len(tx) > MAX_CHARS_LOTE or len(actual) >= MAX_TEXTOS_LOTE):
            lotes.append(actual)
            actual, chars = [], 0
        actual.append(i)
        chars += len(tx)
    if actual:
        lotes.append(actual)
    return lotes


def _pedir_lote(backend: OllamaBackend, modelo: str, textos: list[str]) -> Optional[list[str]]:
    """Traducciones del lote, o None si la respuesta no es válida tras los reintentos. Propaga LLMError."""
    mensajes = [
        {"role": "system", "content": _prompt_sistema()},
        {"role": "user", "content": json.dumps({"textos": textos}, ensure_ascii=False)},
    ]
    for _ in range(1 + REINTENTOS):
        r = backend.chat(modelo, mensajes, esquema=ESQUEMA_SALIDA, temperatura=0.0, num_ctx=config.NUM_CTX)
        try:
            datos = json.loads(r.texto)
            lista = datos["traducciones"] if isinstance(datos, dict) else None
        except (ValueError, KeyError, TypeError):
            lista = None
        if isinstance(lista, list) and len(lista) == len(textos) and all(isinstance(x, str) and x.strip() for x in lista):
            return [x.strip() for x in lista]
        log.warning("Traducción: respuesta no válida (%s elementos, se esperaban %s).",
                    len(lista) if isinstance(lista, list) else "?", len(textos))
    return None


def _pedir(backend: OllamaBackend, modelo: str, textos: list[str]) -> Optional[list[str]]:
    """Traduce un lote con el motor configurado. Único punto que habla con el exterior."""
    if motor_traduccion() == "deepl":
        return _pedir_lote_deepl(textos)
    return _pedir_lote(backend, modelo, textos)


def _pedir_lote_deepl(textos: list[str], enviar=None) -> Optional[list[str]]:
    """Traducciones del lote con DeepL, o None si la respuesta no sirve. ``enviar`` se inyecta en los tests."""
    clave = deepl_api_key()
    if not clave:
        log.warning("Traducción: falta DEEPL_API_KEY en el entorno.")
        return None
    datos = {
        "text": [proteger(t) for t in textos],
        "source_lang": "ES",
        "target_lang": "EN-GB",
        "tag_handling": "xml",
        "ignore_tags": [_ETIQUETA],
        "preserve_formatting": True,
    }
    enviar = enviar or _enviar_deepl
    try:
        respuesta = enviar(deepl_url(), clave, datos)
    except Exception as e:  # red, tiempo de espera, 456 (cuota agotada)...
        log.warning("Traducción: DeepL no respondió (%s).", e)
        return None
    traducciones = (respuesta or {}).get("translations")
    if not isinstance(traducciones, list) or len(traducciones) != len(textos):
        log.warning("Traducción: DeepL devolvió %s elementos, se esperaban %s.",
                    len(traducciones) if isinstance(traducciones, list) else "?", len(textos))
        return None
    salida = [desproteger(str(t.get("text", ""))).strip() for t in traducciones]
    return salida if all(salida) else None


def _enviar_deepl(url: str, clave: str, datos: dict) -> dict:
    r = requests.post(url, headers={"Authorization": f"DeepL-Auth-Key {clave}"}, json=datos,
                      timeout=config.LLM_TIMEOUT)
    r.raise_for_status()
    return r.json()


def etiqueta_motor(modelo: Optional[str] = None) -> str:
    """Lo que se enseña al usuario como origen de la traducción."""
    return "DeepL" if motor_traduccion() == "deepl" else (modelo or modelo_traduccion())


def _codigo_error(e: LLMError) -> str:
    msg = str(e)
    if "no está instalado" in msg:
        return "modelo"
    if "No se puede conectar" in msg or "no respondió" in msg:
        return "ollama"
    return "otro"


def traducir_sentencia(
    sentencia: SentenciaJudicial, modelo: Optional[str] = None, backend: Optional[OllamaBackend] = None
) -> ResultadoTraduccion:
    """Copia de ``sentencia`` con los textos en inglés. No modifica la original ni lanza excepciones."""
    modelo = modelo or modelo_traduccion()
    res = ResultadoTraduccion(sentencia=sentencia, modelo=modelo)
    if not traduccion_activa():
        res.codigo = "desactivada"
        res.avisos.append("La traducción está desactivada (TRADUCCION_ACTIVA=0).")
        return res

    # 1) Recoger todos los textos traducibles, con su posición.
    textos: list[str] = []
    destinos: list[tuple] = []  # (campo, índice, subcampo/lista)

    def añadir(tx: Optional[str], destino: tuple) -> None:
        if tx and tx.strip():
            textos.append(tx)
            destinos.append(destino)

    for i, h in enumerate(sentencia.hechos_probados):
        añadir(h.descripcion, ("hp", i))
    for i, h in enumerate(sentencia.hechos_no_probados):
        añadir(h.descripcion, ("hnp_d", i))
        añadir(h.motivo, ("hnp_m", i))
    for i, f in enumerate(sentencia.fundamentos_de_derecho):
        añadir(f.texto, ("fd", i))
    v = sentencia.valoracion_argumentos
    for lista in ("fiscal_aceptados", "fiscal_rechazados", "defensa_aceptados", "defensa_rechazados"):
        for i, tx in enumerate(getattr(v, lista)):
            añadir(tx, ("val", lista, i))
    añadir(sentencia.pena_impuesta, ("pena",))
    res.textos_total = len(textos)
    if not textos:
        return res

    # 2) Traducir por lotes.
    backend = backend or OllamaBackend(url=config.OLLAMA_URL)
    traducidos: list[Optional[str]] = [None] * len(textos)
    try:
        for lote in _lotes(textos):
            salida = _pedir(backend, modelo, [textos[i] for i in lote])
            if salida is None:
                res.codigo = res.codigo or "formato"
                res.avisos.append(
                    f"El modelo '{modelo}' no devolvió una traducción válida para {len(lote)} texto(s): se muestran en español."
                )
                continue
            for i, tr in zip(lote, salida):
                traducidos[i] = tr
    except LLMError as e:
        res.codigo = _codigo_error(e)
        res.avisos = [f"No se pudo traducir la sentencia: {e}"]
        res.textos_conservados = list(textos)
        return res

    # 3) Validar IDs y números: un texto que pierde alguno se queda en español.
    finales: list[str] = []
    perdieron_id = False
    for original, tr in zip(textos, traducidos):
        if tr is not None and conserva_ids(original, tr):
            finales.append(tr)
            res.textos_traducidos += 1
        else:
            finales.append(original)
            res.textos_conservados.append(original)
            perdieron_id = perdieron_id or tr is not None
    if perdieron_id:
        res.codigo = res.codigo or "ids"
        res.avisos.append("Algunos textos se dejaron en español porque la traducción perdía un identificador o un número.")

    if res.textos_traducidos == 0:
        return res

    # 4) Construir la copia (model_copy no revalida: el aviso fijo y el fallo no se tocan).
    nueva = sentencia.model_copy(deep=True)
    for (campo, *pos), tx in zip(destinos, finales):
        if campo == "hp":
            nueva.hechos_probados[pos[0]].descripcion = tx
        elif campo == "hnp_d":
            nueva.hechos_no_probados[pos[0]].descripcion = tx
        elif campo == "hnp_m":
            nueva.hechos_no_probados[pos[0]].motivo = tx
        elif campo == "fd":
            nueva.fundamentos_de_derecho[pos[0]].texto = tx
        elif campo == "val":
            getattr(nueva.valoracion_argumentos, pos[0])[pos[1]] = tx
        elif campo == "pena":
            nueva.pena_impuesta = tx
    res.sentencia = nueva
    res.traducida = True
    return res


# ---------------------------------------------------------------------------------------------------------------------
# Todo lo que escriben los agentes (informe del Perito, escritos, consultas y sentencia), en una sola pasada
# ---------------------------------------------------------------------------------------------------------------------


@dataclass
class ResultadoTraduccionEstado:
    """Versión inglesa de lo que se muestra de un juicio. Las ``cita`` del Perito NO se traducen: son texto literal del folio."""

    sentencia: SentenciaJudicial
    informe: Optional[InformePericial] = None
    fiscal: Optional[Escrito] = None
    defensa: Optional[Escrito] = None
    consultas: dict = field(default_factory=dict)  # rol -> consultas al Código Penal
    validaciones: list = field(default_factory=list)  # intentos de las partes con los escritos que fallaron, traducidos
    traducida: bool = False
    modelo: str = ""
    avisos: list[str] = field(default_factory=list)
    codigo: str = ""                      # "", "desactivada", "ollama", "modelo", "formato", "ids", "otro"
    textos_total: int = 0
    textos_traducidos: int = 0
    textos_conservados: list[str] = field(default_factory=list)


def _traducir_lista(backend: OllamaBackend, modelo: str, textos: list[str]):
    """(finales, nº traducidos, conservados, avisos, código). Un texto que pierde un ID o un número se queda en español."""
    traducidos: list[Optional[str]] = [None] * len(textos)
    avisos: list[str] = []
    codigo = ""
    try:
        for lote in _lotes(textos):
            salida = _pedir(backend, modelo, [textos[i] for i in lote])
            if salida is None:
                codigo = codigo or "formato"
                avisos.append(f"El modelo '{modelo}' no devolvió una traducción válida para {len(lote)} texto(s): se muestran en español.")
                continue
            for i, tr in zip(lote, salida):
                traducidos[i] = tr
    except LLMError as e:
        return list(textos), 0, list(textos), [f"No se pudo traducir: {e}"], _codigo_error(e)
    finales: list[str] = []
    conservados: list[str] = []
    n = 0
    perdieron_id = False
    for original, tr in zip(textos, traducidos):
        if tr is not None and conserva_ids(original, tr):
            finales.append(tr)
            n += 1
        else:
            finales.append(original)
            conservados.append(original)
            perdieron_id = perdieron_id or tr is not None
    if perdieron_id:
        codigo = codigo or "ids"
        avisos.append("Algunos textos se dejaron en español porque la traducción perdía un identificador o un número.")
    return finales, n, conservados, avisos, codigo


@dataclass
class ResultadoTextos:
    """Lo que hay que mostrar para cada texto original. No modifica nada del dominio."""

    mapa: dict          # original -> lo que se pinta (traducido, o el propio original si no se pudo)
    traducidos: int = 0
    avisos: list = field(default_factory=list)
    codigo: str = ""

    def __call__(self, texto):
        """``t(texto)`` devuelve lo que se muestra; si no se conoce, el original."""
        return self.mapa.get(texto, texto) if texto else texto


def traducir_textos(
    textos, modelo: Optional[str] = None, backend: Optional[OllamaBackend] = None
) -> ResultadoTextos:
    """Traduce textos sueltos **para mostrarlos**: capa de presentación, no toca el estado del juicio.

    Devuelve un mapa original -> texto a pintar. Los repetidos se mandan una sola vez y los que
    pierden un identificador o una cifra se quedan en español, como en el resto del módulo.
    """
    unicos = list(dict.fromkeys(t for t in textos if t and t.strip()))
    if not unicos:
        return ResultadoTextos(mapa={})
    if not traduccion_activa():
        return ResultadoTextos(mapa={t: t for t in unicos}, codigo="desactivada",
                               avisos=["La traducción está desactivada (TRADUCCION_ACTIVA=0)."])
    modelo = modelo or modelo_traduccion()
    backend = backend or OllamaBackend(url=config.OLLAMA_URL)
    finales, n, _conservados, avisos, codigo = _traducir_lista(backend, modelo, unicos)
    return ResultadoTextos(mapa=dict(zip(unicos, finales)), traducidos=n, avisos=avisos, codigo=codigo)


def traducir_estado(estado: dict, modelo: Optional[str] = None, backend: Optional[OllamaBackend] = None) -> ResultadoTraduccionEstado:
    """Copia de ``informe_pericial``, ``escrito_fiscal``, ``escrito_defensa``, ``consultas_legales`` y ``sentencia`` con los
    textos en inglés. No modifica nada del estado ni lanza excepciones. Va siempre a Ollama local."""
    modelo = modelo or modelo_traduccion()
    sentencia = estado["sentencia"]
    res = ResultadoTraduccionEstado(
        sentencia=sentencia, informe=estado.get("informe_pericial"), fiscal=estado.get("escrito_fiscal"),
        defensa=estado.get("escrito_defensa"), validaciones=list(estado.get("validaciones") or []), consultas={k: list(v) for k, v in (estado.get("consultas_legales") or {}).items()},
        modelo=modelo,
    )
    if not traduccion_activa():
        res.codigo = "desactivada"
        res.avisos.append("La traducción está desactivada (TRADUCCION_ACTIVA=0).")
        return res

    informe = res.informe.model_copy(deep=True) if res.informe else None
    fiscal = res.fiscal.model_copy(deep=True) if res.fiscal else None
    defensa = res.defensa.model_copy(deep=True) if res.defensa else None
    nueva = sentencia.model_copy(deep=True)
    consultas = {k: list(v) for k, v in res.consultas.items()}
    # Solo los intentos que fallaron: el último intento válido es el escrito final, que ya se traduce aparte
    validaciones = [v.model_copy(deep=True) if (v.escrito is not None and v.errores) else v for v in res.validaciones]

    destinos: list[tuple] = []  # (contenedor, clave): lista -> índice; modelo -> atributo

    def leer(c, k):
        return c[k] if isinstance(c, (list, dict)) else getattr(c, k)

    def poner(c, k, v) -> None:
        if isinstance(c, (list, dict)):
            c[k] = v
        else:
            setattr(c, k, v)

    def reg(c, k) -> None:
        tx = leer(c, k)
        if isinstance(tx, str) and tx.strip():
            destinos.append((c, k))

    if informe:
        for i in range(len(informe.hechos)):
            reg(informe.hechos, i)
        for e in informe.evidencias:
            reg(e, "descripcion")  # la cita NO: es el texto literal del folio
    for escrito in (fiscal, defensa):
        if escrito:
            reg(escrito, "pretension")
            reg(escrito, "pena_solicitada")
            for a in escrito.argumentos:
                reg(a, "texto")
    for lista in consultas.values():
        for i in range(len(lista)):
            reg(lista, i)
    for v in validaciones:
        if v.escrito is not None and v.errores:
            reg(v.escrito, "pretension")
            reg(v.escrito, "pena_solicitada")
            for a in v.escrito.argumentos:
                reg(a, "texto")
    for h in nueva.hechos_probados:
        reg(h, "descripcion")
    for h in nueva.hechos_no_probados:
        reg(h, "descripcion")
        reg(h, "motivo")
    for f in nueva.fundamentos_de_derecho:
        reg(f, "texto")
    v = nueva.valoracion_argumentos
    for nombre in ("fiscal_aceptados", "fiscal_rechazados", "defensa_aceptados", "defensa_rechazados"):
        lista = getattr(v, nombre)
        for i in range(len(lista)):
            reg(lista, i)
    reg(nueva, "pena_impuesta")

    textos = [leer(c, k) for c, k in destinos]
    res.textos_total = len(textos)
    if not textos:
        return res
    finales, n, conservados, avisos, codigo = _traducir_lista(backend or OllamaBackend(url=config.OLLAMA_URL), modelo, textos)
    res.textos_traducidos, res.textos_conservados, res.avisos, res.codigo = n, conservados, avisos, codigo
    if n == 0:
        return res
    for (c, k), tx in zip(destinos, finales):
        poner(c, k, tx)
    res.informe, res.fiscal, res.defensa, res.sentencia, res.consultas = informe, fiscal, defensa, nueva, consultas
    res.validaciones = validaciones
    res.traducida = True
    return res
