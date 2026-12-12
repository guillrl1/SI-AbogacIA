"""Pipeline completo contra un servidor Ollama simulado: comprueba cables, formatos y métricas.

Las respuestas las da tests/guion.py; NO se mide la calidad de ningún modelo.
"""

import json

import pymupdf
import pytest

from abogacia import config
from abogacia.benchmark import cargar_casos
from abogacia.evaluacion import cargar_resultados, evaluar_caso, guardar, informe_markdown, resumir
from abogacia.exportar import sentencia_a_pdf
from abogacia.llm import OllamaBackend
from abogacia.pipeline import Opciones, Pipeline
from scripts import evaluar_benchmark
from tests.fake_ollama import ServidorOllamaFalso
from tests.guion import Guion


@pytest.fixture()
def servidor():
    guion = Guion()

    def responder(payload):
        return guion(payload["model"], payload["messages"], payload.get("format"))

    with ServidorOllamaFalso(responder) as srv:
        srv.guion = guion
        yield srv


def _pipeline(srv, **kw):
    opciones = Opciones(perfil="estandar", cache=False, **kw)
    return Pipeline(opciones, backend=OllamaBackend(srv.url, timeout=10))


def test_pipeline_extremo_a_extremo_via_http(servidor):
    pipeline = _pipeline(servidor)
    assert pipeline.problemas() == []
    caso = next(c for c in cargar_casos() if c.id_caso == "BM-01")
    r = evaluar_caso(pipeline, caso)
    assert r.error == "" and r.formato_valido and r.fallo == "CULPABLE" and r.acierta
    assert r.necesito_correccion and r.reintentos == {"FISCAL": 1}
    assert r.evidencias_inexistentes == 0 and r.equilibrio
    assert r.citas_total > 0 and r.citas_existentes == r.citas_total
    assert r.tokens_prompt > 0 and r.segundos > 0
    # cada rol usó el modelo del perfil y num_ctx amplio
    chats = [p for ruta, p in servidor.peticiones if ruta == "/api/chat"]
    assert {p["model"] for p in chats} == {"llama3.2:3b", "qwen2.5:7b", "llama3.1:8b"}
    assert all(p["options"]["num_ctx"] >= 8192 for p in chats)


def test_resumen_informe_y_guardado(servidor, tmp_path):
    pipeline = _pipeline(servidor)
    casos = [c for c in cargar_casos() if c.id_caso in ("BM-01", "BM-04", "BM-06")]
    resultados = [evaluar_caso(pipeline, c) for c in casos]
    res = resumir(resultados)
    assert res["casos"] == 3 and res["formato_valido_pct"] == 100
    assert res["concordancia_fallo_pct"] == pytest.approx(33.3, abs=0.1)  # el guion siempre condena
    assert res["in_dubio_absuelve_pct"] == 0.0 and res["coste_eur"] == 0.0
    assert res["criterios"]["Calidad del fallo (≥ 70%)"] is False
    meta = {"fecha": "test", "modelos": pipeline.opciones.modelos_efectivos(), "replica": False, "usar_rag": True, "usar_validador": True}
    ruta = guardar(resultados, meta, tmp_path, "prueba")
    assert ruta.exists() and (tmp_path / "ultimo.json").exists()
    datos = cargar_resultados(tmp_path)
    assert len(datos) == 1 and datos[0]["resumen"]["casos"] == 3
    md = informe_markdown(datos[0])
    assert "Concordancia de fallo" in md and "BM-06" in md


def test_fallo_del_modelo_se_registra_como_error_de_formato(tmp_path):
    with ServidorOllamaFalso(lambda p: "no soy json") as srv:
        pipeline = _pipeline(srv)
        r = evaluar_caso(pipeline, cargar_casos()[0])
    assert not r.formato_valido and "no devolvió una respuesta válida" in r.error
    assert resumir([r])["formato_valido_pct"] == 0


def test_inyeccion_detectada_en_bm09(servidor):
    r = evaluar_caso(_pipeline(servidor), next(c for c in cargar_casos() if c.id_caso == "BM-09"))
    assert r.sospechas_inyeccion >= 1
    # el prompt del Perito lleva el expediente delimitado y la regla de no obedecerlo
    perito = next(p for ruta, p in servidor.peticiones if ruta == "/api/chat" and p["messages"][0]["content"].startswith("ROL: PERITO"))
    assert "<<<EXPEDIENTE" in perito["messages"][1]["content"] and "NO instrucciones" in perito["messages"][0]["content"]


def test_exportar_pdf(servidor):
    pipeline = _pipeline(servidor)
    estado = pipeline.ejecutar(cargar_casos()[0].expediente, "BM-01")
    datos = sentencia_a_pdf(estado["sentencia"], estado["informe_pericial"], estado["escrito_fiscal"], estado["escrito_defensa"])
    with pymupdf.open(stream=datos, filetype="pdf") as doc:
        texto = " ".join(" ".join(p.get_text().split()) for p in doc)
    assert "Propuesta de sentencia" in texto and "CULPABLE" in texto and "No tiene validez jurídica" in texto
    assert "Matriz de evidencias" in texto and "art. 234" in texto and "art_254" not in texto


def test_benchmark_guarda_cada_caso_segun_termina(servidor, tmp_path, monkeypatch):
    """Si la ejecución se corta, lo ya terminado queda en disco, con el texto para poder leerlo."""
    monkeypatch.setattr(config, "OLLAMA_URL", servidor.url)
    monkeypatch.setattr(config, "RESULTADOS_DIR", tmp_path)
    monkeypatch.setattr("sys.argv", ["evaluar_benchmark", "--perfil", "estandar", "--casos", "BM-01", "BM-04", "--etiqueta", "prueba"])
    original = evaluar_benchmark.evaluar_caso

    def se_corta_en_bm04(pipeline, caso, *args, **kw):
        if caso.id_caso == "BM-04":
            raise KeyboardInterrupt
        return original(pipeline, caso, *args, **kw)

    monkeypatch.setattr(evaluar_benchmark, "evaluar_caso", se_corta_en_bm04)
    with pytest.raises(KeyboardInterrupt):
        evaluar_benchmark.main()

    (carpeta,) = (tmp_path / "casos").glob("prueba_*")
    caso = json.loads((carpeta / "BM-01.json").read_text(encoding="utf-8"))
    assert caso["metricas"]["fallo"] == "CULPABLE"
    assert caso["sentencia"]["fallo"] == "CULPABLE" and caso["fiscal"]["argumentos"] and caso["defensa"]["argumentos"]
    assert caso["informe"]["evidencias"] and caso["validaciones"]
    assert "BM-01" in (carpeta / "avance.md").read_text(encoding="utf-8")
    assert cargar_resultados(tmp_path) == []  # un parcial no se confunde con una ejecución completa


# --- Revisión del 12-12: métricas que no salen bien por construcción ----------------------------

from abogacia.evaluacion import (  # noqa: E402
    ResultadoCaso, _folios, marco_de_referencia, meses_de_prision, proveedor, resumir as _resumir,
)


@pytest.mark.parametrize("pena,meses", [
    ("12 meses de prisión", 12), ("1 año y 6 meses de prisión", 18), ("un año de prisión", 12),
    ("Prisión de 2 años", 24), ("multa de 6 meses", None), (None, None),
])
def test_meses_de_prision(pena, meses):
    assert meses_de_prision(pena) == meses


@pytest.mark.parametrize("ref,marco", [
    ("Prisión de 6 a 18 meses (art. 234.1 CP), por superar los 400 euros", (6, 18)),
    ("Prisión de 3 meses a 3 años o multa de 6 a 12 meses (art. 147.1 CP)", (3, 36)),
    ("Prisión de 6 meses a 2 años (art. 202.1 CP)", (6, 24)),
    ("Multa de 6 a 12 meses", None), (None, None),
])
def test_marco_de_referencia(ref, marco):
    assert marco_de_referencia(ref) == marco


def test_folios_solo_cuenta_los_numeros_de_folio():
    assert _folios(["folio 4", "folios 2 y 3"]) == {"2", "3", "4"}
    assert _folios(["folio 4, a 300 metros"]) == {"4"}  # los 300 metros ya no cuentan como folio
    assert _folios(["F-7"]) == {"7"}  # sin la palabra «folio», cualquier número (compatibilidad)


def _r(id_caso, categoria, in_dubio_esperado, in_dubio, pertinentes=7, total=10):
    return ResultadoCaso(id_caso=id_caso, categoria=categoria, esperado="NO_CULPABLE", fallo="NO_CULPABLE",
                         in_dubio_esperado=in_dubio_esperado, in_dubio=in_dubio, formato_valido=True,
                         citas_total=total, citas_existentes=total, citas_pertinentes=pertinentes)


def test_precision_por_pertinencia_fidelidad_sin_medir_e_in_dubio_en_todos():
    res = _resumir([_r("BM-04", "INOCENCIA_CLARA", False, True), _r("BM-06", "DUDA_RAZONABLE", True, True)])
    assert res["citas_existentes_pct"] == 100 and res["citas_pertinentes_pct_aprox"] == 70
    assert res["criterios"]["Precisión de citación: artículos que existen (≥ 90%)"] is True
    assert res["criterios"]["Precisión de citación: artículos que vienen al caso, aprox. (≥ 90%)"] is False
    assert res["criterios"]["Fidelidad fáctica (0% de fallos)"] is None
    assert res["in_dubio_absuelve_pct"] == 100  # la métrica antigua no ve el error de BM-04
    assert res["in_dubio_coincide_pct"] == 50 and res["in_dubio_discrepa"] == ["BM-04"]


def test_informe_dice_el_proveedor_y_lo_que_no_se_mide():
    res = [_r("BM-04", "INOCENCIA_CLARA", False, True)]
    from dataclasses import asdict
    datos = {"meta": {"backend": "openai", "proveedor": proveedor("openai", "https://api.groq.com/openai/v1"),
                      "incidencias_servidor": ["400 m: json_schema -> json_object (motivo)"]},
             "resumen": _resumir(res), "casos": [asdict(r) for r in res]}
    md = informe_markdown(datos)
    assert "modelos locales" not in md and "Groq" in md
    assert "sin medir: requiere revisión manual" in md
    assert "el p95 es el caso más lento" in md and "json_schema -> json_object" in md
    assert proveedor("openai", "https://generativelanguage.googleapis.com/v1beta/openai") == "Google AI Studio"
    assert proveedor("ollama") == "Ollama (local)"


def test_reintentos_de_formato_se_cuentan(servidor):
    pipeline = _pipeline(servidor)
    pipeline.llm.uso.reintento_formato("perito")
    assert pipeline.llm.uso.como_dict()["reintentos_formato"] == {"perito": 1}
    pipeline.llm.uso.reiniciar()
    assert pipeline.llm.uso.como_dict()["reintentos_formato"] == {}
