import pytest

from abogacia.agentes import crear_agentes_llm
from abogacia.agentes.citas import normalizar_articulos, normalizar_evidencias
from abogacia.agentes.esquemas import SentenciaLLM, a_sentencia
from abogacia.grafo import construir_grafo
from abogacia.llm import LLM, FakeBackend, LLMError
from abogacia.rag.consulta import ConsultaLegal
from tests.guion import SENTENCIA_CULPABLE, Guion

EXPEDIENTE = "Folio 1. EXP-2026-882. Atestado policial... " * 3


@pytest.fixture(scope="module")
def consulta():
    return ConsultaLegal()  # Código Penal real; sin índice vectorial usa palabras clave


def _ejecutar(guion, consulta, **kw):
    llm = LLM(FakeBackend(guion), {"perito": "p", "partes": "q", "juez": "j"})
    agentes = crear_agentes_llm(llm, consulta, consulta.existe_articulo)
    grafo = construir_grafo(consulta.existe_articulo, agentes=agentes, **kw)
    entrada = {"expediente": EXPEDIENTE}
    pasos = [(n, u) for paso in grafo.stream(entrada, stream_mode="updates") for n, u in paso.items()]
    return llm, pasos


def _final(pasos):
    estado = {}
    for _, u in pasos:
        estado.update(u)
    return estado


def test_normalizar_citas():
    assert normalizar_evidencias(["e1", "E 2.", "E3, E4", "5", "xx", "E1"]) == ["E1", "E2", "E3", "E4", "E5"]
    assert normalizar_articulos(["art. 234.1 CP"]) == ["art_234"]
    assert normalizar_articulos(["Artículo 570 quáter"]) == ["art_570_quater"]
    assert normalizar_articulos(["arts. 20, 21 y 22"]) == ["art_20", "art_21", "art_22"]
    assert normalizar_articulos(["sin número"]) == []


def test_pipeline_completo_con_correccion(consulta):
    guion = Guion()
    llm, pasos = _ejecutar(guion, consulta)
    nodos = [n for n, _ in pasos]
    assert nodos[0] == "perito" and set(nodos[1:3]) == {"fiscal", "defensor"}
    assert nodos[3] == "validador" and nodos[4:] == ["fiscal", "validador", "juez"]
    estado = _final(pasos)

    informe = estado["informe_pericial"]
    assert informe.id_caso == "EXP-2026-882"
    assert [e.id for e in informe.evidencias] == ["E1", "E2", "E3", "E4", "E5"]

    # El primer escrito del Fiscal cita E7 (inexistente): se detecta y se corrige una vez
    validaciones = [v for n, u in pasos if n == "validador" for v in u["validaciones"]]
    assert [(v.rol, v.intento, [e.referencia for e in v.errores]) for v in validaciones] == [
        ("FISCAL", 1, ["E7"]), ("DEFENSA", 1, []), ("FISCAL", 2, []),
    ]
    # La defensa cita "art. 254" y el fiscal "art. 234.1 CP": se normalizan a IDs canónicos y existen
    assert estado["escrito_defensa"].argumentos[1].articulos == ["art_254"]
    assert estado["escrito_fiscal"].argumentos[0].articulos == ["art_234"]

    s = estado["sentencia"]
    assert s.fallo == "CULPABLE" and s.pena_impuesta
    assert [f.verificado_rag for f in s.fundamentos_de_derecho] == [True, False]  # calculado por código
    assert s.hechos_probados[0].evidencias == ["E1", "E2"]
    # Fiscal y Defensor formularon consultas una sola vez (la corrección las reutiliza)
    assert guion.llamadas.count("FISCAL:consultas") == 1
    assert guion.llamadas.count("FISCAL") == 2 and guion.llamadas.count("DEFENSA") == 1
    assert llm.uso.llamadas == len(guion.llamadas) and llm.uso.tokens_prompt > 0


def test_juez_solo_ve_material_verificado(consulta):
    guion = Guion()
    llm, pasos = _ejecutar(guion, consulta)
    prompt_juez = next(m for m in llm.backend.llamadas if m[1][0]["content"].startswith("ROL: JUEZ"))[1]
    texto = prompt_juez[1]["content"]
    assert "E7" not in texto.replace("E1, E2, E3, E4, E5", "")  # la evidencia inventada no llega al Juez
    assert "<<<EXPEDIENTE" not in texto  # el Juez no recibe el expediente en bruto


def test_juez_reintenta_si_la_sentencia_es_incoherente(consulta):
    guion = Guion(juez_falla_primero=True)
    llm, pasos = _ejecutar(guion, consulta)
    assert guion.llamadas.count("JUEZ") == 2  # condena sin pena -> se le devuelve el error
    assert _final(pasos)["sentencia"].pena_impuesta


def test_absolucion_elimina_pena_y_marca_in_dubio(consulta):
    llm, pasos = _ejecutar(Guion(fallo="NO_CULPABLE"), consulta)
    s = _final(pasos)["sentencia"]
    assert s.fallo == "NO_CULPABLE" and s.pena_impuesta is None and s.aplicacion_in_dubio_pro_reo


def test_replica_se_ejecuta_una_vez_y_se_valida(consulta):
    guion = Guion()
    llm, pasos = _ejecutar(guion, consulta, replica=True)
    nodos = [n for n, _ in pasos]
    assert nodos.count("replica") == 2  # tras la corrección del Fiscal el nodo se reactiva pero no repite
    assert guion.llamadas.count("FISCAL_REPLICA") == 1 and guion.llamadas.count("DEFENSA_REPLICA") == 1
    estado = _final(pasos)
    assert any(a.es_replica for a in estado["escrito_defensa"].argumentos)


def test_ablacion_sin_validador_deja_pasar_el_error(consulta):
    llm, pasos = _ejecutar(Guion(), consulta, usar_validador=False)
    nodos = [n for n, _ in pasos]
    assert nodos.count("fiscal") == 1  # no hay corrección
    estado = _final(pasos)
    assert any("E7" in a.evidencias for a in estado["escrito_fiscal"].argumentos)
    assert estado["validaciones"][0].errores  # pero el error queda registrado


def test_ablacion_sin_rag_no_consulta_el_codigo(consulta):
    guion = Guion()
    llm = LLM(FakeBackend(guion), {"perito": "p", "partes": "q", "juez": "j"})
    agentes = crear_agentes_llm(llm, consulta, consulta.existe_articulo, usar_rag=False)
    grafo = construir_grafo(consulta.existe_articulo, agentes=agentes)
    grafo.invoke({"expediente": EXPEDIENTE})
    assert not any(c.endswith(":consultas") for c in guion.llamadas)


def test_sentencia_con_evidencia_o_articulo_inexistente_pide_correccion():
    s = SentenciaLLM.model_validate({**SENTENCIA_CULPABLE, "hechos_probados": [{"descripcion": "algo", "evidencias": ["E9"]}]})
    with pytest.raises(ValueError, match="E9"):
        a_sentencia(s, "X", {"E1", "E2"}, lambda a: True)
    s2 = SentenciaLLM.model_validate(SENTENCIA_CULPABLE)
    with pytest.raises(ValueError, match="no existen"):
        a_sentencia(s2, "X", {"E1", "E2", "E4"}, lambda a: False)


def test_modelo_que_no_devuelve_json_da_error_claro(consulta):
    llm = LLM(FakeBackend(lambda *a: "lo siento, no puedo"), {"perito": "p", "partes": "q", "juez": "j"}, reintentos_formato=1)
    agentes = crear_agentes_llm(llm, consulta, consulta.existe_articulo)
    with pytest.raises(LLMError, match="perito"):
        construir_grafo(consulta.existe_articulo, agentes=agentes).invoke({"expediente": EXPEDIENTE})
