from abogacia import demo
from abogacia.grafo import construir_grafo, diagrama_mermaid
from abogacia.grafo.validador import depurar_escrito, validar_escrito


def _ejecutar(**kwargs):
    """Ejecuta el grafo y devuelve (lista de pasos (nodo, actualización), estado final)."""
    grafo = construir_grafo(**kwargs)
    entrada = {"expediente": demo.EXPEDIENTE}
    pasos = [(nodo, upd) for paso in grafo.stream(entrada, stream_mode="updates") for nodo, upd in paso.items()]
    return pasos, grafo.invoke(entrada)


def test_flujo_completo_con_correccion():
    pasos, final = _ejecutar()
    nodos = [n for n, _ in pasos]
    assert nodos[0] == "perito"
    assert set(nodos[1:3]) == {"fiscal", "defensor"}  # en paralelo
    assert nodos[3] == "validador"
    assert nodos[4:] == ["fiscal", "validador", "juez"]  # el Fiscal corrige su escrito
    assert final["sentencia"].fallo == "CULPABLE"
    assert final["reintentos"] == {"FISCAL": 1}
    primera = final["validaciones"][0]
    assert primera.rol == "FISCAL" and [e.referencia for e in primera.errores] == ["E7"]


def test_reintentos_agotados_descartan_argumentos():
    # Con 0 reintentos el escrito no vuelve al Fiscal: se depura y se pasa al Juez.
    pasos, final = _ejecutar(max_reintentos=0)
    assert [n for n, _ in pasos][-2:] == ["validador", "juez"]
    escrito = final["escrito_fiscal"]
    assert len(escrito.argumentos) == len(demo.ESCRITO_FISCAL_CON_ERROR.argumentos) - 1
    assert all("E7" not in a.evidencias for a in escrito.argumentos)
    assert final["validaciones"][0].argumentos_descartados == 1


def test_articulo_inexistente():
    errores = validar_escrito(demo.ESCRITO_DEFENSA, demo.INFORME_PERICIAL, lambda art: art != "art_254")
    assert [(e.tipo, e.referencia) for e in errores] == [("ARTICULO_INEXISTENTE", "art_254")]


def test_si_no_queda_ningun_argumento_se_indica():
    # Ningún artículo existe: los tres argumentos de la Defensa tienen errores.
    errores = validar_escrito(demo.ESCRITO_DEFENSA, demo.INFORME_PERICIAL, lambda art: False)
    errores += validar_escrito(
        demo.ESCRITO_DEFENSA,
        demo.INFORME_PERICIAL.model_copy(update={"evidencias": demo.INFORME_PERICIAL.evidencias[:1]}),
        lambda art: True,
    )  # y además solo existe E1
    depurado, descartados = depurar_escrito(demo.ESCRITO_DEFENSA, errores)
    assert descartados == 3
    assert depurado.argumentos[0].texto.startswith("La parte no presentó")


def test_diagrama():
    mermaid = diagrama_mermaid()
    for nodo in ("perito", "fiscal", "defensor", "validador", "juez"):
        assert nodo in mermaid
