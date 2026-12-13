# Código Penal y motor RAG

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

* **Modelo: `bge-m3`**, local y gratuito. Por defecto se ejecuta **a través de Ollama** (`ollama pull bge-m3`),
  de modo que no hace falta PyTorch. Es el mismo modelo que `BAAI/bge-m3` de sentence-transformers, que sigue
  disponible con `EMBEDDING_BACKEND=sentence-transformers` (descarga ~2,3 GB y requiere `pip install sentence-transformers`).
  * Multilingüe, de los mejores modelos abiertos para recuperación en español.
  * Contexto de 8192 tokens: los artículos caben enteros.
  * Embeddings normalizados y distancia coseno.
* **ChromaDB persistente** en `data/chroma/`, colección `codigo_penal`. Metadatos por fragmento:
  `articulo_id`, `numero`, `tipo`, `libro`, `titulo`, `capitulo`, `seccion`, `parte`, `total_partes`,
  `fecha_vigencia`.
* El nombre del embedder (`ollama:bge-m3` o `BAAI/bge-m3`), la dimensión (`embedding_dim`) y los prefijos de consulta/documento
  (si el modelo los usa) se guardan en los metadatos de la colección. Si se consulta con otro modelo o con otra dimensión,
  `ConsultaLegal` da un error claro en vez de devolver resultados sin sentido. Un índice creado con
  sentence-transformers se sigue abriendo con ese backend.

## Búsqueda híbrida (`abogacia/rag/bm25.py`, `consulta.py`)

`buscar(consulta, k, modo="hibrido")` combina dos rankings con *Reciprocal Rank Fusion* (RRF):

1. **Vectorial** (ChromaDB + bge-m3): entiende el lenguaje coloquial («matar a otra persona» → art. 138).
2. **Palabras clave** (BM25 propio en Python puro): acierta con los términos jurídicos exactos que formulan los agentes.

Si no existe el índice vectorial o Ollama no responde, la búsqueda **degrada sola a BM25** y `ConsultaLegal.aviso`
explica por qué (la interfaz lo muestra). Así el sistema funciona antes de ejecutar `python -m scripts.indexar`.

Los agentes no llaman a esta búsqueda con *tool calling* nativo (poco fiable en modelos de 3-8 B): formulan 2-4 consultas
en lenguaje jurídico y `ConsultaLegal.buscar_varias()` reúne los mejores artículos de cada una.

## Consulta (`abogacia/rag/consulta.py`)

```python
from abogacia.rag.consulta import ConsultaLegal

cl = ConsultaLegal()
cl.buscar("quedarse con una cartera encontrada en la calle", k=5)  # híbrida (o BM25 si falta el índice)
cl.articulo("art. 234 bis")      # acceso directo por cita
cl.existe_articulo("art. 617")   # False: derogado (lo usa el Validador)
```

`buscar` devuelve artículos sin repetir (si un artículo largo tiene varios fragmentos, aparece una vez).

## Evaluación de la recuperación

`data/consultas_prueba.json` contiene 23 consultas en lenguaje natural con el artículo esperado
(hurto, robo, homicidio, estafa, legítima defensa, atenuantes, persona jurídica...).

```
python -m scripts.evaluar_recuperacion                  # modo híbrido
python -m scripts.evaluar_recuperacion --modo palabras  # solo BM25
python -m scripts.evaluar_recuperacion --modo vectorial
```

Calcula acierto@1, acierto@5 y MRR y guarda el informe en `data/processed/evaluacion_recuperacion_<modo>.txt`.

| Modo | Acierto@1 | Acierto@5 | MRR | Origen |
|---|---:|---:|---:|---|
| Vectorial (bge-m3, sentence-transformers) | 65 % | 87 % | 0,739 | medido por el equipo en H2 (`evaluacion_recuperacion.txt`) |
| Solo palabras clave (BM25) | 48 % | 70 % | 0,552 | medido al desarrollar el modo de respaldo (`evaluacion_recuperacion_palabras.txt`) |
| Híbrido (vectorial + BM25) | 61 % | 74 % | 0,667 | medido el 12-12-2026 (`evaluacion_recuperacion_hibrido.txt`) |

BM25 falla justo en las consultas más coloquiales (hurto, estafa, apropiación de cosa perdida) y, al fusionarlo, empeora el
resultado vectorial. Por eso los agentes buscan **solo en vectorial** (`buscar_varias`, modo `auto`) y usan BM25 únicamente si
falta el índice o no responden los embeddings. Son 23 consultas: conviene repetir la medida si se amplía el conjunto.

## Robustez de los embeddings (comprobada con tests y un Ollama simulado)

* La indexación calcula todos los embeddings **antes** de borrar la colección: si Ollama falla a mitad, el índice anterior sigue intacto.
* Ollama apagado, modelo sin instalar (HTTP 404), error HTTP, timeout, JSON no válido o vectores vacíos/incompletos dan
  `EmbeddingError` con el motivo; en modo híbrido/auto la búsqueda degrada a BM25 y `ConsultaLegal.aviso` lo explica.
* Índice vacío, consulta vacía y `k` mayor que el número de artículos devuelven listas válidas (sin excepciones de Chroma).

## Por qué el híbrido sale peor que el vectorial (23 consultas, k = 5)

Cruce consulta a consulta de los tres informes: el híbrido mejora al vectorial en 2 consultas, empata en 16 y empeora en 5.

* **Brecha de vocabulario, no de ranking.** BM25 no acierta ninguna vez en 7 de 23 consultas (el 30 %): «soborno» (el Código dice
  «cohecho»), «romper el coche» («daños»), «empresas» («personas jurídicas»), «ayudar a un herido» («omisión del deber de socorro»),
  «móvil», «engañar», «cartera». Esas palabras no aparecen en el artículo esperado (se ha comprobado en `articulos.jsonl`).
  Cuando BM25 falla, su primer puesto es un artículo equivocado.
* **RRF con pesos iguales y K = 60** da casi el mismo valor al puesto 1 (1/61) y al 3 (1/63): un artículo equivocado en el top de
  BM25 compite de igual a igual con el acierto del vectorial. En «funcionario que acepta un soborno», el vectorial acierta en
  la posición 1 y el híbrido lo pierde del top-5; en «romper el coche» y «responsabilidad de las empresas», el vectorial acierta
  en la posición 3 y el híbrido no.
* **BM25 propio, sin análisis morfológico real:** raíz truncada a 6 letras (por ejemplo `respon` agrupa «responsabilidad»,
  «responder», «responsable») y el texto indexado incluye la ruta de títulos del artículo, que añade coincidencias de capítulo.
  Esto último es una hipótesis: sin medir.
* **Aun así BM25 aporta** en 2 consultas (p. ej. «matar con alevosía», «vender drogas»), donde el término jurídico exacto ayuda.

**Recomendación (no aplicada):** mantener `modo="auto"` (vectorial, BM25 solo de respaldo) en los agentes. Si se quiere un híbrido útil,
probar un RRF ponderado con peso de BM25 menor (0,25–0,5) y/o K menor; `diagnosticar_embeddings.bat` mide ese barrido con los
rankings reales (sección 3 del informe). Con 23 consultas las diferencias de 1 consulta (4 puntos) no son concluyentes.

## Diagnóstico y comparación de modelos en el equipo

* `diagnosticar_embeddings.bat` → `data/diagnostico_embeddings_<fecha>.txt`: hardware (CPU, RAM, GPU/VRAM), Ollama, latencias, GPU o CPU,
  coherencia modelo/dimensión con el índice y recuperación en los tres modos (informes con sufijo `_diag_<fecha>`, sin pisar los existentes).
* `comparar_embeddings.bat [todos]` → indexa cada candidato en `data/chroma_<etiqueta>` (no toca `data/chroma/`) y deja
  `data/comparacion_embeddings_<fecha>.txt`. Descargas (fichas de Ollama): `qwen3-embedding:0.6b` 639 MB, `embeddinggemma:300m` 622 MB,
  `snowflake-arctic-embed2:568m` 1,2 GB y, con `todos`, `qwen3-embedding:4b` 2,5 GB.
* Prefijos por configuración (`EMBEDDING_PREFIJO_CONSULTA` / `EMBEDDING_PREFIJO_DOCUMENTO`), guardados en el índice:
  Qwen3-Embedding `Instruct: <tarea>\nQuery:` solo en consulta; EmbeddingGemma `task: search result | query: ` y `title: none | text: `;
  Arctic Embed 2 `query: ` solo en consulta; bge-m3 ninguno.
* Reranker: no se ha preparado; no se ha podido confirmar que Ollama tenga un endpoint de reranking nativo.
