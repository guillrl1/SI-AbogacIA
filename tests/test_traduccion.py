"""Traducción de la sentencia con un Ollama simulado: IDs y fallo intactos, fallbacks y backend en la nube."""

import json

import pytest

from abogacia import config, traduccion
from abogacia.schemas import SentenciaJudicial
from abogacia.traduccion import conserva_ids, traducir_sentencia
from tests.fake_ollama import ServidorOllamaFalso
from tests.guion import SENTENCIA_CULPABLE

MODELO = "gemma3:4b"
MODELOS = ["llama3.2:3b", MODELO]


def sentencia(**cambios) -> SentenciaJudicial:
    datos = json.loads(json.dumps(SENTENCIA_CULPABLE))
    datos["id_caso"] = "EXP-T"
    datos["hechos_probados"][0]["evidencias"] = ["E1", "E2"]
    datos["hechos_probados"][0]["descripcion"] = "El acusado estaba en la cafetería (E1, E2)."
    datos["fundamentos_de_derecho"][0].update(texto="Delito de hurto del art_234 del Código Penal.", articulos=["art_234"])
    datos.update(cambios)
    return SentenciaJudicial.model_validate(datos)


def textos_de(payload: dict) -> list[str]:
    return json.loads(payload["messages"][-1]["content"])["textos"]


def en(payload: dict) -> str:
    return json.dumps({"traducciones": [f"EN: {x}" for x in textos_de(payload)]})


@pytest.fixture(autouse=True)
def entorno(monkeypatch):
    monkeypatch.delenv("TRADUCCION_MODELO", raising=False)
    monkeypatch.delenv("TRADUCCION_ACTIVA", raising=False)


def test_traduce_y_conserva_ids_fallo_y_citas(monkeypatch):
    s = sentencia()
    with ServidorOllamaFalso(en, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_sentencia(s)
        payload = srv.peticiones[0][1]
    assert r.traducida and not r.avisos and r.textos_traducidos == r.textos_total
    assert payload["model"] == MODELO and payload["options"]["temperature"] == 0.0
    assert payload["format"]["required"] == ["traducciones"]  # salida con JSON Schema
    assert "judgment" in payload["messages"][0]["content"] and "Public Prosecutor" in payload["messages"][0]["content"]
    t = r.sentencia
    assert t.hechos_probados[0].descripcion.startswith("EN: ") and "E1, E2" in t.hechos_probados[0].descripcion
    assert t.hechos_probados[0].evidencias == ["E1", "E2"]
    assert t.fundamentos_de_derecho[0].articulos == ["art_234"] and "art_234" in t.fundamentos_de_derecho[0].texto
    assert t.pena_impuesta.startswith("EN: ")
    assert (t.fallo, t.nivel_de_confianza, t.aviso) == (s.fallo, s.nivel_de_confianza, s.aviso)
    assert t.aplicacion_in_dubio_pro_reo == s.aplicacion_in_dubio_pro_reo
    assert s.hechos_probados[0].descripcion.startswith("El acusado")  # la original no se toca


def test_un_texto_que_pierde_un_id_se_queda_en_espanol(monkeypatch):
    def responder(payload):
        return json.dumps({"traducciones": [x.replace("E1, E2", "the evidence") if "E1" in x else f"EN: {x}"
                                            for x in textos_de(payload)]})

    s = sentencia()
    with ServidorOllamaFalso(responder, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_sentencia(s)
    assert r.traducida and r.codigo == "ids" and r.avisos
    assert r.sentencia.hechos_probados[0].descripcion == s.hechos_probados[0].descripcion
    assert r.sentencia.fundamentos_de_derecho[0].texto.startswith("EN: ")
    assert s.hechos_probados[0].descripcion in r.textos_conservados


def test_conserva_ids_detecta_ids_y_numeros():
    assert conserva_ids("Pruebas E1 y E12, art_31_bis, 6 meses", "Evidence E12 and E1, art_31_bis, 6 months")
    assert not conserva_ids("Prueba E1", "Evidence E2")
    assert not conserva_ids("Prueba E1", "Evidence")
    assert not conserva_ids("art_234", "article 234")
    assert not conserva_ids("6 meses", "months")


def test_longitud_distinta_reintenta_y_luego_devuelve_el_original(monkeypatch):
    llamadas = []

    def responder(payload):
        llamadas.append(1)
        return json.dumps({"traducciones": ["solo uno"]})

    s = sentencia()
    with ServidorOllamaFalso(responder, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_sentencia(s)
    assert len(llamadas) == 2  # intento + 1 reintento
    assert not r.traducida and r.codigo == "formato" and r.avisos
    assert r.sentencia == s


def test_un_reintento_puede_arreglar_la_longitud(monkeypatch):
    n = []

    def responder(payload):
        n.append(1)
        return json.dumps({"traducciones": []}) if len(n) == 1 else en(payload)

    with ServidorOllamaFalso(responder, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_sentencia(sentencia())
    assert r.traducida and not r.avisos and len(n) == 2


def test_lotes_largos_se_trocean(monkeypatch):
    monkeypatch.setattr(traduccion, "MAX_TEXTOS_LOTE", 2)
    with ServidorOllamaFalso(en, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_sentencia(sentencia())
        lotes = [len(textos_de(p)) for ruta, p in srv.peticiones if ruta == "/api/chat"]
    assert r.traducida and len(lotes) > 1 and sum(lotes) == r.textos_total and max(lotes) <= 2


def test_ollama_caido_devuelve_el_original(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    s = sentencia()
    r = traducir_sentencia(s)
    assert not r.traducida and r.sentencia == s and r.codigo == "ollama"
    assert "Ollama" in r.avisos[0]


def test_modelo_no_instalado(monkeypatch):
    with ServidorOllamaFalso(en, ["llama3.2:3b"]) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_sentencia(sentencia())
    assert not r.traducida and r.codigo == "modelo" and "ollama pull gemma3:4b" in r.avisos[0]


def test_variables_de_entorno(monkeypatch):
    monkeypatch.setenv("TRADUCCION_MODELO", "qwen2.5:3b")
    with ServidorOllamaFalso(en, ["qwen2.5:3b"]) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        assert traducir_sentencia(sentencia()).traducida
        assert srv.peticiones[0][1]["model"] == "qwen2.5:3b"
        monkeypatch.setenv("TRADUCCION_ACTIVA", "0")
        n = len(srv.peticiones)
        r = traducir_sentencia(sentencia())
        assert not r.traducida and r.codigo == "desactivada" and len(srv.peticiones) == n


def test_con_backend_openai_la_traduccion_va_a_ollama(monkeypatch):
    monkeypatch.setattr(config, "LLM_BACKEND", "openai")
    monkeypatch.setattr(config, "LLM_URL", "https://api.groq.com/openai/v1")  # nunca se llama
    with ServidorOllamaFalso(en, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_sentencia(sentencia())
        assert r.traducida and srv.peticiones and all(ruta == "/api/chat" for ruta, _ in srv.peticiones)


# --- Todo lo que escriben los agentes (traducir_estado) ---------------------------------------------------------------

from abogacia import demo  # noqa: E402
from abogacia.traduccion import traducir_estado  # noqa: E402


def _estado():
    return {"informe_pericial": demo.INFORME_PERICIAL, "escrito_fiscal": demo.ESCRITO_FISCAL,
            "escrito_defensa": demo.ESCRITO_DEFENSA, "sentencia": demo.SENTENCIA,
            "consultas_legales": {"FISCAL": ["delito de hurto de cosa mueble ajena"], "DEFENSA": ["apropiación de cosa perdida"]}}


def test_traducir_estado_cubre_perito_escritos_consultas_y_sentencia(monkeypatch):
    estado = _estado()
    with ServidorOllamaFalso(en, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_estado(estado)
    assert r.traducida and r.codigo == "" and r.textos_traducidos == r.textos_total > 10
    assert r.informe.hechos[0].startswith("EN: ") and r.informe.evidencias[0].descripcion.startswith("EN: ")
    assert r.informe.evidencias[0].cita == demo.INFORME_PERICIAL.evidencias[0].cita  # la cita literal NO se traduce
    assert [e.id for e in r.informe.evidencias] == [e.id for e in demo.INFORME_PERICIAL.evidencias]
    assert r.fiscal.pretension.startswith("EN: ") and r.defensa.argumentos[0].texto.startswith("EN: ")
    assert r.fiscal.argumentos[0].evidencias == demo.ESCRITO_FISCAL.argumentos[0].evidencias
    assert r.consultas["FISCAL"][0].startswith("EN: ")
    assert r.sentencia.hechos_probados[0].descripcion.startswith("EN: ") and r.sentencia.fallo == demo.SENTENCIA.fallo
    # nada del estado original se modifica
    assert demo.INFORME_PERICIAL.hechos[0].startswith("El ") and estado["consultas_legales"]["FISCAL"][0].startswith("delito")
    assert demo.ESCRITO_FISCAL.pretension == estado["escrito_fiscal"].pretension


def test_traducir_estado_sin_ollama_devuelve_el_original(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    r = traducir_estado(_estado())
    assert not r.traducida and r.codigo == "ollama" and r.avisos
    assert r.informe is demo.INFORME_PERICIAL and r.sentencia is demo.SENTENCIA


def test_traducir_estado_desactivada(monkeypatch):
    monkeypatch.setenv("TRADUCCION_ACTIVA", "0")
    r = traducir_estado(_estado())
    assert not r.traducida and r.codigo == "desactivada"


def test_traducir_estado_sin_informe_ni_escritos(monkeypatch):
    with ServidorOllamaFalso(en, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_estado({"sentencia": sentencia()})
    assert r.traducida and r.informe is None and r.fiscal is None


def test_traducir_estado_traduce_tambien_el_intento_fallido(monkeypatch):
    from abogacia.historial import historial_por_rol
    from tests.test_historial import _correr

    estado = _correr()
    with ServidorOllamaFalso(en, MODELOS) as srv:
        monkeypatch.setattr(config, "OLLAMA_URL", srv.url)
        r = traducir_estado(estado)
    assert r.traducida
    h = historial_por_rol({"validaciones": r.validaciones})["FISCAL"]
    assert h[0].escrito.pretension.startswith("EN: ")  # intento fallido, traducido
    assert [a.evidencias for a in h[0].escrito.argumentos] == [a.evidencias for a in demo.ESCRITO_FISCAL_CON_ERROR.argumentos]
    assert h[0].errores == historial_por_rol(estado)["FISCAL"][0].errores  # los errores (IDs) no se tocan
    assert not h[1].escrito.pretension.startswith("EN: ")  # el válido se muestra con el escrito final traducido
    assert estado["validaciones"][0].escrito.pretension == demo.ESCRITO_FISCAL_CON_ERROR.pretension  # original intacto


# --- Motor DeepL (13-12) --------------------------------------------------------------------
# La diferencia con un modelo generativo: los IDs y las cifras no se le confían, se le impiden
# tocar con el modo XML (tag_handling=xml + ignore_tags).


def test_proteger_envuelve_ids_cifras_e_importes_y_la_vuelta_es_exacta():
    from abogacia.traduccion import desproteger, proteger

    t = "El acusado tomó el móvil (E1, E4) valorado en 450 € el 14/03/2026, art_234."
    p = proteger(t)
    assert "<noxlate>E1</noxlate>" in p and "<noxlate>art_234</noxlate>" in p and "<noxlate>450 €</noxlate>" in p
    assert desproteger(p) == t


def test_proteger_escapa_los_caracteres_que_romperian_el_xml():
    from abogacia.traduccion import desproteger, proteger

    t = "Daños < 400 € y perjuicios & costas"
    assert "&lt;" in proteger(t) and "&amp;" in proteger(t)
    assert desproteger(proteger(t)) == t


def test_deepl_traduce_el_lote_y_devuelve_el_texto_sin_etiquetas(monkeypatch):
    from abogacia import traduccion

    monkeypatch.setenv("DEEPL_API_KEY", "clave-de-prueba:fx")
    enviado = {}

    def enviar(url, clave, datos):
        enviado.update(url=url, clave=clave, datos=datos)
        return {"translations": [{"text": "The defendant took the phone (<noxlate>E1</noxlate>)."}]}

    salida = traduccion._pedir_lote_deepl(["El acusado tomó el móvil (E1)."], enviar=enviar)
    assert salida == ["The defendant took the phone (E1)."]
    assert enviado["url"].startswith("https://api-free.deepl.com")  # la clave acaba en :fx
    assert enviado["datos"]["tag_handling"] == "xml"
    assert enviado["datos"]["ignore_tags"] == ["noxlate"]


def test_deepl_sin_clave_no_llama_y_devuelve_none(monkeypatch):
    from abogacia import traduccion

    monkeypatch.delenv("DEEPL_API_KEY", raising=False)

    def enviar(*a, **k):  # pragma: no cover - no debe llamarse
        raise AssertionError("no debería llamar a DeepL sin clave")

    assert traduccion._pedir_lote_deepl(["texto"], enviar=enviar) is None


def test_deepl_caido_devuelve_none_y_el_texto_se_queda_en_espanol(monkeypatch):
    from abogacia import traduccion

    monkeypatch.setenv("DEEPL_API_KEY", "clave:fx")

    def enviar(*a, **k):
        raise RuntimeError("456 Quota exceeded")

    assert traduccion._pedir_lote_deepl(["texto"], enviar=enviar) is None


def test_deepl_con_numero_de_traducciones_distinto_se_descarta(monkeypatch):
    from abogacia import traduccion

    monkeypatch.setenv("DEEPL_API_KEY", "clave:fx")
    enviar = lambda *a, **k: {"translations": [{"text": "one"}]}
    assert traduccion._pedir_lote_deepl(["uno", "dos"], enviar=enviar) is None


def test_la_clave_de_pago_usa_el_otro_servidor(monkeypatch):
    from abogacia import traduccion

    monkeypatch.setenv("DEEPL_API_KEY", "clave-de-pago")
    assert traduccion.deepl_url().startswith("https://api.deepl.com")
    monkeypatch.setenv("DEEPL_API_KEY", "clave-gratis:fx")
    assert traduccion.deepl_url().startswith("https://api-free.deepl.com")


def test_el_motor_por_defecto_sigue_siendo_el_local(monkeypatch):
    from abogacia import traduccion

    monkeypatch.delenv("TRADUCCION_MOTOR", raising=False)
    assert traduccion.motor_traduccion() == "ollama"
    assert traduccion.etiqueta_motor("gemma3:4b") == "gemma3:4b"
    monkeypatch.setenv("TRADUCCION_MOTOR", "deepl")
    assert traduccion.etiqueta_motor("gemma3:4b") == "DeepL"


# --- traducir_textos: la capa de presentación (13-12) ---------------------------------------
# Traduce textos sueltos justo antes de pintarlos. El estado del juicio no se toca nunca.


def _motor_falso(monkeypatch, respuesta):
    """Sustituye el único punto de salida del módulo; devuelve la lista de lotes que recibió."""
    from abogacia import traduccion

    lotes = []

    def _pedir(backend, modelo, textos):
        lotes.append(list(textos))
        return respuesta(textos)

    monkeypatch.setattr(traduccion, "_pedir", _pedir)
    return lotes


def test_traducir_textos_devuelve_un_mapa_y_se_usa_como_funcion(monkeypatch):
    from abogacia.traduccion import traducir_textos

    _motor_falso(monkeypatch, lambda ts: [f"EN:{t}" for t in ts])
    t = traducir_textos(["Hechos probados", "Fundamentos"])
    assert t("Hechos probados") == "EN:Hechos probados"
    assert t.traducidos == 2


def test_un_texto_repetido_se_manda_una_sola_vez(monkeypatch):
    from abogacia.traduccion import traducir_textos

    lotes = _motor_falso(monkeypatch, lambda ts: [f"EN:{t}" for t in ts])
    traducir_textos(["hurto", "hurto", "robo", "hurto"])
    assert sorted(lotes[0]) == ["hurto", "robo"]


def test_lo_que_no_se_conoce_se_devuelve_tal_cual(monkeypatch):
    from abogacia.traduccion import traducir_textos

    _motor_falso(monkeypatch, lambda ts: [f"EN:{t}" for t in ts])
    t = traducir_textos(["uno"])
    assert t("algo que nadie tradujo") == "algo que nadie tradujo"
    assert t("") == "" and t(None) is None


def test_una_traduccion_que_pierde_un_id_se_queda_en_espanol(monkeypatch):
    from abogacia.traduccion import traducir_textos

    _motor_falso(monkeypatch, lambda ts: ["The defendant took the phone."])  # se come el E1
    original = "El acusado tomó el móvil (E1)."
    t = traducir_textos([original])
    assert t(original) == original
    assert t.codigo == "ids"


def test_si_el_motor_falla_se_muestra_todo_en_espanol(monkeypatch):
    from abogacia.traduccion import traducir_textos

    _motor_falso(monkeypatch, lambda ts: None)
    t = traducir_textos(["Hechos probados"])
    assert t("Hechos probados") == "Hechos probados"
    assert t.traducidos == 0 and t.avisos


def test_con_la_traduccion_desactivada_no_se_llama_al_motor(monkeypatch):
    from abogacia import traduccion

    monkeypatch.setenv("TRADUCCION_ACTIVA", "0")

    def _no(*a, **k):  # pragma: no cover
        raise AssertionError("no debería llamarse")

    monkeypatch.setattr(traduccion, "_pedir", _no)
    t = traduccion.traducir_textos(["Hechos probados"])
    assert t("Hechos probados") == "Hechos probados" and t.codigo == "desactivada"


def test_el_folio_se_protege_entero_para_que_no_cambie_de_nombre():
    """Traducido sale «Exhibit 1» en un sitio y «Page 1» en otro, y deja de casar con la matriz."""
    from abogacia.traduccion import desproteger, proteger

    t = "Folio 4. La grabación del folio 4 no identifica el rostro."
    p = proteger(t)
    assert "<noxlate>Folio 4</noxlate>" in p and "<noxlate>folio 4</noxlate>" in p
    assert desproteger(p) == t
