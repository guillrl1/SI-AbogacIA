"""Exportación de la propuesta de sentencia a PDF (reportlab, sin dependencias del sistema).

El aspecto es el de la interfaz: EB Garamond (``abogacia/fuentes``, licencia SIL OFL), tinta casi negra, filetes finos en
vez de cajas, ordinales «Primero.», «Segundo.» como en una resolución judicial y notas al pie. Si faltan las fuentes se usa
Times, así que el PDF se genera igualmente.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from abogacia.historial import historial_por_rol, hubo_correccion
from abogacia.ids import numero_legible
from abogacia.schemas import Escrito, InformePericial, SentenciaJudicial

TINTA, GRIS, LINEA = colors.HexColor("#1E2329"), colors.HexColor("#5E6670"), colors.HexColor("#D5D9DD")
AZUL, GRANATE = colors.HexColor("#2B4C6F"), colors.HexColor("#8A3333")
_COLOR_PARTE = {"ACUSACION": "#8A3333", "DEFENSA": "#2B4C6F", "NEUTRA": "#5E6670"}

_FUENTES = Path(__file__).resolve().parent / "fuentes"
_TIPOS = {"Regular": "EBG", "Italic": "EBG-I", "SemiBold": "EBG-B", "SemiBoldItalic": "EBG-BI"}


def _registrar_fuentes() -> tuple[str, str, str, str]:
    """(normal, cursiva, negrita, negrita cursiva). EB Garamond si está; si no, Times."""
    try:
        for archivo, nombre in _TIPOS.items():
            if nombre not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(nombre, str(_FUENTES / f"EBGaramond-{archivo}.ttf")))
        pdfmetrics.registerFontFamily("EBG", normal="EBG", italic="EBG-I", bold="EBG-B", boldItalic="EBG-BI")
        return "EBG", "EBG-I", "EBG-B", "EBG-BI"
    except Exception:  # fuentes ausentes o dañadas
        return "Times-Roman", "Times-Italic", "Times-Bold", "Times-BoldItalic"


_ORDINALES = {
    "es": ("Primero", "Segundo", "Tercero", "Cuarto", "Quinto", "Sexto", "Séptimo", "Octavo", "Noveno", "Décimo"),
    "en": ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Ninth", "Tenth"),
}
_UNICO = {"es": "Único", "en": "Sole"}


def _ordinal(i: int, total: int, idioma: str) -> str:
    if total == 1:
        return _UNICO[idioma] + "."
    lista = _ORDINALES[idioma]
    return (lista[i - 1] if i <= len(lista) else str(i)) + "."


# Etiquetas fijas del documento. El contenido generado por los agentes (hechos, fundamentos...) sigue en español.
_ETIQUETAS = {
    "es": {
        "titulo": "Propuesta de sentencia", "expediente": "Expediente", "fallo": "Fallo", "pena": "Pena impuesta.",
        "sin_pena": "ninguna (absolución)", "in_dubio": "In dubio pro reo", "aplicado": "Aplicado", "no_aplicado": "No aplicado",
        "confianza": "Confianza", "probados": "Hechos probados", "no_probados": "Hechos no probados", "motivo": "Motivo.",
        "fundamentos": "Fundamentos de derecho", "verificado": "Artículos verificados en el Código Penal.",
        "sin_cita": "Razonamiento sin cita.", "valoracion": "Valoración de los argumentos",
        "fiscal_aceptados": "Fiscal, aceptados", "fiscal_rechazados": "Fiscal, rechazados",
        "defensa_aceptados": "Defensa, aceptados", "defensa_rechazados": "Defensa, rechazados",
        "anexo_a": "Anexo A. Matriz de evidencias del Perito", "anexo_b": "Anexo B. Escrito de la Fiscalía",
        "anexo_c": "Anexo C. Escrito de la Defensa", "tipo": "Tipo", "fuente": "Fuente", "favorece": "Favorece", "cita_nv": "cita no verificada",
        "anexo_d": "Anexo D. Rastro de verificación", "intento": "Intento", "arg": "Argumento", "parte_FISCAL": "Fiscal", "parte_DEFENSA": "Defensa",
        "r_valido": "verificado", "r_devuelto": "devuelto al Validador y corregido después", "r_depurado": "se descartaron argumentos no verificables", "r_sin_corregir": "con errores sin corregir",
        "e_EVIDENCIA_INEXISTENTE": "evidencia inexistente", "e_ARTICULO_INEXISTENTE": "artículo inexistente o derogado", "e_ARGUMENTO_SIN_CITAS": "argumento sin citas", "e_CITA_ARTICULO_NO_VERIFICADA": "cita del artículo no verificada",
        "descripcion": "Descripción", "pretension": "Pretensión.", "pena_solicitada": "Pena solicitada.",
        "art": "art.", "evidencias": "Evidencias", "evidencia": "Evidencia", "arts": "Arts.", "art1": "Art.",
        "pie": "AbogacIA. Prototipo académico. Sujeto a revisión humana.", "pagina": "Página",
        "aviso_extra": "", "nota": "", "nota_traduccion": "",
    },
    "en": {
        "titulo": "Proposed judgment", "expediente": "Case file", "fallo": "Verdict", "pena": "Sentence imposed.",
        "sin_pena": "none (acquittal)", "in_dubio": "In dubio pro reo", "aplicado": "Applied", "no_aplicado": "Not applied",
        "confianza": "Confidence", "probados": "Proven facts", "no_probados": "Facts not proven", "motivo": "Reason.",
        "fundamentos": "Legal grounds", "verificado": "Articles verified in the Criminal Code.",
        "sin_cita": "Reasoning without citation.", "valoracion": "Assessment of the arguments",
        "fiscal_aceptados": "Prosecutor, accepted", "fiscal_rechazados": "Prosecutor, rejected",
        "defensa_aceptados": "Defence, accepted", "defensa_rechazados": "Defence, rejected",
        "anexo_a": "Annex A. Expert witness evidence matrix", "anexo_b": "Annex B. Prosecution brief",
        "anexo_c": "Annex C. Defence brief", "tipo": "Type", "fuente": "Source", "favorece": "Favours", "cita_nv": "unverified quotation",
        "anexo_d": "Annex D. Verification trail", "intento": "Attempt", "arg": "Argument", "parte_FISCAL": "Prosecutor", "parte_DEFENSA": "Defence",
        "r_valido": "verified", "r_devuelto": "returned by the Validator and corrected afterwards", "r_depurado": "unverifiable arguments were discarded", "r_sin_corregir": "errors left uncorrected",
        "e_EVIDENCIA_INEXISTENTE": "non-existent evidence", "e_ARTICULO_INEXISTENTE": "non-existent or repealed article", "e_ARGUMENTO_SIN_CITAS": "argument without citations", "e_CITA_ARTICULO_NO_VERIFICADA": "article quotation not verified",
        "descripcion": "Description", "pretension": "Claim.", "pena_solicitada": "Sentence requested.",
        "art": "art.", "evidencias": "Evidence", "evidencia": "Evidence", "arts": "Arts.", "art1": "Art.",
        "pie": "AbogacIA. Academic prototype. Subject to human review.", "pagina": "Page",
        "aviso_extra": "Proposed judgment generated by an AI system for academic purposes only. It has no legal validity "
                       "and must be reviewed by a professional.",
        "nota": "The reasoning is generated in Spanish because the sources (the Spanish Criminal Code and the case files) "
                "are in Spanish.",
        "nota_traduccion": "The judgment text (not the annexes) is an automatic translation by a local model. "
                           "The Spanish original is the one that counts.",
    },
}
_FALLO = {"es": {"CULPABLE": "Culpable", "NO_CULPABLE": "No culpable"}, "en": {"CULPABLE": "Guilty", "NO_CULPABLE": "Not guilty"}}
_CONFIANZA = {"es": {"ALTO": "Alta", "MEDIO": "Media", "BAJO": "Baja"}, "en": {"ALTO": "High", "MEDIO": "Medium", "BAJO": "Low"}}
_TIPO = {"es": {}, "en": {"TESTIFICAL": "Testimonial", "DOCUMENTAL": "Documentary", "PERICIAL": "Expert", "MATERIAL": "Physical"}}
_FAVORECE = {"es": {}, "en": {"ACUSACION": "Prosecution", "DEFENSA": "Defence", "NEUTRA": "Neutral"}}


def _e(texto) -> str:
    return escape(str(texto)).replace("\n", "<br/>")


def _frase(texto: str) -> str:
    texto = texto.strip()
    return texto if texto[-1:] in ".;:!?" else texto + "."


def sentencia_a_pdf(
    sentencia: SentenciaJudicial,
    informe: Optional[InformePericial] = None,
    fiscal: Optional[Escrito] = None,
    defensa: Optional[Escrito] = None,
    idioma: str = "es",
    traducida: bool = False,
    validaciones: Optional[list] = None,
) -> bytes:
    """PDF de la propuesta de sentencia. ``idioma`` ("es" por defecto, o "en") cambia las etiquetas fijas.

    ``traducida=True`` indica que ``sentencia`` es una traducción automática (ver ``abogacia.traduccion``): en inglés se
    añade una nota. Los anexos (informe y escritos) siguen en español."""
    idioma = idioma if idioma in _ETIQUETAS else "es"
    L = _ETIQUETAS[idioma]
    f_n, f_i, f_b, _f_bi = _registrar_fuentes()

    normal = ParagraphStyle("n", fontName=f_n, fontSize=11, leading=15.5, textColor=TINTA, spaceAfter=6, alignment=TA_LEFT)
    pequeno = ParagraphStyle("s", parent=normal, fontSize=9.5, leading=12.5, spaceAfter=3)
    nota = ParagraphStyle("nota", parent=pequeno, textColor=GRIS, spaceAfter=2)
    titulo = ParagraphStyle("t", parent=normal, fontName=f_b, fontSize=26, leading=30, spaceAfter=2)
    subtitulo = ParagraphStyle("st", parent=normal, textColor=GRIS, spaceAfter=14)
    h2 = ParagraphStyle("h2", parent=normal, fontName=f_b, fontSize=15, leading=18, spaceBefore=14, spaceAfter=6, keepWithNext=1)
    etiqueta = ParagraphStyle("e", parent=normal, fontName=f_i, fontSize=9.5, leading=12, textColor=GRIS, spaceAfter=0)
    valor = ParagraphStyle("v", parent=normal, fontName=f_b, fontSize=17, leading=21, spaceAfter=0)
    arg = ParagraphStyle("arg", parent=normal, leftIndent=16, firstLineIndent=-16)

    gris = lambda txt: f'<font color="#5E6670"><i>{txt}</i></font>'

    def refs(evidencias=(), articulos=()) -> str:
        r = [*evidencias, *(f"{L['art']} {numero_legible(a)}" for a in articulos)]
        return " " + gris(_e("(" + ", ".join(r) + ")")) if r else ""

    def citas_largas(evidencias, articulos) -> str:
        partes = []
        if evidencias:
            partes.append(f"{L['evidencias' if len(evidencias) > 1 else 'evidencia']} {', '.join(evidencias)}.")
        if articulos:
            partes.append(f"{L['arts' if len(articulos) > 1 else 'art1']} {', '.join(numero_legible(a) for a in articulos)}.")
        return " ".join(partes)

    def ordinales(textos: list[str]) -> list[Paragraph]:
        return [Paragraph(f"<i>{_ordinal(i, len(textos), idioma)}</i> {t}", normal) for i, t in enumerate(textos, 1)]

    h: list = [
        Paragraph(_e(L["titulo"]), titulo),
        Paragraph(_e(f"{L['expediente']} {sentencia.id_caso}"), subtitulo),
    ]
    cifras = Table(
        [[Paragraph(_e(L[k]), etiqueta) for k in ("fallo", "confianza", "in_dubio")],
         [Paragraph(_e(_FALLO[idioma].get(sentencia.fallo, sentencia.fallo)), valor),
          Paragraph(_e(_CONFIANZA[idioma].get(sentencia.nivel_de_confianza, sentencia.nivel_de_confianza)), valor),
          Paragraph(_e(L["aplicado"] if sentencia.aplicacion_in_dubio_pro_reo else L["no_aplicado"]), valor)]],
        colWidths=[5.5 * cm] * 3, hAlign="LEFT",
        style=TableStyle([("LINEABOVE", (0, 0), (-1, 0), 1.2, TINTA), ("LINEBELOW", (0, -1), (-1, -1), 0.5, LINEA),
                          ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
                          ("TOPPADDING", (0, 1), (-1, 1), 0), ("BOTTOMPADDING", (0, 1), (-1, 1), 7)]),
    )
    h += [cifras, Spacer(1, 8),
          Paragraph(f"<b>{_e(L['pena'])}</b> {_e(sentencia.pena_impuesta or L['sin_pena'])}", normal),
          Paragraph(_e(L["probados"]), h2),
          *ordinales([f"{_e(x.descripcion)}{refs(x.evidencias)}" for x in sentencia.hechos_probados])]
    if sentencia.hechos_no_probados:
        h.append(Paragraph(_e(L["no_probados"]), h2))
        h += ordinales([f"{_e(_frase(x.descripcion))} <i>{_e(L['motivo'])}</i> {_e(x.motivo)}" for x in sentencia.hechos_no_probados])

    h.append(Paragraph(_e(L["fundamentos"]), h2))
    notas: list[str] = []  # cada fundamento remite a su nota con ¹ o ²
    fundamentos = []
    for f in sentencia.fundamentos_de_derecho:
        marca, texto_nota = ("¹", L["verificado"]) if f.verificado_rag else ("²", L["sin_cita"])
        if (marca, texto_nota) not in notas:
            notas.append((marca, texto_nota))
        fundamentos.append(f"{_e(f.texto)}{refs((), f.articulos)}{marca}")
    h += ordinales(fundamentos)

    v = sentencia.valoracion_argumentos
    h.append(Paragraph(_e(L["valoracion"]), h2))
    for clave, lista in (("fiscal_aceptados", v.fiscal_aceptados), ("fiscal_rechazados", v.fiscal_rechazados),
                         ("defensa_aceptados", v.defensa_aceptados), ("defensa_rechazados", v.defensa_rechazados)):
        if lista:
            h.append(Paragraph(f"<i>{_e(L[clave])}.</i> " + " ".join(_e(_frase(x)) for x in lista), normal))

    # Pie de la hoja: notas de los fundamentos y aviso legal (el que lleva la sentencia, en español, no se quita nunca).
    h += [Spacer(1, 6), HRFlowable(width="100%", thickness=0.5, color=LINEA, spaceBefore=2, spaceAfter=4),
          *[Paragraph(_e(f"{m} {n}"), nota) for m, n in sorted(notas, key=lambda x: "¹²".index(x[0]))],
          Paragraph(_e(sentencia.aviso), nota),
          *([Paragraph(_e(L["aviso_extra"]), nota)] if L["aviso_extra"] else []),
          *([Paragraph(_e(L["nota"]), nota)] if L["nota"] else []),
          *([Paragraph(_e(L["nota_traduccion"]), nota)] if traducida and L["nota_traduccion"] else [])]

    if informe:
        # OCULTO (12-12): columna «favorece» quitada (antes: L["favorece"] en la cabecera, un Paragraph con _COLOR_PARTE y
        # _FAVORECE por fila y un ancho de 2.4 cm). Para revertir, volver a añadirlos.
        cab = [Paragraph(_e(c), etiqueta) for c in ("ID", L["tipo"], L["fuente"], L["descripcion"])]
        filas = [cab] + [
            [Paragraph(f"<b>{_e(e.id)}</b>", pequeno), Paragraph(_e(_TIPO[idioma].get(e.tipo, e.tipo)), pequeno), Paragraph(_e(e.fuente), pequeno),
             Paragraph(_e(e.descripcion) + (f'<br/><i>«{_e(e.cita)}»</i>' if e.cita else '')
                       + (f' <i>({_e(L["cita_nv"])})</i>' if e.cita_verificada is False else ''), pequeno)]
            for e in informe.evidencias]
        n = len(filas)
        estilo = [("LINEABOVE", (0, 0), (-1, 0), 1.2, TINTA), ("LINEBELOW", (0, 0), (-1, 0), 0.6, TINTA),
                  ("LINEBELOW", (0, n - 1), (-1, n - 1), 1.2, TINTA), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                  ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                  ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        estilo += [("LINEBELOW", (0, i), (-1, i), 0.4, LINEA) for i in range(1, n - 1)]
        h += [Paragraph(_e(L["anexo_a"]), h2),
              Table(filas, colWidths=[1.1 * cm, 2.5 * cm, 1.9 * cm, 10.8 * cm], repeatRows=1, hAlign="LEFT", style=TableStyle(estilo))]

    for rotulo, escrito, color in ((L["anexo_b"], fiscal, GRANATE), (L["anexo_c"], defensa, AZUL)):
        if not escrito:
            continue
        bloque = [HRFlowable(width="100%", thickness=1.5, color=color, spaceBefore=14, spaceAfter=0),
                  Paragraph(_e(rotulo), ParagraphStyle("h2b", parent=h2, spaceBefore=6)),
                  Paragraph(f"<b>{_e(L['pretension'])}</b> {_e(escrito.pretension)}", normal)]
        if escrito.pena_solicitada:
            bloque.append(Paragraph(f"<b>{_e(L['pena_solicitada'])}</b> {_e(escrito.pena_solicitada)}", normal))
        h.append(KeepTogether(bloque))
        for i, a in enumerate(escrito.argumentos, 1):
            cita = citas_largas(a.evidencias, a.articulos)
            h.append(Paragraph(f"<b>{i}.</b> {_e(a.texto)}" + (f"<br/>{gris(_e(cita))}" if cita else ""), arg))

    # Anexo D: solo si alguna parte tuvo que corregir su escrito (intentos fallidos con su motivo)
    historial = historial_por_rol({"validaciones": validaciones or []})
    if any(hubo_correccion(v) for v in historial.values()):
        h += [HRFlowable(width="100%", thickness=1.5, color=TINTA, spaceBefore=14, spaceAfter=0),
              Paragraph(_e(L["anexo_d"]), ParagraphStyle("h2d", parent=h2, spaceBefore=6))]
        for rol, intentos in historial.items():
            if not hubo_correccion(intentos):
                continue
            for i in intentos:
                h.append(Paragraph(f"<b>{_e(L['parte_' + rol])}, {_e(L['intento'].lower())} {i.numero}:</b> {_e(L['r_' + i.resultado])}", normal))
                for e in i.errores:
                    arg_txt = i.escrito.argumentos[e.argumento].texto if i.escrito and e.argumento < len(i.escrito.argumentos) else ""
                    h.append(Paragraph(f"{_e(L['arg'])} {e.argumento + 1}: {_e(e.referencia)} ({_e(L['e_' + e.tipo])})"
                                       + (f"<br/>{gris(_e(arg_txt))}" if arg_txt else ""), arg))

    def decorar(canvas, doc):
        """Marca arriba y pie de página en todas las páginas, con filete fino."""
        ancho, alto = A4
        canvas.saveState()
        canvas.setStrokeColor(LINEA)
        canvas.setLineWidth(0.5)
        canvas.setFont(f_b, 12)
        canvas.setFillColor(TINTA)
        canvas.drawString(2.2 * cm, alto - 1.4 * cm, "AbogacIA")
        canvas.line(2.2 * cm, alto - 1.7 * cm, ancho - 2.2 * cm, alto - 1.7 * cm)
        canvas.line(2.2 * cm, 1.6 * cm, ancho - 2.2 * cm, 1.6 * cm)
        canvas.setFont(f_i, 9)
        canvas.setFillColor(GRIS)
        canvas.drawString(2.2 * cm, 1.1 * cm, L["pie"])
        canvas.drawRightString(ancho - 2.2 * cm, 1.1 * cm, f"{L['pagina']} {doc.page}")
        canvas.restoreState()

    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2.6 * cm, bottomMargin=2.4 * cm,
                      title=f"{L['titulo']} {sentencia.id_caso}", author="AbogacIA").build(h, onFirstPage=decorar, onLaterPages=decorar)
    return buffer.getvalue()
