import json

import pytest

from abogacia.agentes import crear_agentes_llm
from abogacia.agentes.citas import limpiar_consulta, normalizar_articulos, normalizar_evidencias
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


def test_referencias_a_otras_normas_no_son_articulos():
    # "LO 10/1995" no debe leerse como art_10 (existe) ni "1995" como art_995
    assert normalizar_articulos(["LO 10/1995", "Ley Orgánica 10/1995, de 23 de noviembre", "Real Decreto 39/2015", "1995"]) == []
    assert normalizar_articulos(["art. 21.4 de la LO 10/1995"]) == ["art_21"]
    assert normalizar_articulos(["LECrim art. 579", "art. 24 de la Constitución"]) == []
    assert normalizar_articulos(["art. 234.1 CP", "Artículo 570 quáter", "arts. 20, 21 y 22"]) == [
        "art_234", "art_570_quater", "art_20", "art_21", "art_22",
    ]


def test_los_prompts_caben_en_la_ventana_de_contexto(consulta):
    """Ollama trunca en silencio lo que no cabe: con el expediente al límite y artículos largos, nada debe pasar de NUM_CTX."""
    import json

    from abogacia import config
    from abogacia.ingesta import preparar_expediente

    guion = Guion()
    evidencias = [
        {"tipo": "TESTIFICAL", "descripcion": "Declaración extensa " * 30, "fuente": f"folio {i}", "favorece": "ACUSACION", "cita": "Texto del expediente con muchos datos."}
        for i in range(1, 13)
    ]
    tamanos: dict[str, int] = {}

    def responder(modelo, mensajes, esquema):
        rol = Guion.rol(mensajes)
        tamanos[rol] = max(tamanos.get(rol, 0), sum(len(m["content"]) for m in mensajes))
        if rol == "PERITO":
            return json.dumps({"hechos": ["hecho"], "evidencias": evidencias})
        if rol in ("FISCAL", "DEFENSA") and "Formula entre 2 y 4 consultas" in mensajes[1]["content"]:
            # consultas que recuperan los artículos más largos del Código (personas jurídicas, penas...)
            return json.dumps({"consultas": ["responsabilidad penal de las personas jurídicas", "delitos de tráfico de drogas",
                                              "organizaciones y grupos criminales", "penas privativas de libertad"]})
        return guion(modelo, mensajes, esquema)

    llm = LLM(FakeBackend(responder), {"perito": "p", "partes": "q", "juez": "j"})
    agentes = crear_agentes_llm(llm, consulta, consulta.existe_articulo)
    expediente = preparar_expediente("Folio 1. EXP-2026-1. " + ("Texto del expediente con muchos datos. " * 800)).texto
    assert len(expediente) <= config.MAX_CHARS_EXPEDIENTE
    construir_grafo(consulta.existe_articulo, agentes=agentes, replica=True).invoke({"expediente": expediente})

    limite = llm.num_ctx * config.CHARS_POR_TOKEN - config.RESERVA_SALIDA_TOKENS * config.CHARS_POR_TOKEN
    for rol, chars in tamanos.items():
        assert chars <= limite, f"{rol}: {chars} caracteres > presupuesto {limite:.0f}"
    assert not llm.uso.avisos


@pytest.mark.parametrize(
    "consulta_llm, esperada",
    [
        ("art_316 CP", ""),
        ("art_317 bis CP", ""),
        ("arts. 20, 21 y 22 del Código Penal", ""),
        ("art_22 CC (eximentes)", "eximentes"),
        ("delito de hurto (art. 234.1 CP)", "delito de hurto"),
        ("hurto de cosa de más de 400 euros", "hurto de cosa de más de 400 euros"),
    ],
)
def test_limpiar_consulta_quita_los_numeros_de_articulo(consulta_llm, esperada):
    assert limpiar_consulta(consulta_llm) == esperada


class GuionConsultas(Guion):
    """El Fiscal formula consultas según ``respuestas``; la última se repite."""

    def __init__(self, respuestas):
        super().__init__(fiscal_con_error=False)
        self.respuestas = list(respuestas)
        self.peticiones = 0

    def __call__(self, modelo, mensajes, esquema=None):
        if self.rol(mensajes) == "FISCAL" and "Formula entre 2 y 4 consultas" in mensajes[1]["content"]:
            self.peticiones += 1
            return json.dumps({"consultas": self.respuestas[min(self.peticiones, len(self.respuestas)) - 1]})
        return super().__call__(modelo, mensajes, esquema)


def test_consultas_que_solo_son_numeros_se_reformulan(consulta):
    guion = GuionConsultas([["art_316 CP", "art_317 CP"], ["delito de hurto de cosa mueble ajena"]])
    _, pasos = _ejecutar(guion, consulta)
    assert guion.peticiones == 2
    fiscal = next(u for n, u in pasos if n == "fiscal")
    assert fiscal["consultas_legales"]["FISCAL"] == ["delito de hurto de cosa mueble ajena"]


def test_si_el_modelo_insiste_en_numeros_se_busca_con_los_hechos(consulta):
    guion = GuionConsultas([["art_316 CP"]])
    _, pasos = _ejecutar(guion, consulta)
    fiscal = next(u for n, u in pasos if n == "fiscal")
    (unica,) = fiscal["consultas_legales"]["FISCAL"]
    assert "móvil" in unica and "art_316" not in unica
    assert "sentencia" in _final(pasos)


@pytest.mark.parametrize(
    "citas, esperado",
    [
        (["E1", "E2", "e4"], []),
        (["E 3", "E 1, E 2", "E5 y E7"], []),
        (["art. 234 (E1)", "E2"], ["art_234"]),
        (["arts. 20 e 21"], ["art_20", "art_21"]),
    ],
)
def test_un_id_de_evidencia_no_es_un_articulo(citas, esperado):
    assert normalizar_articulos(citas) == esperado


# --- Revisión del 13-12: límites que el modo estricto de Groq no transmite -----------------
# El esquema que se manda quita maxItems y minLength, así que el modelo nunca se entera del
# tope. Recortar o descartar sale más barato que invalidar la respuesta y repetir la llamada.


def test_las_consultas_de_mas_se_recortan_en_vez_de_tirar_la_llamada():
    from abogacia.agentes.agentes import _consultas_utiles
    from abogacia.agentes.esquemas import MAX_CONSULTAS, ConsultasLLM

    r = ConsultasLLM(consultas=[f"delito de hurto variante {n}" for n in range(MAX_CONSULTAS + 3)])
    assert len(_consultas_utiles(r)) == MAX_CONSULTAS


def test_un_argumento_sin_texto_se_descarta_y_el_escrito_sobrevive():
    from abogacia.agentes.esquemas import ArgumentoLLM, EscritoLLM, a_escrito

    e = EscritoLLM(
        pretension="Condena por hurto.",
        argumentos=[
            ArgumentoLLM(texto="  ", evidencias=["E1"]),
            ArgumentoLLM(texto="El acusado tomó el móvil con ánimo de lucro.", evidencias=["E1"]),
        ],
    )
    escrito = a_escrito(e, "FISCAL", "EXP-1")
    assert [a.texto for a in escrito.argumentos] == ["El acusado tomó el móvil con ánimo de lucro."]


def test_un_escrito_sin_ningun_argumento_con_texto_si_se_rechaza():
    from abogacia.agentes.esquemas import ArgumentoLLM, EscritoLLM, a_escrito

    e = EscritoLLM(pretension="Condena por hurto.", argumentos=[ArgumentoLLM(texto="")])
    with pytest.raises(ValueError, match="razonamiento"):
        a_escrito(e, "FISCAL", "EXP-1")


def test_la_replica_se_recorta_al_tope():
    from abogacia.agentes.esquemas import (
        MAX_ARGUMENTOS_REPLICA,
        ArgumentoLLM,
        EscritoLLM,
        ReplicaLLM,
        a_escrito,
        anadir_replica,
    )

    escrito = a_escrito(
        EscritoLLM(pretension="Absolución.", argumentos=[ArgumentoLLM(texto="No consta la autoría.")]),
        "DEFENSA",
        "EXP-1",
    )
    r = ReplicaLLM(argumentos=[ArgumentoLLM(texto=f"Réplica número {n}.") for n in range(MAX_ARGUMENTOS_REPLICA + 2)])
    ampliado = anadir_replica(escrito, r)
    assert sum(a.es_replica for a in ampliado.argumentos) == MAX_ARGUMENTOS_REPLICA


def test_un_hecho_probado_sin_evidencias_lo_explica_a_sentencia_no_pydantic():
    """Antes saltaba min_length=1 de Pydantic, con un mensaje peor que el de a_sentencia."""
    from abogacia.agentes.esquemas import HechoProbadoLLM

    h = HechoProbadoLLM(descripcion="El acusado estaba en la cafetería.", evidencias=[])
    assert h.evidencias == []
