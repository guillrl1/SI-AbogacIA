"""Montaje del sistema completo: LLM local + RAG + grafo. Lo usan la interfaz, la CLI y la evaluación."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, Optional

from abogacia import config
from abogacia.agentes import crear_agentes_llm
from abogacia.grafo import construir_grafo
from abogacia.ingesta import preparar_expediente
from abogacia.llm import LLM, Backend, crear_backend
from abogacia.rag.consulta import ConsultaLegal


@dataclass
class Opciones:
    perfil: str = config.PERFIL
    modelos: dict[str, str] = field(default_factory=dict)  # sobrescribe perito / partes / juez
    replica: bool = False
    usar_rag: bool = True
    usar_validador: bool = True
    max_reintentos: int = config.MAX_REINTENTOS
    cache: bool = config.LLM_CACHE

    def modelos_efectivos(self) -> dict[str, str]:
        base = {r: config.modelo_de(r, self.perfil) for r in ("perito", "partes", "juez")}
        base.update({k: v for k, v in self.modelos.items() if v})
        return base


class Pipeline:
    def __init__(self, opciones: Optional[Opciones] = None, backend: Optional[Backend] = None,
                 consulta: Optional[ConsultaLegal] = None):
        self.opciones = o = opciones or Opciones()
        self.llm = LLM(backend or crear_backend(), o.modelos_efectivos(), cache=o.cache)
        self.consulta = consulta or ConsultaLegal()
        agentes = crear_agentes_llm(self.llm, self.consulta, self.consulta.existe_articulo, o.usar_rag)
        self.grafo = construir_grafo(
            self.consulta.existe_articulo, o.max_reintentos, agentes, replica=o.replica,
            usar_validador=o.usar_validador, texto_articulo=self._texto_articulo
        )

    def _texto_articulo(self, cita: str) -> Optional[str]:
        """Texto del artículo, para comprobar la cita literal de las partes (VERIFICAR_CITA_ARTICULO)."""
        art = self.consulta.articulo(cita)
        return art.texto if art is not None else None

    def entrada(self, texto: str, id_caso: Optional[str] = None) -> dict:
        exp = preparar_expediente(texto)
        entrada = {"expediente": exp.texto}
        if id_caso:
            entrada["id_caso"] = id_caso
        return entrada

    def stream(self, texto: str, id_caso: Optional[str] = None) -> Iterator[dict]:
        """Pasos del grafo (``stream_mode='updates'``)."""
        return self.grafo.stream(self.entrada(texto, id_caso), stream_mode="updates")

    def ejecutar(self, texto: str, id_caso: Optional[str] = None) -> dict:
        return self.grafo.invoke(self.entrada(texto, id_caso))

    def problemas(self) -> list[str]:
        """Qué falta para poder ejecutar (servidor apagado, modelos sin descargar)."""
        return self.llm.comprobar()
