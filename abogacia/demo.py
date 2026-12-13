"""Caso sintético de demostración (EXP-2026-882).

Lo usan los nodos *stub* del grafo y el prototipo visual mientras los agentes
reales (tareas 4.2 y 5.2) no estén implementados. Todos los datos son ficticios.
"""

from __future__ import annotations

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

ID_CASO = "EXP-2026-882"

EXPEDIENTE = """\
JUZGADO DE LO PENAL N.º 3 (ficticio) - Procedimiento abreviado EXP-2026-882
CASO SINTÉTICO CON FINES ACADÉMICOS

Folio 1. Atestado policial. El 14 de marzo de 2026, a las 18:40 h, Dña. L. R.
denuncia la desaparición de su teléfono móvil (valor de compra: 450 euros) que
había dejado sobre la mesa de la cafetería "El Puerto" mientras pagaba en la barra.

Folio 2. Declaración de la denunciante. Afirma que un hombre con sudadera gris se
sentó en la mesa contigua y se marchó con prisa justo antes de que ella volviera.

Folio 3. Declaración del camarero, D. J. M. Reconoce al acusado, D. P. G., como
cliente habitual y afirma que esa tarde llevaba una sudadera gris.

Folio 4. Informe de la cámara de seguridad del local. Se observa a un hombre con
sudadera gris guardando un objeto oscuro en una mochila. La calidad de la imagen
no permite identificar el rostro.

Folio 5. Acta de registro. El 15 de marzo se halla el teléfono de la denunciante
en la mochila del acusado, con la tarjeta SIM retirada.

Folio 6. Declaración del acusado. Reconoce haber estado en la cafetería, pero
afirma que encontró el móvil en el suelo de la calle y que pensaba entregarlo.
"""

INFORME_PERICIAL = InformePericial(
    id_caso=ID_CASO,
    hechos=[
        "El 14/03/2026 desaparece el móvil de la denunciante (valor 450 €) en una cafetería.",
        "El acusado estuvo en la cafetería esa tarde.",
        "El 15/03/2026 el móvil aparece en la mochila del acusado sin la tarjeta SIM.",
    ],
    evidencias=[
        Evidencia(id="E1", tipo="TESTIFICAL", descripcion="La denunciante vio a un hombre con sudadera gris marcharse con prisa de la mesa contigua.", fuente="folio 2", favorece="ACUSACION", cita="un hombre con sudadera gris se sentó en la mesa contigua", cita_verificada=True),
        Evidencia(id="E2", tipo="TESTIFICAL", descripcion="El camarero identifica al acusado y confirma que llevaba sudadera gris.", fuente="folio 3", favorece="ACUSACION", cita="esa tarde llevaba una sudadera gris", cita_verificada=True),
        Evidencia(id="E3", tipo="DOCUMENTAL", descripcion="La grabación muestra a un hombre con sudadera gris guardando un objeto; no se distingue el rostro.", fuente="folio 4", favorece="NEUTRA", cita="no permite identificar el rostro", cita_verificada=True),
        Evidencia(id="E4", tipo="MATERIAL", descripcion="El móvil se halla en la mochila del acusado con la SIM retirada.", fuente="folio 5", favorece="ACUSACION", cita="en la mochila del acusado, con la tarjeta SIM retirada", cita_verificada=True),
        Evidencia(id="E5", tipo="TESTIFICAL", descripcion="El acusado afirma que encontró el móvil en la calle y pensaba devolverlo.", fuente="folio 6", favorece="DEFENSA", cita="encontró el móvil en el suelo de la calle", cita_verificada=True),
    ],
)

# Primer escrito del Fiscal: cita a propósito una evidencia inexistente (E7)
# para demostrar el bucle de corrección del Validador Fáctico.
ESCRITO_FISCAL_CON_ERROR = Escrito(
    rol="FISCAL",
    id_caso=ID_CASO,
    pretension="Condena por un delito de hurto (art. 234.1 CP).",
    pena_solicitada="12 meses de prisión",
    argumentos=[
        Argumento(texto="El acusado tomó el móvil de la mesa con ánimo de lucro.", evidencias=["E1", "E2", "E4"], articulos=["art_234"]),
        Argumento(texto="Un segundo testigo vio al acusado salir corriendo.", evidencias=["E7"], articulos=["art_234"]),
        Argumento(texto="Retirar la SIM demuestra la intención de quedarse el terminal.", evidencias=["E4"], articulos=["art_234"]),
    ],
)

ESCRITO_FISCAL = Escrito(
    rol="FISCAL",
    id_caso=ID_CASO,
    pretension="Condena por un delito de hurto (art. 234.1 CP).",
    pena_solicitada="12 meses de prisión",
    argumentos=[
        Argumento(texto="El acusado tomó el móvil de la mesa con ánimo de lucro: estaba allí, vestía como el autor y el móvil apareció en su mochila.", evidencias=["E1", "E2", "E4"], articulos=["art_234"]),
        Argumento(texto="Retirar la SIM demuestra la intención de quedarse el terminal, incompatible con la versión de que pensaba devolverlo.", evidencias=["E4", "E5"], articulos=["art_234"]),
        Argumento(texto="El valor del móvil (450 €) supera los 400 €, por lo que no es delito leve.", evidencias=["E1"], articulos=["art_234"]),
    ],
)

ESCRITO_DEFENSA = Escrito(
    rol="DEFENSA",
    id_caso=ID_CASO,
    pretension="Absolución; subsidiariamente, pena mínima.",
    argumentos=[
        Argumento(texto="La grabación no permite identificar el rostro: la sudadera gris es una prenda común.", evidencias=["E3"], articulos=[]),
        Argumento(texto="El acusado ofrece una explicación alternativa razonable de cómo llegó el móvil a su mochila.", evidencias=["E5"], articulos=["art_254"]),
        Argumento(texto="Ante la duda sobre la autoría debe aplicarse el principio in dubio pro reo.", evidencias=["E3", "E5"], articulos=[]),
    ],
)

SENTENCIA = SentenciaJudicial(
    id_caso=ID_CASO,
    hechos_probados=[
        HechoProbado(descripcion="El 14/03/2026 el acusado estaba en la cafetería, vestido con una sudadera gris, junto a la mesa de la denunciante.", evidencias=["E1", "E2"]),
        HechoProbado(descripcion="Al día siguiente el móvil de la denunciante, valorado en 450 €, estaba en la mochila del acusado con la SIM retirada.", evidencias=["E4"]),
    ],
    hechos_no_probados=[
        HechoNoProbado(descripcion="Que el acusado encontrara el móvil en la calle.", motivo="Es incompatible con haber retirado la SIM y no consta ningún intento de devolución."),
    ],
    fundamentos_de_derecho=[
        FundamentoDerecho(texto="Los hechos constituyen un delito de hurto: el acusado tomó, con ánimo de lucro y sin la voluntad de su dueña, una cosa mueble ajena cuyo valor excede de 400 euros.", articulos=["art_234"], verificado_rag=True),
        FundamentoDerecho(texto="La prueba indiciaria (presencia, vestimenta, hallazgo del objeto y retirada de la SIM) es plural y convergente, por lo que desvirtúa la presunción de inocencia aunque la grabación no identifique el rostro.", articulos=[], verificado_rag=False),
    ],
    valoracion_argumentos=ValoracionArgumentos(
        fiscal_aceptados=["Autoría acreditada por indicios convergentes.", "Ánimo de lucro por la retirada de la SIM."],
        fiscal_rechazados=["Pena de 12 meses: no concurren circunstancias que justifiquen superar el mínimo."],
        defensa_aceptados=["La grabación, por sí sola, no identifica al autor."],
        defensa_rechazados=["Hallazgo casual del móvil: no es verosímil.", "In dubio pro reo: no existe duda razonable sobre la autoría."],
    ),
    fallo="CULPABLE",
    pena_impuesta="6 meses de prisión",
    aplicacion_in_dubio_pro_reo=False,
    nivel_de_confianza="MEDIO",
)

# Artículos que el stub da por existentes mientras no haya índice ChromaDB.
ARTICULOS_CONOCIDOS = {"art_21", "art_22", "art_66", "art_234", "art_235", "art_254"}
