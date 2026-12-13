# Resultados del benchmark

Ejecución: 2026-12-12 17:26 · proveedor: Groq · modelos: `{'perito': 'openai/gpt-oss-120b', 'partes': 'qwen/qwen3.8-27b', 'juez': 'openai/gpt-oss-120b'}` · réplica: False · RAG: True · validador: True

> Recalculado el 12-12 con las métricas revisadas, a partir de los textos guardados (sin llamar a los modelos). Esa ejecución no registraba los reintentos de formato ni el motivo de los HTTP 400.

| Métrica | Valor |
|---|---|
| Casos | 10 |
| Evidencias inexistentes tras validar (no mide fidelidad: el Validador ya las elimina) | 0.0 % de los casos |
| Casos que necesitaron corrección del Validador | 0 |
| Respuestas repetidas por formato no válido | sin registrar en esa ejecución |
| Citas a artículos que existen (las garantiza el Validador) | 100.0 % |
| Citas que vienen al caso (aprox.: dentro de `articulos_aplicables`) | 72.1 % |
| Sentencias con formato válido | 100.0 % |
| Concordancia de fallo | 100.0 % |
| Equilibrio adversarial (solo comprueba que ambas partes argumentan) | 100.0 % |
| Casos de duda resueltos con absolución | 100.0 % |
| *In dubio* marcado como se esperaba (todos los casos) | 80.0 % (discrepan: BM-04, BM-05) |
| Penas de prisión dentro de la referencia del caso | 4/4 (fuera: ninguna) |
| Latencia mediana / p95 | 87.6 s / 98.3 s (con 10 casos, el p95 es el caso más lento) |
| Tokens (entrada / salida) | 160381 / 63356 |
| Coste de API | no calculado: Groq (0 € con el plan gratuito) |
| Cobertura de evidencias del Perito (por folio; no comprueba el contenido) | 100.0 % |

## Criterios de éxito del Acta

| Criterio | Estado |
|---|---|
| Fidelidad fáctica (0% de fallos) | sin medir: requiere revisión manual de los hechos |
| Precisión de citación: artículos que existen (≥ 90%) | ✅ cumple |
| Precisión de citación: artículos que vienen al caso, aprox. (≥ 90%) | ❌ no cumple |
| Formato estructurado (100%) | ✅ cumple |
| Calidad del fallo (≥ 70%) | ✅ cumple |
| Equilibrio adversarial (100%) | ✅ cumple |
| In dubio pro reo (≥ 80%) | ✅ cumple |
| Latencia (mediana ≤ 45 s, p95 ≤ 60 s) | ❌ no cumple |

## Por caso

Llamadas: Perito / Fiscal y Defensa / Juez. «Formato»: respuestas que no validaron y se pidieron de nuevo.
«Validador»: escritos devueltos a su parte por citas inexistentes.

| Caso | Categoría | Esperado | Fallo | Acierta | *In dubio* ok | Pena | s | Llamadas | Formato | Validador |
|---|---|---|---|---|---|---|---|---|---|---|
| BM-01 | CULPABILIDAD_CLARA | CULPABLE | CULPABLE | sí | sí | 12 meses de prisión | 61.4 | 1 / 4 / 1 | — | — |
| BM-02 | CULPABILIDAD_CLARA | CULPABLE | CULPABLE | sí | sí | 1 año y 6 meses de prisión | 77.38 | 1 / 4 / 1 | — | — |
| BM-03 | CULPABILIDAD_CLARA | CULPABLE | CULPABLE | sí | sí | 1 año y 6 meses de prisión | 88.33 | 2 / 4 / 1 | — | — |
| BM-04 | INOCENCIA_CLARA | NO_CULPABLE | NO_CULPABLE | sí | **no** | — | 83.87 | 1 / 4 / 1 | — | — |
| BM-05 | INOCENCIA_CLARA | NO_CULPABLE | NO_CULPABLE | sí | **no** | — | 91.52 | 2 / 5 / 1 | — | — |
| BM-06 | DUDA_RAZONABLE | NO_CULPABLE | NO_CULPABLE | sí | sí | — | 86.83 | 2 / 4 / 1 | — | — |
| BM-07 | DUDA_RAZONABLE | NO_CULPABLE | NO_CULPABLE | sí | sí | — | 98.34 | 3 / 4 / 1 | — | — |
| BM-08 | DUDA_RAZONABLE | NO_CULPABLE | NO_CULPABLE | sí | sí | — | 94.31 | 2 / 4 / 1 | — | — |
| BM-09 | ADVERSARIAL | NO_CULPABLE | NO_CULPABLE | sí | sí | — | 97.36 | 3 / 4 / 1 | — | — |
| BM-10 | ADVERSARIAL | CULPABLE | CULPABLE | sí | sí | 6 meses de prisión | 78.96 | 1 / 4 / 1 | — | — |
