# Arquitectura: grafo LangGraph, agentes y esquemas de datos

## Flujo del grafo

![Flujo de AbogacIA](grafo.png)

Fuente editable: [`grafo.mmd`](grafo.mmd). El diagrama que LangGraph genera **a partir del código**
(`python -m scripts.exportar_diagrama`) está en [`grafo_langgraph.mmd`](grafo_langgraph.mmd) y
[`grafo_langgraph.png`](grafo_langgraph.png). Si cambia el grafo, ese segundo diagrama se regenera
y sigue alineado con el código.

```mermaid
flowchart TD
    START([Expediente]) --> perito
    perito --> fiscal
    perito --> defensor
    fiscal --> validador
    defensor --> validador
    validador -. "errores (≤ 2 reintentos)" .-> fiscal
    validador -. "errores (≤ 2 reintentos)" .-> defensor
    validador -. "verificado" .-> juez
    juez --> END([Sentencia])
```

| Nodo | Implementación | Modelo (perfil `estandar`) |
|---|---|---|
| `perito` | LLM con salida estructurada (`InformeLLM`); el código asigna los IDs `E1..En` y el `id_caso` | `llama3.2:3b` |
| `fiscal`, `defensor` | LLM en dos pasos: formula consultas al Código Penal → búsqueda vectorial → redacta el `Escrito` | `qwen2.5:7b` (ambos) |
| `replica` (opcional) | Una réplica breve de cada parte, en paralelo, entre los escritos y el Validador | `qwen2.5:7b` |
| `validador` | **Determinista, sin IA** (`abogacia/grafo/validador.py`) | — |
| `juez` | LLM de otra familia; recibe solo la matriz y los escritos ya verificados (no el expediente en bruto) | `llama3.1:8b` |

Código: `abogacia/grafo/` (grafo, estado, validador), `abogacia/agentes/` (prompts, esquemas para el LLM, agentes),
`abogacia/llm.py` (cliente de modelos locales). Con `construir_grafo()` sin argumentos se usan los *agentes de
demostración* (`grafo/nodos.py`, caso sintético fijo): sirven para probar el grafo y la interfaz sin ningún modelo.

### Decisiones de diseño

* **Paralelismo.** `perito` tiene dos aristas (a `fiscal` y a `defensor`), así que ambos se ejecutan
  en el mismo paso. Como los dos apuntan a `validador`, este se ejecuta **una sola vez** cuando han
  terminado los dos.
* **Bucle de corrección por parte.** La arista condicional `ruta_tras_validar` devuelve solo los
  nodos con errores (`["fiscal"]`, `["defensor"]` o ambos). Si el escrito del Defensor es correcto,
  no se vuelve a generar: ahorra llamadas a la API.
* **Reintentos.** Cada parte tiene su contador (`reintentos["FISCAL"]`). Con `MAX_REINTENTOS = 2`,
  tras el segundo fallo el Validador **descarta los argumentos no verificables** (`depurar_escrito`)
  y el flujo continúa hacia el Juez.
* **El Juez solo ve material verificado**: recibe los escritos tal como quedan después del Validador.
* **Réplica opcional.** Con `construir_grafo(replica=True)` se inserta el nodo `replica` entre las partes y el Validador
  (diagrama en `grafo_langgraph_replica.mmd`). Sus argumentos llevan `es_replica = True` y los valida el mismo Validador.
  Tras una corrección el nodo se reactiva pero no repite (`replica_realizada`).
* **Ablación.** `usar_validador=False` deja el Validador solo como registro (no corrige ni descarta) y `usar_rag=False`
  en los agentes quita la consulta legal; sirven para medir el impacto de cada pieza.
* **Fiscal y Defensor en dos pasos, sin *tool calling* nativo.** En modelos locales de 3-8 B el *tool calling* es poco fiable.
  El agente formula 2-4 consultas en lenguaje jurídico (salida estructurada), el código recupera los artículos
  (`ConsultaLegal.buscar_varias`) y se redacta el escrito con los artículos y la lista de evidencias válidas a la vista.
  Las consultas se guardan en el estado y se reutilizan al corregir.
* **Citas normalizadas antes de validar.** Los modelos escriben «art. 234.1 CP» o «E 3»; `agentes/citas.py` las convierte a
  `art_234` y `E3` antes de construir el esquema estricto, para que el Validador vea la cita y compruebe si existe en
  lugar de que Pydantic tire el escrito entero.
* **Lo que calcula el código, no el modelo:** los IDs de evidencia, `id_caso`, el `aviso` y `verificado_rag` de cada
  fundamento (comprueba cada artículo contra el índice). Si el Juez cita una evidencia o un artículo inexistente, o dicta una
  sentencia incoherente (condena sin pena, *in dubio* con condena), se le devuelve el error y reintenta (máx. 2).
* **El expediente es un dato no confiable** (`abogacia/ingesta.py`): se sanea, se entrega entre `<<<EXPEDIENTE … FIN_EXPEDIENTE>>>`,
  los prompts dicen que no obedezcan órdenes que aparezcan dentro y se avisa en la interfaz si hay frases de inyección.
  El Juez ni siquiera recibe el expediente en bruto.
* **Los nodos devuelven solo lo que cambian.** Las claves que escriben varios nodos usan *reducers*
  (`_combinar_dict`, `operator.add`) para que las escrituras en paralelo no se pisen.

## Estado compartido (`EstadoJuicio`)

| Clave | Tipo | Quién la escribe |
|---|---|---|
| `expediente` | `str` | entrada |
| `informe_pericial` | `InformePericial` | Perito |
| `id_caso` | `str` | entrada (opcional; si falta, el Perito lo deduce del expediente) |
| `consultas_legales` | `dict[rol, list[str]]` | Fiscal / Defensor |
| `replica_realizada` | `bool` | nodo `replica` |
| `escrito_fiscal` / `escrito_defensa` | `Escrito` | Fiscal / Defensor (y réplica, y Validador al depurar) |
| `pendiente_validacion` | `dict[rol, bool]` | partes (True) y Validador (False) |
| `errores_pendientes` | `dict[rol, list[ErrorValidacion]]` | Validador |
| `reintentos` | `dict[rol, int]` | Validador |
| `validaciones` | `list[ResultadoValidacion]` (historial) | Validador |
| `sentencia` | `SentenciaJudicial` | Juez |

## Esquemas de datos (`abogacia/schemas.py`)

Todos son modelos Pydantic v2 con `extra="forbid"`: se usarán como *structured outputs* de los LLM
(`SentenciaJudicial.model_json_schema()` produce el JSON Schema que se pasa a la API).

### `InformePericial` (Perito, Anexo C)
* `id_caso`, `hechos: list[str]`
* `evidencias: list[Evidencia]`, cada una con `id` (`E1`, `E2`...; validado con regex y sin
  repetidos), `tipo` (TESTIFICAL, DOCUMENTAL, PERICIAL, MATERIAL), `descripcion`, `fuente`, `favorece`
  (ACUSACION, DEFENSA, NEUTRA), `cita` (fragmento copiado literalmente del folio) y `cita_verificada`.
* `avisos`: lo que el código no pudo verificar contra el expediente.
* **Verificación (`abogacia/verificacion.py`, sin modelos):** la cita debe aparecer en el folio de `fuente` y las cifras y
  fechas de `hechos` y `descripcion` deben constar en el expediente. Si falla, el Perito recibe los fallos y repite (hasta
  `PERITO_REINTENTOS_VERIFICACION` = 2 llamadas más); lo que no se verifique queda marcado, no tira el caso.
* `favorece` está **oculto** (12-12): el Perito ya no lo produce y no se muestra en la interfaz, el PDF ni las partes o el Juez
  (sesgo de anclaje). El campo sigue en el esquema como opcional y el código original queda comentado («OCULTO (12-12)») para
  poder revertirlo. Una evidencia con cita sin verificar llega a las partes y al Juez marcada como «cita no verificada».

### `Escrito` (Fiscal y Defensor)
* `rol` (FISCAL / DEFENSA), `id_caso`, `pretension`, `pena_solicitada` (opcional)
* `argumentos: list[Argumento]`: `texto`, `evidencias` (IDs), `articulos` (IDs normalizados
  `art_234`, `art_234_bis`; ver `abogacia/ids.py`) y `es_replica`.

### `ResultadoValidacion` (Validador)
* `rol`, `intento`, `errores: list[ErrorValidacion]` (`EVIDENCIA_INEXISTENTE`, `ARTICULO_INEXISTENTE` o
  `ARGUMENTO_SIN_CITAS`, con `referencia` e índice del `argumento`), `argumentos_descartados`.
  Si tras agotar los reintentos no queda ningún argumento, se conserva uno con el texto de `ARGUMENTO_VACIO`
  («La parte no presentó argumentos verificables») para que el Juez lo sepa; la métrica de equilibrio adversarial lo cuenta como parte sin argumentos.

### `SentenciaJudicial` (Juez, Anexo B)
* `hechos_probados` (con los IDs que los acreditan), `hechos_no_probados` (con motivo),
  `fundamentos_de_derecho` (texto, artículos, `verificado_rag`), `valoracion_argumentos`, `fallo`
  (CULPABLE / NO_CULPABLE), `pena_impuesta`, `aplicacion_in_dubio_pro_reo`, `nivel_de_confianza`
  (ALTO / MEDIO / BAJO) y `aviso` (texto fijo).
* **Reglas de coherencia** validadas por el propio esquema:
  * una absolución no puede imponer pena y una condena debe indicarla;
  * si se aplica *in dubio pro reo*, el fallo es NO_CULPABLE;
  * el aviso no se puede modificar.

### Historial de intentos y traducción (12-12)

* `ResultadoValidacion.escrito` guarda una copia del escrito tal y como llegó a cada intento (antes de depurarlo).
  `abogacia/historial.py` (`historial_por_rol`, `resumen_rol`, `hubo_correccion`) lo convierte en intentos clasificados
  (`valido`, `devuelto`, `depurado`, `sin_corregir`). No llama a ningún modelo.
* La interfaz muestra, **antes de la sentencia**, una sección **Verificación** que fusiona el antiguo registro de validación: el
  informe del Perito (citas literales y avisos) y el escrito exacto de cada parte con la marca «verificado» o el motivo del fallo
  en cada argumento. Si pasó a la primera lleva debajo «(Verificado a la primera)»; si hubo correcciones, los intentos se muestran
  juntos (los fallidos con los argumentos tachados). El PDF añade un **Anexo D. Rastro de verificación** solo si hubo correcciones.
* La traducción al inglés (`traducir_sentencia`, Ollama local) se aplica **solo a la sentencia del Juez**; el informe, los escritos
  y la verificación se quedan en español. (`traducir_estado` sigue disponible pero la interfaz ya no lo usa.)

## Identificadores de artículo

Todo el sistema usa la forma canónica `art_<número>[_<sufijo>]`: `art_234`, `art_31_bis`,
`art_570_quater`. `normalizar_id_articulo()` convierte citas libres ("Artículo 570 quáter",
"art. 234bis") a esa forma. Así, el RAG, los agentes y el Validador hablan el mismo idioma.

## La capa de verificación (13-12)

Dos comprobaciones deterministas, sin modelos de lenguaje, con la misma forma: quien afirma algo copia
un fragmento literal de la fuente, y el código comprueba que ese fragmento está ahí.

| Quién | Campo | Contra qué se comprueba | Si falla |
|---|---|---|---|
| Perito | `Evidencia.cita` | El folio que la propia evidencia declara en `fuente` | Vuelve al Perito (`PERITO_REINTENTOS_VERIFICACION`); lo que sigue sin verificar se marca, no se borra |
| Fiscal y Defensa | `Argumento.cita_articulo` | El texto del artículo que el argumento invoca | El Validador devuelve el escrito a su parte, como con una evidencia inexistente |

Ambas viven en `abogacia/verificacion.py` (`cita_en_expediente` y `cita_en_articulo`) y comparten
normalización: sin acentos, sin puntuación, tolerando saltos de línea y palabras partidas, con «...» para
elidir texto y un mínimo de 12 caracteres alfanuméricos para que una cita identifique algo.

La del artículo está detrás de `VERIFICAR_CITA_ARTICULO`, **apagada por defecto**, para poder medir el
sistema con y sin ella (`scripts.evaluar_benchmark --cita-articulo` / `--sin-cita-articulo`). El
Validador solo comprueba la cita si el artículo existe, para no informar dos veces del mismo fallo.

Lo que esto **no** resuelve: la pertinencia. Un argumento puede citar un fragmento real de un artículo
real que no viene al caso. Lo que sí consigue es que la cita sea comprobable por una persona de un
vistazo, y que el agente tenga que apoyarse en el texto que ha recuperado.

### Límites de formato y modo estricto

El modo `json_schema` de Groq exige que todas las propiedades estén en `required` y rechaza algunas
palabras clave, así que `_esquema_estricto` (`abogacia/llm.py`) quita `minLength`, `maxLength`,
`minItems` y `maxItems` del esquema que se manda. Por eso los topes que el modelo debe respetar van en
la **descripción** del campo, que sí viaja, y se aplican al convertir, recortando (`MAX_CONSULTAS`,
`MAX_ARGUMENTOS_REPLICA`) o descartando el elemento malo (`con_texto`), en vez de invalidar la respuesta
entera y gastar otra llamada. Los `min_length` que quedan en `agentes/esquemas.py` son los que protegen
de una salida vacía, donde reintentar sí es lo correcto.
