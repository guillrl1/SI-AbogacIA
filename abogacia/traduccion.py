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
from dataclasses import dataclass, field
from typing import Optional

from abogacia import config
from abogacia.llm import LLMError, OllamaBackend
from abogacia.schemas import SentenciaJudicial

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
            salida = _pedir_lote(backend, modelo, [textos[i] for i in lote])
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
