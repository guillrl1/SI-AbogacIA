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
