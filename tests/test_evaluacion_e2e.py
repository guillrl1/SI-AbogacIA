"""Pipeline completo contra un servidor Ollama simulado: comprueba cables, formatos y métricas.

Las respuestas las da tests/guion.py; NO se mide la calidad de ningún modelo.
"""

import json

import pymupdf
import pytest

from abogacia.benchmark import cargar_casos
from abogacia.evaluacion import cargar_resultados, evaluar_caso, guardar, informe_markdown, resumir
from abogacia.exportar import sentencia_a_pdf
from abogacia.llm import OllamaBackend
from abogacia.pipeline import Opciones, Pipeline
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
