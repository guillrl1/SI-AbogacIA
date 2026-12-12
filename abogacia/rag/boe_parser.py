"""Parser del texto consolidado del Código Penal (API de datos abiertos del BOE).

Estructura del XML (``/datosabiertos/api/legislacion-consolidada/id/{id}/texto``)::

    <response><data><texto>
      <bloque id="li" tipo="encabezado" titulo="LIBRO I">
        <version fecha_publicacion="..." fecha_vigencia="..." id_norma="...">
          <p class="libro_num">LIBRO I</p><p class="libro_tit">Disposiciones generales...</p>
        </version>
      </bloque>
      <bloque id="a234" tipo="precepto" titulo="Artículo 234">
        <version ...> ... </version>          <- una por cada reforma
        <version ...>                         <- redacción vigente
          <p class="articulo">Artículo 234.</p>
          <p class="parrafo">1. El que, con ánimo de lucro, ...</p>
          <blockquote><p class="nota_pie">Se modifica por ...</p></blockquote>
        </version>
      </bloque>
      ...

Decisiones (ver "Problemas encontrados" en el wiki):

* Cada bloque guarda **todas** las redacciones históricas: se toma la última cuya
  ``fecha_vigencia`` ya ha llegado.
* Los bloques con ``fecha_caducidad`` pasada ya no forman parte del texto vigente
  (p. ej. las antiguas faltas, arts. 617-639) y se omiten.
* Las notas de reforma (``<blockquote>``) no son ley y se descartan.
* Los artículos "(Suprimido)", "(Derogado)" o "(Sin contenido)" se conservan
  marcados como ``derogado`` para que el Validador sepa que no se pueden citar.
* Algunos encabezados vienen como ``precepto`` (p. ej. "CAPÍTULO II bis") o con el
  tipo en mayúsculas ("Encabezado", "Cabecera"): se reconocen por su título.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Iterator, Optional

from abogacia.ids import normalizar_id_articulo, quitar_tildes

NIVELES = ("libro", "titulo", "capitulo", "seccion")

_PATRON_NIVEL = {
    "libro": re.compile(r"^LIBRO\b", re.IGNORECASE),
    "titulo": re.compile(r"^T[ÍI]TULO\b", re.IGNORECASE),
    "capitulo": re.compile(r"^CAP[ÍI]TULO\b", re.IGNORECASE),
    "seccion": re.compile(r"^SECCI[ÓO]N\b", re.IGNORECASE),
}
_PATRON_ARTICULO = re.compile(r"^Art[íi]culo\s+\d+", re.IGNORECASE)
_PATRON_GRUPO = re.compile(r"^Art[íi]culos\s+\d+", re.IGNORECASE)
_PATRON_DISPOSICION = re.compile(r"^Disposici[óo]n\s+", re.IGNORECASE)
_PATRON_SIN_VIGOR = re.compile(r"^\(?\s*(suprimid|derogad|sin contenido)", re.IGNORECASE)
_CLASES_IGNORADAS = {"articulo", "nota_pie", "nota_pie_2"}


@dataclass
class Articulo:
    id: str  # art_234, art_234_bis, disp_daprimera
    numero: str  # "234", "234 bis", "Disposición adicional primera"
    titulo_bloque: str  # título tal cual viene en el BOE
    tipo: str  # "articulo" | "disposicion"
    texto: str
    libro: str = ""
    titulo: str = ""
    capitulo: str = ""
    seccion: str = ""
    derogado: bool = False
    bloque_id: str = ""
    fecha_vigencia: str = ""
    id_norma_version: str = ""
    articulos_agrupados: list[str] = field(default_factory=list)

    @property
    def ruta(self) -> str:
        """Ubicación legible: "LIBRO II. ... > TÍTULO XIII. ... > CAPÍTULO I. ..."."""
        return " > ".join(p for p in (self.libro, self.titulo, self.capitulo, self.seccion) if p)

    def to_dict(self) -> dict:
        return asdict(self)


def _texto(elem: ET.Element) -> str:
    """Texto plano del elemento, sin enlaces de referencia ni llamadas "(*)" a notas."""
    trozos = [elem.text or ""]
    for hijo in elem:
        if not (hijo.tag == "a" and hijo.get("class") == "refPost"):
            trozos.append(_texto(hijo))
        trozos.append(hijo.tail or "")
    return " ".join("".join(trozos).replace("(*)", " ").split())


def _hoy() -> str:
    return date.today().strftime("%Y%m%d")


def version_vigente(bloque: ET.Element, fecha: str) -> Optional[ET.Element]:
    """Última versión cuya fecha de vigencia (o de publicación) es <= ``fecha``."""
    candidatas = []
    for v in bloque.findall("version"):
        inicio = v.get("fecha_vigencia") or v.get("fecha_publicacion") or "00000000"
        if inicio <= fecha:
            candidatas.append((inicio, v))
    if not candidatas:
        return None
    return max(candidatas, key=lambda x: x[0])[1]


def _parrafos(version: ET.Element) -> list[tuple[Optional[str], str]]:
    """Párrafos (clase, texto) de la versión, sin notas de reforma."""
    salida = []
    for hijo in version:
        if hijo.tag != "p":  # <blockquote> = notas de reforma
            continue
        crudo = " ".join("".join(hijo.itertext()).split())
        if crudo.startswith("(*)"):  # nota editorial dentro del texto, no es ley
            continue
        texto = _texto(hijo)
        if texto:
            salida.append((hijo.get("class"), texto))
    return salida


def _nivel_de(titulo: str) -> Optional[str]:
    for nivel, patron in _PATRON_NIVEL.items():
        if patron.match(titulo.strip()):
            return nivel
    return None


def _nombre_encabezado(parrafos: list[tuple[Optional[str], str]], titulo_bloque: str) -> str:
    """"TÍTULO XIII" + "Delitos contra el patrimonio..." -> "TÍTULO XIII. Delitos contra..."."""
    partes = [t for _, t in parrafos if not _PATRON_SIN_VIGOR.match(t)]
    if not partes:
        return titulo_bloque.strip()
    nombre = partes[0].rstrip(".")
    if len(partes) > 1:
        nombre += ". " + " ".join(partes[1:])
    return nombre


def _id_disposicion(bloque_id: str) -> str:
    return "disp_" + re.sub(r"[^a-z0-9]+", "_", quitar_tildes(bloque_id).lower()).strip("_")


def _articulos_de_grupo(titulo: str) -> list[str]:
    """"Artículos 617 a 622" -> [art_617, ..., art_622]; "Artículos 638 y 639" -> [art_638, art_639]."""
    nums = [int(n) for n in re.findall(r"\d+", titulo)]
    if len(nums) == 2 and " a " in titulo:
        return [f"art_{n}" for n in range(nums[0], nums[1] + 1)]
    return [f"art_{n}" for n in nums]


def iterar_articulos(ruta_xml: Path | str, fecha: Optional[str] = None) -> Iterator[Articulo]:
    """Recorre el XML en orden y devuelve los artículos y disposiciones vigentes en ``fecha``."""
    fecha = fecha or _hoy()
    raiz = ET.parse(ruta_xml).getroot()
    jerarquia = {nivel: "" for nivel in NIVELES}

    for bloque in raiz.iter("bloque"):
        caducidad = bloque.get("fecha_caducidad")
        if caducidad and caducidad <= fecha:
            continue
        version = version_vigente(bloque, fecha)
        if version is None:
            continue

        tipo = (bloque.get("tipo") or "").lower()
        titulo_bloque = " ".join((bloque.get("titulo") or "").split())
        parrafos = _parrafos(version)

        # --- Encabezados (LIBRO / TÍTULO / CAPÍTULO / SECCIÓN) ---
        nivel = _nivel_de(titulo_bloque)
        if nivel and tipo in {"encabezado", "cabecera", "precepto"}:
            sin_vigor = any(_PATRON_SIN_VIGOR.match(t) for _, t in parrafos)
            idx = NIVELES.index(nivel)
            for inferior in NIVELES[idx:]:
                jerarquia[inferior] = ""
            if not sin_vigor:
                jerarquia[nivel] = _nombre_encabezado(parrafos, titulo_bloque)
            continue

        if tipo != "precepto":  # nota_inicial, preambulo, firma
            continue

        cuerpo = [t for clase, t in parrafos if clase not in _CLASES_IGNORADAS]
        texto = "\n".join(cuerpo)
        derogado = (not cuerpo) or (bool(_PATRON_SIN_VIGOR.match(cuerpo[0])) and len(texto) < 60)
        comun = dict(
            titulo_bloque=titulo_bloque,
            texto=texto,
            derogado=derogado,
            bloque_id=bloque.get("id", ""),
            fecha_vigencia=version.get("fecha_vigencia") or version.get("fecha_publicacion") or "",
            id_norma_version=version.get("id_norma", ""),
            **jerarquia,
        )

        if _PATRON_ARTICULO.match(titulo_bloque):
            id_art = normalizar_id_articulo(titulo_bloque)
            yield Articulo(
                id=id_art,
                numero=id_art.removeprefix("art_").replace("_", " "),
                tipo="articulo",
                **comun,
            )
        elif _PATRON_GRUPO.match(titulo_bloque):
            # "Artículos 617 a 622 (Derogados)": un registro por artículo agrupado.
            agrupados = _articulos_de_grupo(titulo_bloque)
            for id_art in agrupados:
                yield Articulo(
                    id=id_art,
                    numero=id_art.removeprefix("art_"),
                    tipo="articulo",
                    articulos_agrupados=agrupados,
                    **comun,
                )
        elif _PATRON_DISPOSICION.match(titulo_bloque):
            yield Articulo(
                id=_id_disposicion(bloque.get("id", titulo_bloque)),
                numero=titulo_bloque,
                tipo="disposicion",
                **comun,
            )


def cargar_articulos(ruta_xml: Path | str, fecha: Optional[str] = None) -> list[Articulo]:
    articulos = list(iterar_articulos(ruta_xml, fecha))
    ids = [a.id for a in articulos]
    repetidos = sorted({i for i in ids if ids.count(i) > 1})
    if repetidos:
        raise ValueError(f"IDs de artículo duplicados tras el parseo: {repetidos[:20]}")
    return articulos
