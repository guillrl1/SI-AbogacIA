"""Esquemas que ve el LLM (laxos) y conversión a los esquemas estrictos del dominio.

Separar ambos permite (1) no pedir al modelo campos que calcula el código (IDs de
evidencia, ``id_caso``, ``aviso``, ``verificado_rag``) y (2) normalizar y comprobar
sus citas antes de construir el modelo estricto.
"""

from __future__ import annotations

from typing import Callable, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from abogacia.agentes.citas import normalizar_articulos, normalizar_evidencias
from abogacia.schemas import (
    Argumento,
    Escrito,
    Evidencia,
    Fallo,
    FundamentoDerecho,
    HechoNoProbado,
    HechoProbado,
    InformePericial,
    NivelConfianza,
    SentenciaJudicial,
    ValoracionArgumentos,
    Favorece,
    TipoEvidencia,
)


class ModeloLLM(BaseModel):
    model_config = ConfigDict(extra="ignore", use_enum_values=True)


# Topes que el modo estricto de Groq no transmite (quita maxItems/minLength del esquema): se
# aplican al convertir, recortando o descartando, en vez de invalidar la respuesta entera.
MIN_TEXTO_ARGUMENTO = 3
MAX_CONSULTAS = 5
MAX_ARGUMENTOS_REPLICA = 3


# --- Perito ---------------------------------------------------------------------------


class EvidenciaLLM(ModeloLLM):
    tipo: TipoEvidencia
    descripcion: str = Field(min_length=3, description="Qué dice la prueba, incluidas sus limitaciones.")
    fuente: str = Field(min_length=1, description="Folio donde aparece, p. ej. 'folio 4'.")
    # favorece: Favorece  # OCULTO (12-12): el Perito no valora; ya no se le pide (ver schemas.Evidencia)
    cita: str = Field(
        min_length=3,
        description="Fragmento copiado LITERALMENTE del folio de la fuente (unas 5 a 30 palabras); usa «...» para saltar texto.",
    )


class InformeLLM(ModeloLLM):
    hechos: list[str] = Field(min_length=1, description="Hechos objetivos extraídos del expediente.")
    evidencias: list[EvidenciaLLM] = Field(min_length=1, description="Una entrada por cada prueba distinta.")


def a_informe(i: InformeLLM, id_caso: str) -> InformePericial:
    # OCULTO (12-12): antes se pasaba también favorece=e.favorece a Evidencia(...)
    evidencias = [
        Evidencia(id=f"E{n}", tipo=e.tipo, descripcion=e.descripcion.strip(), fuente=e.fuente.strip(), cita=e.cita.strip().strip('«»"\' ').replace('\\"', '"'))
        for n, e in enumerate(i.evidencias, start=1)
    ]
    return InformePericial(id_caso=id_caso, hechos=[h.strip() for h in i.hechos if h.strip()] or ["(sin hechos)"], evidencias=evidencias)


# --- Fiscal y Defensor -----------------------------------------------------------------


class ConsultasLLM(ModeloLLM):
    consultas: list[str] = Field(
        min_length=1,
        description="Consultas al Código Penal en lenguaje jurídico; como mucho 5 (las de más se descartan).",
    )


class ArgumentoLLM(ModeloLLM):
    texto: str = Field(description="El razonamiento, en una o dos frases.")
    evidencias: list[str] = Field(default_factory=list, description="IDs de la matriz que respaldan el argumento: E1, E2...")
    articulos: list[str] = Field(default_factory=list, description="IDs de artículos del Código Penal: art_234, art_31_bis...")
    replica: bool = Field(default=False, description="true solo si es un argumento de réplica (al corregir, se mantiene).")
    cita_articulo: Optional[str] = Field(
        default=None,
        description="Fragmento copiado LITERALMENTE del artículo citado que sostiene el argumento; null si no se pide.",
    )


class EscritoLLM(ModeloLLM):
    pretension: str = Field(min_length=3, description="Qué pide la parte.")
    pena_solicitada: Optional[str] = Field(default=None, description="Pena que solicita (solo el Fiscal); null si no aplica.")
    argumentos: list[ArgumentoLLM] = Field(min_length=1)


class ReplicaLLM(ModeloLLM):
    argumentos: list[ArgumentoLLM] = Field(
        min_length=1, description="1 o 2 argumentos de réplica; como mucho 3 (los de más se descartan)."
    )


def con_texto(a: ArgumentoLLM) -> bool:
    """¿El argumento trae razonamiento? (13-12) Antes «texto» tenía min_length, y un argumento vacío
    invalidaba el escrito entero, con sus argumentos buenos, y obligaba a repetir la llamada."""
    return len(a.texto.strip()) >= MIN_TEXTO_ARGUMENTO


def _a_argumento(a: ArgumentoLLM, es_replica: bool = False) -> Argumento:
    return Argumento(
        texto=a.texto.strip(),
        evidencias=normalizar_evidencias(a.evidencias),
        articulos=normalizar_articulos(a.articulos),
        es_replica=es_replica or a.replica,
        cita_articulo=(a.cita_articulo or "").strip().strip('«»"\' ') or None,
    )


def _vacio_a_none(texto: Optional[str]) -> Optional[str]:
    if texto is None:
        return None
    t = texto.strip()
    return None if t.lower() in {"", "null", "none", "ninguna", "ninguno", "n/a", "no aplica", "-"} else t


def a_escrito(e: EscritoLLM, rol: str, id_caso: str) -> Escrito:
    pena = _vacio_a_none(e.pena_solicitada) if rol == "FISCAL" else None
    argumentos = [_a_argumento(a) for a in e.argumentos if con_texto(a)]
    if not argumentos:
        raise ValueError(
            "Ningún argumento trae razonamiento. Cada argumento necesita una o dos frases en «texto»."
        )
    return Escrito(
        rol=rol, id_caso=id_caso, pretension=e.pretension.strip(), pena_solicitada=pena,
        argumentos=argumentos,
    )


def anadir_replica(escrito: Escrito, replica: ReplicaLLM) -> Escrito:
    utiles = [a for a in replica.argumentos if con_texto(a)][:MAX_ARGUMENTOS_REPLICA]
    nuevos = [_a_argumento(a, es_replica=True) for a in utiles]
    return escrito.model_copy(update={"argumentos": [*escrito.argumentos, *nuevos]})


# --- Juez -------------------------------------------------------------------------------


class HechoProbadoLLM(ModeloLLM):
    descripcion: str = Field(min_length=3)
    evidencias: list[str] = Field(default_factory=list, description="IDs de la matriz que acreditan el hecho.")


class FundamentoLLM(ModeloLLM):
    texto: str = Field(min_length=3)
    articulos: list[str] = Field(default_factory=list, description="IDs de artículos aplicados (art_234...).")


class SentenciaLLM(ModeloLLM):
    hechos_probados: list[HechoProbadoLLM]
    hechos_no_probados: list[HechoNoProbado] = Field(default_factory=list)
    fundamentos_de_derecho: list[FundamentoLLM] = Field(min_length=1)
    valoracion_argumentos: ValoracionArgumentos
    fallo: Fallo
    pena_impuesta: Optional[str] = Field(default=None, description="Obligatoria si CULPABLE; null si NO_CULPABLE.")
    aplicacion_in_dubio_pro_reo: bool
    nivel_de_confianza: NivelConfianza


def a_sentencia(
    s: SentenciaLLM, id_caso: str, ids_evidencias: set[str], existe_articulo: Callable[[str], bool]
) -> SentenciaJudicial:
    """Construye la sentencia estricta. Lanza ``ValueError`` con un texto útil para que el modelo corrija.

    ``verificado_rag`` NO lo decide el modelo: se calcula comprobando cada artículo contra el índice.
    """
    problemas: list[str] = []
    probados: list[HechoProbado] = []
    for h in s.hechos_probados:
        ids = normalizar_evidencias(h.evidencias)
        malos = [i for i in ids if i not in ids_evidencias]
        if not ids or malos:
            problemas.append(
                f"El hecho probado «{h.descripcion[:60]}» cita evidencias inexistentes {malos or h.evidencias}; "
                f"las válidas son {sorted(ids_evidencias, key=lambda x: int(x[1:]))}."
            )
        else:
            probados.append(HechoProbado(descripcion=h.descripcion.strip(), evidencias=ids))

    fundamentos: list[FundamentoDerecho] = []
    for f in s.fundamentos_de_derecho:
        arts = normalizar_articulos(f.articulos)
        inexistentes = [a for a in arts if not existe_articulo(a)]
        if inexistentes:
            problemas.append(f"Citas artículos que no existen o están derogados: {inexistentes}. Usa solo los artículos proporcionados.")
        fundamentos.append(
            FundamentoDerecho(texto=f.texto.strip(), articulos=arts, verificado_rag=bool(arts) and not inexistentes)
        )
    if s.fallo == Fallo.CULPABLE.value and not probados:
        problemas.append("Una condena necesita al menos un hecho probado acreditado por evidencias.")
    if problemas:
        raise ValueError(" ".join(problemas))

    pena = _vacio_a_none(s.pena_impuesta) if s.fallo == Fallo.CULPABLE.value else None
    try:
        return SentenciaJudicial(
            id_caso=id_caso,
            hechos_probados=probados,
            hechos_no_probados=s.hechos_no_probados,
            fundamentos_de_derecho=fundamentos,
            valoracion_argumentos=s.valoracion_argumentos,
            fallo=s.fallo,
            pena_impuesta=pena,
            aplicacion_in_dubio_pro_reo=s.aplicacion_in_dubio_pro_reo,
            nivel_de_confianza=s.nivel_de_confianza,
        )
    except ValidationError as e:
        raise ValueError("; ".join(err["msg"] for err in e.errors())) from e
