# Código Penal e índice vectorial (tareas 2.3 y 3.1)

## Fuente de datos

* **Norma:** Ley Orgánica 10/1995, de 23 de noviembre, del Código Penal (`BOE-A-1995-25444`).
* **Origen:** API de datos abiertos de legislación consolidada del BOE:
  `https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-1995-25444/texto`
  (cabecera `Accept: application/xml`). Se descarga con `python -m scripts.descargar_codigo_penal`.
* **Aviso:** el texto consolidado del BOE es informativo y no tiene valor oficial.

## Estructura del XML y cómo se procesa (`abogacia/rag/boe_parser.py`)

El XML contiene 985 bloques (`<bloque>`): encabezados (LIBRO, TÍTULO, CAPÍTULO, SECCIÓN),
preceptos (artículos y disposiciones), preámbulo y firma. **Cada bloque guarda todas sus
redacciones históricas** (`<version>`, hasta 9 en algunos artículos).

| Problema encontrado | Solución |
|---|---|
| Un artículo tiene varias redacciones (1995, 2003, 2010, 2015, 2022, 2026...) | Se toma la última `version` con `fecha_vigencia` ≤ hoy (no una futura aún no vigente) |
| Bloques que ya no forman parte del texto (`fecha_caducidad`, p. ej. las antiguas faltas 617-639) | Se omiten |
| Notas de reforma (`<blockquote>`, "Se modifica por...") y notas "(*)" dentro del texto | Se descartan: no son ley |
| Sufijos *bis*, *ter*, *quáter*... (con o sin tilde, espacios finales) | ID normalizado: `art_570_quater` |
| Artículos "(Suprimido)", "(Derogado)", "(Sin contenido)" | Se conservan con `derogado = true`: no se indexan y el Validador no los acepta como cita |
| Bloques agrupados ("Artículos 617 a 622") | Un registro por artículo del grupo |
| Encabezados que llegan como `precepto` ("CAPÍTULO II bis") o con tipo `Encabezado`/`Cabecera` | Se reconocen por su título |
| Jerarquía | Cada artículo guarda su `libro`, `titulo`, `capitulo` y `seccion` (con su nombre) |

**Resultado** (texto vigente a 19/11/2026, incluye la LO 1/2026):

| | Vigentes | Derogados / suprimidos |
|---|---:|---:|
| Artículos | 700 | 46 |
| Disposiciones | 22 | 1 |

La numeración 1-639 está completa, sin huecos ni duplicados (comprobado en `tests/test_codigo_penal_real.py`).

Salida: `data/processed/articulos.jsonl` (un artículo por línea, con texto y metadatos).

## Troceado (`abogacia/rag/chunking.py`)

* **Un fragmento por artículo.** Es la unidad que citan los agentes y que comprueba el Validador.
* Solo si un artículo supera `CHUNK_MAX_CHARS` (4000 caracteres, ~1000 tokens) se divide por párrafos.
  Pasa en 20 artículos (el más largo tiene 7677 caracteres). Todos los fragmentos conservan el mismo
  `articulo_id` (`art_31_bis#1`, `art_31_bis#2`).
* Cada fragmento empieza con una **cabecera de contexto**:
  `Código Penal. Artículo 234 (LIBRO II. Delitos y sus penas > TÍTULO XIII. Delitos contra el patrimonio... > CAPÍTULO I. De los hurtos)`.
  Así el embedding sabe de qué delito trata aunque el texto del artículo no lo nombre.
* Total: **742 fragmentos** (`data/processed/chunks.jsonl`).

## Embeddings e índice (`abogacia/rag/embeddings.py`, `indice.py`)

* **Modelo: `BAAI/bge-m3`** (sentence-transformers, local y gratuito).
  * Multilingüe, de los mejores modelos abiertos para recuperación en español.
  * Contexto de 8192 tokens: los artículos caben enteros.
  * Embeddings normalizados y distancia coseno.
  * Alternativa más ligera: `intfloat/multilingual-e5-base` (cambiar `EMBEDDING_MODEL` en `.env`;
    los prefijos `query:`/`passage:` se añaden solos).
* **ChromaDB persistente** en `data/chroma/`, colección `codigo_penal`. Metadatos por fragmento:
  `articulo_id`, `numero`, `tipo`, `libro`, `titulo`, `capitulo`, `seccion`, `parte`, `total_partes`,
  `fecha_vigencia`.
* El nombre del modelo se guarda en los metadatos de la colección, para que la herramienta de
  consulta (tarea 3.2) use siempre el mismo modelo con el que se indexó.

## Siguiente paso (tarea 3.2)

Herramienta de consulta legal sobre este índice: búsqueda semántica, acceso por número de artículo,
comprobación de que un artículo existe y está vigente (la usará el Validador Fáctico) y evaluación
de la recuperación con un conjunto de consultas de prueba (salida del hito H2).
