"""Genera el expediente en PDF de cada caso del benchmark (benchmark/pdf/BM-XX.pdf).

Uso:  python -m scripts.generar_pdfs_benchmark
El texto del PDF es exactamente el campo `expediente` del JSON, para que la ingesta de PDF se
pruebe con los mismos casos. (Son PDF con texto: el OCR no está incluido.)
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from abogacia.benchmark import cargar_casos
from abogacia.config import RAIZ

DESTINO = RAIZ / "benchmark" / "pdf"


def expediente_a_pdf(texto: str, ruta) -> None:
    estilos = getSampleStyleSheet()
    cuerpo = ParagraphStyle("cuerpo", parent=estilos["BodyText"], fontName="Helvetica", fontSize=10.5, leading=14, spaceAfter=6)
    doc = SimpleDocTemplate(str(ruta), pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm, bottomMargin=2 * cm)
    historia = []
    for bloque in texto.strip().split("\n\n"):
        historia.append(Paragraph(escape(bloque).replace("\n", "<br/>"), cuerpo))
        historia.append(Spacer(1, 2))
    doc.build(historia)


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    for caso in cargar_casos():
        ruta = DESTINO / f"{caso.id_caso}.pdf"
        expediente_a_pdf(caso.expediente, ruta)
        print(f"✓ {ruta.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
