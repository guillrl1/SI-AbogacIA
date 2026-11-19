# Arquitectura: grafo LangGraph y esquemas de datos (tarea 2.2)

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

| Nodo | Implementación actual | Tarea pendiente |
|---|---|---|
| `perito` | *stub*: devuelve el caso de demostración | 4.2: LLM ligero + `InformePericial` |
| `fiscal`, `defensor` | *stub*: el Fiscal comete un error a propósito (cita `E7`) para probar el bucle | 4.2: LLM + herramienta RAG + `Escrito` |
| `validador` | **real y determinista** (`abogacia/grafo/validador.py`) | 5.1: completar casos límite |
| `juez` | *stub*: sentencia del caso de demostración | 5.2: LLM de otro proveedor + `SentenciaJudicial` |

Código: `abogacia/grafo/` (`estado.py`, `nodos.py`, `validador.py`, `construir.py`).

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
* **Los nodos devuelven solo lo que cambian.** Las claves que escriben varios nodos usan *reducers*
  (`_combinar_dict`, `operator.add`) para que las escrituras en paralelo no se pisen.

## Estado compartido (`EstadoJuicio`)

| Clave | Tipo | Quién la escribe |
|---|---|---|
| `expediente` | `str` | entrada |
| `informe_pericial` | `InformePericial` | Perito |
| `escrito_fiscal` / `escrito_defensa` | `Escrito` | Fiscal / Defensor (y Validador al depurar) |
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
  (ACUSACION, DEFENSA, NEUTRA).

### `Escrito` (Fiscal y Defensor)
* `rol` (FISCAL / DEFENSA), `id_caso`, `pretension`, `pena_solicitada` (opcional)
* `argumentos: list[Argumento]`: `texto`, `evidencias` (IDs) y `articulos` (IDs normalizados
  `art_234`, `art_234_bis`; ver `abogacia/ids.py`).

### `ResultadoValidacion` (Validador)
* `rol`, `intento`, `errores: list[ErrorValidacion]` (`EVIDENCIA_INEXISTENTE` o `ARTICULO_INEXISTENTE`,
  `referencia`, índice del `argumento`), `argumentos_descartados`.

### `SentenciaJudicial` (Juez, Anexo B)
* `hechos_probados` (con los IDs que los acreditan), `hechos_no_probados` (con motivo),
  `fundamentos_de_derecho` (texto, artículos, `verificado_rag`), `valoracion_argumentos`, `fallo`
  (CULPABLE / NO_CULPABLE), `pena_impuesta`, `aplicacion_in_dubio_pro_reo`, `nivel_de_confianza`
  (ALTO / MEDIO / BAJO) y `aviso` (texto fijo).
* **Reglas de coherencia** validadas por el propio esquema:
  * una absolución no puede imponer pena y una condena debe indicarla;
  * si se aplica *in dubio pro reo*, el fallo es NO_CULPABLE;
  * el aviso no se puede modificar.

## Identificadores de artículo

Todo el sistema usa la forma canónica `art_<número>[_<sufijo>]`: `art_234`, `art_31_bis`,
`art_570_quater`. `normalizar_id_articulo()` convierte citas libres ("Artículo 570 quáter",
"art. 234bis") a esa forma. Así, el RAG, los agentes y el Validador hablan el mismo idioma.
