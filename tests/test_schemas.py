import pytest
from pydantic import ValidationError

from abogacia import demo
from abogacia.schemas import AVISO_SENTENCIA, Argumento, Evidencia, InformePericial, SentenciaJudicial


def test_demo_valido():
    assert demo.INFORME_PERICIAL.ids_evidencias == {"E1", "E2", "E3", "E4", "E5"}
    assert demo.SENTENCIA.aviso == AVISO_SENTENCIA


def test_evidencia_id_mal_formado():
    with pytest.raises(ValidationError):
        Evidencia(id="X1", tipo="TESTIFICAL", descripcion="d", fuente="f", favorece="NEUTRA")


def test_evidencias_repetidas():
    e = Evidencia(id="E1", tipo="MATERIAL", descripcion="d", fuente="f", favorece="NEUTRA")
    with pytest.raises(ValidationError):
        InformePericial(id_caso="X", hechos=["h"], evidencias=[e, e])


def test_argumento_con_articulo_mal_formado():
    with pytest.raises(ValidationError):
        Argumento(texto="t", articulos=["234"])


def _sentencia(**cambios):
    datos = demo.SENTENCIA.model_dump()
    datos.update(cambios)
    return SentenciaJudicial(**datos)


def test_absolucion_sin_pena():
    with pytest.raises(ValidationError):
        _sentencia(fallo="NO_CULPABLE")  # mantiene la pena de la condena
    s = _sentencia(fallo="NO_CULPABLE", pena_impuesta=None, aplicacion_in_dubio_pro_reo=True)
    assert s.fallo == "NO_CULPABLE"


def test_condena_requiere_pena():
    with pytest.raises(ValidationError):
        _sentencia(pena_impuesta=None)


def test_in_dubio_implica_absolucion():
    with pytest.raises(ValidationError):
        _sentencia(aplicacion_in_dubio_pro_reo=True)


def test_aviso_fijo():
    with pytest.raises(ValidationError):
        _sentencia(aviso="Sentencia firme")


def test_esquema_json_exportable():
    esquema = SentenciaJudicial.model_json_schema()
    assert {"fallo", "hechos_probados", "aviso"} <= set(esquema["properties"])
