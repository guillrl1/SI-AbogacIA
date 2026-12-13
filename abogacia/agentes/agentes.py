"""Agentes con LLM local: Perito, Fiscal, Defensor, réplica y Juez.

Todos tienen la firma de los nodos del grafo: reciben el estado y devuelven solo lo que
cambian. El LLM se inyecta, así que los tests usan un backend simulado.

Fiscal y Defensor trabajan en dos pasos (más fiable con modelos locales de 3-8B que el
*tool calling* nativo):

1. el agente formula 2-4 consultas al Código Penal en lenguaje jurídico (salida estructurada);
2. se recuperan los artículos con la herramienta de consulta legal (búsqueda vectorial) y se
   redacta el escrito con esos artículos y la lista de evidencias válidas a la vista.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from abogacia import config
from abogacia.agentes import prompts
from abogacia.agentes.citas import limpiar_consulta
from abogacia.agentes.esquemas import (
    ConsultasLLM,
    EscritoLLM,
    InformeLLM,
    MAX_CONSULTAS,
    ReplicaLLM,
    SentenciaLLM,
    a_escrito,
    a_informe,
    a_sentencia,
    anadir_replica,
)
from abogacia.grafo.estado import Agentes, EstadoJuicio, Nodo
from abogacia.ingesta import envolver
from abogacia.llm import LLM, LLMError
from abogacia.rag.consulta import ConsultaLegal, Resultado
from abogacia.schemas import Escrito, InformePericial
from abogacia.verificacion import marcar_informe, verificar_informe

ROL_A_CLAVE = {"FISCAL": "escrito_fiscal", "DEFENSA": "escrito_defensa"}


def detectar_id_caso(expediente: str) -> str:
    m = re.search(r"\b([A-Z]{2,4}-\d{2,4}(?:-\d+)?)\b", expediente)
    return m.group(1) if m else "EXP-SIN-ID"


def _consultas_utiles(r: ConsultasLLM) -> list[str]:
    """Las consultas sin números de artículo; si no queda ninguna, pide al modelo que las reformule."""
    utiles = [limpia for c in r.consultas if (limpia := limpiar_consulta(c))][:MAX_CONSULTAS]
    if not utiles:
        raise ValueError(
            "Las consultas no pueden ser números de artículo. Describe con palabras la conducta o la figura que buscas, "
            "por ejemplo «delito de hurto de cosa mueble ajena con ánimo de lucro»."
        )
    return utiles


# ---------------------------------------------------------------------------------------
# Perito
# ---------------------------------------------------------------------------------------


def _verificar(llm: LLM, informe: InformePericial, expediente: str, usuario: str) -> InformePericial:
    """Comprueba citas y cifras del Perito contra el expediente; si fallan, se le devuelven (cada vuelta es una llamada más).

    Se queda con el informe que menos fallos tenga. Lo que no se logre verificar queda marcado en el propio informe
    (``cita_verificada=False`` y ``avisos``) en lugar de tirar el caso.
    """
    mejor, res = informe, verificar_informe(informe, expediente)
    for _ in range(max(0, config.PERITO_REINTENTOS_VERIFICACION)):
        if res.ok:
            break
        uso = getattr(llm, "uso", None)
        if uso is not None:
            uso.reintento_formato("perito")
        anterior = [
            {"tipo": e.tipo, "descripcion": e.descripcion, "fuente": e.fuente, "cita": e.cita}  # OCULTO (12-12): sin "favorece"
            for e in mejor.evidencias
        ]
        feedback = (
            f"{usuario}\n\nTU RESPUESTA ANTERIOR (hechos y evidencias):\n"
            + json.dumps({"hechos": mejor.hechos, "evidencias": anterior}, ensure_ascii=False)
            + "\n\nLA VERIFICACIÓN CONTRA EL EXPEDIENTE ENCONTRÓ ESTOS FALLOS:\n"
            + "\n".join(f"- {p}" for p in res.problemas(mejor))
            + "\n\nVuelve a responder con el JSON completo corrigiendo SOLO esto: copia las citas tal cual del folio y usa "
            "únicamente cifras y fechas que consten en el expediente."
        )
        id_caso = mejor.id_caso
        candidato = llm.estructurado("perito", prompts.PERITO, feedback, InformeLLM, lambda i: a_informe(i, id_caso))
        nuevo = verificar_informe(candidato, expediente)
        if nuevo.n_problemas <= res.n_problemas:
            mejor, res = candidato, nuevo
    return marcar_informe(mejor, res)


def crear_perito(llm: LLM) -> Nodo:
    def perito(estado: EstadoJuicio) -> dict:
        expediente = estado["expediente"]
        id_caso = estado.get("id_caso") or detectar_id_caso(expediente)
        usuario = f"Extrae los hechos y las evidencias del siguiente expediente.\n\n{envolver(expediente)}"
        informe = llm.estructurado("perito", prompts.PERITO, usuario, InformeLLM, lambda i: a_informe(i, id_caso))
        return {"informe_pericial": _verificar(llm, informe, expediente, usuario)}

    return perito


# ---------------------------------------------------------------------------------------
# Fiscal y Defensor
# ---------------------------------------------------------------------------------------

_OBJETIVO = {
    "FISCAL": "sostener la acusación",
    "DEFENSA": "defender al acusado (presunción de inocencia, eximentes, atenuantes, insuficiencia de prueba)",
}


def crear_parte(rol: str, llm: LLM, consulta: Optional[ConsultaLegal], usar_rag: bool = True) -> Nodo:
    clave = ROL_A_CLAVE[rol]
    sistema = prompts.sistema_parte(rol)

    def formular_consultas(estado: EstadoJuicio) -> list[str]:
        usuario = (
            f"{prompts.matriz(estado['informe_pericial'])}\n\n"
            f"Formula entre 2 y 4 consultas al Código Penal, en lenguaje jurídico técnico (por ejemplo «delito de hurto de "
            f"cosa mueble ajena con ánimo de lucro»), para localizar los artículos que necesitas para {_OBJETIVO[rol]}. "
            "Describe la conducta o la figura jurídica con palabras; no escribas números de artículo. "
            'Responde con JSON: {"consultas": ["...", "..."]}.'
        )
        try:
            return llm.estructurado("partes", sistema, usuario, ConsultasLLM, _consultas_utiles)
        except LLMError:
            # El modelo insiste en citar números: se busca por lo que pasó, que sí describe la conducta
            informe = estado["informe_pericial"]
            relato = " ".join([*informe.hechos, *(e.descripcion for e in informe.evidencias)])
            return [limpiar_consulta(relato)[:500]]

    def nodo(estado: EstadoJuicio) -> dict:
        informe = estado["informe_pericial"]
        errores = estado.get("errores_pendientes", {}).get(rol) or []
        previo: Optional[Escrito] = estado.get(clave)
        consultas = list(estado.get("consultas_legales", {}).get(rol) or [])

        articulos = []
        if usar_rag and consulta is not None:
            if not consultas:
                consultas = formular_consultas(estado)
            articulos = consulta.buscar_varias(consultas, k_por_consulta=3, maximo=7)
            if previo is not None:  # al corregir, no se pierden los artículos válidos ya citados
                en_lista = {r.articulo_id for r in articulos}
                for a in previo.argumentos:
                    for art_id in a.articulos:
                        art = consulta.articulo(art_id)
                        if art and not art.derogado and art_id not in en_lista:
                            articulos.append(Resultado(art_id, art.numero, art.ruta, art.texto, 0.0))
                            en_lista.add(art_id)

        partes = [envolver(estado["expediente"]), prompts.matriz(informe)]
        if errores and previo is not None:
            partes.append(
                "CORRECCIÓN. El Validador Fáctico ha encontrado errores en tu escrito anterior:\n"
                + prompts.errores_a_texto(errores, informe)
                + "\n\nTu escrito anterior:\n"
                + prompts.escrito_a_texto(previo, rol)
                + "\n\nDevuelve el escrito COMPLETO corregido, sin repetir esos errores. Mantén los argumentos marcados «(réplica)» "
                "(corregidos si tienen errores) con \"replica\": true."
            )
        else:
            partes.append(f"Redacta tu escrito para {_OBJETIVO[rol]}.")
        formato = 'Responde con JSON: {"pretension": "...", "pena_solicitada": "..." o null, "argumentos": [{"texto", "evidencias", "articulos"}]}.'
        # Los artículos ocupan lo que sobre de la ventana de contexto (evita la truncación silenciosa de Ollama)
        fijo = len(sistema) + sum(len(p) for p in partes) + len(formato) + 200
        articulos = prompts.recortar_articulos(articulos, llm.presupuesto_chars() - fijo)
        partes.insert(2, "ARTÍCULOS DEL CÓDIGO PENAL DISPONIBLES (cítalos por su ID):\n" + prompts.articulos_a_texto(articulos))
        partes.append(formato)

        escrito = llm.estructurado(
            "partes", sistema, "\n\n".join(partes), EscritoLLM, lambda e: a_escrito(e, rol, informe.id_caso)
        )
        return {
            clave: escrito,
            "pendiente_validacion": {rol: True},
            "errores_pendientes": {rol: []},
            "consultas_legales": {rol: consultas},
        }

    return nodo


# ---------------------------------------------------------------------------------------
# Réplica (opcional): entre los escritos iniciales y el Validador
# ---------------------------------------------------------------------------------------


def crear_replica(llm: LLM) -> Nodo:
    def una_replica(rol: str, propio: Escrito, contrario: Escrito, informe) -> Escrito:
        usuario = (
            f"{prompts.matriz(informe)}\n\n{prompts.escrito_a_texto(contrario, 'ESCRITO DE LA PARTE CONTRARIA')}\n\n"
            f"{prompts.escrito_a_texto(propio, 'TU ESCRITO')}\n\n"
            "Redacta 1 o 2 argumentos de réplica que rebatan los de la parte contraria, citando evidencias de la matriz "
            '(y artículos que ya aparezcan en los escritos). Responde con JSON: {"argumentos": [{"texto", "evidencias", "articulos"}]}.'
        )
        r = llm.estructurado("partes", prompts.sistema_replica(rol), usuario, ReplicaLLM)
        return anadir_replica(propio, r)

    def replica(estado: EstadoJuicio) -> dict:
        if estado.get("replica_realizada"):  # tras una corrección, el nodo se vuelve a activar: no repetir
            return {"replica_realizada": True}
        informe, fiscal, defensa = estado["informe_pericial"], estado["escrito_fiscal"], estado["escrito_defensa"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            f = pool.submit(una_replica, "FISCAL", fiscal, defensa, informe)
            d = pool.submit(una_replica, "DEFENSA", defensa, fiscal, informe)
            return {"escrito_fiscal": f.result(), "escrito_defensa": d.result(), "replica_realizada": True}

    return replica


# ---------------------------------------------------------------------------------------
# Juez
# ---------------------------------------------------------------------------------------


def crear_juez(llm: LLM, consulta: Optional[ConsultaLegal], existe_articulo: Callable[[str], bool], usar_rag: bool = True) -> Nodo:
    def juez(estado: EstadoJuicio) -> dict:
        informe = estado["informe_pericial"]
        fiscal, defensa = estado["escrito_fiscal"], estado["escrito_defensa"]

        # Textos de los artículos citados por las partes (ya verificados) y, si no hay ninguno, una búsqueda
        citados: list[str] = []
        for escrito in (fiscal, defensa):
            for a in escrito.argumentos:
                citados += [x for x in a.articulos if x not in citados]
        articulos = []
        if consulta is not None:
            for art_id in citados[:8]:
                art = consulta.articulo(art_id)
                if art and not art.derogado:
                    articulos.append(Resultado(art_id, art.numero, art.ruta, art.texto, 0.0))
            if not articulos and usar_rag:
                articulos = consulta.buscar_varias([fiscal.pretension, defensa.pretension], 2, 4)

        descartes = [
            f"- El Validador descartó {v.argumentos_descartados} argumento(s) no verificables de {'la Fiscalía' if v.rol == 'FISCAL' else 'la Defensa'}."
            for v in estado.get("validaciones", [])
            if v.argumentos_descartados
        ]
        base = [
            f"Expediente {informe.id_caso}.",
            prompts.matriz(informe),
            prompts.escrito_a_texto(fiscal, "ESCRITO DE LA FISCALÍA"),
            prompts.escrito_a_texto(defensa, "ESCRITO DE LA DEFENSA"),
            *(["\n".join(descartes)] if descartes else []),
        ]
        cierre = (
                "Dicta la sentencia. Responde con JSON: "
                '{"hechos_probados": [{"descripcion", "evidencias"}], "hechos_no_probados": [{"descripcion", "motivo"}], '
                '"fundamentos_de_derecho": [{"texto", "articulos"}], "valoracion_argumentos": {"fiscal_aceptados": [], '
                '"fiscal_rechazados": [], "defensa_aceptados": [], "defensa_rechazados": []}, "fallo": "CULPABLE|NO_CULPABLE", '
                '"pena_impuesta": "..." o null, "aplicacion_in_dubio_pro_reo": true|false, "nivel_de_confianza": "ALTO|MEDIO|BAJO"}.'
        )
        fijo = len(prompts.SISTEMA_JUEZ) + sum(len(p) for p in base) + len(cierre) + 200
        articulos = prompts.recortar_articulos(articulos, llm.presupuesto_chars() - fijo, max_por_articulo=1800)
        usuario = "\n\n".join([*base, "ARTÍCULOS DEL CÓDIGO PENAL (cítalos por su ID):\n" + prompts.articulos_a_texto(articulos, 1800), cierre])
        ids = informe.ids_evidencias
        sentencia = llm.estructurado(
            "juez", prompts.SISTEMA_JUEZ, usuario, SentenciaLLM, lambda s: a_sentencia(s, informe.id_caso, ids, existe_articulo)
        )
        return {"sentencia": sentencia}

    return juez


# ---------------------------------------------------------------------------------------


def crear_agentes_llm(
    llm: LLM, consulta: Optional[ConsultaLegal], existe_articulo: Callable[[str], bool], usar_rag: bool = True
) -> Agentes:
    return Agentes(
        perito=crear_perito(llm),
        fiscal=crear_parte("FISCAL", llm, consulta, usar_rag),
        defensor=crear_parte("DEFENSA", llm, consulta, usar_rag),
        juez=crear_juez(llm, consulta, existe_articulo, usar_rag),
        replica=crear_replica(llm),
    )
