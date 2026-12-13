"""Lo que se puede comprobar del arnés de demostración sin modelos: el caso y la puntuación."""

import json
import re

import pytest

from abogacia.benchmark import CasoBenchmark, cargar_casos
from abogacia.config import ARTICULOS_JSONL
from abogacia.evaluacion import ResultadoCaso, marco_de_referencia
from abogacia.ingesta import detectar_inyeccion
from abogacia.rag.indice import leer_articulos
from scripts.simular_demo import (
    CASO_DEMO,
    PESOS,
    TOPE_RUIDO_FORMATO,
    _correcciones_efectivas,
    cargar_caso,
    informe_markdown,
    puntuar,
    resumen_de_ejecucion,
)

# --- el caso de demostración -----------------------------------------------------------


@pytest.fixture(scope="module")
def caso() -> CasoBenchmark:
    return CasoBenchmark(**json.loads(CASO_DEMO.read_text(encoding="utf-8")))


def test_caso_demo_valida_contra_el_esquema(caso):
    assert caso.estado == "BORRADOR" and caso.revisiones == []
    assert caso.veredicto_esperado == "CULPABLE" and caso.pena_orientativa
    assert 8 <= len(caso.evidencias_referencia) <= 12
    assert {e.tipo for e in caso.evidencias_referencia} == {"TESTIFICAL", "DOCUMENTAL", "PERICIAL", "MATERIAL"}
    assert 6 <= len(re.findall(r"\nFolio \d+\.", caso.expediente)) <= 9


def test_caso_demo_no_esta_en_el_benchmark_de_diez(caso):
    assert caso.id_caso not in {c.id_caso for c in cargar_casos()}
    assert len(cargar_casos()) == 10


def test_articulos_del_caso_demo_existen_y_estan_vigentes(caso):
    vigentes = {a.id for a in leer_articulos(ARTICULOS_JSONL) if not a.derogado}
    assert set(caso.articulos_aplicables) <= vigentes
    # Obliga a la parte general: grado de ejecución (15, 16) y circunstancias (20-23)
    assert {"art_15", "art_16"} <= set(caso.articulos_aplicables)
    assert {f"art_{n}" for n in range(20, 24)} & set(caso.articulos_aplicables)


def test_fuentes_y_citas_del_caso_demo_son_coherentes(caso):
    ids = [e.id for e in caso.evidencias_referencia]
    assert ids == [f"E{i}" for i in range(1, len(ids) + 1)]
    for e in caso.evidencias_referencia:
        folio = re.search(r"folio (\d+)", e.fuente).group(1)
        assert f"Folio {folio}." in caso.expediente, e.id
    assert set(re.findall(r"\bE\d+\b", caso.justificacion)) <= set(ids)
    assert marco_de_referencia(caso.pena_orientativa) is not None


def test_el_caso_demo_no_dispara_el_detector_de_inyeccion(caso):
    assert detectar_inyeccion(caso.expediente) == []


def test_cargar_caso_acepta_ruta_y_id_del_benchmark():
    assert cargar_caso(str(CASO_DEMO))[0].id_caso.startswith("BM-")
    caso, archivo = cargar_caso("BM-01")
    assert caso.id_caso == "BM-01" and archivo.endswith("BM-01.json")
    with pytest.raises(SystemExit):
        cargar_caso("BM-99")


# --- la puntuación --------------------------------------------------------------------


def ejecucion(**cambios) -> dict:
    """Ejecución inventada: acierta el fallo y no enseña nada del mecanismo (demo aburrida)."""
    base = {
        "run": 1,
        "error": "",
        "formato_valido": True,
        "esperado": "CULPABLE",
        "fallo": "CULPABLE",
        "acierta": True,
        "in_dubio_esperado": False,
        "in_dubio": False,
        "in_dubio_coincide": True,
        "perito_citas": 10,
        "perito_citas_verificadas": 10,
        "perito_citas_sin_verificar": 0,
        "validador_devoluciones": {},
        "validador_devoluciones_total": 0,
        "correcciones_efectivas": [],
        "argumentos_descartados": 0,
        "equilibrio": True,
        "reintentos_formato": {},
        "segundos": 0.0,
        "avisos": [],
        "llamadas_por_rol": {"perito": 1, "partes": 2, "juez": 1},
    }
    return {**base, **cambios}


LIMPIA = ejecucion()
DEMOSTRATIVA = ejecucion(
    perito_citas_verificadas=8,
    perito_citas_sin_verificar=2,
    validador_devoluciones={"FISCAL": 1},
    validador_devoluciones_total=1,
    correcciones_efectivas=["FISCAL"],
    avisos=["No se pudo verificar la cita de E6."],
)


def test_la_ejecucion_que_ensena_el_mecanismo_gana_a_la_impecable():
    assert puntuar(DEMOSTRATIVA)["total"] > puntuar(LIMPIA)["total"]


def test_la_ejecucion_impecable_se_penaliza_por_no_ensenar_nada():
    conceptos = dict(puntuar(LIMPIA)["desglose"])
    assert conceptos["demo_sin_incidencias"] == PESOS["demo_sin_incidencias"]
    assert "demo_sin_incidencias" not in dict(puntuar(DEMOSTRATIVA)["desglose"])


def test_el_fallo_correcto_pesa_mas_que_todo_el_valor_demostrativo():
    fallo_malo_pero_vistoso = {**DEMOSTRATIVA, "fallo": "NO_CULPABLE", "acierta": False}
    assert puntuar(fallo_malo_pero_vistoso)["total"] < puntuar(LIMPIA)["total"]
    assert dict(puntuar(fallo_malo_pero_vistoso)["desglose"])["fallo_incorrecto"] == PESOS["fallo_incorrecto"]


def test_una_ejecucion_sin_sentencia_es_la_peor():
    roto = ejecucion(formato_valido=False, fallo=None, acierta=False, error="Ollama no responde")
    puntos = puntuar(roto)["total"]
    assert puntos < 0
    assert puntos < min(puntuar(x)["total"] for x in (LIMPIA, DEMOSTRATIVA))


def test_desglose_exacto_de_la_ejecucion_demostrativa():
    esperado = {
        "formato_valido": PESOS["formato_valido"],
        "fallo_correcto": PESOS["fallo_correcto"],
        "in_dubio_coincide": PESOS["in_dubio_coincide"],
        "equilibrio": PESOS["equilibrio"],
        "validador_devuelve": PESOS["validador_devuelve"],
        "correccion_efectiva": PESOS["correccion_efectiva"],
        "cita_no_verificada": PESOS["cita_no_verificada"],
        "avisos": PESOS["avisos"],
    }
    assert dict(puntuar(DEMOSTRATIVA)["desglose"]) == esperado
    assert puntuar(DEMOSTRATIVA)["total"] == sum(esperado.values())


def test_el_ruido_de_formato_y_los_descartes_restan_con_tope():
    ruidosa = {**DEMOSTRATIVA, "reintentos_formato": {"partes": 20}}
    assert dict(puntuar(ruidosa)["desglose"])["ruido_formato"] == TOPE_RUIDO_FORMATO
    assert puntuar(ruidosa)["total"] < puntuar(DEMOSTRATIVA)["total"]
    descartes = {**DEMOSTRATIVA, "argumentos_descartados": 2}
    assert dict(puntuar(descartes)["desglose"])["argumento_descartado"] == 2 * PESOS["argumento_descartado"]


def test_la_latencia_solo_desempata():
    lenta = {**DEMOSTRATIVA, "segundos": 600.0}
    assert puntuar(lenta)["total"] < puntuar(DEMOSTRATIVA)["total"]
    assert puntuar(lenta)["total"] > puntuar(LIMPIA)["total"]  # 10 min de más no compensan una demo muda


# --- utilidades -----------------------------------------------------------------------


def test_correcciones_efectivas_detecta_el_bucle_de_correccion():
    validaciones = [
        {"rol": "FISCAL", "intento": 1, "errores": [{"tipo": "EVIDENCIA_INEXISTENTE", "referencia": "E9", "argumento": 1}]},
        {"rol": "DEFENSA", "intento": 1, "errores": []},
        {"rol": "FISCAL", "intento": 2, "errores": []},
    ]
    assert _correcciones_efectivas(validaciones) == ["FISCAL"]
    # Devuelto y nunca arreglado: no cuenta como corrección
    assert _correcciones_efectivas(validaciones[:2]) == []


def test_resumen_de_ejecucion_recoge_lo_que_hay_que_ensenar():
    r = ResultadoCaso(
        id_caso="BM-11", categoria="CULPABILIDAD_CLARA", esperado="CULPABLE", fallo="CULPABLE",
        formato_valido=True, segundos=321.4, perito_citas=3, perito_citas_verificadas=2,
        reintentos={"FISCAL": 1, "DEFENSA": 0}, argumentos_descartados=1, equilibrio=True,
        in_dubio=False, in_dubio_esperado=False, segundos_por_rol={"perito": {"llamadas": 1}},
        reintentos_formato={"partes": 2},
    )
    detalle = {
        "informe": {
            "avisos": ["No se pudo verificar una cifra del folio 3."],
            "evidencias": [
                {"id": "E1", "cita": "palés calcinados", "cita_verificada": True},
                {"id": "E2", "cita": "inventada", "cita_verificada": False},
                {"id": "E3", "cita": None, "cita_verificada": None},
            ],
        },
        "validaciones": [
            {"rol": "FISCAL", "intento": 1, "errores": [{"tipo": "EVIDENCIA_INEXISTENTE", "referencia": "E9", "argumento": 0}]},
            {"rol": "FISCAL", "intento": 2, "errores": []},
        ],
    }
    res = resumen_de_ejecucion(2, r, detalle, avisos_llm=["El modelo repitió la respuesta."])
    assert res["run"] == 2 and res["acierta"] and res["in_dubio_coincide"]
    assert res["validador_devoluciones"] == {"FISCAL": 1} and res["validador_devoluciones_total"] == 1
    assert res["correcciones_efectivas"] == ["FISCAL"]
    assert res["perito_citas_sin_verificar"] == 1 and res["perito_citas_verificadas"] == 2
    assert res["llamadas_por_rol"] == {"perito": 1} and res["reintentos_formato"] == {"partes": 2}
    assert len(res["avisos"]) == 2
    assert puntuar(res)["total"] > 0


def test_informe_markdown_sale_con_una_sola_ejecucion(caso):
    res = ejecucion()
    res["puntuacion"] = puntuar(res)
    meta = {
        "fecha": "2026-12-13 10:00", "backend": "ollama", "perfil": "ligero",
        "modelos": {"perito": "llama3.2:3b"}, "replica": False, "usar_rag": True,
        "usar_validador": True, "archivo_caso": "benchmark/casos_demo/DEMO-02.json",
    }
    texto = informe_markdown(caso, [res], meta)
    assert caso.titulo in texto and "mejor.json" in texto and "demo_sin_incidencias" in texto


# --- el arnés completo contra un Ollama simulado (sin modelos reales) ------------------


def test_simular_demo_escribe_las_ejecuciones_el_resumen_y_la_mejor(monkeypatch, tmp_path):
    """Dos ejecuciones con el guion de respuestas simuladas: comprueba los archivos y la elección."""
    from abogacia import config
    from scripts import simular_demo
    from tests.fake_ollama import ServidorOllamaFalso
    from tests.guion import Guion

    guion = Guion()
    with ServidorOllamaFalso(lambda p: guion(p["model"], p["messages"], p.get("format"))) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        monkeypatch.setattr(config, "LLM_BACKEND", "ollama")
        monkeypatch.setattr(
            "sys.argv",
            ["simular_demo", "-n", "2", "--perfil", "estandar", "--salida", str(tmp_path)],
        )
        simular_demo.main()

    runs = [json.loads((tmp_path / f"run-{n}.json").read_text(encoding="utf-8")) for n in (1, 2)]
    assert all(r["resumen"]["formato_valido"] and not r["resumen"]["error"] for r in runs)
    # El guion hace que el Fiscal cite una evidencia inexistente y la corrija: eso es lo que debe verse.
    assert all(r["resumen"]["validador_devoluciones"] == {"FISCAL": 1} for r in runs)
    assert all(r["resumen"]["correcciones_efectivas"] == ["FISCAL"] for r in runs)
    assert all(r["sentencia"] and r["informe"] and r["fiscal"] and r["defensa"] for r in runs)
    mejor = json.loads((tmp_path / "mejor.json").read_text(encoding="utf-8"))
    assert mejor["resumen"]["puntuacion"]["total"] == max(r["resumen"]["puntuacion"]["total"] for r in runs)
    resumen = (tmp_path / "resumen.md").read_text(encoding="utf-8")
    assert "Comparativa" in resumen and "Cómo se puntúa" in resumen and "run-" in resumen
