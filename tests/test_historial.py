"""Historial de intentos de las partes: se guarda cada escrito validado y se clasifica cómo acabó."""

from abogacia import demo
from abogacia.grafo import construir_grafo
from abogacia.grafo.nodos import crear_validador
from abogacia.historial import DEPURADO, DEVUELTO, VALIDO, hubo_correccion, historial_por_rol, resumen_rol
from abogacia.schemas import Argumento, Escrito


def _correr(max_reintentos=1):
    estado: dict = {}
    for paso in construir_grafo(max_reintentos=max_reintentos).stream({"expediente": "x"}, stream_mode="updates"):
        for upd in paso.values():
            for k, v in (upd or {}).items():
                estado.setdefault(k, [])
                if k == "validaciones":
                    estado[k] = [*estado[k], *v]
                else:
                    estado[k] = v
    return estado


def test_demo_guarda_el_intento_fallido_y_el_corregido():
    h = historial_por_rol(_correr())
    f = h["FISCAL"]
    assert [i.resultado for i in f] == [DEVUELTO, VALIDO] and [i.numero for i in f] == [1, 2]
    assert f[0].escrito == demo.ESCRITO_FISCAL_CON_ERROR and f[1].escrito == demo.ESCRITO_FISCAL
    assert f[0].errores and f[0].argumentos_con_error and not f[1].errores
    idx = next(iter(f[0].argumentos_con_error))
    assert f[0].errores_de(idx)
    assert hubo_correccion(f) and not hubo_correccion(h["DEFENSA"])
    assert [i.resultado for i in h["DEFENSA"]] == [VALIDO]


def test_resumen_por_rol():
    h = historial_por_rol(_correr())
    assert resumen_rol(h["FISCAL"])["estado"] == "corregido" and resumen_rol(h["FISCAL"])["intentos"] == 2
    assert resumen_rol(h["DEFENSA"])["estado"] == "valido"
    assert resumen_rol([])["estado"] == "sin_datos"


def test_sin_reintentos_se_depura_y_se_conserva_el_escrito_original():
    h = historial_por_rol(_correr(max_reintentos=0))
    f = h["FISCAL"]
    assert [i.resultado for i in f] == [DEPURADO] and f[0].descartados >= 1
    assert f[0].escrito == demo.ESCRITO_FISCAL_CON_ERROR  # el original, no el depurado
    assert resumen_rol(f)["estado"] == "depurado"


def test_estado_sin_validaciones():
    assert historial_por_rol({}) == {}
