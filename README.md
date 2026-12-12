# AbogacIA

Sistema multiagente de debate adversarial y veredicto penal asistido por IA, con RAG sobre el Código Penal.
Proyecto de la asignatura de Sistemas Inteligentes (ULL, curso 2026-27).

> **Aviso:** prototipo académico. No sustituye a profesionales del Derecho ni tiene validez jurídica.
> Solo se usan casos sintéticos, y la sentencia es siempre una *propuesta* sujeta a revisión humana.

## Cómo funciona

1. El **Perito** lee el expediente y extrae los hechos y una matriz de evidencias (`E1`, `E2`...).
2. El **Fiscal** y el **Defensor** redactan sus escritos en paralelo: formulan consultas al Código Penal, la herramienta
   de búsqueda vectorial (con palabras clave como respaldo) les devuelve los artículos y redactan citando solo evidencias y artículos reales.
3. (Opcional) **Ronda de réplica** breve de cada parte.
4. El **Validador Fáctico** comprueba, sin IA, que cada evidencia y cada artículo citados existen. Si hay errores, devuelve
   el escrito a su autor (máximo 2 veces); después descarta lo que no se pueda verificar.
5. El **Juez**, con un modelo de otra familia y solo con el material verificado, dicta una propuesta de sentencia estructurada.

Todo se ejecuta **en local con modelos de [Ollama](https://ollama.com)**: sin claves de API ni coste.

![Flujo](docs/grafo.png)

## Estado

El sistema está completo de extremo a extremo y cubre todos los requisitos MoSCoW del Acta (Debe, Debería y Podría tener).
**Lo que sí está verificado** en el desarrollo (tests automáticos, `python -m pytest`): el grafo, el bucle de corrección, el
Validador, la normalización de citas, el RAG, el cliente HTTP de Ollama (contra un servidor simulado), la ingesta con
protección frente a prompt injection, la evaluación, la exportación a PDF y la interfaz.
**Lo que todavía no se ha medido** porque exige ejecutar los modelos reales en tu equipo: la calidad de los modelos, la
latencia y las métricas del benchmark (ver [docs/estado_y_pendientes.md](docs/estado_y_pendientes.md)).

| Requisito del Acta | Dónde |
|---|---|
| Ingesta (PDF/texto) y Perito | `abogacia/ingesta.py`, `abogacia/agentes/` |
| Motor RAG legal (híbrido) | `abogacia/rag/`, [docs/rag.md](docs/rag.md) |
| Fiscal y Defensor en paralelo, réplica | `abogacia/agentes/`, `abogacia/grafo/` |
| Validador Fáctico y bucle de corrección | `abogacia/grafo/validador.py`, `nodos.py` |
| Juez con sentencia estructurada | `abogacia/agentes/`, `abogacia/schemas.py` |
| Interfaz de tres columnas, PDF, panel de métricas | `app/prototipo.py`, `abogacia/exportar.py` |
| Benchmark de 10 casos y evaluación | `benchmark/`, `abogacia/evaluacion.py`, [docs/benchmark.md](docs/benchmark.md) |
| Comparativa de jueces y ablación (Podría tener) | `scripts/evaluar_benchmark.py` (`--modelo-juez`, `--sin-rag`, `--sin-validador`) |

## Instalación (macOS, Windows o Linux)

Requisitos: Python 3.11 o superior, Git y [Ollama](https://ollama.com/download).

```bash
git clone https://github.com/guillrl1/SI-AbogacIA.git
cd SI-AbogacIA
python3 -m venv .venv              # Windows: py -3.11 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Instala Ollama (macOS: `brew install ollama` o la app; Windows: instalador; Linux: `curl -fsSL https://ollama.com/install.sh | sh`),
ábrelo y descarga los modelos de tu perfil:

```bash
python -m scripts.comprobar_entorno     # detecta tu RAM/GPU y sugiere un perfil (ligero / estandar / potente)
# edita PERFIL en .env si hace falta y luego:
python -m scripts.instalar_modelos      # ollama pull de los modelos del perfil y de bge-m3
python -m scripts.indexar               # índice vectorial del Código Penal (opcional: sin él se usa solo BM25)
python -m scripts.comprobar_entorno     # debe terminar con "Todo listo"
```

Qué perfil elegir y qué esperar de cada equipo (MacBook Air, portátil con RTX 3050...): [docs/modelos_locales.md](docs/modelos_locales.md).

## Uso

```bash
python -m streamlit run app/prototipo.py                 # interfaz (carga de caso, debate en tres columnas, sentencia, métricas)
python -m scripts.ejecutar_caso BM-01 --pdf sentencia.pdf  # un juicio desde la terminal
python -m pytest                                         # tests (no necesitan Ollama)
```

La interfaz está en inglés por defecto; el selector «Language / Idioma» de la barra lateral la cambia a español. Solo se traduce la interfaz: el razonamiento de los agentes y el PDF generado siguen en español (las fuentes están en español). Con un backend en la nube (Groq, Google) la interfaz avisa de que el expediente sale del equipo.

**Traducir la sentencia al inglés.** Con la interfaz en inglés aparece el botón «Translate judgment to English (local model)», que traduce solo para mostrar los textos de la sentencia (hechos, fundamentos, valoración, pena) con un modelo local de Ollama (`TRADUCCION_MODELO`, por defecto `gemma3:4b`; `TRADUCCION_ACTIVA=0` lo oculta). Va siempre a Ollama, aunque los agentes usen Groq, así que no gasta cuota ni envía la sentencia fuera. Los IDs de evidencias y artículos, el fallo y la confianza no se traducen (un texto que pierda un ID se queda en español), se puede volver al original y el PDF en inglés usa la traducción si existe. Es una traducción automática: vale el original en español.

### Evaluación

```bash
python -m scripts.evaluar_benchmark                                   # los 10 casos; resultados en data/resultados/
python -m scripts.evaluar_benchmark --modelo-juez gemma3:12b --etiqueta juez-gemma    # comparar jueces
python -m scripts.evaluar_benchmark --sin-rag --etiqueta ablacion-sin-rag             # ablaciones
python -m scripts.evaluar_benchmark --sin-validador --etiqueta ablacion-sin-validador
python -m scripts.evaluar_recuperacion                                # calidad de la búsqueda (23 consultas)
python -m scripts.evaluar_recuperacion --modo palabras                # solo BM25: no necesita índice ni modelos
```

### Código Penal

El texto procesado ya está en `data/processed/articulos.jsonl`. Para actualizarlo tras una reforma:

```bash
python -m scripts.descargar_codigo_penal && python -m scripts.procesar_codigo_penal && python -m scripts.indexar
python -m scripts.consultar "quedarse con una cartera encontrada en la calle"
```

## Estructura

```
abogacia/
  config.py               rutas, perfiles de modelos y opciones (.env)
  llm.py                  cliente de modelos locales (Ollama / API compatible), salida estructurada con reintentos, caché
  ingesta.py              PDF/texto -> expediente saneado, delimitado y con detección de prompt injection
  schemas.py              esquemas Pydantic: evidencias, escritos, validación y sentencia
  ids.py                  IDs de artículo normalizados: art_234, art_31_bis...
  agentes/                Perito, Fiscal, Defensor, réplica y Juez (prompts, esquemas para el LLM, normalización de citas)
  grafo/                  grafo LangGraph: estado, nodos de demostración, Validador Fáctico y montaje
  rag/                    parser del BOE, chunking, BM25, embeddings (Ollama / sentence-transformers), ChromaDB, búsqueda híbrida
  pipeline.py             LLM + RAG + grafo montados (lo usan la interfaz, la CLI y la evaluación)
  evaluacion.py           métricas del Acta sobre el benchmark
  exportar.py             sentencia a PDF
  benchmark.py            esquema de los casos
app/prototipo.py          interfaz Streamlit
scripts/                  comandos de la sección "Uso"
benchmark/casos/          los 10 casos (BM-01..BM-10) en JSON; benchmark/pdf/ sus expedientes en PDF
data/processed/           Código Penal procesado; data/resultados/ métricas del benchmark (se versionan: sirven para el informe)
docs/                     arquitectura, RAG, benchmark, modelos locales, estado y diagramas
tests/                    pruebas con pytest (incluye un servidor Ollama simulado)
```

## Documentación

| Archivo | Qué es |
|---|---|
| [docs/modelos_locales.md](docs/modelos_locales.md) | Modelos por perfil de equipo, NVIDIA/otros servidores locales, rendimiento esperado |
| [docs/arquitectura.md](docs/arquitectura.md) | Grafo LangGraph, agentes, estado compartido y esquemas |
| [docs/rag.md](docs/rag.md) | Código Penal del BOE, troceado, búsqueda híbrida y su evaluación |
| [docs/benchmark.md](docs/benchmark.md) | Los 10 casos, revisión cruzada y métricas |
| [docs/estado_y_pendientes.md](docs/estado_y_pendientes.md) | Qué está verificado, qué no y qué debe hacer el equipo antes de la entrega |
| [docs/grafo.png](docs/grafo.png) · [docs/grafo.mmd](docs/grafo.mmd) | Diagrama del diseño (fuente editable en Mermaid) |
| [docs/grafo_langgraph.mmd](docs/grafo_langgraph.mmd) | Diagrama generado desde el código: `python -m scripts.exportar_diagrama` |

## Cómo colaborar

1. Crea una rama para tu tarea: `git checkout -b 3.2-herramienta-consulta`.
2. Antes de subir, comprueba que pasan los tests: `python -m pytest` (no necesitan Ollama).
3. Abre un *pull request* para que lo revise otro miembro del equipo.

## Equipo

* Marco Aguiar Álvarez: líder de proyecto y arquitecto de IA.
* Guillermo López Concepción: datos, RAG y evaluación.
* Manuel Cadenas García: agentes y frontend.
