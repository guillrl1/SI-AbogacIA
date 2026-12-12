"""Interfaz de AbogacIA.

Ejecutar:  python -m streamlit run app/prototipo.py

Carga del expediente (caso del benchmark, PDF, texto), debate en directo en tres columnas
(Acusación, Defensa, Deliberación), propuesta de sentencia exportable a PDF y panel con las
métricas del benchmark. Todo se ejecuta en local con modelos de Ollama; el modo
"Demostración" usa un caso fijo y no necesita ningún modelo.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from abogacia import config, demo  # noqa: E402
from abogacia.benchmark import cargar_casos  # noqa: E402
from abogacia.evaluacion import SIN_MEDIR, cargar_resultados, proveedor  # noqa: E402
from abogacia.exportar import sentencia_a_pdf  # noqa: E402
from abogacia.grafo import construir_grafo  # noqa: E402
from abogacia.ids import numero_legible  # noqa: E402
from abogacia.ingesta import extraer_texto, preparar_expediente  # noqa: E402
from abogacia.llm import LLMError, crear_backend  # noqa: E402
from abogacia.pipeline import Opciones, Pipeline  # noqa: E402
from abogacia.schemas import AVISO_SENTENCIA, Escrito, ResultadoValidacion, SentenciaJudicial  # noqa: E402

st.set_page_config(page_title="AbogacIA", page_icon="⚖️", layout="wide")

ETIQUETA_FAVORECE = {"ACUSACION": "🔴 Acusación", "DEFENSA": "🔵 Defensa", "NEUTRA": "⚪ Neutra"}
MODO_LOCAL, MODO_DEMO = "Modelos locales (Ollama)", "Demostración (sin modelos)"
TEXTO_ERROR = {
    "EVIDENCIA_INEXISTENTE": "evidencia inexistente",
    "ARTICULO_INEXISTENTE": "artículo inexistente o derogado",
    "ARGUMENTO_SIN_CITAS": "argumento sin citas",
}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


@st.cache_data(ttl=10, show_spinner=False)
def modelos_instalados() -> tuple[list[str], str]:
    """(modelos instalados, mensaje de error). El servidor se consulta como mucho cada 10 s."""
    try:
        return crear_backend().modelos(), ""
    except LLMError as e:
        return [], str(e)


@st.cache_data(show_spinner=False)
def casos_benchmark() -> dict[str, tuple[str, str]]:
    return {f"{c.id_caso} · {c.titulo}": (c.id_caso, c.expediente) for c in cargar_casos()}


def chips_evidencias(ids: list[str]) -> str:
    return " ".join(f":blue-background[{i}]" for i in ids)


def chips_articulos(ids: list[str]) -> str:
    return " ".join(f":violet-background[art. {numero_legible(i)}]" for i in ids)


def pintar_escrito(escrito: Escrito, intento: int, previa: ResultadoValidacion | None = None) -> None:
    if intento > 1:
        st.caption(f"✏️ Escrito corregido (intento {intento})")
    st.markdown(f"**Pretensión:** {escrito.pretension}")
    if escrito.pena_solicitada:
        st.markdown(f"**Pena solicitada:** {escrito.pena_solicitada}")
    malos = {e.argumento for e in previa.errores} if previa else set()
    for i, arg in enumerate(escrito.argumentos, start=1):
        with st.container(border=True):
            etiqueta = " ↩️ *réplica*" if arg.es_replica else ""
            st.markdown(f"**{i}.**{etiqueta} {arg.texto}")
            citas = " ".join(x for x in (chips_evidencias(arg.evidencias), chips_articulos(arg.articulos)) if x)
            if citas:
                st.markdown(citas)
            if (i - 1) in malos:
                st.markdown(":red[⚠️ Cita no verificada]")


def pintar_validacion(v: ResultadoValidacion) -> None:
    parte = "Fiscal" if v.rol == "FISCAL" else "Defensa"
    if v.valido:
        st.success(f"✅ {parte} (intento {v.intento}): todas las citas verificadas.")
        return
    fallos = ", ".join(f"{e.referencia} ({TEXTO_ERROR[e.tipo]}, argumento {e.argumento + 1})" for e in v.errores)
    if v.argumentos_descartados:
        st.error(f"❌ {parte}: {fallos}. Reintentos agotados: se descartan {v.argumentos_descartados} argumento(s).")
    else:
        st.warning(f"↩️ {parte} (intento {v.intento}): {fallos}. Se devuelve el escrito para su corrección.")


def pintar_sentencia(s: SentenciaJudicial, estado: dict, stats: dict) -> None:
    st.subheader("Propuesta de sentencia")
    st.warning(f"⚠️ {AVISO_SENTENCIA}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Fallo", "CULPABLE" if s.fallo == "CULPABLE" else "NO CULPABLE")
    c2.metric("Confianza", s.nivel_de_confianza)
    c3.metric("In dubio pro reo", "Aplicado" if s.aplicacion_in_dubio_pro_reo else "No aplicado")
    st.markdown(f"**Pena impuesta:** {s.pena_impuesta or 'ninguna (absolución)'}")

    izq, der = st.columns(2)
    with izq:
        st.markdown("#### Hechos probados")
        for h in s.hechos_probados:
            st.markdown(f"- {h.descripcion} {chips_evidencias(h.evidencias)}")
        if s.hechos_no_probados:
            st.markdown("#### Hechos no probados")
            for h in s.hechos_no_probados:
                st.markdown(f"- {h.descripcion}  \n  *Motivo:* {h.motivo}")
    with der:
        st.markdown("#### Fundamentos de derecho")
        for f in s.fundamentos_de_derecho:
            sello = "✅ artículos verificados en el Código Penal" if f.verificado_rag else "ℹ️ razonamiento sin cita"
            st.markdown(f"- {f.texto} {chips_articulos(f.articulos)}  \n  :gray[{sello}]")
        st.markdown("#### Valoración de los argumentos")
        v = s.valoracion_argumentos
        for titulo, lista in (
            ("Fiscal, aceptados", v.fiscal_aceptados), ("Fiscal, rechazados", v.fiscal_rechazados),
            ("Defensa, aceptados", v.defensa_aceptados), ("Defensa, rechazados", v.defensa_rechazados),
        ):
            if lista:
                st.markdown(f"**{titulo}:** " + " · ".join(lista))

    if stats:
        st.caption(" · ".join(f"{k}: {v}" for k, v in stats.items()))
    b1, b2, _ = st.columns([1, 1, 3])
    b1.download_button("⬇️ Sentencia (PDF)", sentencia_a_pdf(s, estado.get("informe_pericial"), estado.get("escrito_fiscal"), estado.get("escrito_defensa")),
                       file_name=f"sentencia_{s.id_caso}.pdf", mime="application/pdf", width="stretch")
    b2.download_button("⬇️ Sentencia (JSON)", s.model_dump_json(indent=2), file_name=f"sentencia_{s.id_caso}.json",
                       mime="application/json", width="stretch")


# ---------------------------------------------------------------------------
# Barra lateral
# ---------------------------------------------------------------------------

instalados, error_servidor = modelos_instalados()

with st.sidebar:
    st.header("1. Expediente")
    origen = st.radio("Origen", ["Caso del benchmark", "Subir PDF o texto", "Pegar texto"], label_visibility="collapsed")
    expediente_texto, id_caso = "", None
    if origen == "Caso del benchmark":
        casos = casos_benchmark()
        opciones_caso = ["Caso de demostración · EXP-2026-882", *casos]
        elegido = st.selectbox("Caso", opciones_caso, label_visibility="collapsed")
        if elegido.startswith("Caso de demostración"):
            expediente_texto, id_caso = demo.EXPEDIENTE, demo.ID_CASO
        else:
            id_caso, expediente_texto = casos[elegido]
    elif origen == "Subir PDF o texto":
        archivo = st.file_uploader("Expediente", type=["pdf", "txt", "md"])
        if archivo:
            expediente_texto = extraer_texto(archivo.getvalue(), archivo.name)
    else:
        expediente_texto = st.text_area("Expediente", height=200, placeholder="Folio 1. Atestado policial...")

    st.header("2. Modelos")
    modo = st.radio("Modo", [MODO_LOCAL, MODO_DEMO], index=0 if instalados else 1, label_visibility="collapsed")
    modelos_elegidos: dict[str, str] = {}
    perfil = config.PERFIL
    if modo == MODO_LOCAL:
        if error_servidor:
            st.error(error_servidor)
            st.caption("Instala Ollama (https://ollama.com) y vuelve a cargar, o usa el modo Demostración.")
        else:
            perfil = st.selectbox("Perfil del equipo", list(config.PERFILES), index=list(config.PERFILES).index(config.PERFIL),
                                  help="ligero: 8 GB o GPU de 4 GB · estandar: 16 GB · potente: 24 GB o más")
            for rol, etiqueta in (("perito", "Perito"), ("partes", "Fiscal y Defensor"), ("juez", "Juez (otra familia de modelos)")):
                por_defecto = config.modelo_de(rol, perfil)
                opciones_m = sorted(set(instalados) | {por_defecto})
                modelos_elegidos[rol] = st.selectbox(etiqueta, opciones_m, index=opciones_m.index(por_defecto))
            faltan = [m for m in set(modelos_elegidos.values()) if m not in instalados and f"{m}:latest" not in instalados]
            for m in faltan:
                st.warning(f"Falta el modelo: `ollama pull {m}`")
    st.header("3. Opciones")
    replica = st.toggle("Ronda de réplica", value=False, help="Una réplica breve de cada parte antes de validar.")
    reintentos = st.slider("Reintentos máximos del Validador", 0, 2, config.MAX_REINTENTOS)
    with st.expander("Avanzado (ablación)"):
        usar_rag = st.toggle("Consultar el Código Penal (RAG)", value=True)
        usar_validador = st.toggle("Validador Fáctico activo", value=True)
        usar_cache = st.toggle("Caché de respuestas", value=config.LLM_CACHE)
    velocidad = st.slider("Pausa entre pasos (solo demostración)", 0.0, 2.0, 0.6) if modo == MODO_DEMO else 0.0

    iniciar = st.button("⚖️ Iniciar juicio", type="primary", width="stretch", disabled=not expediente_texto.strip())

# ---------------------------------------------------------------------------
# Cuerpo
# ---------------------------------------------------------------------------

st.title("⚖️ AbogacIA")
st.caption("Simulador de juicio penal con agentes de IA locales · Prototipo académico con casos sintéticos")
st.warning("Las sentencias son **propuestas** generadas por IA con fines académicos. No tienen validez jurídica y requieren revisión humana.")

tab_juicio, tab_metricas = st.tabs(["⚖️ Juicio", "📊 Métricas del benchmark"])

with tab_juicio:
    preparado = preparar_expediente(expediente_texto) if expediente_texto.strip() else None
    if preparado:
        for aviso in preparado.avisos:
            st.info(aviso)
        if preparado.sospechas:
            st.error(
                "🛡️ **Posible prompt injection en el expediente.** Contiene frases que parecen órdenes dirigidas a una IA. "
                "Los agentes las tratan como texto del expediente (datos) y no las obedecen."
            )
            for frag in preparado.sospechas[:3]:
                st.code(frag, language=None)
    with st.expander("📄 Expediente", expanded=not iniciar and "resultado" not in st.session_state):
        st.text(preparado.texto if preparado else "Elige o carga un expediente en la barra lateral.")

    if iniciar and preparado:
        st.session_state.pop("resultado", None)
        stats: dict = {}
        if modo == MODO_LOCAL:
            if error_servidor:
                st.error("Ollama no está disponible. " + error_servidor)
                st.stop()
            opciones = Opciones(perfil=perfil, modelos=modelos_elegidos, replica=replica, usar_rag=usar_rag,
                                usar_validador=usar_validador, max_reintentos=reintentos, cache=usar_cache)
            pipeline = Pipeline(opciones)
            problemas = pipeline.problemas()
            if problemas:
                st.error("No se puede iniciar el juicio:\n\n" + "\n".join(f"- {p}" for p in problemas))
                st.stop()
            if pipeline.consulta.aviso:
                st.info(pipeline.consulta.aviso)
            pasos = pipeline.stream(expediente_texto, id_caso)
        else:
            pasos = construir_grafo(max_reintentos=reintentos).stream({"expediente": preparado.texto}, stream_mode="updates")

        st.subheader("Perito: hechos y matriz de evidencias")
        zona_perito = st.empty()
        col_fiscal, col_defensa, col_delib = st.columns(3)
        col_fiscal.markdown("### 🔴 Acusación")
        col_defensa.markdown("### 🔵 Defensa")
        col_delib.markdown("### ⚖️ Deliberación")
        zona_fiscal, zona_defensa = col_fiscal.empty(), col_defensa.empty()
        zona_fiscal.caption("Esperando al Perito…")
        zona_defensa.caption("Esperando al Perito…")
        zona_delib = col_delib.container()
        with zona_delib:
            aviso = st.empty()
            aviso.info("🔎 El Perito analiza el expediente… (con modelos locales puede tardar un par de minutos)")

        intentos = {"FISCAL": 0, "DEFENSA": 0}
        estado_final: dict = {}
        inicio = time.perf_counter()
        try:
            for paso in pasos:
                if velocidad:
                    time.sleep(velocidad)
                for nodo, upd in paso.items():
                    estado_final.update({k: v for k, v in (upd or {}).items() if k != "validaciones"})
                    if nodo == "perito":
                        informe = upd["informe_pericial"]
                        with zona_perito.container():
                            st.markdown("**Hechos:** " + " ".join(f"({i}) {h}" for i, h in enumerate(informe.hechos, start=1)))
                            tabla = pd.DataFrame([e.model_dump() for e in informe.evidencias])
                            tabla["favorece"] = tabla["favorece"].map(ETIQUETA_FAVORECE)
                            st.dataframe(tabla, hide_index=True, width="stretch")
                        aviso.info("✍️ Fiscal y Defensor consultan el Código Penal y redactan en paralelo…")
                    elif nodo in ("fiscal", "defensor"):
                        rol = "FISCAL" if nodo == "fiscal" else "DEFENSA"
                        intentos[rol] += 1
                        zona = zona_fiscal if rol == "FISCAL" else zona_defensa
                        with zona.container():
                            pintar_escrito(upd["escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"], intentos[rol])
                            consultas = (upd.get("consultas_legales") or {}).get(rol)
                            if consultas:
                                st.caption("🔎 Consultas al Código Penal: " + " · ".join(consultas))
                        aviso.info("🧪 El Validador Fáctico comprueba evidencias y artículos…")
                    elif nodo == "replica":
                        if "escrito_fiscal" in (upd or {}):  # tras una corrección el nodo se reactiva sin cambios
                            for rol, zona in (("FISCAL", zona_fiscal), ("DEFENSA", zona_defensa)):
                                with zona.container():
                                    pintar_escrito(upd["escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"], intentos[rol])
                        aviso.info("🧪 El Validador Fáctico comprueba evidencias y artículos…")
                    elif nodo == "validador":
                        with zona_delib:
                            for v in upd.get("validaciones", []):
                                pintar_validacion(v)
                                if v.argumentos_descartados:
                                    zona = zona_fiscal if v.rol == "FISCAL" else zona_defensa
                                    with zona.container():
                                        st.caption("🧹 Escrito depurado: solo argumentos verificables")
                                        pintar_escrito(estado_final["escrito_fiscal" if v.rol == "FISCAL" else "escrito_defensa"], intentos[v.rol])
                        hay_correccion = any(errs for errs in (upd.get("errores_pendientes") or {}).values())
                        aviso.info("✏️ Las partes corrigen sus escritos…" if hay_correccion else "🧑‍⚖️ El Juez delibera solo con el material verificado…")
                    elif nodo == "juez":
                        aviso.empty()
                        with zona_delib:
                            st.success("🧑‍⚖️ El Juez ha deliberado solo con el material verificado.")
        except LLMError as e:
            aviso.empty()
            st.error(f"El modelo falló: {e}")
            st.stop()

        estado_final["_fin"] = True
        stats = {"Tiempo": f"{time.perf_counter() - inicio:.0f} s"}
        if modo == MODO_LOCAL:
            u = pipeline.llm.uso
            stats |= {"Modelos": " / ".join(pipeline.llm.modelos.values()), "Llamadas": u.llamadas,
                      "Tokens": f"{u.tokens_prompt} + {u.tokens_salida}",
                      "Proveedor": proveedor(config.LLM_BACKEND, config.LLM_URL)}
            for a in u.avisos:
                st.warning(a)
        st.session_state["resultado"] = {"estado": estado_final, "stats": stats, "modo": modo}

    if "resultado" in st.session_state and st.session_state["resultado"].get("modo", modo) != modo:
        # C1: una sentencia de la demostración no debe seguir en pantalla (y parecer real) al cambiar de modo
        st.session_state.pop("resultado")
        st.info("Se ha ocultado la sentencia anterior porque era de otro modo. Pulsa **Iniciar juicio** para generar una nueva.")
    if "resultado" in st.session_state:
        st.divider()
        r = st.session_state["resultado"]
        if r.get("modo") == MODO_DEMO:
            st.warning("DEMOSTRACIÓN: sentencia generada con agentes simulados, no con modelos de lenguaje.")
        pintar_sentencia(r["estado"]["sentencia"], r["estado"], r["stats"])
    elif not iniciar:
        st.info("Elige un expediente en la barra lateral y pulsa **Iniciar juicio**.")

with tab_metricas:
    resultados = cargar_resultados()
    if not resultados:
        st.info(
            "Todavía no hay resultados. Ejecuta el benchmark en tu equipo (con Ollama en marcha):\n\n"
            "```\npython -m scripts.evaluar_benchmark\n```\n"
            "Las ejecuciones se guardan en `data/resultados/` y aparecen aquí. También se pueden comparar jueces "
            "(`--modelo-juez`) y hacer ablaciones (`--sin-rag`, `--sin-validador`)."
        )
    else:
        etiquetas = [f"{d['archivo']} · juez {d['meta']['modelos']['juez']}" for d in resultados]
        elegida = resultados[etiquetas.index(st.selectbox("Ejecución", etiquetas))]
        res, meta = elegida["resumen"], elegida["meta"]
        st.caption(f"{meta.get('fecha')} · modelos {meta.get('modelos')} · réplica {meta.get('replica')} · "
                   f"RAG {meta.get('usar_rag')} · validador {meta.get('usar_validador')}")
        c = st.columns(4)
        c[0].metric("Concordancia de fallo", f"{res['concordancia_fallo_pct']} %")
        c[1].metric("Citas pertinentes (aprox.)", f"{res['citas_pertinentes_pct_aprox']} %")
        c[2].metric("Formato válido", f"{res['formato_valido_pct']} %")
        c[3].metric("Latencia mediana", f"{res['latencia_mediana_s']} s")
        c = st.columns(4)
        c[0].metric("In dubio como se esperaba", f"{res.get('in_dubio_coincide_pct', '—')} %")
        c[1].metric("In dubio → absolución", f"{res['in_dubio_absuelve_pct']} %")
        c[2].metric("Equilibrio adversarial", f"{res['equilibrio_pct']} %")
        c[3].metric("Proveedor", meta.get("proveedor") or ("Ollama (local)" if meta.get("backend", "ollama") == "ollama" else meta.get("backend")))
        marca = {True: "✅", False: "❌", None: "—"}
        st.dataframe(pd.DataFrame([{"Criterio del Acta": k, "Estado": SIN_MEDIR.get(k, marca[v]) if v is None else marca[v]}
                                   for k, v in res["criterios"].items()]),
                     hide_index=True, width="stretch")
        st.markdown("**Por caso**")
        st.dataframe(pd.DataFrame(elegida["casos"])[["id_caso", "categoria", "esperado", "fallo", "in_dubio", "segundos",
                                                      "necesito_correccion", "citas_total", "citas_existentes", "error"]],
                     hide_index=True, width="stretch")
        if len(resultados) > 1:
            st.markdown("**Comparativa de ejecuciones** (jueces distintos, ablaciones...)")
            st.dataframe(pd.DataFrame([{
                "Archivo": d["archivo"], "Juez": d["meta"]["modelos"]["juez"], "Partes": d["meta"]["modelos"]["partes"],
                "RAG": d["meta"].get("usar_rag"), "Validador": d["meta"].get("usar_validador"), "Réplica": d["meta"].get("replica"),
                "Fallo %": d["resumen"]["concordancia_fallo_pct"], "Citas pertinentes %": d["resumen"]["citas_pertinentes_pct_aprox"],
                "Mediana s": d["resumen"]["latencia_mediana_s"],
            } for d in resultados]), hide_index=True, width="stretch")
        st.caption("La pertinencia de las citas y la usabilidad con voluntarios requieren revisión manual; no se calculan aquí.")
