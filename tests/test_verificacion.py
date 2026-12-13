"""Verificación del Perito: citas literales y cifras frente al expediente (sin modelos)."""

import json

import pytest

from abogacia import config
from abogacia.agentes import crear_agentes_llm
from abogacia.agentes.prompts import matriz
from abogacia.demo import EXPEDIENTE, INFORME_PERICIAL
from abogacia.llm import LLM, FakeBackend
from abogacia.verificacion import (
    cifras_sin_base,
    cita_en_expediente,
    dividir_folios,
    folios_de_fuente,
    marcar_informe,
    verificar_informe,
)
from tests.guion import PERITO, Guion


def test_dividir_folios_y_fuente():
    folios = dividir_folios(EXPEDIENTE)
    assert sorted(folios, key=int) == ["1", "2", "3", "4", "5", "6"]
    assert "sudadera gris" in folios["2"] and "sudadera gris" not in folios["5"]
    assert folios_de_fuente("folios 2 y 3") == ["2", "3"] and folios_de_fuente("Folio 04") == ["4"] and folios_de_fuente("sin folio") == []


def test_cita_literal_en_su_folio():
    assert cita_en_expediente("un hombre con sudadera gris se sentó en la mesa contigua", "folio 2", EXPEDIENTE)
    # el expediente parte las líneas y la cita no: da igual; tampoco importan mayúsculas, acentos ni comillas
    assert cita_en_expediente("Un hombre con SUDADERA gris se sento en la mesa contigua", "folio 2", EXPEDIENTE)
    assert cita_en_expediente("«un hombre con sudadera gris» ... «marchó con prisa»", "folio 2", EXPEDIENTE)


def test_cita_que_no_esta_o_esta_en_otro_folio():
    assert not cita_en_expediente("el acusado confesó haber robado el teléfono", "folio 6", EXPEDIENTE)
    assert not cita_en_expediente("en la mochila del acusado, con la tarjeta SIM retirada", "folio 2", EXPEDIENTE)  # es del folio 5
    assert not cita_en_expediente("sudadera", "folio 2", EXPEDIENTE)  # demasiado corta para identificar nada
    assert not cita_en_expediente("un hombre con sudadera gris ... huyó corriendo", "folio 2", EXPEDIENTE)  # una parte inventada


def test_cita_sin_folios_reconocibles_busca_en_todo_el_texto():
    assert cita_en_expediente("la tarjeta SIM retirada", "acta de registro", EXPEDIENTE)
    assert cita_en_expediente("que esa tarde llevaba una sudadera gris", "folio 99", EXPEDIENTE)  # folio inexistente: todo el texto


def test_cifras_y_fechas_con_base():
    assert cifras_sin_base("El 14/03/2026 desaparece el móvil (valor 450 €) a las 18:40.", EXPEDIENTE) == []
    assert cifras_sin_base("El 14 de marzo de 2026 a las 18.40 h", EXPEDIENTE) == []
    assert cifras_sin_base("El 15/03 se halla el teléfono", EXPEDIENTE) == []  # el año se deduce del contexto


def test_cifras_inventadas():
    assert cifras_sin_base("El móvil valía 540 euros", EXPEDIENTE) == ["540"]
    assert cifras_sin_base("El 16/03/2026 se halla el móvil", EXPEDIENTE) == ["16/03/2026"]
    assert cifras_sin_base("El 14 de marzo de 2025 desaparece", EXPEDIENTE) == ["14/03/2025"]
    assert cifras_sin_base("Se oye a las 20:15 h", EXPEDIENTE) == ["2015"]


def test_informe_de_demo_verificado():
    r = verificar_informe(INFORME_PERICIAL, EXPEDIENTE)
    assert r.ok, r.problemas(INFORME_PERICIAL)
    marcado = marcar_informe(INFORME_PERICIAL, r)
    assert all(e.cita_verificada for e in marcado.evidencias) and marcado.avisos == []


def test_informe_con_cita_inventada_y_cifra_falsa():
    evs = [e.model_copy() for e in INFORME_PERICIAL.evidencias]
    evs[0] = evs[0].model_copy(update={"cita": "vio al acusado forzar la cerradura"})
    hechos = [*INFORME_PERICIAL.hechos[:-1], "El 15/03/2026 el móvil aparece con 999 € en la mochila."]
    informe = INFORME_PERICIAL.model_copy(update={"evidencias": evs, "hechos": hechos})
    r = verificar_informe(informe, EXPEDIENTE)
    assert not r.ok and r.cita_ok[0] is False and r.n_problemas == 2
    marcado = marcar_informe(informe, r)
    assert marcado.evidencias[0].cita_verificada is False and marcado.evidencias[1].cita_verificada is True
    assert len(marcado.avisos) == 2 and any("999" in a for a in marcado.avisos)


def test_el_juez_y_las_partes_no_ven_favorece():
    texto = matriz(INFORME_PERICIAL)
    assert "favorece" not in texto.lower() and "ACUSACION" not in texto and "DEFENSA" not in texto
    assert "E1 [TESTIFICAL, folio 2]" in texto and "no verificada" not in texto
    evs = [INFORME_PERICIAL.evidencias[0].model_copy(update={"cita_verificada": False}), *INFORME_PERICIAL.evidencias[1:]]
    assert "E1 [TESTIFICAL, folio 2]" in matriz(INFORME_PERICIAL.model_copy(update={"evidencias": evs}))
    assert "cita no verificada" in matriz(INFORME_PERICIAL.model_copy(update={"evidencias": evs}))


# --- el Perito reintenta cuando la verificación falla -------------------------------------


class PeritoQueCorrige(Guion):
    """Primero inventa una cita y una cifra; con el aviso de verificación en el mensaje, responde bien."""

    def __init__(self, corrige=True):
        super().__init__()
        self.corrige = corrige
        self.perito_llamadas = 0
        self.mensajes_perito: list[str] = []

    def __call__(self, modelo, mensajes, esquema=None):
        if self.rol(mensajes) == "PERITO":
            self.perito_llamadas += 1
            usuario = mensajes[1]["content"]
            self.mensajes_perito.append(usuario)
            if "VERIFICACIÓN CONTRA EL EXPEDIENTE" in usuario and self.corrige:
                return json.dumps(PERITO)
            malo = json.loads(json.dumps(PERITO))
            malo["evidencias"][0]["cita"] = "vio al acusado forzar la cerradura de la mesa"
            malo["hechos"][0] = "El 14/03/2026 desaparece el móvil de la denunciante (valor 999 €) en una cafetería."
            return json.dumps(malo)
        return super().__call__(modelo, mensajes, esquema)


def _perito(guion):
    llm = LLM(FakeBackend(guion), {"perito": "p", "partes": "q", "juez": "j"})
    agentes = crear_agentes_llm(llm, consulta=None, existe_articulo=lambda a: True)
    return llm, agentes.perito({"expediente": EXPEDIENTE, "id_caso": "EXP-2026-882"})["informe_pericial"]


def test_perito_corrige_tras_el_aviso():
    guion = PeritoQueCorrige()
    llm, informe = _perito(guion)
    assert guion.perito_llamadas == 2
    assert "forzar la cerradura" in guion.mensajes_perito[1] and "999" in guion.mensajes_perito[1]  # le dice qué falló
    assert all(e.cita_verificada for e in informe.evidencias) and informe.avisos == []
    assert llm.uso.reintentos_formato.get("perito") == 1  # la llamada extra queda registrada


def test_perito_que_no_corrige_queda_marcado_y_no_tira_el_caso():
    guion = PeritoQueCorrige(corrige=False)
    _, informe = _perito(guion)
    assert guion.perito_llamadas == 1 + config.PERITO_REINTENTOS_VERIFICACION
    assert informe.evidencias[0].cita_verificada is False and len(informe.avisos) == 2


def test_sin_reintentos_de_verificacion_no_hay_llamadas_extra(monkeypatch):
    monkeypatch.setattr(config, "PERITO_REINTENTOS_VERIFICACION", 0)
    guion = PeritoQueCorrige(corrige=False)
    _, informe = _perito(guion)
    assert guion.perito_llamadas == 1 and informe.evidencias[0].cita_verificada is False


def test_perito_correcto_a_la_primera_no_gasta_llamadas_extra():
    guion = Guion()
    llm, informe = _perito(guion)
    assert guion.llamadas.count("PERITO") == 1 and all(e.cita_verificada for e in informe.evidencias)


def test_la_cita_se_limpia_de_comillas_y_escapes():
    from abogacia.agentes.esquemas import EvidenciaLLM, InformeLLM, a_informe

    ev = EvidenciaLLM(tipo="TESTIFICAL", descripcion="Declara el vigilante.", fuente="folio 2", favorece="NEUTRA",
                      cita='«Vio a la tienda "TecnoHogar" y salió.»')
    informe = a_informe(InformeLLM(hechos=["h"], evidencias=[ev]), "X")
    assert informe.evidencias[0].cita == 'Vio a la tienda "TecnoHogar" y salió.'


def test_fechas_con_varios_dias_en_el_expediente():
    exp = ("Folio 1. Denuncia presentada el 12 de junio de 2026. Entre el 8 y el 10 de junio recibió mensajes.\n"
           "Folio 4. Estuvo en Lisboa del 6 al 11 de junio de 2026.")
    assert cifras_sin_base("Estuvo en Lisboa desde el 6 de junio de 2026", exp) == []
    assert cifras_sin_base("Los mensajes llegaron el 9/06/2026", exp) == ["09/06/2026"]  # el 9 no es ninguno de los dos extremos
    assert cifras_sin_base("Los mensajes llegaron el 8 de junio y el 10 de junio", exp) == []
    assert cifras_sin_base("Fue el 7 de junio", exp) == ["07/06"]


# --- Cita literal del artículo (13-12) ------------------------------------------------------
# Mismo arnés que el del Perito, aplicado a las partes: el Validador comprueba que el artículo
# existe; la cita dice además si la parte lo ha leído. Tras el flag VERIFICAR_CITA_ARTICULO.

ART_234 = (
    "El que, con ánimo de lucro, tomare las cosas muebles ajenas sin la voluntad de su dueño "
    "será castigado, como reo de hurto, con la pena de prisión de seis a dieciocho meses si la "
    "cuantía de lo sustraído excediese de 400 euros."
)
ART_254 = "Quien, fuera de los supuestos del artículo anterior, se apropiare de una cosa mueble ajena..."


def _informe():
    from abogacia.schemas import Evidencia, InformePericial

    return InformePericial(
        id_caso="EXP-1",
        hechos=["El acusado tomó el móvil."],
        evidencias=[Evidencia(id="E1", tipo="TESTIFICAL", descripcion="Un testigo lo vio.", fuente="folio 2")],
    )


def _escrito(cita_articulo, articulos=("art_234",)):
    from abogacia.schemas import Argumento, Escrito

    return Escrito(
        rol="FISCAL",
        id_caso="EXP-1",
        pretension="Condena por hurto.",
        argumentos=[
            Argumento(
                texto="El acusado tomó el móvil con ánimo de lucro.",
                evidencias=["E1"],
                articulos=list(articulos),
                cita_articulo=cita_articulo,
            )
        ],
    )


def _textos(art):
    return {"art_234": ART_234, "art_254": ART_254}.get(art)


def test_cita_en_articulo_acepta_el_fragmento_literal_y_los_saltos():
    from abogacia.verificacion import cita_en_articulo

    assert cita_en_articulo("con ánimo de lucro, tomare las cosas muebles ajenas", [ART_234])
    assert cita_en_articulo("con ánimo de lucro ... reo de hurto", [ART_234])
    assert cita_en_articulo("se apropiare de una cosa mueble ajena", [ART_254, ART_234])


def test_cita_en_articulo_rechaza_la_parafrasis_y_lo_demasiado_corto():
    from abogacia.verificacion import cita_en_articulo

    assert not cita_en_articulo("coger algo de otro para quedárselo", [ART_234])
    assert not cita_en_articulo("de hurto", [ART_234])  # por debajo del mínimo
    assert not cita_en_articulo("", [ART_234])


def test_el_validador_devuelve_el_escrito_si_la_cita_no_esta_en_el_articulo():
    from abogacia.grafo.validador import validar_escrito

    errores = validar_escrito(_escrito("coger algo de otro para quedárselo"), _informe(), lambda a: True, _textos)
    assert [e.tipo for e in errores] == ["CITA_ARTICULO_NO_VERIFICADA"]
    assert errores[0].referencia == "art_234"


def test_el_validador_acepta_la_cita_literal():
    from abogacia.grafo.validador import validar_escrito

    errores = validar_escrito(
        _escrito("tomare las cosas muebles ajenas sin la voluntad de su dueño"), _informe(), lambda a: True, _textos
    )
    assert errores == []


def test_sin_texto_articulo_la_cita_no_se_comprueba():
    """Con VERIFICAR_CITA_ARTICULO apagado el grafo no pasa el acceso al texto: comportamiento de antes."""
    from abogacia.grafo.validador import validar_escrito

    assert validar_escrito(_escrito(None), _informe(), lambda a: True) == []


def test_un_articulo_inexistente_no_se_reporta_dos_veces():
    from abogacia.grafo.validador import validar_escrito

    errores = validar_escrito(_escrito(None, articulos=("art_999",)), _informe(), lambda a: False, _textos)
    assert [e.tipo for e in errores] == ["ARTICULO_INEXISTENTE"]


def test_la_regla_de_la_cita_solo_esta_en_el_prompt_con_el_flag(monkeypatch):
    from abogacia import config
    from abogacia.agentes import prompts

    monkeypatch.setattr(config, "VERIFICAR_CITA_ARTICULO", False)
    assert "cita_articulo" not in prompts.sistema_parte("FISCAL")
    monkeypatch.setattr(config, "VERIFICAR_CITA_ARTICULO", True)
    assert "cita_articulo" in prompts.sistema_parte("FISCAL")
    assert "cita_articulo" in prompts.sistema_replica("DEFENSA")
