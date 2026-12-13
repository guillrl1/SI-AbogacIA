# Estado del proyecto y pendientes antes de la entrega

Este documento separa con claridad lo que está **verificado** de lo que **todavía hay que ejecutar en el equipo del grupo**.
Las cifras del informe deben salir de ejecutar el código (`docs/benchmark.md`), no de este documento.

## Verificado (tests automáticos, `python -m pytest`)

| Qué | Cómo se comprueba |
|---|---|
| Grafo LangGraph: paralelismo, bucle de corrección por parte, descarte tras 2 reintentos, réplica opcional, ablaciones | `tests/test_grafo.py`, `tests/test_agentes.py` |
| Agentes con LLM: formatos, normalización de citas (`art. 234.1 CP` → `art_234`), consultas al RAG, Juez que solo ve material verificado, reintento ante sentencias incoherentes | `tests/test_agentes.py` con un LLM simulado |
| Cliente de Ollama: `format` con JSON Schema, `num_ctx`, modelos ausentes, servidor apagado, caché | `tests/test_llm.py` contra un **servidor HTTP que imita la API de Ollama** |
| Pipeline completo y métricas del Acta | `tests/test_evaluacion_e2e.py` (mismo servidor simulado) |
| Ingesta y protección frente a prompt injection | `tests/test_ingesta.py`; BM-09 dispara el detector y los otros 9 casos no |
| RAG: troceado, índice, búsqueda híbrida, respaldo a BM25, embeddings vía Ollama | `tests/test_rag.py`, `tests/test_codigo_penal_real.py` |
| Interfaz (demo y modo local) y exportación a PDF | `tests/test_app.py` (AppTest de Streamlit), `tests/test_evaluacion_e2e.py` |
| Scripts de entorno e instalación de modelos; compatibilidad con un `.env` antiguo (`EMBEDDING_MODEL=BAAI/bge-m3`) | `tests/test_scripts.py` |
| Presupuesto de contexto: ningún prompt supera `NUM_CTX` con el expediente al límite y artículos largos | `tests/test_agentes.py` |
| Citas a otras normas («LO 10/1995», «art. 24 de la Constitución») no se confunden con artículos del Código Penal | `tests/test_agentes.py`, `tests/test_ids.py` |
| Índice de H2 creado con sentence-transformers sin esa librería instalada: degrada a palabras clave con aviso | `tests/test_rag.py` |
| Suite completa con Python 3.11 y 3.13 en un entorno limpio con solo `requirements.txt` (sin PyTorch) | ejecutada al desarrollar |
| Calidad de la búsqueda por palabras clave sobre el Código Penal real | `python -m scripts.evaluar_recuperacion --modo palabras` (16/23 en acierto@5) |

El LLM simulado (`tests/guion.py`) devuelve respuestas fijas: demuestra que los cables, los formatos y el bucle de corrección
funcionan, **no** que un modelo real razone bien.

## No verificado (hay que ejecutarlo con Ollama en un equipo real)

Al escribir este documento no se había ejecutado ningún modelo real. **Actualización del 12-12-2026:** ya se ha ejecutado
con modelos reales: BM-01 y BM-02 en local (perfil `ligero`) y los 10 casos con Groq
(`data/resultados/benchmark_groq10_20261212-172610.md`, recalculado con las métricas revisadas en
`..._recalculado.md`). El detalle, los fallos vistos y lo pendiente están en `Manu/SEGUIMIENTO.md`.

1. **Funcionamiento con modelos reales**: `python -m scripts.comprobar_entorno`, `python -m scripts.instalar_modelos` y
   `python -m scripts.ejecutar_caso BM-01`. Si un modelo no devuelve JSON válido o es demasiado lento, cambia el perfil o los
   `MODELO_*` en `.env` (`docs/modelos_locales.md`).
2. **Índice vectorial con bge-m3 vía Ollama** (`python -m scripts.indexar`) y la **medición de la búsqueda híbrida**
   (`python -m scripts.evaluar_recuperacion`); hoy solo constan las cifras vectorial (H2) y BM25.
3. **Métricas del benchmark** (`python -m scripts.evaluar_benchmark`): fidelidad, citas, formato, concordancia de fallo, *in dubio
   pro reo*, equilibrio y latencia. Después, las comparativas (`--modelo-juez`) y las ablaciones (`--sin-rag`, `--sin-validador`).
4. **Latencia**: el criterio del Acta (mediana ≤ 45 s, p95 ≤ 60 s) se planteó para APIs remotas. Con modelos locales en un
   portátil modesto lo esperable es mucho más (minutos); conviene decirlo en el informe y proponer el umbral realista tras medirlo.

## Pendiente de las personas del equipo (no automatizable)

* **Revisión ciega de los 10 casos** (`benchmark/casos/*.json`, hoy `BORRADOR` y sin `revisiones`): cada caso lo leen los otros dos
  miembros sin ver el veredicto de referencia; solo entonces pasa a `APROBADO`.
* **Revisión manual de la pertinencia de las citas** y **prueba de usabilidad** con 3-5 voluntarios.
* **Informe del proyecto, presentación y vídeo de demo** con los resultados reales.
* Regenerar `docs/grafo.png` si se quiere que la imagen incluya el nodo de réplica (`docs/grafo.mmd` ya lo recoge; el PNG se
  hace con [mermaid.live](https://mermaid.live)).
