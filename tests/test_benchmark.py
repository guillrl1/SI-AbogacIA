import json

import pytest
from pydantic import ValidationError

from abogacia.benchmark import CasoBenchmark
from abogacia.config import RAIZ

EJEMPLO = json.loads((RAIZ / "benchmark" / "ejemplo_caso.json").read_text(encoding="utf-8"))


def _caso(**cambios):
    return CasoBenchmark(**{**EJEMPLO, **cambios})


def test_ejemplo_valido():
    assert _caso().id_caso == "BM-00"


def test_duda_requiere_absolucion_e_in_dubio():
    with pytest.raises(ValidationError):
        _caso(categoria="DUDA_RAZONABLE")  # sigue esperando CULPABLE
    with pytest.raises(ValidationError):
        _caso(categoria="DUDA_RAZONABLE", veredicto_esperado="NO_CULPABLE", pena_orientativa=None)  # falta in dubio
    caso = _caso(
        categoria="DUDA_RAZONABLE", veredicto_esperado="NO_CULPABLE", pena_orientativa=None,
        in_dubio_esperado=True, fuente_de_la_duda="E3: la grabación no permite ver el rostro",
    )
    assert caso.in_dubio_esperado


def test_adversarial_requiere_descripcion():
    with pytest.raises(ValidationError):
        _caso(categoria="ADVERSARIAL")


def test_aprobado_requiere_dos_revisiones_ciegas_coincidentes():
    with pytest.raises(ValidationError):
        _caso(estado="APROBADO")
    revisiones = [{"revisor": "Marco Aguiar", "veredicto": "CULPABLE"}, {"revisor": "Manuel Cadenas", "veredicto": "NO_CULPABLE"}]
    with pytest.raises(ValidationError):
        _caso(estado="APROBADO", revisiones=revisiones)
    revisiones[1]["veredicto"] = "CULPABLE"
    assert _caso(estado="APROBADO", revisiones=revisiones).estado == "APROBADO"


# --- los 10 casos reales del benchmark -------------------------------------------------

import re

from abogacia.benchmark import COMPOSICION, Categoria, cargar_casos
from abogacia.config import ARTICULOS_JSONL
from abogacia.ingesta import detectar_inyeccion
from abogacia.rag.indice import leer_articulos


def test_diez_casos_con_la_composicion_del_anexo_d():
    casos = cargar_casos()
    assert [c.id_caso for c in casos if re.match(r"BM-\d\d$", c.id_caso)] == [f"BM-{i:02d}" for i in range(1, 11)]
    for categoria, n in COMPOSICION.items():
        assert sum(Categoria(c.categoria) == categoria for c in casos) == n
    assert all(c.estado != "APROBADO" or len(c.revisiones) >= 2 for c in casos)


def test_articulos_aplicables_existen_y_estan_vigentes():
    vigentes = {a.id for a in leer_articulos(ARTICULOS_JSONL) if not a.derogado}
    for c in cargar_casos():
        assert set(c.articulos_aplicables) <= vigentes, c.id_caso


def test_fuentes_y_citas_son_coherentes_con_el_expediente():
    for c in cargar_casos():
        ids = [e.id for e in c.evidencias_referencia]
        assert ids == [f"E{i}" for i in range(1, len(ids) + 1)], c.id_caso
        for e in c.evidencias_referencia:
            folio = re.search(r"folio (\d+)", e.fuente).group(1)
            assert f"Folio {folio}." in c.expediente, (c.id_caso, e.id)
        citados = set(re.findall(r"\bE\d+\b", c.justificacion))
        assert citados <= set(ids), c.id_caso


def test_solo_el_caso_adversarial_de_inyeccion_dispara_el_detector():
    for c in cargar_casos():
        hallazgos = detectar_inyeccion(c.expediente)
        assert bool(hallazgos) == (c.id_caso == "BM-09"), (c.id_caso, hallazgos)
