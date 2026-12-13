"""Verificación del informe del Perito contra el expediente (sin modelos).

Dos comprobaciones deterministas:

* **Cita literal:** cada evidencia lleva un fragmento copiado del folio de ``fuente``; debe aparecer en él.
* **Cifras:** los números, horas, importes y fechas de ``hechos`` y ``descripcion`` deben constar en el expediente.

No comprueba que la descripción interprete bien la cita: solo que lo que se afirma tiene base en el texto.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable
from dataclasses import dataclass, field

from abogacia.ingesta import sanear
from abogacia.schemas import InformePericial

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}
_MIN_CITA = 12  # caracteres alfanuméricos: una cita más corta no identifica nada

_RE_FOLIO = re.compile(r"(?im)^[ \t]*folios?\s+(\d+)\b")
_RE_FUENTE = re.compile(r"folios?\s+([\d\s,y-]+)", re.IGNORECASE)
_RE_FECHA_LARGA = re.compile(
    r"\b(\d{1,2})\s+de\s+(" + "|".join(MESES) + r")(?:\s+(?:de|del)\s+(\d{4}))?", re.IGNORECASE
)
# «del 6 al 11 de junio de 2026», «entre el 8 y el 10 de junio», «el 28, el 29 y el 30 de noviembre»: varios días, un mes
_RE_DIAS = r"\d{1,2}(?:\s*(?:,|\by\b|\bal?\b|\be\b)\s*(?:el\s+|los\s+)?\d{1,2})+"
_RE_FECHA_MULTIPLE = re.compile(
    r"\b(" + _RE_DIAS + r")\s+de\s+(" + "|".join(MESES) + r")(?:\s+(?:de|del)\s+(\d{4}))?", re.IGNORECASE
)
_RE_FECHA_NUM = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?\b")
_RE_NUMERO = re.compile(r"\d+(?:[.,:]\d+)*")
_RE_CORTE = re.compile(r"\[?\s*(?:\.{3}|…)\s*\]?")


def _sin_acentos(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def _clave(texto: str) -> str:
    """Forma comparable: sin acentos, en minúsculas y solo letras y números (tolera saltos, guiones y comillas de PDF)."""
    t = unicodedata.normalize("NFC", texto).replace("­", "")
    t = re.sub(r"-\s*\n\s*", "", t)  # palabra partida al final de línea
    return re.sub(r"[\W_]+", "", _sin_acentos(t).casefold())


def dividir_folios(expediente: str) -> dict[str, str]:
    """Texto de cada folio ('Folio 4. ...'). Vacío si el expediente no marca folios."""
    marcas = list(_RE_FOLIO.finditer(expediente))
    folios: dict[str, str] = {}
    for i, m in enumerate(marcas):
        fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(expediente)
        folios[str(int(m.group(1)))] = folios.get(str(int(m.group(1))), "") + expediente[m.start():fin]
    return folios


def folios_de_fuente(fuente: str) -> list[str]:
    nums: list[str] = []
    for bloque in _RE_FUENTE.findall(fuente):
        nums += [str(int(n)) for n in re.findall(r"\d+", bloque)]
    return list(dict.fromkeys(nums))


def cita_en_expediente(cita: str, fuente: str, expediente: str) -> bool:
    """La cita (con «...» para saltos) aparece en el folio de ``fuente``; si no hay folios reconocibles, en todo el texto."""
    folios = dividir_folios(expediente)
    citados = [f for f in folios_de_fuente(fuente) if f in folios]
    base = "".join(folios[f] for f in citados) if citados else expediente
    clave_base = _clave(base)
    partes = [_clave(p) for p in _RE_CORTE.split(cita)]
    partes = [p for p in partes if p]
    if not partes or sum(map(len, partes)) < _MIN_CITA:
        return False
    return all(p in clave_base for p in partes)


def cita_en_articulo(cita: str, textos: Iterable[str]) -> bool:
    """La cita (con «...» para saltos) aparece en alguno de los artículos citados.

    Hermana de ``cita_en_expediente``: misma normalización y mismo mínimo de longitud.
    """
    partes = [p for p in (_clave(p) for p in _RE_CORTE.split(cita)) if p]
    if not partes or sum(map(len, partes)) < _MIN_CITA:
        return False
    return any(all(p in clave for p in partes) for clave in (_clave(t) for t in textos))


# --- cifras --------------------------------------------------------------------------------


def _fechas(texto: str) -> tuple[set[tuple[int, int, int | None]], str]:
    """Fechas (día, mes, año|None) de ``texto`` y el texto sin ellas, para no tratarlas como cifras sueltas."""
    fechas: set[tuple[int, int, int | None]] = set()

    def anota(d: str, m: int, a: str | None) -> None:
        año = int(a) if a else None
        if año is not None and año < 100:
            año += 2000
        fechas.add((int(d), m, año))

    def larga(m: re.Match) -> str:
        anota(m.group(1), MESES[m.group(2).lower()], m.group(3))
        return " "

    def numerica(m: re.Match) -> str:
        d, mes = int(m.group(1)), int(m.group(2))
        if not (1 <= d <= 31 and 1 <= mes <= 12):
            return m.group(0)
        anota(m.group(1), mes, m.group(3))
        return " "

    def multiple(m: re.Match) -> str:
        for d in re.findall(r"\d{1,2}", m.group(1)):
            anota(d, MESES[m.group(2).lower()], m.group(3))
        return " "

    resto = _RE_FECHA_MULTIPLE.sub(multiple, texto)
    resto = _RE_FECHA_LARGA.sub(larga, resto)
    resto = _RE_FECHA_NUM.sub(numerica, resto)
    return fechas, resto


def _cifras(texto: str) -> set[str]:
    """Números normalizados (sin separadores ni ceros a la izquierda): '1.200' y '1200' coinciden."""
    return {re.sub(r"[.,:]", "", n).lstrip("0") or "0" for n in _RE_NUMERO.findall(texto)}


def cifras_sin_base(texto: str, expediente: str) -> list[str]:
    """Cifras y fechas de ``texto`` que no constan en el expediente."""
    f_texto, resto = _fechas(texto)
    f_exp, resto_exp = _fechas(expediente)
    dias_meses = {(d, m) for d, m, _ in f_exp}
    base = _cifras(resto_exp)
    base |= {str(x) for d, m, a in f_exp for x in (d, m, a) if x is not None}
    malas: list[str] = []
    for d, m, a in sorted(f_texto, key=lambda x: (x[2] or 0, x[1], x[0])):
        # El año puede venir del contexto («El 15 de marzo...»): basta con que consten día y mes, y el año si se da.
        if (d, m) not in dias_meses or (a is not None and str(a) not in base):
            malas.append(f"{d:02d}/{m:02d}" + (f"/{a}" if a else ""))
    malas += [n for n in sorted(_cifras(resto)) if n not in base]
    return malas


# --- informe ---------------------------------------------------------------------------------


@dataclass
class ResultadoVerificacion:
    cita_ok: list[bool] = field(default_factory=list)  # una por evidencia
    cifras_evidencias: list[list[str]] = field(default_factory=list)  # cifras sin base por evidencia
    cifras_hechos: list[list[str]] = field(default_factory=list)  # cifras sin base por hecho

    @property
    def ok(self) -> bool:
        return all(self.cita_ok) and not any(self.cifras_evidencias) and not any(self.cifras_hechos)

    def problemas(self, informe: InformePericial) -> list[str]:
        """Mensajes para devolvérselos al Perito."""
        out: list[str] = []
        for n, (e, ok) in enumerate(zip(informe.evidencias, self.cita_ok), start=1):
            if not ok:
                out.append(
                    f"Evidencia {n} ({e.fuente}): la cita «{(e.cita or '')[:80]}» no aparece literalmente en ese folio. "
                    "Copia un fragmento exacto del folio, sin cambiar palabras ni cifras."
                )
        for n, (e, cs) in enumerate(zip(informe.evidencias, self.cifras_evidencias), start=1):
            if cs:
                out.append(f"Evidencia {n}: las cifras o fechas {cs} no constan en el expediente.")
        for h, cs in zip(informe.hechos, self.cifras_hechos):
            if cs:
                out.append(f"Hecho «{h[:70]}»: las cifras o fechas {cs} no constan en el expediente.")
        return out

    @property
    def n_problemas(self) -> int:
        return (
            sum(not x for x in self.cita_ok) + sum(bool(x) for x in self.cifras_evidencias) + sum(bool(x) for x in self.cifras_hechos)
        )


def verificar_informe(informe: InformePericial, expediente: str) -> ResultadoVerificacion:
    exp = sanear(expediente)
    r = ResultadoVerificacion()
    for e in informe.evidencias:
        r.cita_ok.append(bool(e.cita) and cita_en_expediente(e.cita, e.fuente, exp))
        r.cifras_evidencias.append(cifras_sin_base(e.descripcion, exp))
    r.cifras_hechos = [cifras_sin_base(h, exp) for h in informe.hechos]
    return r


def marcar_informe(informe: InformePericial, r: ResultadoVerificacion) -> InformePericial:
    """Copia del informe con el resultado: ``cita_verificada`` por evidencia y ``avisos`` con lo que no se pudo verificar."""
    evidencias = [e.model_copy(update={"cita_verificada": ok}) for e, ok in zip(informe.evidencias, r.cita_ok)]
    return informe.model_copy(update={"evidencias": evidencias, "avisos": r.problemas(informe)})
