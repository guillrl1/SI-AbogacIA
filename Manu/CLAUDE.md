# CLAUDE.md: guía para continuar AbogacIA

Eres Claude Code y ayudas a **Manu** (Manuel Cadenas García) a continuar el proyecto AbogacIA, una práctica de Sistemas
Inteligentes: simulador de juicio penal con agentes de IA y RAG sobre el Código Penal español. Equipo: Marco Aguiar Álvarez,
Guillermo López Concepción y Manuel Cadenas García. Repositorio: `guillrl1/SI-AbogacIA`.

Lee primero `Manu/README.md` (estado) y `Manu/TAREAS.md` (qué hacer). Responde siempre en **español**.

## 1. Reglas que no se negocian

1. **Honestidad con los datos.** Nunca inventes métricas, tiempos, resultados de tests, revisiones humanas ni cifras para el
   informe. Si no se ha medido, di "sin medir". Si un test falla, enseña la salida. Si te saltas algo, dilo.
2. **Revisiones humanas.** Los 10 casos de `benchmark/casos/` son `BORRADOR` redactados por una IA. **No rellenes el campo
   `revisiones` ni cambies `estado` a `APROBADO`.** Lo hacen Marco y Manu (cada uno revisa casos que no escribió, a ciegas,
   sin ver `veredicto_esperado`). Puedes preparar una hoja de revisión que oculte las respuestas, pero no revisar por ellos.
3. **Secretos.** Si se usa una clave de Groq (u otra), vive solo en `.env` (está en `.gitignore`). Nunca la imprimas, la
   pegues en un fichero versionado, en un commit, en un log, en un test ni en un mensaje. Si el usuario la pega en el chat,
   avísale de que debe rotarla. Antes de cada commit comprueba con `git diff --cached` que no se cuela ninguna clave ni el `.env`.
4. **Privacidad.** Con un servicio en la nube (Groq) solo se envían los casos **ficticios** del benchmark, nunca expedientes
   reales ni datos personales. El modo por defecto del proyecto es 100 % local.
5. **Git.** Trabaja en una rama tuya creada desde `claude/keen-edison-n2xtbf` (por ejemplo `manu/<tema>`) o directamente en esa
   rama si Guillermo lo acuerda. No hagas `push --force`, no reescribas historia ya subida, no toques `main`, `dev` ni
   `version-actual` y no abras PRs salvo que Manu lo pida. Commits pequeños, con mensaje claro en español.
6. **Antes de dar algo por hecho:** ejecuta `python -m pytest`. No des por buena una modificación con tests en rojo.
7. **No toques las cifras del Acta** ni los resultados reales guardados (`data/processed/evaluacion_*.txt`,
   `data/resultados/`). Los resultados nuevos se añaden con etiqueta propia, no se sobrescriben.
8. **Pide confirmación** antes de acciones difíciles de revertir o visibles para otros (borrar ramas, publicar, subir datos
   a servicios externos, instalar software global).

## 2. Arquitectura (resumen)

Flujo del juicio (LangGraph, `abogacia/grafo/`):

```
ingesta -> Perito -> [Fiscal || Defensor] -> Validador (por parte, hasta 2 reintentos) -> [réplica opcional] -> Juez
```

- `abogacia/config.py`: toda la configuración (variables de `.env`), perfiles de modelos, presupuesto de contexto.
- `abogacia/llm.py`: cliente de modelos. `OllamaBackend` (`/api/chat` con `format` = JSON Schema, `num_ctx`, `seed`,
  `keep_alive`), `OpenAICompatBackend` (LM Studio, llama.cpp, vLLM, NIM y también Groq), `FakeBackend` para tests.
  `LLM.estructurado()` valida con Pydantic y reintenta con el error de validación (`LLM_REINTENTOS_FORMATO`).
- `abogacia/agentes/`: `prompts.py` (system prompts que empiezan por `ROL: X`), `esquemas.py` (esquemas "laxos" para el LLM),
  `citas.py` (normaliza `art. 234.1 CP` a `art_234`, ignora otras normas como `LO 10/1995` o la Constitución),
  `agentes.py` (crear_perito/crear_parte/crear_replica/crear_juez). El LLM propone; **el código** asigna IDs (E1..En),
  `id_caso`, aviso legal y `verificado_rag`.
- `abogacia/schemas.py`: esquemas estrictos del dominio (Pydantic). `abogacia/ids.py`: formato de IDs y citas (`art_234`, `art_31_bis`).
- `abogacia/grafo/validador.py`: validación determinista (evidencias existentes, artículos existentes, escrito con citas).
- `abogacia/ingesta.py`: PDF/TXT a texto, saneado, detector de prompt injection, delimitadores `<<<EXPEDIENTE ... FIN_EXPEDIENTE>>>`.
- `abogacia/rag/`: `boe_parser.py` y `chunking.py` (Código Penal a artículos), `indice.py` (ChromaDB), `embeddings.py`
  (bge-m3 por Ollama; sentence-transformers opcional), `bm25.py` (BM25 en Python puro), `consulta.py` (búsqueda híbrida con
  RRF K=60; degrada a BM25 si no hay índice o Ollama).
- `abogacia/pipeline.py`: `Pipeline` y `Opciones` (réplica, ablaciones `usar_rag` / `usar_validador`).
- `abogacia/evaluacion.py`: métricas del Acta y guardado/lectura de resultados. `abogacia/exportar.py`: sentencia a PDF.
- `app/prototipo.py`: interfaz Streamlit (modo Local y modo Demo con agentes de mentira).
- Documentación detallada: `docs/arquitectura.md`, `docs/rag.md`, `docs/benchmark.md`, `docs/modelos_locales.md`,
  `docs/estado_y_pendientes.md`.

Decisiones de diseño que **no** debes deshacer sin consultarlo:
- El Juez no ve el expediente en bruto (evita que sea sesgado por texto sin validar ni inyecciones).
- Los IDs y el aviso de "no tiene validez jurídica" los pone el código, no el modelo.
- El Juez usa una familia de modelo distinta a la de las partes ("otro proveedor" del Acta).
- Las partes usan dos pasos (formular consultas, luego redactar) en vez de tool-calling nativo, porque los modelos pequeños
  fallan con herramientas.
- Presupuesto de contexto: ningún prompt debe superar `NUM_CTX`; hay un test que lo comprueba (`test_los_prompts_caben_en_la_ventana_de_contexto`).

## 3. Comandos

```bash
source .venv/bin/activate
python -m pytest                              # tests (rápidos, sin Ollama)
python -m scripts.comprobar_entorno           # diagnóstico
python -m scripts.instalar_modelos            # descarga modelos del perfil
python -m scripts.indexar                     # índice del Código Penal (necesita Ollama con bge-m3)
python -m scripts.consultar "robo con violencia" --modo hibrido
python -m scripts.evaluar_recuperacion --modo palabras|vectorial|hibrido
python -m scripts.ejecutar_caso BM-01 [--replica] [--pdf salida.pdf]
python -m scripts.evaluar_benchmark [--casos BM-01 BM-05] [--sin-rag] [--sin-validador] [--replica] [--modelo-juez X] [--etiqueta nombre]
python -m scripts.validar_benchmark           # valida formato de los casos
python -m scripts.generar_pdfs_benchmark      # regenera benchmark/pdf/*.pdf
python -m scripts.exportar_diagrama           # regenera docs/*.mmd
streamlit run app/prototipo.py
```

Ejecuta los scripts desde la raíz del repo y con `python -m`. Los benchmarks largos, lánzalos en segundo plano con la salida
a un fichero y consúltalo (`PYTHONUNBUFFERED=1` o `python -u` para que el log no se quede en el búfer).

## 4. Variables de `.env` importantes

`PERFIL` (ligero|estandar|potente), `MODELO_PERITO`, `MODELO_PARTES`, `MODELO_JUEZ`, `NUM_CTX` (8192), `KEEP_ALIVE`,
`LLM_TIMEOUT`, `LLM_SEED`, `LLM_CACHE` (1 activa la caché en disco; falsea latencias), `MAX_CHARS_EXPEDIENTE`,
`LLM_BACKEND` (ollama|openai), `OLLAMA_URL`, `LLM_URL`, `LLM_API_KEY`, `EMBEDDING_BACKEND` (ollama|sentence-transformers),
`MAX_REINTENTOS`. Ver `.env.example`.

## 5. Estado y prioridades

Mira `Manu/TAREAS.md`. Resumen: (1) dejar listo y probar el modo Groq; (2) acelerar el modo local con medidas reales;
(3) mejorar el RAG (en BM-01 se recuperaron artículos irrelevantes) y medir la búsqueda híbrida; (4) ejecutar el benchmark
completo y las ablaciones, con el modelo anotado; (5) apoyar al equipo con la revisión ciega y el informe.

## 6. Cómo trabajar

- Antes de cambiar nada, lee el módulo y su test. Cambia lo mínimo necesario y añade un test para cada comportamiento nuevo.
- Los tests usan `tests/fake_ollama.py` (servidor HTTP falso) y `tests/guion.py` (respuestas guionizadas). Para probar
  reintentos 429 o salidas no JSON amplía el servidor falso, no mockees `requests`.
- Cuando midas algo, guarda el comando exacto, el modelo, el perfil, la fecha y el resultado en `data/resultados/` o en un doc.
- Mantén la compatibilidad con Python 3.11 y 3.13. No añadas dependencias pesadas (PyTorch) a `requirements.txt`.
- Mantén los textos de prompts y docs en español y en un tono sobrio. El aviso legal ("sin validez jurídica") no se quita.
- No hagas refactors grandes ni cambies el nombre de módulos públicos; el equipo usa estos nombres en el informe.
- Si algo del enunciado o del Acta es ambiguo, pregunta a Manu antes de decidir.

## 7. Trampas conocidas

- Los nombres de modelos de Ollama y de Groq se escribieron de memoria. Verifica que existen (`ollama list`, documentación de Groq).
- Python escribe con búfer cuando la salida va a un fichero: un benchmark puede parecer colgado. Usa `python -u`.
- `data/chroma/` no se versiona; si cambias de modelo de embeddings hay que reindexar (`python -m scripts.indexar`).
- Un `.env` antiguo con `EMBEDDING_MODEL=BAAI/bge-m3` se acepta (se traduce a `bge-m3` para Ollama).
- Latencia: Ollama con tres modelos distintos en 8 GB de RAM descarga y recarga modelos; un solo modelo y `NUM_CTX=4096`
  probablemente ayude (hipótesis, hay que medirlo).
- Con modelos de 3B es normal que fallen formatos JSON o citen artículos dudosos: el Validador y los reintentos existen por eso.
- El caso BM-09 contiene una inyección de prompt a propósito; BM-10 tiene fechas contradictorias a propósito.
