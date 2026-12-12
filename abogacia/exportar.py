"""Exportación de la propuesta de sentencia a PDF (reportlab, sin dependencias del sistema)."""

from __future__ import annotations

import io
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from abogacia.ids import numero_legible
from abogacia.schemas import Escrito, InformePericial, SentenciaJudicial


def _p(texto: str, estilo) -> Paragraph:
    return Paragraph(escape(texto).replace("\n", "<br/>"), estilo)


def sentencia_a_pdf(
    sentencia: SentenciaJudicial,
    informe: Optional[InformePericial] = None,
    fiscal: Optional[Escrito] = None,
    defensa: Optional[Escrito] = None,
) -> bytes:
    base = getSampleStyleSheet()
    normal = ParagraphStyle("n", parent=base["BodyText"], fontSize=10, leading=13.5, spaceAfter=4)
    h1 = ParagraphStyle("h1", parent=base["Title"], fontSize=17, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=base["Heading2"], fontSize=12.5, spaceBefore=10, spaceAfter=4)
    aviso = ParagraphStyle("a", parent=normal, backColor=colors.HexColor("#FFF4D6"), borderPadding=6, spaceAfter=10)
    pequeno = ParagraphStyle("s", parent=normal, fontSize=9, leading=12)

    def citas(ids: list[str], articulos: bool = False) -> str:
        return " [" + ", ".join((f"art. {numero_legible(i)}" if articulos else i) for i in ids) + "]" if ids else ""

    h: list = [
        _p(f"Propuesta de sentencia — {sentencia.id_caso}", h1),
        _p(sentencia.aviso, aviso),
        Table(
            [
                ["Fallo", sentencia.fallo.replace("_", " ")],
                ["Pena impuesta", sentencia.pena_impuesta or "ninguna (absolución)"],
                ["In dubio pro reo", "Aplicado" if sentencia.aplicacion_in_dubio_pro_reo else "No aplicado"],
                ["Nivel de confianza", sentencia.nivel_de_confianza],
            ],
            colWidths=[4.5 * cm, 11 * cm],
            style=TableStyle(
                [("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 10),
                 ("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF1F6"))]
            ),
        ),
        _p("Hechos probados", h2),
        *[_p(f"{i}. {x.descripcion}{citas(x.evidencias)}", normal) for i, x in enumerate(sentencia.hechos_probados, 1)],
    ]
    if sentencia.hechos_no_probados:
        h.append(_p("Hechos no probados", h2))
        h += [_p(f"{i}. {x.descripcion} Motivo: {x.motivo}", normal) for i, x in enumerate(sentencia.hechos_no_probados, 1)]
    h.append(_p("Fundamentos de derecho", h2))
    for i, f in enumerate(sentencia.fundamentos_de_derecho, 1):
        sello = " (artículos verificados en el Código Penal)" if f.verificado_rag else ""
        h.append(_p(f"{i}. {f.texto}{citas(f.articulos, True)}{sello}", normal))
    v = sentencia.valoracion_argumentos
    h.append(_p("Valoración de los argumentos", h2))
    for titulo, lista in (("Fiscal, aceptados", v.fiscal_aceptados), ("Fiscal, rechazados", v.fiscal_rechazados),
                          ("Defensa, aceptados", v.defensa_aceptados), ("Defensa, rechazados", v.defensa_rechazados)):
        if lista:
            h.append(_p(f"{titulo}: " + " · ".join(lista), normal))

    if informe:
        h.append(_p("Anexo A. Matriz de evidencias del Perito", h2))
        filas = [["ID", "Tipo", "Fuente", "Favorece", "Descripción"]] + [
            [e.id, e.tipo, e.fuente, e.favorece, Paragraph(escape(e.descripcion), pequeno)] for e in informe.evidencias
        ]
        h.append(Table(filas, colWidths=[1.1 * cm, 2.4 * cm, 2 * cm, 2.4 * cm, 8 * cm], repeatRows=1,
                       style=TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8.5), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                                         ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF1F6")), ("VALIGN", (0, 0), (-1, -1), "TOP")])))
    for etiqueta, escrito in (("Anexo B. Escrito de la Fiscalía", fiscal), ("Anexo C. Escrito de la Defensa", defensa)):
        if escrito:
            h.append(_p(etiqueta, h2))
            h.append(_p(f"Pretensión: {escrito.pretension}" + (f" Pena solicitada: {escrito.pena_solicitada}." if escrito.pena_solicitada else ""), normal))
            for i, a in enumerate(escrito.argumentos, 1):
                h.append(_p(f"{i}. {a.texto}{citas(a.evidencias)}{citas(a.articulos, True)}", pequeno))
    h.append(Spacer(1, 8))
    h.append(_p("Documento generado por AbogacIA, un prototipo académico. Sujeto a revisión humana.", pequeno))

    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                      title=f"Propuesta de sentencia {sentencia.id_caso}").build(h)
    return buffer.getvalue()
