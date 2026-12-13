"""Interfaz de AbogacIA.

Ejecutar:  python -m streamlit run app/prototipo.py

Carga del expediente (caso del benchmark, PDF, texto), debate en directo (escritos de la acusación y la defensa y registro
del Validador), propuesta de sentencia exportable a PDF y panel de evaluación con las métricas del benchmark. Con Ollama
todo se ejecuta en local; el modo "Demostración" usa un caso fijo y no necesita ningún modelo.

El aspecto (EB Garamond, tablas editoriales, la sentencia como una hoja) está en ``.streamlit/config.toml`` y ``app/estilo.css``.

La interfaz está en inglés por defecto y se puede cambiar a español (selector «Language / Idioma»). Solo se
traduce la interfaz: el razonamiento de los agentes sigue en español. La lógica usa claves internas estables
("local", "demo", "CULPABLE"...), nunca el texto que se muestra.
"""

from __future__ import annotations

import hashlib
import json
import re
import html
import sys
import time
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from abogacia import config, demo, demo_clase, demo_clase_en  # noqa: E402
from abogacia.benchmark import cargar_casos  # noqa: E402
from abogacia.evaluacion import SIN_MEDIR, cargar_resultados, proveedor  # noqa: E402
from abogacia.exportar import sentencia_a_pdf  # noqa: E402
from abogacia.grafo import construir_grafo  # noqa: E402
from abogacia.historial import DEPURADO, DEVUELTO, SIN_CORREGIR, VALIDO, historial_por_rol, hubo_correccion, resumen_rol  # noqa: E402
from abogacia.ids import numero_legible  # noqa: E402
from abogacia.ingesta import extraer_texto, preparar_expediente  # noqa: E402
from abogacia.llm import LLMError, crear_backend  # noqa: E402
from abogacia.pipeline import Opciones, Pipeline  # noqa: E402
from abogacia.traduccion import etiqueta_motor, traducir_textos, traduccion_activa  # noqa: E402
from abogacia.schemas import Escrito, ResultadoValidacion, SentenciaJudicial  # noqa: E402
from app.i18n import (  # noqa: E402
    IDIOMAS, NOMBRE_IDIOMA, TEXTOS, backend_en_nube, criterio, idioma, mensaje_backend, ordinal, t,
)

AQUI = Path(__file__).resolve().parent
st.set_page_config(page_title="AbogacIA", page_icon=str(AQUI / "static" / "icono.png"), layout="wide")
st.html(f"<style>{(AQUI / 'estilo.css').read_text(encoding='utf-8')}</style>")

# Claves internas (no se muestran tal cual; ver t("modo.*"), t("origen.*"))
MODO_LOCAL, MODO_DEMO = "local", "demo"
ORIGEN_CASO, ORIGEN_SUBIR, ORIGEN_PEGAR = "benchmark", "subir", "pegar"
CASO_DEMO = "__demo__"
CASO_CLASE = "__clase__"  # caso guionizado de la presentación (abogacia/demo_clase.py): siempre igual, sin modelos
CLASE_PARTE = {"ACUSACION": "pa", "DEFENSA": "pd", "NEUTRA": "pn"}  # color de cada parte en la tabla del Perito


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
    return {f"{c.id_caso}: {c.titulo}": (c.id_caso, c.expediente) for c in cargar_casos()}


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


def esc(valor) -> str:
    """Texto seguro para meter en HTML (los escritos y las sentencias los redacta un modelo)."""
    return html.escape(str(valor), quote=True)


def celda(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return t("si") if v else t("no")
    if isinstance(v, float):
        return f"{v:.1f}"
    return str(v)


def tabla_html(cabecera: list[str], filas: list[list], ancha: bool = False) -> str:
    """Tabla editorial (filetes finos, sin rejilla). Una celda puede ser (texto, clase) para darle estilo propio;
    las columnas con solo números se alinean a la derecha. Con ``ancha`` no se parten las líneas (tablas de muchas columnas)."""
    es_num = [all(r[i] is None or (isinstance(r[i], (int, float)) and not isinstance(r[i], bool)) for r in filas) for i in range(len(cabecera))]
    cab = "".join(f'<th class="{"num" if es_num[i] else ""}">{esc(c)}</th>' for i, c in enumerate(cabecera))
    cuerpo = ""
    for fila in filas:
        celdas = ""
        for i, v in enumerate(fila):
            texto, clase = v if isinstance(v, tuple) else (v, "")
            celdas += f'<td class="{(clase + (" num" if es_num[i] else "")).strip()}">{esc(celda(texto))}</td>'
        cuerpo += f"<tr>{celdas}</tr>"
    return f'<div class="tw"><table class="ed{" ancha" if ancha else ""}"><thead><tr>{cab}</tr></thead><tbody>{cuerpo}</tbody></table></div>'


def cifras_html(items: list[tuple[str, str]]) -> str:
    celdas = "".join(f"<div><dt>{esc(etiqueta)}</dt><dd>{esc(valor)}</dd></div>" for etiqueta, valor in items)
    return f'<dl class="cifras c4">{celdas}</dl>'


def estado_etiqueta(clave: str) -> str:
    return t(f"estado.{clave}")


def cabecera_html(id_caso: str | None, estado: str, modo_texto: str, reintentos: int, demo_activo: bool) -> str:
    titulo = t("cab.expediente", id=esc(id_caso)) if id_caso else t("cab.sin_ref")
    datos = "".join(f"<div><dt>{esc(e)}</dt><dd>{esc(v)}</dd></div>"
                    for e, v in ((t("cab.estado"), estado_etiqueta(estado)), (t("cab.modo"), modo_texto), (t("cab.reintentos"), reintentos)))
    aviso = f'<p class="demo">{esc(t("demo.aviso"))}</p>' if demo_activo else ""
    return f'<header class="cab"><h1>{titulo}</h1><p class="sub">{esc(t("app.subtitulo"))}</p><dl class="datos">{datos}</dl>{aviso}</header>'


def citas_texto(evidencias: list[str], articulos: list[str]) -> str:
    """«Evidencias E1, E2. Art. 234.»"""
    partes = []
    if evidencias:
        partes.append(f"{t('cita.evs' if len(evidencias) > 1 else 'cita.ev1')} {', '.join(evidencias)}.")
    if articulos:
        partes.append(f"{t('cita.arts' if len(articulos) > 1 else 'cita.art1')} {', '.join(numero_legible(a) for a in articulos)}.")
    return " ".join(partes)


def citas_en_linea(evidencias: list[str], articulos: list[str] = ()) -> str:
    """Referencias entre paréntesis y en gris al final de un párrafo de la sentencia (markdown): «(E1, E2)» o «(art. 234)»."""
    refs = [*evidencias, *(f"{t('chip.articulo')} {numero_legible(a)}" for a in articulos)]
    return f" :gray[*({', '.join(refs)})*]" if refs else ""


def escrito_html(escrito: Escrito, intento: int, previa: ResultadoValidacion | None = None,
                 consultas: list[str] | None = None, depurado: bool = False, errores: list | None = None) -> str:
    """``errores``: los de un intento fallido; marca (tachados, con su motivo) los argumentos que no pasaron la verificación."""
    lista = errores if errores is not None else (previa.errores if previa else [])
    malos = {e.argumento for e in lista}
    notas = ([t("escrito.corregido", intento=intento)] if intento > 1 else []) + ([t("depurado")] if depurado else [])
    h = [f'<p class="nota">{esc(n)}</p>' for n in notas]
    h.append(f"<p><b>{esc(t('escrito.pretension'))}</b> {esc(tt(escrito.pretension))}</p>")
    if escrito.pena_solicitada:
        h.append(f"<p><b>{esc(t('escrito.pena_solicitada'))}</b> {esc(tt(escrito.pena_solicitada))}</p>")
    for i, arg in enumerate(escrito.argumentos, start=1):
        replica = f" <i>({esc(t('escrito.replica'))})</i>" if arg.es_replica else ""
        cita = esc(citas_texto(arg.evidencias, arg.articulos))
        if cita:
            h_cita = f'<span class="cite">{cita}</span>'
        else:
            h_cita = ""
        if (i - 1) not in malos and errores is not None:
            h_cita += f'<span class="cite ok">✓ {esc(t("ver.arg_ok"))}</span>'
        if (i - 1) in malos and errores is not None:
            motivos = "; ".join(t("ver.motivo", ref=e.referencia, tipo=t(f"error.{e.tipo}")) for e in lista if e.argumento == i - 1)
            h_cita += f'<span class="cite mal">{esc(motivos)}</span>'
            h.append(f'<div class="arg bad"><span class="n">{i}.</span>{replica.strip()} <span class="t">{esc(tt(arg.texto))}</span>{h_cita}</div>')
            continue
        if (i - 1) in malos:
            h_cita += f'<span class="cite mal">{esc(t("escrito.cita_no_verificada"))}</span>'
        h.append(f'<div class="arg"><span class="n">{i}.</span>{replica.strip()} {esc(tt(arg.texto))}{h_cita}</div>')
    if consultas:
        h.append(f'<p class="nota">{esc(t("consultas") + "; ".join(tt(c) for c in consultas))}</p>')
    return f'<div class="esc">{"".join(h)}</div>'


def entrada_registro(v: ResultadoValidacion) -> tuple[str, str, bool]:
    """(quién, qué ha pasado, ¿es un fallo?) de una validación, para el registro."""
    quien = t("reg.etiqueta", parte=t(f"parte.{v.rol}"), intento=v.intento)
    if v.valido:
        return quien, t("val.ok"), False
    fallos = ", ".join(t("val.fallo_item", ref=e.referencia, tipo=t(f"error.{e.tipo}"), n=e.argumento + 1) for e in v.errores)
    if v.argumentos_descartados:
        return quien, t("val.descartados", fallos=fallos, n=v.argumentos_descartados), True
    return quien, t("val.devuelto", fallos=fallos), True


def registro_html(entradas: list[tuple[str, str, bool]]) -> str:
    filas = "".join(f'<div class="reg"><b>{esc(q)}</b><span class="{"mal" if mal else ""}">{esc(que)}</span></div>' for q, que, mal in entradas)
    return f'<div class="registro">{filas}</div>'


def tabla_evidencias(evidencias) -> str:
    # OCULTO (12-12): la columna «favorece» se quitó. Para revertir: añadir a cada fila
    #   (texto_de("favorece", e.favorece), "nw " + CLASE_PARTE.get(e.favorece, ""))
    # y "favorece" al final de la lista de columnas de abajo.
    filas = [[(e.id, "id"), texto_de("tipo", e.tipo), tt(e.descripcion),
              (f"«{tt(e.cita)}»" if e.cita else "—") + (f" ({t('tabla.cita_nv')})" if e.cita_verificada is False else ""),
              (tt(e.fuente), "nw")]
             for e in evidencias]
    return tabla_html([t(f"tabla.{c}") for c in ("id", "tipo", "descripcion", "cita", "fuente")], filas)


# --- Traducción: capa de presentación ---------------------------------------------------
# El estado del juicio y el PDF se quedan SIEMPRE en español, que es el original y lo que se
# verificó. Aquí solo se traduce lo que se pinta, justo antes de pintarlo, y se cachea por
# texto: Streamlit reejecuta el script en cada clic y sin caché se retraduciría la pantalla.


def _cache_trad() -> dict:
    return st.session_state.setdefault("trad_textos", {})


def preparar(textos) -> None:
    """Traduce de una vez lo que falte de ``textos``. En español no llama a nadie."""
    if idioma() != "en" or not traduccion_activa():
        return
    cache = _cache_trad()
    faltan = [x for x in dict.fromkeys(textos) if x and x.strip() and x not in cache]
    if not faltan:
        return
    with st.spinner(t("trad.spinner", modelo=etiqueta_motor())):
        res = traducir_textos(faltan)
    cache.update(res.mapa)
    if res.codigo:  # el motivo se enseña con el catálogo del idioma, no con el texto español del módulo
        avisos = st.session_state.setdefault("trad_avisos", [])
        msg = t(f"trad.err.{res.codigo}", modelo=etiqueta_motor())
        if msg not in avisos:
            avisos.append(msg)


def tt(valor):
    """Lo que se pinta de un texto del dominio: el inglés si lo tenemos, y si no, el español."""
    if not valor or idioma() != "en":
        return valor
    return _cache_trad().get(valor, valor)


def parrafos(texto: str) -> list:
    """Párrafos del expediente (separados por línea en blanco), con los saltos internos deshechos.

    Traducir línea a línea parte las frases por la mitad: el traductor pierde el sujeto y se
    lo inventa («había dejado» -> «I'd left it»). La unidad mínima con sentido es el párrafo.
    """
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", texto or "") if p.strip()]


def _textos_escrito(e) -> list:
    return [e.pretension, e.pena_solicitada, *(a.texto for a in e.argumentos)]


def textos_de_la_sentencia(estado: dict) -> list:
    """Todo el español que aparece en la verificación y en la hoja de la sentencia."""
    fuera: list = parrafos(estado.get("expediente") or "")
    informe = estado.get("informe_pericial")
    if informe is not None:
        fuera += [*informe.hechos, *informe.avisos]
        for e in informe.evidencias:
            fuera += [e.descripcion, e.cita, e.fuente]
    for clave in ("escrito_fiscal", "escrito_defensa"):
        if estado.get(clave) is not None:
            fuera += _textos_escrito(estado[clave])
    for v in estado.get("validaciones") or []:
        if getattr(v, "escrito", None) is not None:
            fuera += _textos_escrito(v.escrito)
    for lista in (estado.get("consultas_legales") or {}).values():
        fuera += list(lista or [])
    s = estado.get("sentencia")
    if s is not None:
        val = s.valoracion_argumentos
        fuera += [
            s.pena_impuesta,
            *(h.descripcion for h in s.hechos_probados),
            *(x for h in s.hechos_no_probados for x in (h.descripcion, h.motivo)),
            *(f.texto for f in s.fundamentos_de_derecho),
            *val.fiscal_aceptados, *val.fiscal_rechazados,
            *val.defensa_aceptados, *val.defensa_rechazados,
        ]
    return [x for x in fuera if x]


def frase(texto: str) -> str:
    """Cierra con punto un texto suelto para poder encadenar varios en un párrafo."""
    texto = texto.strip()
    return texto if texto[-1:] in ".;:!?" else texto + "."


def _estado_rol(rol: str, intentos: list) -> tuple[str, bool]:
    """(frase de estado, ¿es un problema?) de la verificación de una parte."""
    r = resumen_rol(intentos)
    texto = t(f"ver.estado.{r['estado']}", n=r["intentos"], d=r["descartados"])
    return texto, r["estado"] in ("depurado", "con_errores")


def _nota(texto: str, problema: bool = False) -> None:
    st.html(f'<p class="nota{" mal" if problema else ""}">{esc(texto)}</p>')


def _bloque_parte(rol: str, intentos: list, final: Escrito | None) -> None:
    """Escrito exacto de una parte con la marca de cada argumento. Verificado a la primera: el escrito y su mensaje debajo. Con
    correcciones: todos los intentos juntos (los fallidos con sus argumentos tachados y el motivo) y el estado al final."""
    st.markdown(f"**{t(f'ver.parte.{rol}')}**")
    texto, problema = _estado_rol(rol, intentos)
    if not hubo_correccion(intentos):
        if intentos[-1].escrito is not None:
            st.html(escrito_html(intentos[-1].escrito, 1, errores=[]))
        _nota(texto)
        return
    for i in intentos:
        if i.escrito is None:
            continue
        clave = {VALIDO: "valido", DEVUELTO: "devuelto", DEPURADO: "depurado", SIN_CORREGIR: "sin_corregir"}[i.resultado]
        with st.expander(t(f"ver.intento.{clave}", n=i.numero, k=len(i.errores), d=i.descartados), expanded=True):
            if i.errores:
                st.caption(t("ver.nota_corregido"))
            st.html(escrito_html(i.escrito, 1, errores=i.errores))
    ultimo = intentos[-1]
    if ultimo.resultado in (DEPURADO, SIN_CORREGIR) and final is not None:
        with st.expander(t("ver.final"), expanded=True):
            st.html(escrito_html(final, ultimo.numero, depurado=ultimo.resultado == DEPURADO))
    _nota(texto, problema)


def pintar_verificacion(estado: dict) -> None:
    """Sección de verificación, antes del Juez: Perito (citas literales y cifras) y los escritos de cada parte, exactos, con lo
    que pasó o falló en cada argumento. Fusiona lo que antes era el registro de validación."""
    historial = historial_por_rol(estado)
    informe = estado.get("informe_pericial")
    if not historial and informe is None:
        return
    with st.container(key="verificacion"):
        st.subheader(t("ver.titulo"))
        st.caption(t("ver.sub"))
        if idioma() == "en":
            st.caption(t("ver.en_espanol"))
        if informe is not None:
            st.markdown(f"**{t('ver.rol.PERITO')}**")
            con_cita = [e for e in informe.evidencias if e.cita]
            if con_cita:
                ok = sum(1 for e in con_cita if e.cita_verificada is not False)
                _nota(t("ver.perito.ok", n=ok, total=len(con_cita)), ok < len(con_cita))
            else:
                _nota(t("ver.perito.sin_citas"))
            sin_verificar = [e for e in con_cita if e.cita_verificada is False]
            if sin_verificar or informe.avisos:
                with st.expander(t("ver.perito.avisos"), expanded=False):
                    for e in sin_verificar:
                        st.markdown(f"- **{e.id}** ({t('tabla.cita_nv')}): «{tt(e.cita)}»")
                    for a in informe.avisos:
                        st.markdown(f"- {tt(a)}")
        for rol in ("FISCAL", "DEFENSA"):
            intentos = historial.get(rol, [])
            if intentos:
                _bloque_parte(rol, intentos, estado.get("escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"))
            else:
                st.markdown(f"**{t(f'ver.parte.{rol}')}**")
                _nota(t("ver.estado.sin_datos"))


def pintar_sentencia(original: SentenciaJudicial, estado: dict, stats: dict) -> None:
    preparar(textos_de_la_sentencia(estado))  # una sola llamada para toda la pantalla
    for aviso in st.session_state.get("trad_avisos", []):
        st.warning(aviso)
    pintar_verificacion(estado)  # antes del Juez, fuera de la hoja de la sentencia
    with st.container(key="hoja"):
        _pintar_sentencia(original, estado, stats)


def _pintar_sentencia(original: SentenciaJudicial, estado: dict, stats: dict) -> None:
    st.subheader(t("sent.titulo"))
    s = original
    with st.container(key="cifras"):
        c1, c2, c3 = st.columns(3)
        c1.metric(t("sent.fallo"), texto_de("fallo", s.fallo))
        c2.metric(t("sent.confianza"), texto_de("confianza", s.nivel_de_confianza))
        c3.metric(t("sent.in_dubio"), t("sent.aplicado") if s.aplicacion_in_dubio_pro_reo else t("sent.no_aplicado"))
    st.markdown(f"{t('sent.pena')} {tt(s.pena_impuesta) or t('sent.sin_pena')}")

    izq, der = st.columns(2, gap="large")
    with izq:
        st.markdown(t("sent.hechos_probados"))
        for i, h in enumerate(s.hechos_probados, start=1):
            st.markdown(f"*{ordinal(i, len(s.hechos_probados))}* {tt(h.descripcion)}{citas_en_linea(h.evidencias)}")
        if s.hechos_no_probados:
            st.markdown(t("sent.hechos_no_probados"))
            for i, h in enumerate(s.hechos_no_probados, start=1):
                st.markdown(f"*{ordinal(i, len(s.hechos_no_probados))}* {frase(tt(h.descripcion))} {t('sent.motivo')} {tt(h.motivo)}")
    notas: list[str] = []  # notas al pie de la hoja: cada fundamento remite a la suya con ¹ o ²
    with der:
        st.markdown(t("sent.fundamentos"))
        for i, f in enumerate(s.fundamentos_de_derecho, start=1):
            marca, nota = ("¹", t("sent.verificado")) if f.verificado_rag else ("²", t("sent.sin_cita"))
            if (marca, nota) not in notas:
                notas.append((marca, nota))
            st.markdown(f"*{ordinal(i, len(s.fundamentos_de_derecho))}* {tt(f.texto)}{citas_en_linea([], f.articulos)}{marca}")
        st.markdown(t("sent.valoracion"))
        v = s.valoracion_argumentos
        for clave, lista in (
            ("fiscal_aceptados", v.fiscal_aceptados), ("fiscal_rechazados", v.fiscal_rechazados),
            ("defensa_aceptados", v.defensa_aceptados), ("defensa_rechazados", v.defensa_rechazados),
        ):
            if lista:
                st.markdown(f"*{t('val.' + clave)}.* " + " ".join(frase(tt(x)) for x in lista))

    # Pie de la hoja: notas de los fundamentos y aviso legal (en español, el que mete el código en la sentencia).
    lineas = [f"{m} {n}" for m, n in sorted(notas, key=lambda x: "¹²".index(x[0]))]
    lineas.append(original.aviso if idioma() == "es" else t("aviso_sentencia"))
    if idioma() == "en":
        lineas.append(t("nota_razonamiento"))
        motor = t("trad.motor_clase") if original.id_caso == demo_clase.ID_CASO else etiqueta_motor()
        lineas.append(t("trad.pie", motor=motor))
    st.html('<div class="pie-hoja">' + "".join(f"<p>{esc(x)}</p>" for x in lineas) + "</div>")

    if stats:
        st.caption(". ".join(f"{t('stat.' + k)}: {nombre_proveedor(v) if k == 'proveedor' else v}" for k, v in stats.items()) + ".")
    b1, b2, _ = st.columns([1, 1, 4])
    nombre = t("archivo.sentencia")
    b1.download_button(t("btn.pdf"), sentencia_a_pdf(original, estado.get("informe_pericial"), estado.get("escrito_fiscal"),
                                                     estado.get("escrito_defensa"), idioma=idioma(), traducida=False,
                                                     validaciones=estado.get("validaciones")),
                       file_name=f"{nombre}_{s.id_caso}.pdf", mime="application/pdf")
    b2.download_button(t("btn.json"), original.model_dump_json(indent=2), file_name=f"{nombre}_{original.id_caso}.json",
                       mime="application/json")


# ---------------------------------------------------------------------------
# Barra lateral
# ---------------------------------------------------------------------------

instalados, error_servidor = modelos_instalados()
# Los format_func se evalúan al pintar el widget; se atan al catálogo del idioma actual para no depender de session_state
# en el momento de la llamada (AppTest, por ejemplo, los vuelve a llamar fuera de la ejecución del script).
TX = TEXTOS[idioma()]

with st.sidebar:
    st.subheader(t("lat.titulo"))
    st.radio(TEXTOS["en"]["idioma.etiqueta"], list(IDIOMAS), key="lang", horizontal=True,
             format_func=lambda c: NOMBRE_IDIOMA[c], label_visibility="collapsed")  # por defecto el primero: inglés

    st.header(t("lat.expediente"))
    origen = st.radio(t("lat.origen"), [ORIGEN_CASO, ORIGEN_SUBIR, ORIGEN_PEGAR], key="origen",
                      format_func=lambda o: TX[f"origen.{o}"], label_visibility="collapsed")
    expediente_texto, id_caso = "", None
    es_clase = False
    if origen == ORIGEN_CASO:
        casos = casos_benchmark()
        elegido = st.selectbox(t("caso.etiqueta"), [CASO_DEMO, *casos, CASO_CLASE], key="caso",
                               format_func=lambda c: TX["caso.demo"] if c == CASO_DEMO else demo_clase.ETIQUETA if c == CASO_CLASE else c,
                               label_visibility="collapsed")
        if elegido == CASO_CLASE:
            expediente_texto, id_caso, es_clase = demo_clase.EXPEDIENTE, demo_clase.ID_CASO, True
            # Traducción al inglés ya hecha: la caché la sirve sin llamar a ningún traductor (funciona sin internet).
            _cache_trad().update(demo_clase_en.TRADUCCIONES)
            st.session_state.pop("trad_avisos", None)  # los avisos que hubiera eran de otros textos
        elif elegido == CASO_DEMO or elegido not in casos:  # valor obsoleto al cambiar de idioma: caer a la demo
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
    velocidad = st.slider(t("opt.pausa"), 0.0, 2.0, 0.6, key="velocidad") if modo == MODO_DEMO or es_clase else 0.0

    iniciar = st.button(t("btn.iniciar"), type="primary", width="stretch", disabled=not expediente_texto.strip(), key="iniciar")

# ---------------------------------------------------------------------------
# Cuerpo
# ---------------------------------------------------------------------------

tab_juicio, tab_metricas = st.tabs([t("tab.juicio"), t("tab.metricas")])

with tab_juicio:
    # El caso de la presentación nunca usa modelos: la cabecera no dice «Local» aunque ese sea el modo elegido.
    modo_texto = etiqueta_local if modo == MODO_LOCAL and not es_clase else etiqueta_demo
    slot_cabecera = st.empty()

    def pintar_cabecera(estado: str) -> None:
        slot_cabecera.html(cabecera_html(id_caso, estado, modo_texto, reintentos, modo == MODO_DEMO and not es_clase))

    r_previo = st.session_state.get("resultado")
    pintar_cabecera("sentencia" if r_previo and r_previo.get("modo", modo) == modo else "espera")

    if en_nube() and modo == MODO_LOCAL and not es_clase:
        aviso_privacidad()
    preparado = preparar_expediente(expediente_texto) if expediente_texto.strip() else None
    if preparado:
        for aviso in preparado.avisos:
            st.info(mensaje_backend(aviso))
        if preparado.sospechas:
            st.error(t("inyeccion"))
            for frag in preparado.sospechas[:3]:
                st.code(frag, language=None)
    with st.expander(t("exp.titulo"), expanded=not iniciar and "resultado" not in st.session_state):
        if not preparado:
            st.text(t("exp.vacio"))
        else:
            # En inglés no se enseña español: se traduce al pintar. La caché por texto hace que
            # solo cueste la primera vez por expediente.
            parrafos_exp = parrafos(preparado.texto)
            preparar(parrafos_exp)
            st.text("\n\n".join(tt(x) for x in parrafos_exp))

    if iniciar and preparado:
        st.session_state.pop("resultado", None)
        pintar_cabecera("curso")
        stats: dict = {}
        if es_clase:  # guion fijo por el grafo y el Validador reales, en cualquier modo y sin servidor de modelos
            pasos = demo_clase.construir(max_reintentos=reintentos, replica=replica, usar_validador=usar_validador).stream(
                {"expediente": preparado.texto, "id_caso": demo_clase.ID_CASO}, stream_mode="updates")
        elif modo == MODO_LOCAL:
            if error_servidor:
                pintar_cabecera("interrumpido")
                st.error(t("ollama.no_disponible", detalle=mensaje_backend(error_servidor)))
                st.stop()
            opciones = Opciones(perfil=perfil, modelos=modelos_elegidos, replica=replica, usar_rag=usar_rag,
                                usar_validador=usar_validador, max_reintentos=reintentos, cache=usar_cache)
            pipeline = Pipeline(opciones)
            problemas = pipeline.problemas()
            if problemas:
                pintar_cabecera("interrumpido")
                st.error(t("no_se_puede_iniciar") + "\n\n" + "\n".join(f"- {mensaje_backend(p)}" for p in problemas))
                st.stop()
            if pipeline.consulta.aviso:
                st.info(mensaje_backend(pipeline.consulta.aviso))
            pasos = pipeline.stream(expediente_texto, id_caso)
        else:
            pasos = construir_grafo(max_reintentos=reintentos).stream({"expediente": preparado.texto}, stream_mode="updates")

        st.subheader(t("perito.titulo"))
        zona_perito = st.empty()
        st.subheader(t("escritos.titulo"))
        col_fiscal, col_defensa = st.columns(2, gap="large")
        with col_fiscal, st.container(key="esc_fiscal"):
            st.markdown(t("col.acusacion"))
            zona_fiscal = st.empty()
            zona_fiscal.caption(t("esperando_perito"))
        with col_defensa, st.container(key="esc_defensa"):
            st.markdown(t("col.defensa"))
            zona_defensa = st.empty()
            zona_defensa.caption(t("esperando_perito"))
        titulo_registro = st.empty()  # el registro es solo el avance en vivo: al acabar lo recoge la sección Verification
        titulo_registro.subheader(t("reg.titulo"))
        linea_estado = st.empty()
        linea_estado.caption(t("paso.perito"))
        zona_registro = st.empty()
        registro: list[tuple[str, str, bool]] = []

        intentos = {"FISCAL": 0, "DEFENSA": 0}
        depurados = {"FISCAL": False, "DEFENSA": False}  # ¿se descartaron argumentos de su escrito?
        consultas_acum: dict = {}
        validaciones_acum: list = []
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
                            st.markdown(t("hechos") + " " + " ".join(f"({i}) {tt(h)}" for i, h in enumerate(informe.hechos, start=1)))
                            st.html(tabla_evidencias(informe.evidencias))
                        linea_estado.caption(t("paso.partes"))
                    elif nodo in ("fiscal", "defensor"):
                        rol = "FISCAL" if nodo == "fiscal" else "DEFENSA"
                        intentos[rol] += 1
                        zona = zona_fiscal if rol == "FISCAL" else zona_defensa
                        consultas = (upd.get("consultas_legales") or {}).get(rol)
                        consultas_acum.update(upd.get("consultas_legales") or {})
                        zona.html(escrito_html(upd["escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"], intentos[rol], consultas=consultas))
                        linea_estado.caption(t("paso.validador"))
                    elif nodo == "replica":
                        if "escrito_fiscal" in (upd or {}):  # tras una corrección el nodo se reactiva sin cambios
                            for rol, zona in (("FISCAL", zona_fiscal), ("DEFENSA", zona_defensa)):
                                zona.html(escrito_html(upd["escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"], intentos[rol]))
                        linea_estado.caption(t("paso.validador"))
                    elif nodo == "validador":
                        for v in upd.get("validaciones", []):
                            validaciones_acum.append(v)
                            registro.append(entrada_registro(v))
                            zona_registro.html(registro_html(registro))
                            if v.argumentos_descartados:
                                depurados[v.rol] = True
                                zona = zona_fiscal if v.rol == "FISCAL" else zona_defensa
                                zona.html(escrito_html(estado_final["escrito_fiscal" if v.rol == "FISCAL" else "escrito_defensa"],
                                                       intentos[v.rol], depurado=True))
                        hay_correccion = any(errs for errs in (upd.get("errores_pendientes") or {}).values())
                        linea_estado.caption(t("paso.correccion") if hay_correccion else t("paso.juez"))
                    elif nodo == "juez":
                        linea_estado.empty()
                        registro.append((t("reg.juez"), t("juez.listo"), False))
                        zona_registro.html(registro_html(registro))
        except LLMError as e:
            linea_estado.empty()
            pintar_cabecera("interrumpido")
            st.error(t("modelo_fallo", detalle=mensaje_backend(str(e))))
            st.stop()

        estado_final["consultas_legales"] = consultas_acum
        estado_final["validaciones"] = validaciones_acum
        titulo_registro.empty()
        zona_registro.empty()
        estado_final["_fin"] = True
        # Las zonas vivas se pintaron mientras llegaban los pasos, cuando aún no había traducción:
        # se traduce la pantalla entera de una vez y se repintan con el resultado.
        preparar(textos_de_la_sentencia(estado_final))
        informe_final = estado_final.get("informe_pericial")
        if informe_final is not None:
            with zona_perito.container():
                st.markdown(t("hechos") + " " + " ".join(f"({i}) {tt(h)}" for i, h in enumerate(informe_final.hechos, start=1)))
                st.html(tabla_evidencias(informe_final.evidencias))
        for rol_final, zona_final in (("FISCAL", zona_fiscal), ("DEFENSA", zona_defensa)):
            clave_final = "escrito_fiscal" if rol_final == "FISCAL" else "escrito_defensa"
            if estado_final.get(clave_final) is not None:
                zona_final.html(escrito_html(estado_final[clave_final], intentos.get(rol_final, 1)))
        # Claves estables (no el texto mostrado): se traducen al pintar, así cambiar de idioma no pierde nada.
        stats = {"tiempo": f"{time.perf_counter() - inicio:.0f} s"}
        if modo == MODO_LOCAL and not es_clase:
            u = pipeline.llm.uso
            stats |= {"modelos": " / ".join(pipeline.llm.modelos.values()), "llamadas": u.llamadas,
                      "tokens": f"{u.tokens_prompt} + {u.tokens_salida}",
                      "proveedor": proveedor(config.LLM_BACKEND, config.LLM_URL)}
            for a in u.avisos:
                st.warning(mensaje_backend(a))
        st.session_state["resultado"] = {"estado": estado_final, "stats": stats, "modo": modo}
        pintar_cabecera("sentencia")

    if "resultado" in st.session_state and st.session_state["resultado"].get("modo", modo) != modo:
        # C1: una sentencia de la demostración no debe seguir en pantalla (y parecer real) al cambiar de modo
        st.session_state.pop("resultado")
        pintar_cabecera("espera")
        st.info(t("ocultada"))
    if "resultado" in st.session_state:
        r = st.session_state["resultado"]
        pintar_sentencia(r["estado"]["sentencia"], r["estado"], r["stats"])
    elif not iniciar:
        st.info(t("elige_expediente"))

with tab_metricas:
    st.html(f'<header class="cab"><h1>{esc(t("met.titulo"))}</h1></header>')
    resultados = cargar_resultados()
    if not resultados:
        st.info(t("met.vacio"))
    else:
        etiquetas = [f"{d['archivo']}: {t('met.juez')} {d['meta']['modelos']['juez']}" for d in resultados]
        elegida = resultados[etiquetas.index(st.selectbox(t("met.ejecucion"), etiquetas, key="ejecucion"))]
        res, meta = elegida["resumen"], elegida["meta"]
        st.caption(t("met.linea", fecha=meta.get("fecha"), modelos=", ".join(f"{t('mrol.' + k)} {v}" for k, v in (meta.get("modelos") or {}).items()),
                     replica=celda(meta.get("replica")), rag=celda(meta.get("usar_rag")), validador=celda(meta.get("usar_validador"))))
        prov = (nombre_proveedor(meta.get("proveedor")) if meta.get("proveedor")
                else (t("met.ollama_local") if meta.get("backend", "ollama") == "ollama" else meta.get("backend")))
        st.html(cifras_html([
            (t("met.concordancia"), f"{res['concordancia_fallo_pct']} %"), (t("met.citas"), f"{res['citas_pertinentes_pct_aprox']} %"),
            (t("met.formato"), f"{res['formato_valido_pct']} %"), (t("met.latencia"), f"{res['latencia_mediana_s']} s"),
            (t("met.in_dubio_esperado"), f"{res.get('in_dubio_coincide_pct', '—')} %"), (t("met.in_dubio_absuelve"), f"{res['in_dubio_absuelve_pct']} %"),
            (t("met.equilibrio"), f"{res['equilibrio_pct']} %"), (t("met.proveedor"), prov),
        ]))
        marca = {True: t("met.cumple"), False: (t("met.no_cumple"), "mal"), None: "—"}
        st.html(tabla_html([t("met.criterio"), t("met.estado")],
                           [[criterio(k), t("sin_medir") if v is None and k in SIN_MEDIR else marca[v]] for k, v in res["criterios"].items()]))
        st.markdown(t("met.por_caso"))
        columnas = ["id_caso", "categoria", "esperado", "fallo", "in_dubio", "segundos",
                    "necesito_correccion", "citas_total", "citas_existentes", "error"]
        filas = [[(texto_de("fallo", c[k]) if k in ("esperado", "fallo") and isinstance(c[k], str) else c[k]) for k in columnas]
                 for c in elegida["casos"]]
        st.html(tabla_html([t(f"col.{k}") for k in columnas], filas, ancha=True))
        if len(resultados) > 1:
            st.markdown(t("met.comparativa"))
            st.html(tabla_html(
                [t(f"cmp.{k}") for k in ("archivo", "juez", "partes", "rag", "validador", "replica", "fallo_pct", "citas_pct", "mediana")],
                [[d["archivo"], d["meta"]["modelos"]["juez"], d["meta"]["modelos"]["partes"], d["meta"].get("usar_rag"),
                  d["meta"].get("usar_validador"), d["meta"].get("replica"), d["resumen"]["concordancia_fallo_pct"],
                  d["resumen"]["citas_pertinentes_pct_aprox"], d["resumen"]["latencia_mediana_s"]] for d in resultados], ancha=True))
        st.caption(t("met.pie"))

st.html(f'<div class="pie"><span>{esc(t("pie.proyecto"))}</span><span>{esc(t("app.aviso_propuestas"))}</span></div>')
