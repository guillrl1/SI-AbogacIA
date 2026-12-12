"""Interfaz de AbogacIA.

Ejecutar:  python -m streamlit run app/prototipo.py

Carga del expediente (caso del benchmark, PDF, texto), debate en directo en tres columnas
(Acusación, Defensa, Deliberación), propuesta de sentencia exportable a PDF y panel con las
métricas del benchmark. Con Ollama todo se ejecuta en local; el modo "Demostración" usa un caso fijo
y no necesita ningún modelo.

La interfaz está en inglés por defecto y se puede cambiar a español (selector «Language / Idioma»). Solo se
traduce la interfaz: el razonamiento de los agentes sigue en español. La lógica usa claves internas estables
("local", "demo", "CULPABLE"...), nunca el texto que se muestra.
"""

from __future__ import annotations

import hashlib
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
from abogacia.traduccion import modelo_traduccion, traducir_sentencia, traduccion_activa  # noqa: E402
from abogacia.schemas import Escrito, ResultadoValidacion, SentenciaJudicial  # noqa: E402
from app.i18n import (  # noqa: E402
    IDIOMAS, NOMBRE_IDIOMA, TEXTOS, backend_en_nube, criterio, idioma, mensaje_backend, t,
)

st.set_page_config(page_title="AbogacIA", page_icon="⚖️", layout="wide")

# Claves internas (no se muestran tal cual; ver t("modo.*"), t("origen.*"))
MODO_LOCAL, MODO_DEMO = "local", "demo"
ORIGEN_CASO, ORIGEN_SUBIR, ORIGEN_PEGAR = "benchmark", "subir", "pegar"
CASO_DEMO = "__demo__"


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


def en_nube() -> bool:
    return backend_en_nube(config.LLM_BACKEND, config.LLM_URL)


def nombre_proveedor(nombre: str | None = None) -> str:
    """Nombre del proveedor de modelos, traducido a la interfaz."""
    nombre = nombre or proveedor(config.LLM_BACKEND, config.LLM_URL)
    if idioma() == "en":
        nombre = nombre.replace("servidor compatible con OpenAI (local)", "OpenAI-compatible server (local)")
    return nombre


def aviso_privacidad() -> None:
    st.warning(t("privacidad", proveedor=nombre_proveedor()))


def texto_de(prefijo: str, valor: str) -> str:
    """Traduce un valor del dominio (CULPABLE, TESTIFICAL...) para mostrarlo; si no hay traducción, lo deja como está."""
    return TEXTOS[idioma()].get(f"{prefijo}.{valor}", valor)


def chips_evidencias(ids: list[str]) -> str:
    return " ".join(f":blue-background[{i}]" for i in ids)


def chips_articulos(ids: list[str]) -> str:
    return " ".join(f":violet-background[{t('chip.articulo')} {numero_legible(i)}]" for i in ids)


def pintar_escrito(escrito: Escrito, intento: int, previa: ResultadoValidacion | None = None) -> None:
    if intento > 1:
        st.caption(t("escrito.corregido", intento=intento))
    st.markdown(f"{t('escrito.pretension')} {escrito.pretension}")
    if escrito.pena_solicitada:
        st.markdown(f"{t('escrito.pena_solicitada')} {escrito.pena_solicitada}")
    malos = {e.argumento for e in previa.errores} if previa else set()
    for i, arg in enumerate(escrito.argumentos, start=1):
        with st.container(border=True):
            etiqueta = t("escrito.replica") if arg.es_replica else ""
            st.markdown(f"**{i}.**{etiqueta} {arg.texto}")
            citas = " ".join(x for x in (chips_evidencias(arg.evidencias), chips_articulos(arg.articulos)) if x)
            if citas:
                st.markdown(citas)
            if (i - 1) in malos:
                st.markdown(t("escrito.cita_no_verificada"))


def pintar_validacion(v: ResultadoValidacion) -> None:
    parte = t(f"parte.{v.rol}")
    if v.valido:
        st.success(t("val.ok", parte=parte, intento=v.intento))
        return
    fallos = ", ".join(t("val.fallo_item", ref=e.referencia, tipo=t(f"error.{e.tipo}"), n=e.argumento + 1) for e in v.errores)
    if v.argumentos_descartados:
        st.error(t("val.descartados", parte=parte, fallos=fallos, n=v.argumentos_descartados))
    else:
        st.warning(t("val.devuelto", parte=parte, fallos=fallos, intento=v.intento))


def traduccion_de(s: SentenciaJudicial):
    """Botón y selector de la traducción al inglés (solo en la interfaz inglesa). Devuelve la sentencia que se muestra
    y si es la traducida. La traducción se guarda en session_state: no se repite al cambiar de idioma y volver."""
    if idioma() != "en" or not traduccion_activa():
        return s, False
    guardadas = st.session_state.setdefault("traducciones", {})
    clave = hashlib.sha1(s.model_dump_json().encode()).hexdigest()
    res = guardadas.get(clave)
    if res is None or not res.traducida:
        hueco = st.empty()
        if hueco.button(t("trad.boton"), help=t("trad.ayuda"), key="traducir"):
            with st.spinner(t("trad.spinner", modelo=modelo_traduccion())):
                res = guardadas[clave] = traducir_sentencia(s)
            if res.traducida:
                hueco.empty()
            if res.traducida:
                st.session_state["vista_sentencia"] = "trad"
    if res is None:
        return s, False
    if res.codigo:
        st.warning(t(f"trad.err.{res.codigo}", modelo=res.modelo))
    if not res.traducida:
        return s, False
    if res.textos_traducidos < res.textos_total:
        st.caption(t("trad.parcial", n=res.textos_traducidos, total=res.textos_total))
    vista = st.radio(t("trad.vista"), ["trad", "orig"], key="vista_sentencia", horizontal=True,
                     format_func=lambda v: TEXTOS["en"]["trad.ver_traduccion" if v == "trad" else "trad.ver_original"])
    if vista == "trad":
        st.info(f"ℹ️ {t('trad.nota', modelo=res.modelo)}")
        return res.sentencia, True
    return s, False


def pintar_sentencia(original: SentenciaJudicial, estado: dict, stats: dict) -> None:
    st.subheader(t("sent.titulo"))
    s = original
    # En español se muestra el aviso que el código mete en la sentencia; en inglés, su traducción.
    st.warning(f"⚠️ {s.aviso if idioma() == 'es' else t('aviso_sentencia')}")
    if idioma() == "en":
        st.info(f"ℹ️ {t('nota_razonamiento')}")
    s, es_traduccion = traduccion_de(original)
    c1, c2, c3 = st.columns(3)
    c1.metric(t("sent.fallo"), texto_de("fallo", s.fallo))
    c2.metric(t("sent.confianza"), texto_de("confianza", s.nivel_de_confianza))
    c3.metric(t("sent.in_dubio"), t("sent.aplicado") if s.aplicacion_in_dubio_pro_reo else t("sent.no_aplicado"))
    st.markdown(f"{t('sent.pena')} {s.pena_impuesta or t('sent.sin_pena')}")

    izq, der = st.columns(2)
    with izq:
        st.markdown(t("sent.hechos_probados"))
        for h in s.hechos_probados:
            st.markdown(f"- {h.descripcion} {chips_evidencias(h.evidencias)}")
        if s.hechos_no_probados:
            st.markdown(t("sent.hechos_no_probados"))
            for h in s.hechos_no_probados:
                st.markdown(f"- {h.descripcion}  \n  {t('sent.motivo')} {h.motivo}")
    with der:
        st.markdown(t("sent.fundamentos"))
        for f in s.fundamentos_de_derecho:
            sello = t("sent.verificado") if f.verificado_rag else t("sent.sin_cita")
            st.markdown(f"- {f.texto} {chips_articulos(f.articulos)}  \n  :gray[{sello}]")
        st.markdown(t("sent.valoracion"))
        v = s.valoracion_argumentos
        for clave, lista in (
            ("fiscal_aceptados", v.fiscal_aceptados), ("fiscal_rechazados", v.fiscal_rechazados),
            ("defensa_aceptados", v.defensa_aceptados), ("defensa_rechazados", v.defensa_rechazados),
        ):
            if lista:
                st.markdown(f"**{t('val.' + clave)}:** " + " · ".join(lista))

    if stats:
        st.caption(" · ".join(f"{t('stat.' + k)}: {nombre_proveedor(v) if k == 'proveedor' else v}" for k, v in stats.items()))
    b1, b2, _ = st.columns([1, 1, 3])
    nombre = t("archivo.sentencia")
    b1.download_button(t("btn.pdf"), sentencia_a_pdf(s, estado.get("informe_pericial"), estado.get("escrito_fiscal"),
                                                     estado.get("escrito_defensa"), idioma=idioma(), traducida=es_traduccion),
                       file_name=f"{nombre}_{s.id_caso}.pdf", mime="application/pdf", width="stretch")
    b2.download_button(t("btn.json"), original.model_dump_json(indent=2), file_name=f"{nombre}_{original.id_caso}.json",
                       mime="application/json", width="stretch")


# ---------------------------------------------------------------------------
# Barra lateral
# ---------------------------------------------------------------------------

instalados, error_servidor = modelos_instalados()
# Los format_func se evalúan al pintar el widget; se atan al catálogo del idioma actual para no depender de session_state
# en el momento de la llamada (AppTest, por ejemplo, los vuelve a llamar fuera de la ejecución del script).
TX = TEXTOS[idioma()]

with st.sidebar:
    st.radio(TEXTOS["en"]["idioma.etiqueta"], list(IDIOMAS), key="lang", horizontal=True,
             format_func=lambda c: NOMBRE_IDIOMA[c])  # por defecto el primero: inglés

    st.header(t("lat.expediente"))
    origen = st.radio(t("lat.origen"), [ORIGEN_CASO, ORIGEN_SUBIR, ORIGEN_PEGAR], key="origen",
                      format_func=lambda o: TX[f"origen.{o}"], label_visibility="collapsed")
    expediente_texto, id_caso = "", None
    if origen == ORIGEN_CASO:
        casos = casos_benchmark()
        elegido = st.selectbox(t("caso.etiqueta"), [CASO_DEMO, *casos], key="caso",
                               format_func=lambda c: TX["caso.demo"] if c == CASO_DEMO else c, label_visibility="collapsed")
        if elegido == CASO_DEMO:
            expediente_texto, id_caso = demo.EXPEDIENTE, demo.ID_CASO
        else:
            id_caso, expediente_texto = casos[elegido]
    else:
        if en_nube():  # el expediente saldría del equipo: aviso junto al sitio donde se sube o pega
            aviso_privacidad()
        if origen == ORIGEN_SUBIR:
            archivo = st.file_uploader(t("subir.etiqueta"), type=["pdf", "txt", "md"], key="archivo")
            if archivo:
                expediente_texto = extraer_texto(archivo.getvalue(), archivo.name)
        else:
            expediente_texto = st.text_area(t("pegar.etiqueta"), height=200, placeholder=t("pegar.ejemplo"), key="texto")

    st.header(t("lat.modelos"))
    etiqueta_local = t("modo.nube", proveedor=nombre_proveedor()) if en_nube() else TX["modo.local"]
    etiqueta_demo = TX["modo.demo"]
    modo = st.radio(t("modo.etiqueta"), [MODO_LOCAL, MODO_DEMO], index=0 if instalados else 1, key="modo",
                    format_func=lambda m: etiqueta_local if m == MODO_LOCAL else etiqueta_demo, label_visibility="collapsed")
    modelos_elegidos: dict[str, str] = {}
    perfil = config.PERFIL
    if modo == MODO_LOCAL:
        if error_servidor:
            st.error(mensaje_backend(error_servidor))
            st.caption(t("servidor.instalar") if config.LLM_BACKEND == "openai" else t("ollama.instalar"))
        else:
            perfil = st.selectbox(t("perfil.etiqueta"), list(config.PERFILES), index=list(config.PERFILES).index(config.PERFIL),
                                  format_func=lambda p: TX.get(f"perfil.{p}", p), help=t("perfil.ayuda"), key="perfil")
            for rol in ("perito", "partes", "juez"):
                por_defecto = config.modelo_de(rol, perfil)
                opciones_m = sorted(set(instalados) | {por_defecto})
                modelos_elegidos[rol] = st.selectbox(t(f"rol.{rol}"), opciones_m, index=opciones_m.index(por_defecto),
                                                     key=f"modelo_{rol}_{perfil}")
            faltan = [m for m in set(modelos_elegidos.values()) if m not in instalados and f"{m}:latest" not in instalados]
            for m in faltan:
                st.warning(t("falta_modelo", modelo=m))
    st.header(t("lat.opciones"))
    replica = st.toggle(t("opt.replica"), value=False, help=t("opt.replica_ayuda"), key="replica")
    reintentos = st.slider(t("opt.reintentos"), 0, 2, config.MAX_REINTENTOS, key="reintentos")
    with st.expander(t("opt.avanzado")):
        usar_rag = st.toggle(t("opt.rag"), value=True, key="usar_rag")
        usar_validador = st.toggle(t("opt.validador"), value=True, key="usar_validador")
        usar_cache = st.toggle(t("opt.cache"), value=config.LLM_CACHE, key="usar_cache")
    velocidad = st.slider(t("opt.pausa"), 0.0, 2.0, 0.6, key="velocidad") if modo == MODO_DEMO else 0.0

    iniciar = st.button(t("btn.iniciar"), type="primary", width="stretch", disabled=not expediente_texto.strip(), key="iniciar")

# ---------------------------------------------------------------------------
# Cuerpo
# ---------------------------------------------------------------------------

st.title("⚖️ AbogacIA")
st.caption(t("app.subtitulo"))
st.warning(t("app.aviso_propuestas"))
if en_nube() and modo == MODO_LOCAL:
    aviso_privacidad()

tab_juicio, tab_metricas = st.tabs([t("tab.juicio"), t("tab.metricas")])

with tab_juicio:
    preparado = preparar_expediente(expediente_texto) if expediente_texto.strip() else None
    if preparado:
        for aviso in preparado.avisos:
            st.info(mensaje_backend(aviso))
        if preparado.sospechas:
            st.error(t("inyeccion"))
            for frag in preparado.sospechas[:3]:
                st.code(frag, language=None)
    with st.expander(t("exp.titulo"), expanded=not iniciar and "resultado" not in st.session_state):
        st.text(preparado.texto if preparado else t("exp.vacio"))

    if iniciar and preparado:
        st.session_state.pop("resultado", None)
        stats: dict = {}
        if modo == MODO_LOCAL:
            if error_servidor:
                st.error(t("ollama.no_disponible", detalle=mensaje_backend(error_servidor)))
                st.stop()
            opciones = Opciones(perfil=perfil, modelos=modelos_elegidos, replica=replica, usar_rag=usar_rag,
                                usar_validador=usar_validador, max_reintentos=reintentos, cache=usar_cache)
            pipeline = Pipeline(opciones)
            problemas = pipeline.problemas()
            if problemas:
                st.error(t("no_se_puede_iniciar") + "\n\n" + "\n".join(f"- {mensaje_backend(p)}" for p in problemas))
                st.stop()
            if pipeline.consulta.aviso:
                st.info(mensaje_backend(pipeline.consulta.aviso))
            pasos = pipeline.stream(expediente_texto, id_caso)
        else:
            pasos = construir_grafo(max_reintentos=reintentos).stream({"expediente": preparado.texto}, stream_mode="updates")

        st.subheader(t("perito.titulo"))
        zona_perito = st.empty()
        col_fiscal, col_defensa, col_delib = st.columns(3)
        col_fiscal.markdown(t("col.acusacion"))
        col_defensa.markdown(t("col.defensa"))
        col_delib.markdown(t("col.deliberacion"))
        zona_fiscal, zona_defensa = col_fiscal.empty(), col_defensa.empty()
        zona_fiscal.caption(t("esperando_perito"))
        zona_defensa.caption(t("esperando_perito"))
        zona_delib = col_delib.container()
        with zona_delib:
            aviso = st.empty()
            aviso.info(t("paso.perito"))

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
                            st.markdown(t("hechos") + " " + " ".join(f"({i}) {h}" for i, h in enumerate(informe.hechos, start=1)))
                            tabla = pd.DataFrame([e.model_dump() for e in informe.evidencias])
                            tabla["tipo"] = tabla["tipo"].map(lambda x: texto_de("tipo", x))
                            tabla["favorece"] = tabla["favorece"].map(lambda x: texto_de("favorece", x))
                            tabla = tabla.rename(columns={c: t(f"tabla.{c}") for c in tabla.columns})
                            st.dataframe(tabla, hide_index=True, width="stretch")
                        aviso.info(t("paso.partes"))
                    elif nodo in ("fiscal", "defensor"):
                        rol = "FISCAL" if nodo == "fiscal" else "DEFENSA"
                        intentos[rol] += 1
                        zona = zona_fiscal if rol == "FISCAL" else zona_defensa
                        with zona.container():
                            pintar_escrito(upd["escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"], intentos[rol])
                            consultas = (upd.get("consultas_legales") or {}).get(rol)
                            if consultas:
                                st.caption(t("consultas") + " · ".join(consultas))
                        aviso.info(t("paso.validador"))
                    elif nodo == "replica":
                        if "escrito_fiscal" in (upd or {}):  # tras una corrección el nodo se reactiva sin cambios
                            for rol, zona in (("FISCAL", zona_fiscal), ("DEFENSA", zona_defensa)):
                                with zona.container():
                                    pintar_escrito(upd["escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"], intentos[rol])
                        aviso.info(t("paso.validador"))
                    elif nodo == "validador":
                        with zona_delib:
                            for v in upd.get("validaciones", []):
                                pintar_validacion(v)
                                if v.argumentos_descartados:
                                    zona = zona_fiscal if v.rol == "FISCAL" else zona_defensa
                                    with zona.container():
                                        st.caption(t("depurado"))
                                        pintar_escrito(estado_final["escrito_fiscal" if v.rol == "FISCAL" else "escrito_defensa"], intentos[v.rol])
                        hay_correccion = any(errs for errs in (upd.get("errores_pendientes") or {}).values())
                        aviso.info(t("paso.correccion") if hay_correccion else t("paso.juez"))
                    elif nodo == "juez":
                        aviso.empty()
                        with zona_delib:
                            st.success(t("juez.listo"))
        except LLMError as e:
            aviso.empty()
            st.error(t("modelo_fallo", detalle=mensaje_backend(str(e))))
            st.stop()

        estado_final["_fin"] = True
        # Claves estables (no el texto mostrado): se traducen al pintar, así cambiar de idioma no pierde nada.
        stats = {"tiempo": f"{time.perf_counter() - inicio:.0f} s"}
        if modo == MODO_LOCAL:
            u = pipeline.llm.uso
            stats |= {"modelos": " / ".join(pipeline.llm.modelos.values()), "llamadas": u.llamadas,
                      "tokens": f"{u.tokens_prompt} + {u.tokens_salida}",
                      "proveedor": proveedor(config.LLM_BACKEND, config.LLM_URL)}
            for a in u.avisos:
                st.warning(mensaje_backend(a))
        st.session_state["resultado"] = {"estado": estado_final, "stats": stats, "modo": modo}

    if "resultado" in st.session_state and st.session_state["resultado"].get("modo", modo) != modo:
        # C1: una sentencia de la demostración no debe seguir en pantalla (y parecer real) al cambiar de modo
        st.session_state.pop("resultado")
        st.info(t("ocultada"))
    if "resultado" in st.session_state:
        st.divider()
        r = st.session_state["resultado"]
        if r.get("modo") == MODO_DEMO:
            st.warning(t("demo.aviso"))
        pintar_sentencia(r["estado"]["sentencia"], r["estado"], r["stats"])
    elif not iniciar:
        st.info(t("elige_expediente"))

with tab_metricas:
    resultados = cargar_resultados()
    if not resultados:
        st.info(t("met.vacio"))
    else:
        etiquetas = [f"{d['archivo']} · {t('met.juez')} {d['meta']['modelos']['juez']}" for d in resultados]
        elegida = resultados[etiquetas.index(st.selectbox(t("met.ejecucion"), etiquetas, key="ejecucion"))]
        res, meta = elegida["resumen"], elegida["meta"]
        st.caption(t("met.linea", fecha=meta.get("fecha"), modelos=", ".join(f"{t('mrol.' + k)} {v}" for k, v in (meta.get("modelos") or {}).items()), replica=meta.get("replica"),
                     rag=meta.get("usar_rag"), validador=meta.get("usar_validador")))
        c = st.columns(4)
        c[0].metric(t("met.concordancia"), f"{res['concordancia_fallo_pct']} %")
        c[1].metric(t("met.citas"), f"{res['citas_pertinentes_pct_aprox']} %")
        c[2].metric(t("met.formato"), f"{res['formato_valido_pct']} %")
        c[3].metric(t("met.latencia"), f"{res['latencia_mediana_s']} s")
        c = st.columns(4)
        c[0].metric(t("met.in_dubio_esperado"), f"{res.get('in_dubio_coincide_pct', '—')} %")
        c[1].metric(t("met.in_dubio_absuelve"), f"{res['in_dubio_absuelve_pct']} %")
        c[2].metric(t("met.equilibrio"), f"{res['equilibrio_pct']} %")
        c[3].metric(t("met.proveedor"), nombre_proveedor(meta.get("proveedor")) if meta.get("proveedor")
                    else (t("met.ollama_local") if meta.get("backend", "ollama") == "ollama" else meta.get("backend")))
        marca = {True: "✅", False: "❌", None: "—"}
        st.dataframe(pd.DataFrame([{t("met.criterio"): criterio(k), t("met.estado"): t("sin_medir") if v is None and k in SIN_MEDIR else marca[v]}
                                   for k, v in res["criterios"].items()]),
                     hide_index=True, width="stretch")
        st.markdown(t("met.por_caso"))
        columnas = ["id_caso", "categoria", "esperado", "fallo", "in_dubio", "segundos",
                    "necesito_correccion", "citas_total", "citas_existentes", "error"]
        por_caso = pd.DataFrame(elegida["casos"])[columnas]
        for col in ("esperado", "fallo"):
            por_caso[col] = por_caso[col].map(lambda x: texto_de("fallo", x) if isinstance(x, str) else x)
        st.dataframe(por_caso.rename(columns={c_: t(f"col.{c_}") for c_ in columnas}), hide_index=True, width="stretch")
        if len(resultados) > 1:
            st.markdown(t("met.comparativa"))
            st.dataframe(pd.DataFrame([{
                t("cmp.archivo"): d["archivo"], t("cmp.juez"): d["meta"]["modelos"]["juez"], t("cmp.partes"): d["meta"]["modelos"]["partes"],
                t("cmp.rag"): d["meta"].get("usar_rag"), t("cmp.validador"): d["meta"].get("usar_validador"),
                t("cmp.replica"): d["meta"].get("replica"),
                t("cmp.fallo_pct"): d["resumen"]["concordancia_fallo_pct"], t("cmp.citas_pct"): d["resumen"]["citas_pertinentes_pct_aprox"],
                t("cmp.mediana"): d["resumen"]["latencia_mediana_s"],
            } for d in resultados]), hide_index=True, width="stretch")
        st.caption(t("met.pie"))
