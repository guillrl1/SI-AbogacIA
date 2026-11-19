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
| 2.2 Grafo y esquemas | Diagrama del flujo, esqueleto del grafo LangGraph y esquemas Pydantic de los Anexos B y C del Acta | `abogacia/grafo/`, `abogacia/schemas.py`, [docs/arquitectura.md](docs/arquitectura.md) |
| 2.3 Código Penal y benchmark | Descarga del Código Penal (BOE), diseño del benchmark y plantilla de caso | [docs/benchmark.md](docs/benchmark.md), `benchmark/` |
| 3.1 Chunking e indexación | Código Penal troceado por artículos e indexado en ChromaDB | `abogacia/rag/`, [docs/rag.md](docs/rag.md) |

**Importante:** los agentes (Perito, Fiscal, Defensor y Juez) todavía no usan IA. Son *stubs*:
funciones que devuelven un caso de ejemplo fijo (`abogacia/demo.py`) para que el grafo y el
prototipo se puedan ejecutar. Los agentes reales llegan en las tareas 4.2 y 5.2.

## Instalación

Requisitos: Python 3.11 o superior y Git.

```powershell
git clone https://github.com/guillrl1/SI-AbogacIA.git
cd SI-AbogacIA
python -m venv .venv            # Linux/macOS: python3 -m venv .venv
.venv\Scripts\Activate.ps1      # Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env          # Linux/macOS: cp .env.example .env
```

Si PowerShell no deja activar el entorno: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
Comprueba con `python --version` que tienes 3.11 o superior.

## Uso

```powershell
# Tests
python -m pytest

# Prototipo visual en el navegador
python -m streamlit run app/prototipo.py

# Código Penal: el procesado ya está en data/processed/. Para regenerarlo:
python -m scripts.descargar_codigo_penal   # descarga el XML del BOE a data/raw/
python -m scripts.procesar_codigo_penal    # XML -> data/processed/articulos.jsonl y chunks.jsonl

# Índice vectorial (no se sube a GitHub; cada uno lo genera en su ordenador)
python -m scripts.indexar                  # la primera vez descarga el modelo BAAI/bge-m3 (~2,3 GB)
```

## Estructura

```
abogacia/                 código del sistema
  schemas.py              esquemas de datos (Pydantic): evidencias, escritos, validación y sentencia
  ids.py                  IDs de artículo normalizados: art_234, art_31_bis, art_570_quater
  config.py               rutas y opciones (se leen de .env)
  demo.py                 caso sintético EXP-2026-882 que usan los stubs y el prototipo
  grafo/
    estado.py             estado compartido del grafo
    nodos.py              nodos del grafo (agentes simulados)
    validador.py          versión mínima del Validador Fáctico
    construir.py          montaje del grafo LangGraph
  rag/
    boe_parser.py         XML del BOE -> artículos vigentes con su jerarquía
    chunking.py           un fragmento por artículo (los muy largos se dividen)
    embeddings.py         modelo de embeddings local (bge-m3)
    indice.py             creación del índice ChromaDB
app/prototipo.py          interfaz Streamlit
scripts/                  descargar, procesar e indexar el Código Penal
data/
  processed/              Código Penal procesado (articulos.jsonl, chunks.jsonl)
  raw/, chroma/           XML descargado e índice vectorial (no se suben a GitHub)
benchmark/                plantilla y caso de ejemplo; los 10 casos irán en benchmark/casos/
docs/                     documentación (ver abajo)
tests/                    pruebas con pytest
```

## Documentación

| Archivo | Qué es |
|---|---|
| [docs/arquitectura.md](docs/arquitectura.md) | El grafo LangGraph (nodos, paralelismo, bucle de corrección, estado) y los esquemas de datos |
| [docs/rag.md](docs/rag.md) | Cómo se obtiene y procesa el Código Penal, cómo se trocea y qué modelo de embeddings se usa |
| [docs/benchmark.md](docs/benchmark.md) | Diseño de los 10 casos de prueba: categorías, reparto propuesto, plantilla y métricas |
| [docs/grafo.png](docs/grafo.png) / [docs/grafo.mmd](docs/grafo.mmd) | Diagrama del flujo (imagen y fuente editable en Mermaid) |

## Siguientes pasos

* **3.2** Herramienta de consulta legal sobre el índice y evaluación con consultas de prueba (hito H2).
* **3.3** Redactar los 10 casos en `benchmark/casos/` siguiendo `benchmark/plantilla_caso.json`.
* **4.1 / 4.2** Ingesta de PDF y agentes Perito, Fiscal y Defensor con LLM.

## Cómo colaborar

1. Crea una rama para tu tarea: `git checkout -b 3.2-herramienta-consulta`.
2. Antes de subir, comprueba que pasan los tests: `python -m pytest`.
3. Abre un *pull request* para que lo revise otro miembro del equipo.

## Equipo

* Marco Aguiar Álvarez: líder de proyecto y arquitecto de IA.
* Guillermo López Concepción: datos, RAG y evaluación.
* Manuel Cadenas García: agentes y frontend.
