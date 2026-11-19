# AbogacIA

Sistema multiagente de debate adversarial y veredicto penal asistido por IA, con RAG sobre el Código Penal.
Proyecto de la asignatura de Sistemas Inteligentes (ULL, curso 2026-27).

> **Aviso:** prototipo académico. No sustituye a profesionales del Derecho ni tiene validez jurídica.
> Solo se usan casos sintéticos, y la sentencia es siempre una *propuesta* sujeta a revisión humana.

## Cómo funciona

1. El **Perito** lee el expediente y extrae los hechos y una matriz de evidencias (`E1`, `E2`...).
2. El **Fiscal** y el **Defensor** redactan sus escritos en paralelo, consultando el Código Penal (RAG).
3. El **Validador Fáctico** comprueba, sin IA, que cada evidencia y cada artículo citados existen.
   Si hay errores, devuelve el escrito (máximo 2 veces). Después descarta lo que no se pueda verificar.
4. El **Juez**, que usa otro proveedor de LLM, dicta una propuesta de sentencia estructurada.

![Flujo](docs/grafo.png)

## Estado actual

| Tarea | Qué hay | Dónde |
|---|---|---|
| 2.1 Prototipo visual | App Streamlit: carga de caso, matriz de evidencias, debate en tres columnas y sentencia | `app/prototipo.py` |
| 2.2 Grafo y esquemas | Grafo LangGraph completo y esquemas Pydantic de los Anexos B y C del Acta | `abogacia/grafo/`, `abogacia/schemas.py`, [docs/arquitectura.md](docs/arquitectura.md) |
| 2.3 Código Penal y benchmark | Descarga del BOE, diseño del benchmark, plantilla y validador de casos | [docs/benchmark.md](docs/benchmark.md), `benchmark/` |
| 3.1 Chunking e indexación | Código Penal troceado por artículos e indexado en ChromaDB | `abogacia/rag/`, [docs/rag.md](docs/rag.md) |

**Importante:** Perito, Fiscal, Defensor y Juez son todavía *stubs*: funciones que devuelven un
caso de ejemplo fijo (`abogacia/demo.py`) para que el grafo y la interfaz funcionen de principio a
fin. El Validador Fáctico y el RAG sí son reales. Los agentes con LLM llegan en las tareas 4.2 y 5.2.

## Instalación

Requisitos: Python 3.11 o superior y Git.

```powershell
git clone https://github.com/guillrl1/SI-AbogacIA.git
cd SI-AbogacIA
py -3.11 -m venv .venv          # Linux/macOS: python3 -m venv .venv
.venv\Scripts\Activate.ps1      # Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env          # Linux/macOS: cp .env.example .env
```

Si PowerShell no deja activar el entorno: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Uso

### Sin descargar nada más

```powershell
python -m pytest                 # 51 tests, en unos segundos
streamlit run app/prototipo.py   # prototipo visual en el navegador
```

### Búsqueda en el Código Penal (RAG)

El Código Penal ya procesado está en `data/processed/articulos.jsonl`. Solo falta crear el índice
vectorial, que no se sube a GitHub porque se genera en cada ordenador:

```powershell
python -m scripts.indexar                # la primera vez descarga el modelo BAAI/bge-m3 (~2,3 GB)
python -m scripts.evaluar_recuperacion   # 23 consultas de prueba: acierto@1, acierto@5 y MRR
python -m scripts.consultar "quedarse con una cartera encontrada en la calle"
python -m scripts.consultar --articulo "art. 234"
```

Para actualizar el Código Penal tras una reforma:

```powershell
python -m scripts.descargar_codigo_penal   # data/raw/codigo_penal_boe.xml (API de datos abiertos del BOE)
python -m scripts.procesar_codigo_penal    # regenera data/processed/*.jsonl
python -m scripts.indexar
```

### Otros

```powershell
python -m scripts.validar_benchmark    # valida los casos de benchmark/casos/ y su composición
python -m scripts.exportar_diagrama    # diagrama del grafo generado desde el código
```

## Estructura

```
abogacia/                 código del sistema
  schemas.py              esquemas de datos (Pydantic): evidencias, escritos, validación y sentencia
  ids.py                  IDs de artículo normalizados: art_234, art_31_bis, art_570_quater
  config.py               rutas y opciones (se leen de .env)
  demo.py                 caso sintético EXP-2026-882 que usan los stubs y el prototipo
  benchmark.py            esquema de los casos del benchmark
  grafo/
    estado.py             estado compartido del grafo
    nodos.py              Perito, Fiscal, Defensor y Juez (stubs) + Validador
    validador.py          comprobación determinista de evidencias y artículos
    construir.py          montaje del grafo LangGraph
  rag/
    boe_parser.py         XML del BOE -> artículos vigentes con su jerarquía
    chunking.py           un fragmento por artículo (los muy largos se dividen)
    embeddings.py         modelo de embeddings local (bge-m3)
    indice.py             creación del índice ChromaDB
    consulta.py           búsqueda semántica y acceso por artículo
app/prototipo.py          interfaz Streamlit
scripts/                  comandos de la sección "Uso"
data/
  processed/              Código Penal procesado (articulos.jsonl, chunks.jsonl)
  consultas_prueba.json   consultas para evaluar el RAG
  raw/, chroma/           XML descargado e índice vectorial (no se suben a GitHub)
benchmark/                plantilla, caso de ejemplo y casos (benchmark/casos/BM-XX.json)
docs/                     arquitectura, RAG, benchmark y diagramas
tests/                    pruebas con pytest
```

## Documentación

Cada documento cubre una parte del proyecto; los diagramas van en pareja: fuente editable (`.mmd`) e imagen (`.png`).

| Archivo | Qué es | Cuándo leerlo |
|---|---|---|
| [docs/arquitectura.md](docs/arquitectura.md) | Cómo funciona el grafo LangGraph (nodos, paralelismo, bucle de corrección, estado compartido) y qué contiene cada esquema de datos | Antes de tocar los agentes o el grafo |
| [docs/rag.md](docs/rag.md) | Cómo se obtiene y procesa el Código Penal del BOE, por qué se trocea así, qué modelo de embeddings se usa y cómo se evalúa la búsqueda | Antes de tocar el RAG o la herramienta de consulta |
| [docs/benchmark.md](docs/benchmark.md) | Diseño de los 10 casos de prueba: categorías, reparto propuesto, plantilla, revisión cruzada y métricas | Antes de redactar casos o de evaluar el sistema |
| [docs/grafo.png](docs/grafo.png) | Diagrama del flujo completo para presentaciones y el wiki (el de arriba) | — |
| [docs/grafo.mmd](docs/grafo.mmd) | Fuente editable de `grafo.png` en Mermaid (se edita en [mermaid.live](https://mermaid.live)) | Si cambia el diseño |
| [docs/grafo_langgraph.mmd](docs/grafo_langgraph.mmd) | Diagrama que LangGraph genera **desde el código** con `python -m scripts.exportar_diagrama`; sirve para comprobar que el código coincide con el diseño | Tras cambiar `abogacia/grafo/` |
| [docs/grafo_langgraph.png](docs/grafo_langgraph.png) | Imagen del diagrama anterior | — |

## Siguientes pasos

* **3.2** Herramienta de consulta legal para los agentes (*tool calling*) a partir de `ConsultaLegal`.
* **3.3** Redactar los 10 casos en `benchmark/casos/` siguiendo `benchmark/plantilla_caso.json`.
* **4.2 / 5.2** Sustituir los *stubs* de `abogacia/grafo/nodos.py` por agentes con LLM, con las
  mismas firmas y los esquemas de `schemas.py` como salida estructurada.

## Cómo colaborar

1. Crea una rama para tu tarea: `git checkout -b 3.2-herramienta-consulta`.
2. Antes de subir, comprueba que pasan los tests: `python -m pytest`.
3. Abre un *pull request* para que lo revise otro miembro del equipo.

## Equipo

* Marco Aguiar Álvarez: líder de proyecto y arquitecto de IA.
* Guillermo López Concepción: datos, RAG y evaluación.
* Manuel Cadenas García: agentes y frontend.
