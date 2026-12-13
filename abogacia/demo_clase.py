"""Caso guionizado para la presentación en clase (PA-412-2026, robo con intimidación).

Todo el contenido de este módulo está escrito a mano: no llama a ningún modelo, no consulta el índice del Código Penal y
da siempre el mismo resultado. Los agentes guionizados pasan por el grafo real (paralelismo, réplica, bucle de corrección)
y por el Validador Fáctico real, que es quien detecta y devuelve los errores puestos a propósito en los primeros escritos:

* Perito: 11 evidencias de los cuatro tipos; una cita no aparece en su folio y la verificación real la marca.
* Fiscal: el primer escrito cita una evidencia y un artículo inexistentes; el segundo los corrige.
* Defensa: el primer escrito trae un argumento sin citas y una evidencia inexistente; corrige lo primero pero insiste en lo
  segundo, así que, agotados los reintentos, el Validador descarta ese argumento.
* Réplica (si se activa): un argumento por parte, que se conserva en las correcciones.
* Juez: condena con hechos no probados, fundamentos verificados y uno sin artículo, y valoración de las cuatro listas.

Las personas, direcciones y datos son inventados (solo iniciales, como en las sentencias anonimizadas). Los artículos del
Código Penal citados existen en ``data/processed/articulos.jsonl`` y su contenido se ha comprobado (lo prueba un test).
"""

from __future__ import annotations

from abogacia.grafo import construir_grafo
from abogacia.grafo.estado import Agentes, EstadoJuicio
from abogacia.schemas import (
    Argumento,
    Escrito,
    Evidencia,
    FundamentoDerecho,
    HechoNoProbado,
    HechoProbado,
    InformePericial,
    SentenciaJudicial,
    ValoracionArgumentos,
)
from abogacia.verificacion import marcar_informe, verificar_informe

ID_CASO = "PA-412-2026"
TITULO = "Robo con intimidación en la vía pública"
ETIQUETA = f"{ID_CASO}: {TITULO}"

EXPEDIENTE = """\
JUZGADO DE LO PENAL N.º 2
Procedimiento abreviado 412/2026, dimanante de las diligencias previas 1873/2026 del Juzgado de Instrucción n.º 5
Acusado: D. I. M. R. Delito: robo con violencia o intimidación en las personas (arts. 237 y 242 del Código Penal)

Folio 1. Atestado policial. El 8 de noviembre de 2026, a las 23:52 h, una patrulla es requerida en la calle Alfareros, a la
altura del número 40, donde D.ª M. S. P. manifiesta que acaba de ser asaltada por un hombre que la amenazó con un objeto
metálico y se llevó su bolso. En el bolso llevaba su teléfono móvil y una cartera con 85 euros en efectivo. El autor huyó en
un patinete eléctrico en dirección a la avenida del Puerto.

Folio 2. Declaración de la víctima, D.ª M. S. P. Declara que, sobre las 23:45 h, cuando volvía andando a casa, un hombre con
capucha oscura se le acercó por la espalda, le mostró un objeto metálico que parecía una navaja y le dijo «dame el bolso o te
pincho». Asustada, le entregó el bolso sin oponer resistencia. Describe al autor como un hombre joven, de complexión delgada y
de unos 1,80 metros, que vestía una chaqueta negra con una franja reflectante en la manga izquierda. Añade que no pudo ver bien
la hoja del objeto porque estaba oscuro y que el hombre no llegó a tocarla.

Folio 3. Informe sobre las imágenes de la cámara de seguridad de la farmacia situada en el número 46 de la calle Alfareros.
A las 23:47 h se observa a un hombre que circula en patinete eléctrico a gran velocidad, con un bolso de mujer colgado del
brazo y una chaqueta oscura con una franja reflectante en la manga. La capucha y la baja iluminación impiden distinguir su
rostro. No se aprecia ningún objeto en sus manos.

Folio 4. Informe de localización del teléfono. La víctima facilita a los agentes el acceso a la aplicación de localización de
su teléfono. A las 00:20 h del 9 de noviembre de 2026 el terminal aparece ubicado en el edificio de la calle Tejares, número
12, a 1,2 kilómetros del lugar de los hechos. A las 00:34 h la señal se pierde. Los agentes comprueban que en el piso 3.º B de
ese edificio reside el acusado, D. I. M. R.

Folio 5. Acta de entrada y registro. Con autorización del Juzgado de Instrucción n.º 5, el 9 de noviembre de 2026, a las
11:30 h, se registra la vivienda del acusado en la calle Tejares, número 12, 3.º B. Se intervienen el teléfono móvil de la
víctima, apagado y sin la tarjeta SIM, dentro de un cajón del dormitorio; una chaqueta negra con una franja reflectante en la
manga izquierda; y un patinete eléctrico de color gris. No se encuentra ninguna navaja ni el bolso, la cartera o el dinero.

Folio 6. Informe pericial lofoscópico. En la funda del teléfono intervenido se revelan dos huellas dactilares útiles. Ambas
corresponden al dedo índice y al pulgar de la mano derecha del acusado. No se hallan huellas de terceras personas.

Folio 7. Diligencia de reconocimiento en rueda. El 10 de noviembre de 2026, ante el Juzgado de Instrucción n.º 5, la víctima
observa una rueda de cinco personas de características físicas similares. Señala al acusado y manifiesta que lo reconoce «con
bastante seguridad, por la complexión y por la voz», aunque precisa que «no le vi la cara entera porque llevaba la capucha
puesta».

Folio 8. Declaración del acusado, D. I. M. R. Niega los hechos. Afirma que esa noche estuvo en su casa con un amigo jugando a
videojuegos y que, sobre las 00:05 h, bajó a un parque cercano, donde un hombre al que no conocía le vendió el teléfono por 50
euros. Reconoce que la chaqueta y el patinete son suyos, pero dice que son muy comunes en el barrio. No sabe explicar por qué
el teléfono estaba apagado y sin la tarjeta SIM.

Folio 9. Declaración del testigo D. R. F. G., amigo del acusado. Confirma que estuvo en casa del acusado jugando a videojuegos
esa noche, pero que se marchó «sobre las once y media», por lo que no sabe qué hizo el acusado después.

Folio 10. Informe médico. La víctima es atendida en el centro de salud a las 00:40 h por una crisis de ansiedad. No presenta
lesiones físicas.

Folio 11. Documentación. Factura de compra del teléfono intervenido, de marzo de 2026, por importe de 620 euros. Certificación
del Registro Central de Penados: no constan antecedentes penales del acusado.
"""

# Artículos del Código Penal que maneja el caso (existen y están vigentes en el índice). Los que los escritos citan por error
# (art_242_bis) no están aquí, así que el Validador los rechaza igual que con el índice real.
ARTICULOS = {"art_56", "art_66", "art_109", "art_116", "art_237", "art_242"}

# ---------------------------------------------------------------------------------------
# Perito
# ---------------------------------------------------------------------------------------

_INFORME = InformePericial(
    id_caso=ID_CASO,
    hechos=[
        "El 8 de noviembre de 2026, sobre las 23:45 h, un hombre con capucha amenazó a la víctima en la calle Alfareros con un "
        "objeto metálico y se llevó su bolso, con su teléfono móvil y 85 euros.",
        "El autor huyó en un patinete eléctrico; a las 00:20 h el teléfono aparece en el edificio donde vive el acusado.",
        "El 9 de noviembre se hallan en casa del acusado el teléfono, apagado y sin SIM, una chaqueta como la descrita y un "
        "patinete eléctrico; no aparece ninguna navaja.",
        "El acusado niega los hechos y afirma que compró el teléfono a un desconocido.",
    ],
    evidencias=[
        Evidencia(id="E1", tipo="TESTIFICAL", fuente="folio 2",
                  descripcion="La víctima relata que un hombre con capucha le mostró un objeto metálico que parecía una navaja, "
                              "la amenazó y se llevó su bolso sin llegar a tocarla.",
                  cita="le mostró un objeto metálico que parecía una navaja y le dijo «dame el bolso o te pincho»"),
        Evidencia(id="E2", tipo="TESTIFICAL", fuente="folio 2",
                  descripcion="Describe al autor como un hombre joven y delgado, de unos 1,80 metros, con chaqueta negra y franja "
                              "reflectante en la manga izquierda; no vio bien la hoja del objeto.",
                  cita="una chaqueta negra con una franja reflectante en la manga izquierda"),
        Evidencia(id="E3", tipo="DOCUMENTAL", fuente="folio 3",
                  descripcion="La cámara de la farmacia graba a las 23:47 h a un hombre en patinete con un bolso de mujer y una "
                              "chaqueta con franja reflectante; no se distingue su rostro ni ningún objeto en sus manos.",
                  cita="La capucha y la baja iluminación impiden distinguir su rostro"),
        Evidencia(id="E4", tipo="DOCUMENTAL", fuente="folio 4",
                  descripcion="A las 00:20 h del 9 de noviembre la aplicación sitúa el teléfono en el edificio donde reside el "
                              "acusado, a 1,2 kilómetros del lugar de los hechos.",
                  cita="el terminal aparece ubicado en el edificio de la calle Tejares, número 12"),
        Evidencia(id="E5", tipo="MATERIAL", fuente="folio 5",
                  descripcion="En el registro se intervienen el teléfono de la víctima, apagado y sin SIM, una chaqueta negra con "
                              "franja reflectante y un patinete eléctrico; no aparecen la navaja, el bolso ni el dinero.",
                  cita="No se encuentra ninguna navaja ni el bolso, la cartera o el dinero"),
        Evidencia(id="E6", tipo="PERICIAL", fuente="folio 6",
                  descripcion="Las dos huellas útiles de la funda del teléfono son del acusado; no hay huellas de terceros.",
                  cita="Ambas corresponden al dedo índice y al pulgar de la mano derecha del acusado"),
        # La cita no es literal (el folio dice «con bastante seguridad»): la verificación contra el expediente la marca.
        Evidencia(id="E7", tipo="TESTIFICAL", fuente="folio 7",
                  descripcion="En la rueda, la víctima señala al acusado por la complexión y la voz, aunque no le vio la cara "
                              "entera.",
                  cita="lo reconoce sin ninguna duda por la complexión y por la voz"),
        Evidencia(id="E8", tipo="TESTIFICAL", fuente="folio 8",
                  descripcion="El acusado niega los hechos y dice que compró el teléfono por 50 euros a un desconocido hacia las "
                              "00:05 h; no explica por qué estaba apagado y sin SIM.",
                  cita="un hombre al que no conocía le vendió el teléfono por 50 euros"),
        Evidencia(id="E9", tipo="TESTIFICAL", fuente="folio 9",
                  descripcion="El amigo del acusado confirma que estuvo con él esa noche, pero se marchó sobre las once y media.",
                  cita="se marchó «sobre las once y media», por lo que no sabe qué hizo el acusado después"),
        Evidencia(id="E10", tipo="PERICIAL", fuente="folio 10",
                  descripcion="La víctima sufre una crisis de ansiedad; no presenta lesiones físicas.",
                  cita="No presenta lesiones físicas"),
        Evidencia(id="E11", tipo="DOCUMENTAL", fuente="folio 11",
                  descripcion="Factura del teléfono por 620 euros; el acusado no tiene antecedentes penales.",
                  cita="no constan antecedentes penales del acusado"),
    ],
)

# Las marcas de verificación las pone el código real, como con un Perito de verdad.
INFORME_PERICIAL = marcar_informe(_INFORME, verificar_informe(_INFORME, EXPEDIENTE))

# ---------------------------------------------------------------------------------------
# Fiscal
# ---------------------------------------------------------------------------------------

CONSULTAS_FISCAL = [
    "robo con violencia o intimidación en las personas",
    "uso de armas u otros medios peligrosos en el robo",
    "responsabilidad civil derivada del delito",
]

_PRETENSION_FISCAL = (
    "Condena por un delito de robo con violencia o intimidación en las personas (arts. 237 y 242.1 CP), con el subtipo "
    "agravado de uso de armas u otros medios peligrosos (art. 242.3 CP)."
)
_PENA_FISCAL = (
    "4 años de prisión, inhabilitación especial para el derecho de sufragio pasivo durante el tiempo de la condena e "
    "indemnización a la víctima de 85 euros"
)

_F_INTIMIDACION = Argumento(
    texto="El acusado se apoderó del bolso de la víctima con ánimo de lucro y doblegó su voluntad con la amenaza «dame el bolso "
          "o te pincho»: es un robo con intimidación en las personas.",
    evidencias=["E1"], articulos=["art_237", "art_242"])
_F_INDICIOS = Argumento(
    texto="La autoría resulta de indicios que apuntan en la misma dirección: la chaqueta con franja reflectante que describe la "
          "víctima y que graba la cámara aparece en su casa junto al patinete, y el teléfono se localiza en su edificio 35 "
          "minutos después de los hechos.",
    evidencias=["E2", "E3", "E4", "E5"])
_F_TELEFONO = Argumento(
    texto="El teléfono estaba en su dormitorio, apagado y sin la tarjeta SIM, y con sus huellas en la funda: es la conducta de "
          "quien quiere evitar que lo localicen, no la de un comprador de buena fe.",
    evidencias=["E5", "E6"])
_F_VECINO = Argumento(  # error: no hay ningún vecino en el expediente
    texto="Un vecino vio al acusado entrar en el portal con un bolso de mujer poco después de los hechos.",
    evidencias=["E12"])
_F_RUEDA = Argumento(
    texto="La víctima lo reconoció en rueda por la complexión y por la voz, lo que refuerza los demás indicios.",
    evidencias=["E7"])
_F_ARMA_MAL = Argumento(  # error: el art. 242 bis no existe (el subtipo está en el art. 242.3)
    texto="El autor exhibió un objeto metálico con apariencia de navaja, un medio peligroso que obliga a imponer la pena en su "
          "mitad superior.",
    evidencias=["E1"], articulos=["art_242_bis"])
_F_ARMA = _F_ARMA_MAL.model_copy(update={"articulos": ["art_242"]})
_F_CIVIL = Argumento(
    texto="El acusado debe indemnizar a la víctima con los 85 euros que no se han recuperado.",
    evidencias=["E1", "E5"], articulos=["art_109", "art_116"])

FISCAL_INTENTOS = [
    [_F_INTIMIDACION, _F_INDICIOS, _F_TELEFONO, _F_VECINO, _F_ARMA_MAL, _F_CIVIL],
    [_F_INTIMIDACION, _F_INDICIOS, _F_TELEFONO, _F_RUEDA, _F_ARMA, _F_CIVIL],
]

REPLICA_FISCAL = Argumento(
    texto="La compra a un desconocido no se sostiene: nadie compra a medianoche un teléfono por 50 euros sin preguntarse de "
          "dónde sale, y el propio acusado no explica por qué lo apagó y le quitó la tarjeta SIM.",
    evidencias=["E5", "E8"], es_replica=True)

# ---------------------------------------------------------------------------------------
# Defensa
# ---------------------------------------------------------------------------------------

CONSULTAS_DEFENSA = [
    "menor entidad de la violencia o intimidación en el robo",
    "presunción de inocencia y prueba de indicios",
    "circunstancias atenuantes de la responsabilidad criminal",
]

_PRETENSION_DEFENSA = (
    "Libre absolución por falta de prueba de cargo suficiente sobre la autoría; subsidiariamente, que se aprecie la menor "
    "entidad de la intimidación (art. 242.4 CP)."
)
_PENA_DEFENSA = "Subsidiariamente, 1 año de prisión"

_D_ROSTRO = Argumento(
    texto="Nadie ha visto la cara del autor: la víctima reconoce que no le vio la cara entera y la cámara no permite distinguir "
          "su rostro.",
    evidencias=["E3", "E7"])
_D_COMUNES = Argumento(
    texto="Una chaqueta negra y un patinete eléctrico son objetos comunes que no permiten individualizar a nadie.",
    evidencias=["E2", "E5"])
_D_COMPRA = Argumento(
    texto="El acusado explica cómo llegó a tener el teléfono: lo compró a un desconocido después de la hora de los hechos, lo "
          "que es compatible con la localización y con sus huellas en la funda.",
    evidencias=["E4", "E6", "E8"])
_D_AMIGO_SIN_CITAS = Argumento(  # error: no cita nada
    texto="Su amigo confirma que esa noche estaba en casa con él.")
_D_AMIGO = _D_AMIGO_SIN_CITAS.model_copy(update={"evidencias": ["E9"]})
_D_NAVAJA = Argumento(
    texto="No se ha encontrado ninguna navaja y la víctima no vio bien la hoja: no puede aplicarse el subtipo agravado de uso "
          "de armas.",
    evidencias=["E1", "E2", "E5"], articulos=["art_242"])
_D_MENOR = Argumento(
    texto="La intimidación fue de escasa entidad: no hubo contacto físico ni lesiones, por lo que procede la pena inferior en "
          "grado.",
    evidencias=["E1", "E10"], articulos=["art_242"])
_D_OTRO = Argumento(  # error que la Defensa no corrige: no hay ningún testigo del parque
    texto="Un testigo vio a otro hombre con una chaqueta parecida en el parque esa misma noche.",
    evidencias=["E13"])
_D_OTRO_2 = _D_OTRO.model_copy(update={
    "texto": "Esa misma noche, un testigo vio en el parque a otro hombre con una chaqueta similar, lo que abre una "
             "alternativa razonable sobre la autoría."})

DEFENSA_INTENTOS = [
    [_D_ROSTRO, _D_COMUNES, _D_COMPRA, _D_AMIGO_SIN_CITAS, _D_NAVAJA, _D_MENOR, _D_OTRO],
    [_D_ROSTRO, _D_COMUNES, _D_COMPRA, _D_AMIGO, _D_NAVAJA, _D_MENOR, _D_OTRO],
    [_D_ROSTRO, _D_COMUNES, _D_COMPRA, _D_AMIGO, _D_NAVAJA, _D_MENOR, _D_OTRO_2],
]

REPLICA_DEFENSA = Argumento(
    texto="Las huellas de la funda prueban, como mucho, que el acusado tuvo el teléfono, no que lo robara: encajan con su "
          "versión de la compra.",
    evidencias=["E6", "E8"], es_replica=True)

# ---------------------------------------------------------------------------------------
# Juez
# ---------------------------------------------------------------------------------------

SENTENCIA = SentenciaJudicial(
    id_caso=ID_CASO,
    hechos_probados=[
        HechoProbado(
            descripcion="Sobre las 23:45 h del 8 de noviembre de 2026, en la calle Alfareros, el acusado abordó por la espalda "
                        "a D.ª M. S. P., le exhibió un objeto metálico y le dijo «dame el bolso o te pincho», con lo que logró "
                        "que le entregara el bolso, en el que llevaba su teléfono móvil, valorado en 620 euros, y una cartera "
                        "con 85 euros.",
            evidencias=["E1", "E2", "E11"]),
        HechoProbado(
            descripcion="El acusado huyó en un patinete eléctrico, vestido con una chaqueta negra con una franja reflectante "
                        "en la manga izquierda.",
            evidencias=["E2", "E3", "E5"]),
        HechoProbado(
            descripcion="A las 00:20 h el teléfono estaba en el edificio donde vive el acusado, y al día siguiente se halló en "
                        "su dormitorio, apagado y sin la tarjeta SIM, con sus huellas en la funda.",
            evidencias=["E4", "E5", "E6"]),
        HechoProbado(
            descripcion="La víctima no sufrió lesiones físicas, aunque sí una crisis de ansiedad. El teléfono se ha "
                        "recuperado; los 85 euros, no.",
            evidencias=["E5", "E10"]),
    ],
    hechos_no_probados=[
        HechoNoProbado(
            descripcion="Que el objeto exhibido fuera una navaja u otro instrumento peligroso.",
            motivo="La víctima no vio bien la hoja porque estaba oscuro, la cámara no recoge ningún objeto en sus manos y en el "
                   "registro no se encontró ninguna navaja."),
        HechoNoProbado(
            descripcion="Que el acusado comprara el teléfono a un desconocido en un parque.",
            motivo="No aporta ningún dato que lo corrobore, no explica por qué lo apagó y le retiró la SIM, y su amigo se marchó "
                   "a las once y media, antes de los hechos, por lo que no le proporciona coartada."),
    ],
    fundamentos_de_derecho=[
        FundamentoDerecho(
            texto="Los hechos probados constituyen un delito de robo con violencia o intimidación en las personas: el acusado "
                  "se apoderó, con ánimo de lucro, de bienes muebles ajenos doblegando la voluntad de la víctima con una "
                  "amenaza seria e inmediata.",
            articulos=["art_237", "art_242"], verificado_rag=True),
        FundamentoDerecho(
            texto="La autoría se acredita por prueba indiciaria plural, convergente y no desvirtuada: la coincidencia de la "
                  "vestimenta y del medio de huida, la localización del teléfono en su edificio 35 minutos después, su hallazgo "
                  "apagado y sin SIM en su dormitorio y sus huellas en la funda. El reconocimiento en rueda, prestado con "
                  "reservas, solo corrobora esos indicios.",
            articulos=[], verificado_rag=False),
        FundamentoDerecho(
            texto="No procede el subtipo agravado de uso de armas u otros medios peligrosos: es un hecho que debe probarse con "
                  "la misma certeza que el resto y no ha quedado acreditado.",
            articulos=["art_242"], verificado_rag=True),
        FundamentoDerecho(
            texto="Tampoco procede la pena inferior en grado por menor entidad de la intimidación: amenazar con herir a la "
                  "víctima, de noche y abordándola por la espalda, no es una intimidación leve aunque no hubiera contacto "
                  "físico.",
            articulos=["art_242"], verificado_rag=True),
        FundamentoDerecho(
            texto="No concurren circunstancias modificativas de la responsabilidad criminal, por lo que la pena se fija dentro "
                  "de todo el marco legal atendiendo a la gravedad del hecho y a las circunstancias personales; se impone una "
                  "pena próxima al mínimo por la ausencia de antecedentes y la recuperación del teléfono, con la accesoria de "
                  "inhabilitación especial para el derecho de sufragio pasivo.",
            articulos=["art_66", "art_56"], verificado_rag=True),
        FundamentoDerecho(
            texto="Todo responsable criminalmente de un delito lo es también civilmente: el acusado debe restituir a la víctima "
                  "los 85 euros no recuperados.",
            articulos=["art_109", "art_116"], verificado_rag=True),
    ],
    valoracion_argumentos=ValoracionArgumentos(
        fiscal_aceptados=[
            "La sustracción del bolso mediante amenazas constituye un robo con intimidación",
            "La autoría resulta de indicios convergentes: vestimenta, patinete, localización, hallazgo del teléfono sin SIM y "
            "huellas",
            "La versión de la compra a un desconocido no es creíble",
            "Procede indemnizar a la víctima con 85 euros",
        ],
        fiscal_rechazados=[
            "El subtipo agravado de uso de armas: no se ha probado que el objeto fuera una navaja",
            "La pena de 4 años, que dependía de ese subtipo",
        ],
        defensa_aceptados=[
            "No ha quedado acreditado el uso de una navaja",
            "El reconocimiento en rueda, por sí solo, no bastaría para identificar al autor",
        ],
        defensa_rechazados=[
            "La compra del teléfono a un desconocido, que no tiene ningún respaldo",
            "La coartada: el amigo se marchó antes de los hechos",
            "In dubio pro reo: los indicios no dejan una duda razonable sobre la autoría",
            "La menor entidad de la intimidación",
        ],
    ),
    fallo="CULPABLE",
    pena_impuesta="2 años y 6 meses de prisión, con la accesoria de inhabilitación especial para el derecho de sufragio pasivo "
                  "durante el tiempo de la condena, e indemnización a la víctima de 85 euros",
    aplicacion_in_dubio_pro_reo=False,
    nivel_de_confianza="ALTO",
)

# ---------------------------------------------------------------------------------------
# Nodos guionizados
# ---------------------------------------------------------------------------------------


def _intento(estado: EstadoJuicio, rol: str) -> int:
    """Número de intento (1, 2, 3...) según las veces que el Validador ha devuelto el escrito a la parte."""
    return (estado.get("reintentos") or {}).get(rol, 0) + 1


def _escrito(rol: str, argumentos: list[Argumento], replica: Argumento | None) -> Escrito:
    pretension, pena = (_PRETENSION_FISCAL, _PENA_FISCAL) if rol == "FISCAL" else (_PRETENSION_DEFENSA, _PENA_DEFENSA)
    return Escrito(rol=rol, id_caso=ID_CASO, pretension=pretension, pena_solicitada=pena,
                   argumentos=[*argumentos, *([replica] if replica else [])])


def perito(estado: EstadoJuicio) -> dict:
    return {"informe_pericial": INFORME_PERICIAL}


def _parte(rol: str, intentos: list, replica: Argumento, consultas: list[str]):
    clave = "escrito_fiscal" if rol == "FISCAL" else "escrito_defensa"

    def nodo(estado: EstadoJuicio) -> dict:
        n = _intento(estado, rol)
        argumentos = intentos[min(n, len(intentos)) - 1]
        # Tras la réplica, la corrección conserva los argumentos de réplica (como los agentes con LLM).
        escrito = _escrito(rol, argumentos, replica if estado.get("replica_realizada") else None)
        return {clave: escrito, "pendiente_validacion": {rol: True}, "errores_pendientes": {rol: []},
                "consultas_legales": {rol: consultas}}

    return nodo


fiscal = _parte("FISCAL", FISCAL_INTENTOS, REPLICA_FISCAL, CONSULTAS_FISCAL)
defensor = _parte("DEFENSA", DEFENSA_INTENTOS, REPLICA_DEFENSA, CONSULTAS_DEFENSA)


def replica(estado: EstadoJuicio) -> dict:
    if estado.get("replica_realizada"):  # el bucle de corrección vuelve a activar el nodo: no se repite
        return {"replica_realizada": True}
    salida: dict = {"replica_realizada": True}
    for clave, arg in (("escrito_fiscal", REPLICA_FISCAL), ("escrito_defensa", REPLICA_DEFENSA)):
        escrito = estado[clave]
        salida[clave] = escrito.model_copy(update={"argumentos": [*escrito.argumentos, arg]})
    return salida


def juez(estado: EstadoJuicio) -> dict:
    return {"sentencia": SENTENCIA}


AGENTES = Agentes(perito=perito, fiscal=fiscal, defensor=defensor, juez=juez, replica=replica)


def construir(max_reintentos: int = 2, replica: bool = False, usar_validador: bool = True):
    """Grafo real con los agentes guionizados y la lista de artículos del caso."""
    return construir_grafo(existe_articulo=ARTICULOS.__contains__, max_reintentos=max_reintentos, agentes=AGENTES,
                           replica=replica, usar_validador=usar_validador)


def estado_inicial() -> dict:
    return {"expediente": EXPEDIENTE, "id_caso": ID_CASO}
