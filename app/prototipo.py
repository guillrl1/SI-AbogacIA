"""Prototipo visual de AbogacIA (tarea 2.1).

Ejecutar:  python -m streamlit run app/prototipo.py

Muestra el flujo completo de la interfaz: carga del expediente, matriz de
evidencias del Perito, debate en tres columnas (Acusación, Defensa y
Deliberación) con el bucle de corrección del Validador, y la propuesta de
sentencia. El debate se genera con el grafo LangGraph real, pero con agentes
*stub* que devuelven un caso sintético mientras no estén los agentes con LLM.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from abogacia import demo  # noqa: E402
from abogacia.grafo import construir_grafo  # noqa: E402
from abogacia.ids import numero_legible  # noqa: E402
from abogacia.schemas import AVISO_SENTENCIA, Escrito, ResultadoValidacion, SentenciaJudicial  # noqa: E402

st.set_page_config(page_title="AbogacIA", page_icon="⚖️", layout="wide")

# ---------------------------------------------------------------------------
# Utilidades de presentación
# ---------------------------------------------------------------------------

ETIQUETA_FAVORECE = {"ACUSACION": "🔴 Acusación", "DEFENSA": "🔵 Defensa", "NEUTRA": "⚪ Neutra"}


def chips_evidencias(ids: list[str]) -> str:
    return " ".join(f":blue-background[{i}]" for i in ids)


def chips_articulos(ids: list[str]) -> str:
    return " ".join(f":violet-background[art. {numero_legible(i)}]" for i in ids)


def leer_expediente(archivo) -> str:
    datos = archivo.getvalue()
    if archivo.name.lower().endswith(".pdf"):
        try:
            import fitz  # PyMuPDF

            with fitz.open(stream=datos, filetype="pdf") as doc:
                return "\n".join(pagina.get_text() for pagina in doc)
        except ImportError:
            return "(Instala PyMuPDF para extraer el texto del PDF: pip install pymupdf)"
    return datos.decode("utf-8", errors="replace")


def pintar_escrito(escrito: Escrito, intento: int, errores_previos: ResultadoValidacion | None = None) -> None:
    if intento > 1:
        st.caption(f"✏️ Escrito corregido (intento {intento})")
    st.markdown(f"**Pretensión:** {escrito.pretension}")
    if escrito.pena_solicitada:
        st.markdown(f"**Pena solicitada:** {escrito.pena_solicitada}")
    malos = {e.argumento for e in errores_previos.errores} if errores_previos else set()
    for i, arg in enumerate(escrito.argumentos, start=1):
        with st.container(border=True):
            st.markdown(f"**{i}.** {arg.texto}")
            citas = " ".join(x for x in (chips_evidencias(arg.evidencias), chips_articulos(arg.articulos)) if x)
            if citas:
                st.markdown(citas)
            if (i - 1) in malos:
                st.markdown(":red[⚠️ Cita no verificada]")


def pintar_validacion(v: ResultadoValidacion) -> None:
    parte = "Fiscal" if v.rol == "FISCAL" else "Defensa"
    if v.valido:
        st.success(f"✅ {parte} (intento {v.intento}): todas las evidencias y artículos existen.")
    else:
        fallos = ", ".join(
            f"{e.referencia} ({'evidencia' if e.tipo == 'EVIDENCIA_INEXISTENTE' else 'artículo'} inexistente, argumento {e.argumento + 1})"
            for e in v.errores
        )
        if v.argumentos_descartados:
            st.error(f"❌ {parte}: {fallos}. Reintentos agotados: se descartan {v.argumentos_descartados} argumento(s).")
        else:
            st.warning(f"↩️ {parte} (intento {v.intento}): {fallos}. Se devuelve el escrito para su corrección.")


def pintar_sentencia(s: SentenciaJudicial) -> None:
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
            sello = "✅ verificado en el Código Penal" if f.verificado_rag else "ℹ️ razonamiento sin cita"
            st.markdown(f"- {f.texto} {chips_articulos(f.articulos)}  \n  :gray[{sello}]")
        st.markdown("#### Valoración de los argumentos")
        v = s.valoracion_argumentos
        for titulo, lista in (
            ("Fiscal, aceptados", v.fiscal_aceptados),
            ("Fiscal, rechazados", v.fiscal_rechazados),
            ("Defensa, aceptados", v.defensa_aceptados),
            ("Defensa, rechazados", v.defensa_rechazados),
        ):
            if lista:
                st.markdown(f"**{titulo}:** " + " · ".join(lista))

    st.download_button(
        "⬇️ Descargar sentencia (JSON)",
        data=s.model_dump_json(indent=2),
        file_name=f"sentencia_{s.id_caso}.json",
        mime="application/json",
    )


# ---------------------------------------------------------------------------
# Barra lateral: carga del caso y opciones
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("1. Expediente")
    origen = st.radio("Origen", ["Caso de ejemplo (EXP-2026-882)", "Subir PDF o texto"], label_visibility="collapsed")
    expediente = demo.EXPEDIENTE
    if origen == "Subir PDF o texto":
        archivo = st.file_uploader("Expediente", type=["pdf", "txt", "md"])
        if archivo:
            expediente = leer_expediente(archivo)
            st.info("Prototipo: el texto se muestra, pero el debate usa el caso de ejemplo hasta que los agentes estén conectados.")

    st.header("2. Opciones")
    st.selectbox("Proveedor del Juez", ["Anthropic (Claude)", "OpenAI (GPT)"], help="El Juez usa un proveedor distinto al de las partes.")
    st.toggle("Ronda de réplica", value=False, disabled=True, help="Debería tener (MoSCoW): pendiente.")
    reintentos = st.slider("Reintentos máximos del Validador", 0, 2, 2)
    velocidad = st.slider("Velocidad de la animación", 0.0, 2.0, 0.8, help="Segundos entre pasos (solo prototipo).")

    iniciar = st.button("⚖️ Iniciar juicio", type="primary", width="stretch")

# ---------------------------------------------------------------------------
# Cuerpo
# ---------------------------------------------------------------------------

st.title("⚖️ AbogacIA")
st.caption("Simulador de juicio penal con agentes de IA · Prototipo académico con casos sintéticos")
st.warning("Las sentencias son **propuestas** generadas por IA con fines académicos. No tienen validez jurídica y requieren revisión humana.")

with st.expander("📄 Expediente", expanded=not iniciar and "resultado" not in st.session_state):
    st.text(expediente)

if iniciar:
    st.session_state.pop("resultado", None)
    grafo = construir_grafo(max_reintentos=reintentos)

    st.subheader("Perito: hechos y matriz de evidencias")
    zona_perito = st.empty()
    col_fiscal, col_defensa, col_delib = st.columns(3)
    col_fiscal.markdown("### 🔴 Acusación")
    col_defensa.markdown("### 🔵 Defensa")
    col_delib.markdown("### ⚖️ Deliberación")
    zona_fiscal, zona_defensa = col_fiscal.empty(), col_defensa.empty()
    with zona_fiscal.container():
        st.caption("Esperando al Perito…")
    with zona_defensa.container():
        st.caption("Esperando al Perito…")
    zona_delib = col_delib.container()

    intentos = {"FISCAL": 0, "DEFENSA": 0}
    ultima_validacion: dict[str, ResultadoValidacion] = {}
    estado_final: dict = {}

    with zona_delib:
        aviso = st.empty()
        aviso.info("🔎 El Perito analiza el expediente…")

    for paso in grafo.stream({"expediente": expediente}, stream_mode="updates"):
        time.sleep(velocidad)
        for nodo, upd in paso.items():
            estado_final.update({k: v for k, v in upd.items() if k not in {"validaciones"}})
            if nodo == "perito":
                informe = upd["informe_pericial"]
                with zona_perito.container():
                    st.markdown("**Hechos:** " + " ".join(f"({i}) {h}" for i, h in enumerate(informe.hechos, start=1)))
                    tabla = pd.DataFrame([e.model_dump() for e in informe.evidencias])
                    tabla["favorece"] = tabla["favorece"].map(ETIQUETA_FAVORECE)
                    st.dataframe(tabla, hide_index=True, width="stretch")
                with zona_delib:
                    aviso.info("✍️ Fiscal y Defensor redactan en paralelo consultando el Código Penal…")
            elif nodo in ("fiscal", "defensor"):
                rol = "FISCAL" if nodo == "fiscal" else "DEFENSA"
                intentos[rol] += 1
                zona = zona_fiscal if rol == "FISCAL" else zona_defensa
                escrito = upd["escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"]
                with zona.container():
                    pintar_escrito(escrito, intentos[rol])
            elif nodo == "validador":
                with zona_delib:
                    for v in upd["validaciones"]:
                        pintar_validacion(v)
                        ultima_validacion[v.rol] = v
                        if v.argumentos_descartados:
                            rol = v.rol
                            zona = zona_fiscal if rol == "FISCAL" else zona_defensa
                            escrito = upd["escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"]
                            with zona.container():
                                st.caption("🧹 Escrito depurado: solo argumentos verificables")
                                pintar_escrito(escrito, intentos[rol])
            elif nodo == "juez":
                with zona_delib:
                    aviso.empty()
                    st.success("🧑‍⚖️ El Juez ha deliberado solo con el material verificado.")
    st.session_state["resultado"] = estado_final

if "resultado" in st.session_state:
    st.divider()
    pintar_sentencia(st.session_state["resultado"]["sentencia"])
elif not iniciar:
    st.info("Elige un expediente en la barra lateral y pulsa **Iniciar juicio**.")
